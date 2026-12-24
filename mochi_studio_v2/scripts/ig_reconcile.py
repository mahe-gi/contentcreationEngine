#!/usr/bin/env python3
"""Read-only Instagram media reconciliation & revision-queue conflict analyzer.

Safety guarantees:
- Strictly HTTP GET read-only calls to the official Meta Graph API.
- NEVER modifies episode_history.json, carousel_history.json, story_history.json,
  publishing_log.json, revision_queue.json, or any manifest.json.
- NEVER auto-marks uncertain matches as published.
- Redacts all access tokens and app secrets from logs and persisted JSON.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from analytics_collector import _get_json
from automation_core import (
    DEFAULT_ROOT,
    IST,
    atomic_write_json,
    load_json_safe,
    now_ist,
    redact_text,
)
from meta_ig_check import DEFAULT_ENV_PATH, detect_api_host, load_env_file

RECON_REL_PATH = Path("logs") / "instagram_reconciliation.json"


def _to_ist_iso(raw_ts: str | None) -> str | None:
    if not raw_ts:
        return None
    s = raw_ts.strip()
    if s.endswith("+0000"):
        s = s[:-5] + "+00:00"
    elif s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).isoformat(timespec="seconds")
    except Exception:
        return raw_ts


def _norm_text(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _match_candidates(
    media: dict[str, Any],
    episodes: list[dict[str, Any]],
    carousels: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    cap = _norm_text(media.get("caption"))
    cap_raw = media.get("caption") or ""
    mtype = str(media.get("media_type") or "").upper()
    ptype = str(media.get("media_product_type") or "").upper()
    hits: list[dict[str, Any]] = []

    if ptype == "REELS" or mtype == "VIDEO":
        for ep in episodes:
            chars = [c for c in (ep.get("japanese_characters") or []) if c]
            title_words = [w for w in re.findall(r"[a-z]{4,}", _norm_text(ep.get("title"))) if w not in ("this", "that", "what", "when", "does", "mean", "kanji", "japanese", "word", "with", "from")]
            score = 0
            reasons = []
            char_hits = [c for c in chars if c in cap_raw]
            if char_hits:
                score += 40 * len(char_hits)
                reasons.append(f"characters {','.join(char_hits)}")
            vocab_hits = []
            for v in (ep.get("vocabulary") or []):
                rom = _norm_text(v.get("romaji"))
                if rom and len(rom) >= 3 and re.search(rf"\b{re.escape(rom)}\b", cap):
                    vocab_hits.append(rom)
                ch = v.get("character") or ""
                if ch and ch in cap_raw and ch not in char_hits:
                    vocab_hits.append(ch)
            if vocab_hits:
                score += 25 * min(len(vocab_hits), 3)
                reasons.append(f"vocab {','.join(vocab_hits[:3])}")
            word_hits = [w for w in title_words if w in cap]
            if len(word_hits) >= 2:
                score += 15 * min(len(word_hits), 3)
                reasons.append(f"keywords {','.join(word_hits[:3])}")
            ep_num = (ep.get("episode_number") or "").lower()
            if ep_num and ep_num in cap:
                score += 30
                reasons.append(f"tag {ep.get('episode_number')}")
            if score >= 25:
                hits.append({
                    "kind": "episode",
                    "id": ep.get("episode_number"),
                    "title": ep.get("title"),
                    "score": min(score, 100),
                    "confidence": "high" if score >= 60 else "medium",
                    "reason": "; ".join(reasons),
                })

    if mtype == "CAROUSEL_ALBUM":
        for c in carousels:
            title_words = [w for w in re.findall(r"[a-z]{4,}", _norm_text(c.get("title"))) if w not in ("this", "that", "your", "help", "with", "from")]
            word_hits = [w for w in title_words if w in cap]
            score = 0
            reasons = []
            src = (c.get("source_episode") or "").lower()
            if src and src in cap:
                score += 40
                reasons.append(f"episode {c.get('source_episode')}")
            if len(word_hits) >= 2:
                score += 20 * min(len(word_hits), 3)
                reasons.append(f"keywords {','.join(word_hits[:3])}")
            if "明" in cap_raw and "bright" in cap and "akarui" in _norm_text(c.get("carousel_id")):
                score += 60
                reasons.append("明/bright caption cue")
            if score >= 30:
                hits.append({
                    "kind": "carousel",
                    "id": c.get("carousel_id"),
                    "title": c.get("title"),
                    "score": min(score, 100),
                    "confidence": "high" if score >= 60 else "medium",
                    "reason": "; ".join(reasons),
                })

    hits.sort(key=lambda h: h["score"], reverse=True)
    return hits


def detect_revision_conflicts(root: Path) -> list[dict[str, Any]]:
    rq = load_json_safe(root / "revision_queue.json", {"items": []})
    cal = load_json_safe(root / "content_calendar.json", {"daily_packs": []})
    mf_by_date: dict[str, dict[str, Any]] = {}
    daily = root / "daily_content"
    if daily.is_dir():
        for mp in daily.glob("*/manifest.json"):
            mf = load_json_safe(mp)
            if not mf.get("supplemental"):
                mf_by_date[str(mf.get("date") or mp.parent.name)] = mf

    conflicts: list[dict[str, Any]] = []
    for item in rq.get("items", []):
        if item.get("status") != "pending":
            continue
        due = str(item.get("due_date") or "")
        fmt = str(item.get("target_format") or "")
        if fmt == "carousel" and due in mf_by_date:
            mf = mf_by_date[due]
            car_slot = next((s for s in mf.get("slots", []) if s.get("content_type") == "carousel"), None)
            if car_slot and car_slot.get("approval_status") == "approved" and not car_slot.get("published_confirmed"):
                ep_slot = str(car_slot.get("episode_id") or "")
                rev_ep = str(item.get("episode_number") or "")
                if rev_ep and rev_ep not in ep_slot:
                    # Find first open future date (no approved carousel)
                    dt = datetime.fromisoformat(due).date()
                    rec_date = None
                    for offset in range(1, 10):
                        cand = (dt + timedelta(days=offset)).isoformat()
                        cand_mf = mf_by_date.get(cand)
                        cand_car = next((s for s in (cand_mf or {}).get("slots", []) if s.get("content_type") == "carousel"), None)
                        if not cand_car or cand_car.get("approval_status") != "approved":
                            rec_date = cand
                            break
                    conflicts.append({
                        "episode_number": rev_ep,
                        "stage": item.get("stage"),
                        "target_format": fmt,
                        "due_date": due,
                        "conflicts_with": f"{ep_slot} Carousel (13:00 IST)",
                        "conflict_reason": (
                            f"{rev_ep} Day-1 reinforcement carousel is due on {due}, "
                            f"but {due} already has an approved {ep_slot} carousel scheduled at 13:00 IST."
                        ),
                        "recommended_deferred_date": rec_date or (dt + timedelta(days=1)).isoformat(),
                        "resolution_status": "needs_deferral_approval",
                        "preserved_existing": True,
                    })
    return conflicts


def reconcile_instagram(
    root: Path,
    *,
    env_path: Path = DEFAULT_ENV_PATH,
    save_report: bool = True,
) -> dict[str, Any]:
    env_vals = load_env_file(env_path)
    tok = os.environ.get("IG_ACCESS_TOKEN") or env_vals.get("IG_ACCESS_TOKEN") or ""
    ig_id = os.environ.get("IG_USER_ID") or env_vals.get("IG_USER_ID") or ""
    secrets = [tok, env_vals.get("META_APP_SECRET") or ""]
    if not tok or not ig_id:
        return {"ok": False, "error": "Missing IG_ACCESS_TOKEN or IG_USER_ID."}

    host = detect_api_host(tok, os.environ.get("IG_API_HOST") or env_vals.get("IG_API_HOST") or "auto")
    ver = os.environ.get("META_GRAPH_VERSION") or env_vals.get("META_GRAPH_VERSION") or "v22.0"

    # 1. Account baseline
    acct_code, acct_data = _get_json(
        f"{host}/{ver}/{ig_id}?{urllib.parse.urlencode({'fields': 'id,username,followers_count,media_count', 'access_token': tok})}",
        secrets,
    )
    account = {
        "id": acct_data.get("id") if acct_code == 200 else ig_id,
        "username": acct_data.get("username") if acct_code == 200 else None,
        "followers_count": acct_data.get("followers_count") if acct_code == 200 else None,
        "media_count": acct_data.get("media_count") if acct_code == 200 else None,
    }

    # 2. Fetch all accessible published media (paginated)
    media_items: list[dict[str, Any]] = []
    fields = "id,caption,media_type,media_product_type,permalink,thumbnail_url,media_url,timestamp,like_count,comments_count"
    next_url: str | None = f"{host}/{ver}/{ig_id}/media?{urllib.parse.urlencode({'fields': fields, 'limit': 50, 'access_token': tok})}"
    api_error = None
    pages = 0
    while next_url and pages < 10:
        code, data = _get_json(next_url, secrets)
        pages += 1
        if code != 200:
            api_error = redact_text(json.dumps(data.get("error") or data), secrets)
            break
        media_items.extend(data.get("data") or [])
        nxt = (data.get("paging") or {}).get("next")
        next_url = nxt if isinstance(nxt, str) and nxt.startswith("https://") else None

    # 3. Also check active (non-expired) Stories read-only
    active_stories: list[dict[str, Any]] = []
    sc, sd = _get_json(
        f"{host}/{ver}/{ig_id}/stories?{urllib.parse.urlencode({'fields': 'id,media_type,media_product_type,permalink,thumbnail_url,timestamp', 'access_token': tok})}",
        secrets,
    )
    if sc == 200:
        active_stories = sd.get("data") or []

    # 4. Load local records (READ-ONLY)
    ep_hist = load_json_safe(root / "episode_history.json", {"episodes": []})
    car_hist = load_json_safe(root / "carousel_history.json", {"carousels": []})
    st_hist = load_json_safe(root / "story_history.json", {"stories": []})
    pub_log = load_json_safe(root / "publishing_log.json", {"records": []})

    episodes = ep_hist.get("episodes", [])
    carousels = car_hist.get("carousels", [])
    stories = st_hist.get("stories", [])
    pub_by_mid = {str(r.get("ig_media_id") or ""): r for r in pub_log.get("records", []) if r.get("ig_media_id")}
    ep_by_mid = {str(e.get("ig_media_id") or ""): e for e in episodes if e.get("ig_media_id")}
    ep_by_perm = {str(e.get("permalink") or "").rstrip("/"): e for e in episodes if e.get("permalink")}
    car_by_mid = {str(c.get("ig_media_id") or ""): c for c in carousels if c.get("ig_media_id")}

    # 5. Reconcile every Instagram media item
    reconciled_media: list[dict[str, Any]] = []
    matched_local_ids: dict[str, list[str]] = {}
    potential_duplicates: list[dict[str, Any]] = []
    seen_caps: dict[str, str] = {}

    for m in media_items:
        mid = str(m.get("id") or "")
        perm = str(m.get("permalink") or "")
        perm_norm = perm.rstrip("/")
        ts_ist = _to_ist_iso(m.get("timestamp"))
        cap = m.get("caption") or ""
        cap_sig = _norm_text(cap)[:120]
        if cap_sig and cap_sig in seen_caps:
            potential_duplicates.append({
                "type": "similar_caption_on_instagram",
                "media_ids": [seen_caps[cap_sig], mid],
                "snippet": cap[:80],
            })
        elif cap_sig:
            seen_caps[cap_sig] = mid

        thumb = m.get("thumbnail_url") or (m.get("media_url") if str(m.get("media_type")).upper() == "IMAGE" else None)
        pub_rec = pub_by_mid.get(mid)
        ep_exact = ep_by_mid.get(mid) or (ep_by_perm.get(perm_norm) if perm_norm else None)
        car_exact = car_by_mid.get(mid)

        classification = "unmatched_instagram_post"
        matched_local = None
        candidates: list[dict[str, Any]] = []
        requires_confirmation = False
        duplicate_risk = False

        if pub_rec:
            is_manual = str(pub_rec.get("publish_method") or "").lower() == "manual" or bool(pub_rec.get("confirmed_by_user"))
            classification = "manual_published_confirmed" if is_manual else "auto_published"
            slot_key = str(pub_rec.get("slot_key") or "")
            m_ep = re.search(r"(EP\d{3}(?:-EP\d{3})?)", slot_key)
            matched_local = {
                "kind": pub_rec.get("content_type") or "reel",
                "id": m_ep.group(1) if m_ep else (ep_exact.get("episode_number") if ep_exact else slot_key),
                "title": ep_exact.get("title") if ep_exact else slot_key,
                "source": "publishing_log.json (manual confirmation)" if is_manual else "publishing_log.json (exact ig_media_id)",
            }
            matched_local_ids.setdefault(str(matched_local["id"]), []).append(mid)
        elif ep_exact:
            classification = "manual_published_confirmed"
            matched_local = {
                "kind": "episode",
                "id": ep_exact.get("episode_number"),
                "title": ep_exact.get("title"),
                "source": "episode_history.json (exact id/permalink)",
            }
            matched_local_ids.setdefault(str(matched_local["id"]), []).append(mid)
        elif car_exact:
            classification = "manual_published_confirmed"
            matched_local = {
                "kind": "carousel",
                "id": car_exact.get("carousel_id"),
                "title": car_exact.get("title"),
                "source": "carousel_history.json (exact ig_media_id)",
            }
            matched_local_ids.setdefault(str(matched_local["id"]), []).append(mid)
        else:
            candidates = _match_candidates(m, episodes, carousels)
            if candidates:
                top = candidates[0]
                classification = "manual_match_candidate"
                requires_confirmation = True
                duplicate_risk = True
                matched_local_ids.setdefault(f"candidate:{top['id']}", []).append(mid)

        reconciled_media.append({
            "ig_media_id": mid,
            "media_type": m.get("media_type"),
            "media_product_type": m.get("media_product_type"),
            "timestamp_utc": m.get("timestamp"),
            "published_at_ist": ts_ist,
            "published_date_ist": ts_ist[:10] if ts_ist else None,
            "caption": cap,
            "permalink": perm,
            "thumbnail_url": thumb,
            "like_count": m.get("like_count"),
            "comments_count": m.get("comments_count"),
            "classification": classification,
            "matched_local": matched_local,
            "match_candidates": candidates,
            "requires_manual_confirmation": requires_confirmation,
            "duplicate_risk": duplicate_risk,
        })

    # Detect local items matched to >1 IG post
    for lid, mids in matched_local_ids.items():
        if len(mids) > 1:
            potential_duplicates.append({
                "type": "multiple_ig_posts_for_local_item",
                "local_id": lid,
                "media_ids": mids,
            })

    # Check active stories
    story_items = []
    for sm in active_stories:
        ts_ist = _to_ist_iso(sm.get("timestamp"))
        story_items.append({
            "ig_media_id": str(sm.get("id") or ""),
            "media_type": sm.get("media_type"),
            "published_at_ist": ts_ist,
            "permalink": sm.get("permalink"),
            "thumbnail_url": sm.get("thumbnail_url"),
        })

    # Summarize local items confirmed vs suspected
    confirmed_auto_ids = {r["matched_local"]["id"] for r in reconciled_media if r["classification"] == "auto_published" and r.get("matched_local")}
    suspected_local_ids: dict[str, dict[str, Any]] = {}
    for r in reconciled_media:
        if r["classification"] == "manual_match_candidate" and r["match_candidates"]:
            top = r["match_candidates"][0]
            suspected_local_ids[str(top["id"])] = {
                "ig_media_id": r["ig_media_id"],
                "permalink": r["permalink"],
                "published_at_ist": r["published_at_ist"],
                "confidence": top["confidence"],
                "score": top["score"],
                "reason": top["reason"],
            }

    # Revision queue conflicts
    conflicts = detect_revision_conflicts(root)

    # Counts summary (strictly factual)
    counts = {
        "total_ig_media_fetched": len(reconciled_media),
        "account_media_count": account.get("media_count"),
        "active_stories_fetched": len(story_items),
        "auto_published": sum(1 for r in reconciled_media if r["classification"] == "auto_published"),
        "manual_published_confirmed": sum(1 for r in reconciled_media if r["classification"] == "manual_published_confirmed"),
        "manual_match_candidates": sum(1 for r in reconciled_media if r["classification"] == "manual_match_candidate"),
        "unmatched_instagram_posts": sum(1 for r in reconciled_media if r["classification"] == "unmatched_instagram_post"),
        "potential_duplicates": len(potential_duplicates),
        "confirmed_local_carousels_manual": sum(1 for c in carousels if c.get("published_confirmed") and not c.get("ig_media_id")),
        "total_likes_across_fetched": sum(int(r["like_count"]) for r in reconciled_media if isinstance(r.get("like_count"), int)),
        "total_comments_across_fetched": sum(int(r["comments_count"]) for r in reconciled_media if isinstance(r.get("comments_count"), int)),
    }

    report = {
        "schema_version": "1.0",
        "ok": api_error is None,
        "api_error": api_error,
        "synced_at_ist": now_ist().isoformat(timespec="seconds"),
        "account": account,
        "counts": counts,
        "instagram_media": reconciled_media,
        "active_stories": story_items,
        "suspected_local_matches": suspected_local_ids,
        "potential_duplicates": potential_duplicates,
        "revision_conflicts": conflicts,
        "note": (
            "Read-only reconciliation snapshot. History files were NOT modified. "
            "Expired Stories (>24h) are not returned by Meta's /stories endpoint."
        ),
    }

    if save_report:
        out_path = root / RECON_REL_PATH
        out_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(out_path, report)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Read-only Instagram media reconciliation")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--no-save", action="store_true")
    args = ap.parse_args()
    rep = reconcile_instagram(Path(args.root).resolve(), save_report=not args.no_save)
    # Print sanitized summary only
    print(json.dumps({
        "ok": rep.get("ok"),
        "api_error": rep.get("api_error"),
        "synced_at_ist": rep.get("synced_at_ist"),
        "account": rep.get("account"),
        "counts": rep.get("counts"),
        "instagram_media": [
            {
                "ig_media_id": m["ig_media_id"],
                "type": m["media_type"],
                "product": m["media_product_type"],
                "published_at_ist": m["published_at_ist"],
                "likes": m["like_count"],
                "comments": m["comments_count"],
                "classification": m["classification"],
                "matched_local": m["matched_local"],
                "top_candidate": m["match_candidates"][0] if m["match_candidates"] else None,
                "permalink": m["permalink"],
                "caption_head": (m["caption"] or "")[:90].replace("\n", " "),
            }
            for m in rep.get("instagram_media", [])
        ],
        "active_stories": len(rep.get("active_stories", [])),
        "potential_duplicates": rep.get("potential_duplicates"),
        "revision_conflicts": rep.get("revision_conflicts"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
