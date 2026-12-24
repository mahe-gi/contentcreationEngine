#!/usr/bin/env python3
"""Read-only Instagram analytics collector & weekly performance report generator.

Honesty invariants:
- Never fabricates unavailable metrics. Missing/unsupported values remain strictly null.
- Never blocks publishing if analytics permissions or network are unavailable.
- Preserves historical `snapshots[]` and `account_snapshots[]` with duplicate prevention.
- Checks token permissions (`instagram_manage_insights` / `instagram_business_manage_insights`)
  and caches redacted token health metadata without ever printing secrets.
- Supports follower growth, views, reach, likes, comments, saves, shares, watch time,
  average watch time, individual Reel/Carousel performance, topic rankings, Character
  vs Regular Reel comparison, and evidence-based weekly growth recommendations.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    load_json_safe,
    log_event,
    now_ist,
    notify,
    process_lock,
    redact_text,
    retry_backoff,
    today_ist_iso,
)
from meta_ig_check import (
    DEFAULT_ENV_PATH,
    DEFAULT_STATUS_CACHE_PATH,
    INSIGHTS_SCOPES,
    compute_expiration_warning,
    detect_api_host,
    fmt_ts,
    load_env_file,
)

WINDOWS_HOURS = [
    ("24h", 20.0, 48.0),
    ("72h", 48.0, 120.0),
    ("7d", 120.0, 240.0),
]

_EP_RE = re.compile(r"\b((?:EP|CH)\d+(?:-EP\d+)?)\b", re.IGNORECASE)


def parse_episode_id_from_slot_key(slot_key: str | None) -> str | None:
    if not slot_key:
        return None
    m = _EP_RE.search(str(slot_key))
    return m.group(1).upper() if m else None


def _norm_ep_key(ep_id: str | None) -> str | None:
    if not ep_id:
        return None
    s = str(ep_id).strip().upper()
    if s.startswith("EP"):
        return s[2:].zfill(3) if s[2:].isdigit() else s
    if s.isdigit():
        return s.zfill(3)
    return s


def _get_json(url: str, secrets: list[str], timeout: int = 20) -> tuple[int, dict[str, Any]]:
    """Bounded retry GET returning sanitized JSON (never leaks URLs or secrets)."""
    def _do() -> tuple[int, dict[str, Any]]:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                raise
            raw = e.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(redact_text(raw, secrets))
            except Exception:
                data = {"error": {"message": redact_text(raw[:240], secrets)}}
            return e.code, data

    try:
        return retry_backoff(
            _do,
            attempts=3,
            base_delay=1.0,
            retry_if=lambda e: isinstance(e, (urllib.error.URLError, TimeoutError, urllib.error.HTTPError)),
        )
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(redact_text(raw, secrets))
        except Exception:
            data = {"error": {"message": redact_text(raw[:240], secrets)}}
        return e.code, data
    except Exception as ex:
        return 0, {"error": {"message": redact_text(str(ex), secrets)}}


def _fetch_media_insights_safe(
    host: str,
    ver: str,
    media_id: str,
    content_type: str,
    token: str,
    secrets: list[str],
) -> tuple[dict[str, Any], list[str]]:
    """Fetch supported media insights, gracefully retrying without optional unsupported metrics."""
    if content_type == "reel":
        attempts = [
            "views,reach,saved,shares,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time",
            "views,reach,saved,shares,total_interactions,ig_reels_avg_watch_time",
            "views,reach,saved,shares,total_interactions",
            "reach,saved,shares,total_interactions",
        ]
    elif content_type == "story":
        attempts = [
            "views,reach,replies,shares,total_interactions",
            "reach,replies,shares",
            "reach",
        ]
    else:
        attempts = [
            "views,reach,saved,shares,total_interactions",
            "reach,saved,shares,total_interactions",
        ]

    errors: list[str] = []
    for metric_str in attempts:
        q = urllib.parse.urlencode({"metric": metric_str, "access_token": token})
        code, data = _get_json(f"{host}/{ver}/{media_id}/insights?{q}", secrets)
        if code == 200 and isinstance(data.get("data"), list):
            out: dict[str, Any] = {}
            for item in data["data"]:
                name = item.get("name")
                vals = item.get("values") or []
                if name and vals:
                    out[name] = vals[0].get("value")
            return out, errors
        err = data.get("error") if isinstance(data.get("error"), dict) else {}
        err_code = err.get("code")
        errors.append(f"{metric_str}: http={code} code={err_code}")
        # Only fall back on unsupported/invalid metric (code 100); stop on auth/perm errors
        if err_code not in (100, None) and code in (400, 401, 403):
            break
    return {}, errors


def _build_metadata_maps(root: Path) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    ep_hist = load_json_safe(root / "episode_history.json", {"episodes": []})
    ch_hist = load_json_safe(root / "character_history.json", {"episodes": []})
    ep_map: dict[str, dict[str, str]] = {}
    for e in ep_hist.get("episodes") or []:
        eid = _norm_ep_key(e.get("episode_id"))
        if not eid:
            continue
        ep_map[eid] = {
            "episode_id": f"EP{eid}" if eid.isdigit() else eid,
            "title": str(e.get("title") or ""),
            "category": str(e.get("series") or e.get("category") or "Interesting Japanese"),
            "series": "regular",
        }
    ch_map: dict[str, dict[str, str]] = {}
    for c in ch_hist.get("episodes") or []:
        cid = str(c.get("episode_id") or "").strip().upper()
        if not cid:
            continue
        st = str(c.get("script_type") or "character").strip().capitalize()
        ch_map[cid] = {
            "episode_id": cid,
            "title": str(c.get("display_title") or c.get("title") or f"Character {c.get('character') or cid}"),
            "category": f"Character · {st}",
            "series": "character_daily",
        }
    return ep_map, ch_map


def _resolve_post_meta(
    slot_key: str,
    episode_id: str | None,
    content_type: str,
    ep_map: dict[str, dict[str, str]],
    ch_map: dict[str, dict[str, str]],
) -> dict[str, str]:
    raw_ep = (episode_id or parse_episode_id_from_slot_key(slot_key) or "").strip().upper()
    if raw_ep.startswith("CH") or "05_Character_Reel_1030" in str(slot_key):
        if raw_ep in ch_map:
            return ch_map[raw_ep]
        return {
            "episode_id": raw_ep or "CH",
            "title": raw_ep or "Character Reel",
            "category": "Character Daily",
            "series": "character_daily",
        }
    if "-" in raw_ep:
        return {
            "episode_id": raw_ep,
            "title": f"Weekly Revision ({raw_ep})",
            "category": "Weekly Revision",
            "series": "regular",
        }
    nkey = _norm_ep_key(raw_ep)
    if nkey and nkey in ep_map:
        info = dict(ep_map[nkey])
        if content_type == "carousel":
            info["category"] = f"Revision · {info['category']}"
        return info
    return {
        "episode_id": raw_ep or "",
        "title": raw_ep or content_type.capitalize(),
        "category": "Uncategorized",
        "series": "regular",
    }


def _avg_non_null(vals: list[Any]) -> float | None:
    nums = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 1)


def _sum_non_null(vals: list[Any]) -> int | float | None:
    nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return None
    s = sum(nums)
    return int(s) if all(isinstance(v, int) for v in nums) else round(float(s), 1)


def compute_analytics_summary(root: Path, ah: dict[str, Any]) -> dict[str, Any]:
    """Compute honest, zero-fabrication analytics summary from stored real history."""
    ep_map, ch_map = _build_metadata_maps(root)
    pub_log = load_json_safe(root / "publishing_log.json", {"slots": {}})
    slots_map = pub_log.get("slots") or {}
    min_samples = int(ah.get("minimum_samples_for_trend", 3))

    # Build latest metric record per ig_media_id: start from historical snapshots, overlay media_latest
    latest_by_id: dict[str, dict[str, Any]] = {}
    for s in ah.get("snapshots") or []:
        mid = str(s.get("ig_media_id") or "")
        if not mid:
            continue
        prev = latest_by_id.get(mid)
        if not prev or str(s.get("collected_at_ist") or "") >= str(prev.get("collected_at_ist") or ""):
            sk = str(s.get("slot_key") or "")
            ct = str(s.get("content_type") or "reel").lower()
            meta = _resolve_post_meta(sk, s.get("episode_id"), ct, ep_map, ch_map)
            latest_by_id[mid] = {
                "ig_media_id": mid,
                "slot_key": sk,
                "episode_id": meta["episode_id"] or None,
                "title": meta["title"] or None,
                "category": meta["category"],
                "series": meta["series"],
                "content_type": ct,
                "permalink": s.get("permalink"),
                "published_at_ist": s.get("published_at_ist"),
                "collected_at_ist": s.get("collected_at_ist"),
                "insights_permission_granted": bool(s.get("insights_permission_granted")),
                "metrics": dict(s.get("metrics") or {}),
            }

    for mid, rec in (ah.get("media_latest") or {}).items():
        mid_s = str(mid)
        sk = str(rec.get("slot_key") or "")
        ct = str(rec.get("content_type") or "reel").lower()
        meta = _resolve_post_meta(sk, rec.get("episode_id"), ct, ep_map, ch_map)
        latest_by_id[mid_s] = {
            "ig_media_id": mid_s,
            "slot_key": sk,
            "episode_id": rec.get("episode_id") or meta["episode_id"] or None,
            "title": rec.get("title") or meta["title"] or None,
            "category": rec.get("category") or meta["category"],
            "series": rec.get("series") or meta["series"],
            "content_type": ct,
            "permalink": rec.get("permalink"),
            "published_at_ist": rec.get("published_at_ist"),
            "collected_at_ist": rec.get("collected_at_ist"),
            "insights_permission_granted": bool(rec.get("insights_permission_granted")),
            "metrics": dict(rec.get("metrics") or {}),
        }

    # Include any published slots from publishing_log not yet snapshotted (metrics stay null)
    for sk, entry in slots_map.items():
        if entry.get("status") != "published" or not entry.get("ig_media_id"):
            continue
        mid_s = str(entry["ig_media_id"])
        if mid_s in latest_by_id:
            continue
        ct = str(entry.get("content_type") or "reel").lower()
        meta = _resolve_post_meta(sk, entry.get("episode_id"), ct, ep_map, ch_map)
        latest_by_id[mid_s] = {
            "ig_media_id": mid_s,
            "slot_key": sk,
            "episode_id": meta["episode_id"] or None,
            "title": meta["title"] or None,
            "category": meta["category"],
            "series": meta["series"],
            "content_type": ct,
            "permalink": entry.get("permalink"),
            "published_at_ist": entry.get("published_at_ist"),
            "collected_at_ist": None,
            "insights_permission_granted": bool(ah.get("insights_permission_granted")),
            "metrics": {
                "likes": None, "comments": None, "views": None, "reach": None,
                "saves": None, "shares": None, "total_interactions": None,
                "avg_watch_time_ms": None, "total_watch_time_ms": None,
            },
        }

    posts = list(latest_by_id.values())

    def _sort_key(p: dict[str, Any]) -> tuple[float, float, float, float]:
        m = p.get("metrics") or {}
        return (
            float(m["views"]) if isinstance(m.get("views"), (int, float)) else -1.0,
            float(m["saves"]) if isinstance(m.get("saves"), (int, float)) else -1.0,
            float(m["likes"]) if isinstance(m.get("likes"), (int, float)) else -1.0,
            float(m["comments"]) if isinstance(m.get("comments"), (int, float)) else -1.0,
        )

    reels = sorted([p for p in posts if p["content_type"] == "reel"], key=_sort_key, reverse=True)
    carousels = sorted([p for p in posts if p["content_type"] == "carousel"], key=_sort_key, reverse=True)
    stories = sorted([p for p in posts if p["content_type"] == "story"], key=_sort_key, reverse=True)

    # Follower growth series (real account snapshots only)
    acct_snaps = sorted(
        [a for a in (ah.get("account_snapshots") or []) if isinstance(a.get("followers_count"), (int, float))],
        key=lambda x: str(x.get("date_ist") or x.get("collected_at_ist") or ""),
    )
    if acct_snaps:
        first_f = int(acct_snaps[0]["followers_count"])
        last_f = int(acct_snaps[-1]["followers_count"])
        follower_growth = {
            "latest": last_f,
            "start": first_f,
            "net_change": last_f - first_f if len(acct_snaps) >= 2 else None,
            "since_date": acct_snaps[0].get("date_ist"),
            "latest_date": acct_snaps[-1].get("date_ist"),
            "data_points": len(acct_snaps),
            "series": [
                {
                    "date_ist": a.get("date_ist"),
                    "followers_count": int(a["followers_count"]),
                    "account_reach_day": a.get("account_reach_day"),
                    "account_views_day": a.get("account_views_day"),
                }
                for a in acct_snaps[-14:]
            ],
        }
    else:
        follower_growth = {
            "latest": ah.get("followers_latest"),
            "start": None,
            "net_change": None,
            "since_date": None,
            "latest_date": None,
            "data_points": 0,
            "series": [],
        }

    # Totals across non-story feed/reel posts (or all posts where non-null)
    feed_posts = reels + carousels
    totals = {
        "views": _sum_non_null([(p.get("metrics") or {}).get("views") for p in feed_posts]),
        "reach": _sum_non_null([(p.get("metrics") or {}).get("reach") for p in feed_posts]),
        "likes": _sum_non_null([(p.get("metrics") or {}).get("likes") for p in feed_posts]),
        "comments": _sum_non_null([(p.get("metrics") or {}).get("comments") for p in feed_posts]),
        "saves": _sum_non_null([(p.get("metrics") or {}).get("saves") for p in feed_posts]),
        "shares": _sum_non_null([(p.get("metrics") or {}).get("shares") for p in feed_posts]),
        "total_watch_time_ms": _sum_non_null([(p.get("metrics") or {}).get("total_watch_time_ms") for p in reels]),
        "avg_watch_time_ms": _avg_non_null([(p.get("metrics") or {}).get("avg_watch_time_ms") for p in reels]),
    }

    # Character Reel vs Regular Reel comparison
    def _group_stats(items: list[dict[str, Any]], label: str) -> dict[str, Any]:
        return {
            "label": label,
            "count": len(items),
            "avg_views": _avg_non_null([(x.get("metrics") or {}).get("views") for x in items]),
            "avg_reach": _avg_non_null([(x.get("metrics") or {}).get("reach") for x in items]),
            "avg_likes": _avg_non_null([(x.get("metrics") or {}).get("likes") for x in items]),
            "avg_comments": _avg_non_null([(x.get("metrics") or {}).get("comments") for x in items]),
            "avg_saves": _avg_non_null([(x.get("metrics") or {}).get("saves") for x in items]),
            "avg_shares": _avg_non_null([(x.get("metrics") or {}).get("shares") for x in items]),
            "avg_watch_time_ms": _avg_non_null([(x.get("metrics") or {}).get("avg_watch_time_ms") for x in items]),
        }

    char_reels = [r for r in reels if r.get("series") == "character_daily"]
    reg_reels = [r for r in reels if r.get("series") != "character_daily"]
    series_comparison = {
        "character_daily": _group_stats(char_reels, "Character Reels (10:30)"),
        "regular": _group_stats(reg_reels, "Regular Reels (19:30)"),
        "comparison_ready": bool(len(char_reels) >= 1 and len(reg_reels) >= 1),
    }

    # Best-performing Japanese learning topics (grouped by category across Reels + Carousels)
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in feed_posts:
        by_cat[p.get("category") or "Uncategorized"].append(p)
    topic_performance = []
    for cat, items in by_cat.items():
        st = _group_stats(items, cat)
        st["category"] = cat
        st["total_likes"] = _sum_non_null([(x.get("metrics") or {}).get("likes") for x in items])
        st["total_saves"] = _sum_non_null([(x.get("metrics") or {}).get("saves") for x in items])
        st["total_views"] = _sum_non_null([(x.get("metrics") or {}).get("views") for x in items])
        topic_performance.append(st)
    topic_performance.sort(
        key=lambda t: (
            float(t["avg_views"]) if isinstance(t.get("avg_views"), (int, float)) else -1.0,
            float(t["avg_saves"]) if isinstance(t.get("avg_saves"), (int, float)) else -1.0,
            float(t["avg_likes"]) if isinstance(t.get("avg_likes"), (int, float)) else -1.0,
        ),
        reverse=True,
    )

    # Evidence-based recommendations (never over-claim on small samples)
    insights_ok = bool(ah.get("insights_permission_granted"))
    sample_count = len(feed_posts)
    data_status = "sufficient_data" if sample_count >= min_samples else "insufficient_data"
    recs: list[str] = []
    if not insights_ok:
        recs.append("Install the reauthorized Meta token with `instagram_manage_insights` locally to unlock views, reach, saves, shares, and watch time automatically.")
    if data_status != "sufficient_data":
        recs.append(f"Sample size is {sample_count}/{min_samples} — keep publishing consistently before drawing strong topic or hook conclusions.")
    if topic_performance:
        top = topic_performance[0]
        if top.get("avg_views") is not None:
            recs.append(f"Top topic by avg views: {top['category']} ({top['avg_views']} views, {top['count']} post{'s' if top['count']!=1 else ''}).")
        elif top.get("avg_likes") is not None:
            recs.append(f"Top topic by avg likes (basic metrics): {top['category']} ({top['avg_likes']} likes, {top['count']} post{'s' if top['count']!=1 else ''}).")
    if reels:
        best_r = reels[0]
        bm = best_r.get("metrics") or {}
        if bm.get("views") is not None:
            recs.append(f"Top Reel: {best_r.get('episode_id') or best_r['title']} ({bm['views']} views, {bm.get('saves') if bm.get('saves') is not None else '—'} saves). Reuse its hook pacing.")
        elif bm.get("likes") is not None:
            recs.append(f"Top Reel by likes: {best_r.get('episode_id') or best_r['title']} ({bm['likes']} likes). Compare watch time once Insights sync runs.")
    if not char_reels:
        recs.append("Character Reels (10:30 IST) start 2026-12-25 — Character vs Regular Reel comparison will populate automatically after CH001 publishes and syncs.")
    else:
        recs.append(f"Character Reels ({len(char_reels)}) vs Regular Reels ({len(reg_reels)}): monitor saves/reach ratio after 3+ posts in each series.")
    if follower_growth["data_points"] < 2:
        recs.append("Follower growth trend begins after 2+ daily analytics syncs (22:00 IST).")

    return {
        "data_status": data_status,
        "minimum_samples_for_trend": min_samples,
        "insights_permission_granted": insights_ok,
        "sample_count": sample_count,
        "follower_growth": follower_growth,
        "totals": totals,
        "reels": reels,
        "carousels": carousels,
        "stories_count": len(stories),
        "series_comparison": series_comparison,
        "topic_performance": topic_performance,
        "recommendations": recs,
    }


def _check_token_expiry_alert(root: Path, env_vals: dict[str, str], tok: str, secrets: list[str], host: str, ver: str) -> dict[str, Any] | None:
    """Optionally check /debug_token when app creds exist and warn if expiring within 14 days."""
    app_id = os.environ.get("META_APP_ID") or env_vals.get("META_APP_ID") or ""
    app_secret = os.environ.get("META_APP_SECRET") or env_vals.get("META_APP_SECRET") or ""
    if not (app_id and app_secret and host.endswith("graph.facebook.com")):
        return None
    app_tok = f"{app_id}|{app_secret}"
    q = urllib.parse.urlencode({"input_token": tok, "access_token": app_tok})
    code, data = _get_json(f"https://graph.facebook.com/{ver}/debug_token?{q}", secrets + [app_tok])
    if code != 200 or not isinstance(data.get("data"), dict):
        return None
    dd = data["data"]
    exp_unix = dd.get("expires_at")
    is_valid = dd.get("is_valid")
    warn = compute_expiration_warning(exp_unix, is_valid, app_creds_present=True)
    scopes = list(dd.get("scopes") or [])
    status = {
        "checked_at_ist": now_ist().isoformat(timespec="seconds"),
        "is_valid": is_valid,
        "token_type": dd.get("type"),
        "expires_at_unix": exp_unix,
        "expires_at_ist": fmt_ts(exp_unix),
        "days_until_expiry": warn.get("days_until_expiry"),
        "expiration_warning_level": warn.get("level"),
        "expiration_warning_message": warn.get("message"),
        "insights_ok": any(s in scopes for s in INSIGHTS_SCOPES),
        "app_creds_configured": True,
    }
    atomic_write_json(DEFAULT_STATUS_CACHE_PATH if root == DEFAULT_ROOT else root / "logs" / "instagram_token_status.json", status)
    if warn["level"] in ("expiring_soon", "critical", "expired"):
        notify(
            root,
            "instagram_token_expiring",
            "Meta Token Expiration Warning",
            warn["message"],
            details={"level": warn["level"], "expires_at_ist": status["expires_at_ist"]},
            toast=True,
        )
    return status


def collect_analytics(
    root: Path,
    *,
    env_path: Path = DEFAULT_ENV_PATH,
    force_window: str | None = None,
) -> dict[str, Any]:
    env_vals = load_env_file(env_path)
    tok = os.environ.get("IG_ACCESS_TOKEN") or env_vals.get("IG_ACCESS_TOKEN") or ""
    ig_id = os.environ.get("IG_USER_ID") or env_vals.get("IG_USER_ID") or ""
    secrets = [tok, env_vals.get("META_APP_SECRET") or ""]
    if not tok or not ig_id:
        msg = "Missing IG_ACCESS_TOKEN or IG_USER_ID for analytics collection."
        log_event(root, "analytics_skipped", msg, level="WARNING")
        return {"ok": False, "error": msg, "snapshots_added": 0}

    host = detect_api_host(tok, os.environ.get("IG_API_HOST") or env_vals.get("IG_API_HOST") or "auto")
    ver = os.environ.get("META_GRAPH_VERSION") or env_vals.get("META_GRAPH_VERSION") or "v22.0"

    # Check permissions safely
    perm_code, perm_data = _get_json(f"{host}/{ver}/me/permissions?{urllib.parse.urlencode({'access_token': tok})}", secrets)
    scopes = [d["permission"] for d in perm_data.get("data", []) if d.get("status") == "granted"] if perm_code == 200 else []
    insights_ok = any(s in scopes for s in INSIGHTS_SCOPES)

    # Check token expiry when META_APP_ID / META_APP_SECRET are configured
    tok_status = _check_token_expiry_alert(root, env_vals, tok, secrets, host, ver)
    if tok_status and tok_status.get("insights_ok") is not None:
        insights_ok = bool(insights_ok or tok_status["insights_ok"])

    # Account followers & optional daily reach/views baseline
    acct_code, acct_data = _get_json(
        f"{host}/{ver}/{ig_id}?{urllib.parse.urlencode({'fields': 'id,username,followers_count,media_count', 'access_token': tok})}",
        secrets,
    )
    followers_now = acct_data.get("followers_count") if acct_code == 200 else None
    media_count_now = acct_data.get("media_count") if acct_code == 200 else None
    acct_reach_day = None
    acct_views_day = None
    if insights_ok:
        ai_code, ai_data = _get_json(
            f"{host}/{ver}/{ig_id}/insights?{urllib.parse.urlencode({'metric': 'reach', 'period': 'day', 'access_token': tok})}",
            secrets,
        )
        if ai_code == 200 and isinstance(ai_data.get("data"), list) and ai_data["data"]:
            vals = ai_data["data"][0].get("values") or []
            if vals:
                acct_reach_day = vals[-1].get("value")
        av_code, av_data = _get_json(
            f"{host}/{ver}/{ig_id}/insights?{urllib.parse.urlencode({'metric': 'views', 'metric_type': 'total_value', 'period': 'day', 'access_token': tok})}",
            secrets,
        )
        if av_code == 200 and isinstance(av_data.get("data"), list) and av_data["data"]:
            tv = av_data["data"][0].get("total_value") or {}
            acct_views_day = tv.get("value")

    pub_log = load_json_safe(root / "publishing_log.json", {"slots": {}, "records": []})
    ah_path = root / "analytics_history.json"
    ah = load_json_safe(
        ah_path,
        {"brand": "MochiTeaches", "handle": "@mochiteaches", "minimum_samples_for_trend": 3, "records": [], "snapshots": []},
    )
    ah.setdefault("snapshots", [])
    ah.setdefault("account_snapshots", [])
    ah.setdefault("media_latest", {})
    existing_keys = {(str(s.get("ig_media_id")), s.get("window")) for s in ah["snapshots"]}

    ep_map, ch_map = _build_metadata_maps(root)
    added: list[dict[str, Any]] = []
    latest_updated = 0
    now = now_ist()
    date_ist = now.strftime("%Y-%m-%d")

    # Record daily account snapshot (deduped by date_ist, updates same-day latest values)
    if followers_now is not None or acct_reach_day is not None:
        acct_entry = {
            "date_ist": date_ist,
            "collected_at_ist": now.isoformat(timespec="seconds"),
            "followers_count": followers_now,
            "media_count": media_count_now,
            "account_reach_day": acct_reach_day,
            "account_views_day": acct_views_day,
        }
        same_day = [i for i, a in enumerate(ah["account_snapshots"]) if a.get("date_ist") == date_ist]
        if same_day:
            ah["account_snapshots"][same_day[-1]] = acct_entry
        else:
            ah["account_snapshots"].append(acct_entry)

    # Fetch metrics for all published items (always refresh media_latest; add windowed snapshot once per window)
    for slot_key, entry in (pub_log.get("slots") or {}).items():
        if entry.get("status") != "published" or not entry.get("ig_media_id"):
            continue
        media_id = str(entry["ig_media_id"])
        pub_ts_raw = entry.get("published_at_ist")
        if not pub_ts_raw:
            continue
        try:
            pub_dt = datetime.fromisoformat(pub_ts_raw)
        except Exception:
            continue
        age_hours = (now - pub_dt).total_seconds() / 3600.0
        content_type = str(entry.get("content_type") or "reel").lower()
        meta = _resolve_post_meta(slot_key, entry.get("episode_id"), content_type, ep_map, ch_map)

        # Determine if a longitudinal snapshot window is due
        target_window = force_window
        if not target_window:
            for w_name, lo, hi in WINDOWS_HOURS:
                if lo <= age_hours < hi and (media_id, w_name) not in existing_keys:
                    target_window = w_name
                    break

        m_code, m_data = _get_json(
            f"{host}/{ver}/{media_id}?{urllib.parse.urlencode({'fields': 'id,like_count,comments_count,media_type,media_product_type,permalink,timestamp', 'access_token': tok})}",
            secrets,
        )
        if m_code != 200 or "error" in m_data:
            log_event(root, "analytics_media_error", f"Could not fetch metrics for {media_id}", level="WARNING", details={"http_status": m_code})
            continue

        metrics: dict[str, Any] = {
            "likes": m_data.get("like_count"),
            "comments": m_data.get("comments_count"),
            "followers_total": followers_now,
            "views": None,
            "reach": None,
            "saves": None,
            "shares": None,
            "total_interactions": None,
            "avg_watch_time_ms": None,
            "total_watch_time_ms": None,
            "story_engagement": None,
        }
        ins_warnings: list[str] = []
        if insights_ok:
            imap, ins_warnings = _fetch_media_insights_safe(host, ver, media_id, content_type, tok, secrets)
            if imap:
                metrics["views"] = imap.get("views")
                metrics["reach"] = imap.get("reach")
                metrics["saves"] = imap.get("saved")
                metrics["shares"] = imap.get("shares")
                metrics["total_interactions"] = imap.get("total_interactions")
                metrics["avg_watch_time_ms"] = imap.get("ig_reels_avg_watch_time")
                metrics["total_watch_time_ms"] = imap.get("ig_reels_video_view_total_time")
                if content_type == "story" and imap.get("replies") is not None:
                    metrics["story_engagement"] = imap.get("replies")

        latest_rec: dict[str, Any] = {
            "collected_at_ist": now.isoformat(timespec="seconds"),
            "slot_key": slot_key,
            "episode_id": meta["episode_id"] or None,
            "title": meta["title"] or None,
            "category": meta["category"],
            "series": meta["series"],
            "content_type": content_type,
            "ig_media_id": media_id,
            "permalink": m_data.get("permalink") or entry.get("permalink"),
            "published_at_ist": pub_ts_raw,
            "age_hours": round(age_hours, 2),
            "insights_permission_granted": insights_ok,
            "missing_permission": None if insights_ok else "instagram_manage_insights",
            "metrics": metrics,
        }
        if ins_warnings:
            latest_rec["insights_warnings"] = ins_warnings[:3]
        ah["media_latest"][media_id] = latest_rec
        latest_updated += 1

        if target_window and ((media_id, target_window) not in existing_keys or force_window):
            snap = dict(latest_rec)
            snap["window"] = target_window
            ah["snapshots"].append(snap)
            existing_keys.add((media_id, target_window))
            added.append(snap)

    ah["insights_permission_granted"] = insights_ok
    ah["missing_permissions"] = [] if insights_ok else ["instagram_manage_insights"]
    ah["last_collected_at"] = now.isoformat(timespec="seconds")
    if followers_now is not None:
        ah["followers_latest"] = followers_now
    ah["summary"] = compute_analytics_summary(root, ah)

    with process_lock(root, "analytics_history"):
        atomic_write_json(ah_path, ah)

    st_path = root / "automation_state.json"
    if st_path.exists():
        st = load_json_safe(st_path)
        st["last_analytics_at"] = now.isoformat(timespec="seconds")
        atomic_write_json(st_path, st)

    result = {
        "ok": True,
        "collected_at_ist": now.isoformat(timespec="seconds"),
        "insights_permission_granted": insights_ok,
        "missing_permissions": [] if insights_ok else ["instagram_manage_insights"],
        "followers_latest": followers_now,
        "account_reach_day": acct_reach_day,
        "media_latest_updated": latest_updated,
        "snapshots_added": len(added),
        "token_warning_level": (tok_status or {}).get("expiration_warning_level"),
        "note": (
            "Full Insights collected (real API data only; unsupported fields remain null)."
            if insights_ok
            else "Token lacks instagram_manage_insights — collected real likes, comments & followers only; unavailable metrics kept strictly null. Publishing is unaffected."
        ),
    }
    log_event(root, "analytics_collected", result["note"], details={"snapshots_added": len(added), "media_updated": latest_updated, "insights_ok": insights_ok})
    return result


def generate_weekly_report(root: Path) -> dict[str, Any]:
    ah = load_json_safe(root / "analytics_history.json", {"minimum_samples_for_trend": 3, "records": [], "snapshots": []})
    summary = compute_analytics_summary(root, ah)
    report_date = today_ist_iso()
    out_dir = root / "weekly_reports"
    out_dir.mkdir(parents=True, exist_ok=True)

    data = {
        "report_date": report_date,
        "timezone": "Asia/Kolkata",
        "data_status": summary["data_status"],
        "minimum_samples_for_trend": summary["minimum_samples_for_trend"],
        "published_posts_count": summary["sample_count"],
        "published_snapshots_count": len(ah.get("snapshots") or []),
        "manual_records_count": len(ah.get("records") or []),
        "insights_permission_granted": summary["insights_permission_granted"],
        "missing_permissions": ah.get("missing_permissions", ["instagram_manage_insights"]),
        "follower_growth": summary["follower_growth"],
        "totals": summary["totals"],
        "series_comparison": summary["series_comparison"],
        "topic_performance": summary["topic_performance"],
        "top_reels": summary["reels"][:5],
        "top_carousels": summary["carousels"][:5],
        "recommendations": summary["recommendations"],
    }

    json_path = out_dir / f"weekly_report_{report_date}.json"
    md_path = out_dir / f"weekly_report_{report_date}.md"
    atomic_write_json(json_path, data)

    def _fmt_ms(ms: Any) -> str:
        return f"{round(float(ms)/1000.0, 1)}s" if isinstance(ms, (int, float)) else "null"

    sc = summary["series_comparison"]
    md_lines = [
        f"# MochiTeaches Weekly Performance Report — {report_date} (IST)",
        "",
        f"- **Data Status:** `{data['data_status']}` ({data['published_posts_count']} / {data['minimum_samples_for_trend']} minimum samples)",
        f"- **Insights Permission Granted:** `{data['insights_permission_granted']}`",
        f"- **Followers:** `{summary['follower_growth']['latest']}` (net change: `{summary['follower_growth']['net_change']}`)",
        f"- **Totals (real data only — `null` = unavailable):** views=`{data['totals']['views']}`, reach=`{data['totals']['reach']}`, likes=`{data['totals']['likes']}`, comments=`{data['totals']['comments']}`, saves=`{data['totals']['saves']}`, shares=`{data['totals']['shares']}`, avg_watch_time=`{_fmt_ms(data['totals']['avg_watch_time_ms'])}`",
        "",
        "## Character Reels vs Regular Reels",
        f"- **Character Reels (10:30):** count=`{sc['character_daily']['count']}`, avg_views=`{sc['character_daily']['avg_views']}`, avg_saves=`{sc['character_daily']['avg_saves']}`, avg_likes=`{sc['character_daily']['avg_likes']}`, avg_watch_time=`{_fmt_ms(sc['character_daily']['avg_watch_time_ms'])}`",
        f"- **Regular Reels (19:30):** count=`{sc['regular']['count']}`, avg_views=`{sc['regular']['avg_views']}`, avg_saves=`{sc['regular']['avg_saves']}`, avg_likes=`{sc['regular']['avg_likes']}`, avg_watch_time=`{_fmt_ms(sc['regular']['avg_watch_time_ms'])}`",
        "",
        "## Topic Performance",
    ] + [
        f"- **{t['category']}** (`{t['count']}` posts): avg_views=`{t['avg_views']}`, avg_saves=`{t['avg_saves']}`, avg_likes=`{t['avg_likes']}`"
        for t in data["topic_performance"]
    ] + ["", "## Weekly Growth Recommendations"] + [f"- {r}" for r in data["recommendations"]]
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    notify(
        root,
        "weekly_report_ready",
        "MochiTeaches Weekly Report Ready",
        f"Report generated for {report_date} ({data['data_status']}).",
        details={"json": str(json_path), "md": str(md_path)},
        toast=True,
    )
    data["json_path"] = str(json_path)
    data["md_path"] = str(md_path)
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Analytics Collector & Weekly Report")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--env-file", default=str(DEFAULT_ENV_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp_c = sub.add_parser("collect")
    sp_c.add_argument("--force-window", default=None)
    sub.add_parser("weekly-report")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.cmd == "collect":
        out = collect_analytics(root, env_path=Path(args.env_file), force_window=args.force_window)
    else:
        out = generate_weekly_report(root)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
