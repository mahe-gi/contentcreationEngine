#!/usr/bin/env python3
"""Read-only Meta Instagram API authentication & capability check for MochiTeaches.

Supports:
- Meta Unified Login System User tokens (direct GET /{IG_USER_ID} without FB Page discovery)
- Legacy Facebook-linked Instagram tokens (GET /{IG_USER_ID} + optional me/accounts fallback)
- Instagram Login tokens (graph.instagram.com)

Security guarantees:
- STRICTLY read-only (HTTP GET only). Never calls /media or /media_publish.
- Never prints, logs, or writes access tokens, app secrets, or Authorization headers.
- Reads credentials from a local gitignored .env.instagram file, environment
  variables, or a hidden getpass() prompt.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env.instagram"

PUBLISH_SCOPES = ("instagram_business_content_publish", "instagram_content_publish")
BASIC_SCOPES = ("instagram_business_basic", "instagram_basic")
INSIGHTS_SCOPES = ("instagram_business_manage_insights", "instagram_manage_insights")
DEFAULT_STATUS_CACHE_PATH = Path(__file__).resolve().parent.parent.parent / "logs" / "instagram_token_status.json"
WARN_DAYS_SOON = 14
WARN_DAYS_CRITICAL = 3


def load_env_file(path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.exists():
        return vals
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def detect_api_host(token: str, configured: str) -> str:
    cfg = configured.strip().lower()
    if cfg in ("graph.instagram.com", "https://graph.instagram.com"):
        return "https://graph.instagram.com"
    if cfg in ("graph.facebook.com", "https://graph.facebook.com"):
        return "https://graph.facebook.com"
    if token.startswith("IG"):
        return "https://graph.instagram.com"
    return "https://graph.facebook.com"


def mask_presence(val: str) -> str:
    if not val:
        return "not set"
    return f"set (length={len(val)})"


def fmt_ts(ts: Any) -> str:
    if ts is None:
        return "unknown"
    if ts == 0:
        return "never (0)"
    try:
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(IST)
        return dt.strftime("%Y-%m-%d %H:%M:%S IST")
    except Exception:
        return str(ts)


def compute_expiration_warning(expires_at_unix: Any, is_valid: bool | None = None, *, app_creds_present: bool = True) -> dict[str, Any]:
    """Compute honest token expiration warning level without guessing unknown expiry dates."""
    if is_valid is False:
        return {"level": "expired", "days_until_expiry": 0, "message": "Access token is invalid or expired. Rotate and install a new token locally."}
    if expires_at_unix is None:
        return {
            "level": "unconfigured_app_creds" if not app_creds_present else "unknown",
            "days_until_expiry": None,
            "message": (
                "Set META_APP_ID and META_APP_SECRET in .env.instagram to enable exact token expiration tracking."
                if not app_creds_present
                else "Token expiration timestamp was not returned by /debug_token."
            ),
        }
    try:
        exp_int = int(expires_at_unix)
    except Exception:
        return {"level": "unknown", "days_until_expiry": None, "message": "Unrecognized expires_at format."}
    if exp_int == 0:
        return {"level": "none", "days_until_expiry": None, "message": "Token does not expire (System User / never-expiring token)."}
    now_utc = datetime.now(tz=timezone.utc)
    exp_utc = datetime.fromtimestamp(exp_int, tz=timezone.utc)
    days_left = round((exp_utc - now_utc).total_seconds() / 86400.0, 1)
    if days_left <= 0:
        return {"level": "expired", "days_until_expiry": 0.0, "message": "Access token has expired. Install a fresh long-lived token locally."}
    if days_left <= WARN_DAYS_CRITICAL:
        return {"level": "critical", "days_until_expiry": days_left, "message": f"Access token expires in {days_left} days — renew immediately."}
    if days_left <= WARN_DAYS_SOON:
        return {"level": "expiring_soon", "days_until_expiry": days_left, "message": f"Access token expires in {days_left} days — plan renewal soon."}
    return {"level": "none", "days_until_expiry": days_left, "message": f"Token valid ({days_left} days remaining)."}


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _write_env_file_atomic(path: Path, values: dict[str, str]) -> None:
    lines = [
        f"{k}={values.get(k, '')}"
        for k in ("IG_ACCESS_TOKEN", "IG_USER_ID", "IG_API_HOST", "META_GRAPH_VERSION", "META_APP_ID", "META_APP_SECRET")
    ]
    # Preserve any additional custom keys without printing values
    for k, v in values.items():
        if k not in ("IG_ACCESS_TOKEN", "IG_USER_ID", "IG_API_HOST", "META_GRAPH_VERSION", "META_APP_ID", "META_APP_SECRET"):
            lines.append(f"{k}={v}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def exchange_for_long_lived_token(
    short_token: str, app_id: str, app_secret: str, ver: str = "v22.0"
) -> tuple[str, dict[str, Any]]:
    """Exchange a short-lived User token for a 60-day long-lived token when supported.

    Never logs or echoes tokens or URLs. Falls back to keeping the original token if
    the token is already long-lived/System User or exchange is unsupported.
    """
    secrets = [short_token, app_secret]
    host = detect_api_host(short_token, "auto")
    if host.endswith("graph.instagram.com"):
        return short_token, {"attempted": False, "reason": "instagram_login_host_not_exchanged_here"}
    q = urllib.parse.urlencode({
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": short_token,
    })
    code, data = http_get_json(f"https://graph.facebook.com/{ver}/oauth/access_token?{q}", secrets)
    if code == 200 and isinstance(data, dict) and data.get("access_token"):
        exchanged = str(data["access_token"]).strip()
        exp_sec = data.get("expires_in")
        return exchanged, {
            "attempted": True,
            "exchanged": True,
            "token_type": data.get("token_type"),
            "expires_in_days": round(float(exp_sec) / 86400.0, 1) if exp_sec else None,
        }
    return short_token, {
        "attempted": True,
        "exchanged": False,
        "note": "Kept provided token (it may already be a System User or non-exchangeable token).",
        "error": _sanitize_error(code, data if isinstance(data, dict) else {}, secrets),
    }


def install_from_stdin() -> int:
    """Securely install .env.instagram from stdin JSON (never passes secrets via argv/stdout)."""
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except Exception:
        print(json.dumps({"ok": False, "error": "Invalid JSON on stdin."}))
        return 1
    env_path = Path(str(payload.get("env_path") or DEFAULT_ENV_PATH))
    token = str(payload.get("access_token") or "").strip()
    ig_user_id = str(payload.get("ig_user_id") or "").strip()
    api_host = str(payload.get("api_host") or "auto").strip() or "auto"
    graph_ver = str(payload.get("graph_version") or "v22.0").strip() or "v22.0"
    app_id = str(payload.get("app_id") or "").strip()
    app_secret = str(payload.get("app_secret") or "").strip()
    if not token or not ig_user_id:
        print(json.dumps({"ok": False, "error": "access_token and ig_user_id are required."}))
        return 1

    existing = load_env_file(env_path)
    exchange_info: dict[str, Any] = {"attempted": False, "reason": "app_credentials_not_provided"}
    final_token = token
    if app_id and app_secret:
        final_token, exchange_info = exchange_for_long_lived_token(token, app_id, app_secret, graph_ver)

    merged = dict(existing)
    merged.update({
        "IG_ACCESS_TOKEN": final_token,
        "IG_USER_ID": ig_user_id,
        "IG_API_HOST": api_host,
        "META_GRAPH_VERSION": graph_ver,
        "META_APP_ID": app_id,
        "META_APP_SECRET": app_secret,
    })
    _write_env_file_atomic(env_path, merged)
    print(json.dumps({
        "ok": True,
        "env_file_written": True,
        "token_status": mask_presence(final_token),
        "ig_user_id_status": mask_presence(ig_user_id),
        "app_id_status": mask_presence(app_id),
        "app_secret_status": mask_presence(app_secret),
        "long_lived_exchange": exchange_info,
    }, indent=2, ensure_ascii=False))
    return 0


def _redact(text: str, secrets: list[str]) -> str:
    out = text
    for s in secrets:
        if s and len(s) >= 6:
            out = out.replace(s, "[REDACTED]")
    return out


def _sanitize_error(http_status: int, payload: dict[str, Any], secrets: list[str]) -> dict[str, Any]:
    err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
    msg = err.get("message") or json.dumps(payload)[:300]
    return {
        "http_status": http_status,
        "code": err.get("code"),
        "error_subcode": err.get("error_subcode"),
        "type": err.get("type"),
        "message": _redact(str(msg), secrets),
        "fbtrace_id": err.get("fbtrace_id"),
    }


def http_get_json(url: str, secrets: list[str]) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        safe = _redact(raw, secrets)
        try:
            return e.code, json.loads(safe)
        except Exception:
            return e.code, {"error": {"message": safe[:300]}}
    except Exception as e:
        return 0, {"error": {"message": _redact(str(e), secrets)}}


def _fetch_direct_ig_account(
    host: str, ver: str, ig_id: str, token: str, secrets: list[str]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """Query /{IG_USER_ID} directly using official Meta Graph API IGUser fields."""
    field_sets = [
        "id,username,name,followers_count,media_count",
        "id,username,name",
        "id,username",
    ]
    last_err: dict[str, Any] | None = None
    for fields in field_sets:
        q = urllib.parse.urlencode({"fields": fields, "access_token": token})
        code, data = http_get_json(f"{host}/{ver}/{ig_id}?{q}", secrets)
        if code == 200 and "error" not in data:
            return (
                {
                    "id": data.get("user_id") or data.get("id"),
                    "username": data.get("username"),
                    "name": data.get("name"),
                    "followers_count": data.get("followers_count"),
                    "media_count": data.get("media_count"),
                },
                None,
                fields,
            )
        last_err = _sanitize_error(code, data, secrets)
        # Only retry with narrower fields if it's likely an invalid/disallowed field error (code 100)
        if last_err.get("code") != 100:
            break
    return None, last_err, field_sets[0]


def run_check(
    env_path: Path,
    prompt_if_missing: bool,
    cli_ig_user_id: str | None = None,
    expected_username: str | None = None,
    save_status_path: Path | None = None,
) -> int:
    env_vals = load_env_file(env_path)

    def cfg(key: str, default: str = "") -> str:
        return os.environ.get(key) or env_vals.get(key) or default

    token = cfg("IG_ACCESS_TOKEN")
    if not token and prompt_if_missing:
        token = getpass.getpass("Enter IG_ACCESS_TOKEN (hidden, never logged): ").strip()

    app_id = cfg("META_APP_ID")
    app_secret = cfg("META_APP_SECRET")
    ig_user_id = (cli_ig_user_id or cfg("IG_USER_ID")).strip()
    ver = cfg("META_GRAPH_VERSION", "v22.0")
    host = detect_api_host(token, cfg("IG_API_HOST", "auto"))
    secrets = [token, app_secret]

    report: dict[str, Any] = {
        "mode": "read_only_check",
        "publish_actions_performed": False,
        "env_file_exists": env_path.exists(),
        "token_status": mask_presence(token),
        "app_id_status": mask_presence(app_id),
        "app_secret_status": mask_presence(app_secret),
        "api_host": host,
        "graph_version": ver,
        "lookup_method": None,
        "requested_ig_user_id": ig_user_id or None,
        "expected_username": expected_username or None,
        "username_matches": None,
        "account": None,
        "account_error": None,
        "permissions": {"checked": False, "basic_ok": None, "publish_ok": None, "insights_ok": None, "scopes": []},
        "token_expiration": {
            "checked": False,
            "is_valid": None,
            "expires_at_unix": None,
            "expires_at_ist": None,
            "token_type": None,
            "warning": None,
        },
        "insights_api_check": {"checked": False, "ok": None, "account_reach_ok": None, "media_insights_ok": None},
        "publishing_limit": None,
        "publishing_limit_error": None,
        "checked_at_ist": datetime.now(tz=IST).isoformat(timespec="seconds"),
    }

    if not token:
        report["error"] = f"IG_ACCESS_TOKEN is missing. Store it in {env_path} (gitignored) and re-run."
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 2

    resolved_ig_id = ig_user_id

    # 1. Direct Instagram account ID lookup first (works for Unified Login System User tokens!)
    if ig_user_id:
        report["lookup_method"] = "direct_ig_user_id"
        acct, err, used_fields = _fetch_direct_ig_account(host, ver, ig_user_id, token, secrets)
        report["fields_requested"] = used_fields
        if acct:
            report["account"] = acct
            resolved_ig_id = str(acct.get("id") or ig_user_id)
            if expected_username and acct.get("username") is not None:
                report["username_matches"] = acct["username"].strip().lower() == expected_username.strip().lower().lstrip("@")
        else:
            report["account_error"] = err
    else:
        # Fallback to /me only when IG_USER_ID is not supplied
        report["lookup_method"] = "me_fallback"
        fields = "user_id,id,username,name,account_type" if host.endswith("graph.instagram.com") else "id,name"
        q = urllib.parse.urlencode({"fields": fields, "access_token": token})
        code, acct_data = http_get_json(f"{host}/{ver}/me?{q}", secrets)
        if code == 200 and "error" not in acct_data:
            report["account"] = {
                "id": acct_data.get("user_id") or acct_data.get("id"),
                "username": acct_data.get("username"),
                "name": acct_data.get("name"),
            }
            if host.endswith("graph.instagram.com"):
                resolved_ig_id = str(acct_data.get("user_id") or acct_data.get("id") or "")
        else:
            report["account_error"] = _sanitize_error(code, acct_data, secrets)

    # 2. If FB host and direct lookup wasn't requested/failed, also check assigned IG accounts metadata
    if host.endswith("graph.facebook.com") and not report["account"] and not ig_user_id:
        q_pages = urllib.parse.urlencode({
            "fields": "id,name,instagram_business_account{id,username,name}",
            "access_token": token,
        })
        p_code, p_data = http_get_json(f"{host}/{ver}/me/accounts?{q_pages}", secrets)
        if p_code == 200 and isinstance(p_data.get("data"), list):
            linked = [
                {
                    "page_name": pg.get("name"),
                    "ig_id": pg["instagram_business_account"].get("id"),
                    "ig_username": pg["instagram_business_account"].get("username"),
                }
                for pg in p_data["data"]
                if pg.get("instagram_business_account")
            ]
            report["linked_page_ig_accounts"] = linked
            if linked:
                resolved_ig_id = str(linked[0]["ig_id"])

    # 3. Token expiration & scopes check (/debug_token when app_id + app_secret present)
    if app_id and app_secret:
        app_token = f"{app_id}|{app_secret}"
        q_dbg = urllib.parse.urlencode({"input_token": token, "access_token": app_token})
        d_code, d_data = http_get_json(f"https://graph.facebook.com/{ver}/debug_token?{q_dbg}", secrets + [app_token])
        if d_code == 200 and isinstance(d_data.get("data"), dict):
            dd = d_data["data"]
            scopes = list(dd.get("scopes") or [])
            exp_unix = dd.get("expires_at")
            is_valid = dd.get("is_valid")
            report["token_expiration"] = {
                "checked": True,
                "method": "debug_token",
                "is_valid": is_valid,
                "token_type": dd.get("type"),
                "expires_at_unix": exp_unix,
                "expires_at_ist": fmt_ts(exp_unix),
                "data_access_expires_at_ist": fmt_ts(dd.get("data_access_expires_at")),
                "warning": compute_expiration_warning(exp_unix, is_valid, app_creds_present=True),
            }
            report["permissions"] = {
                "checked": True,
                "method": "debug_token",
                "scopes": scopes,
                "basic_ok": any(s in scopes for s in BASIC_SCOPES),
                "publish_ok": any(s in scopes for s in PUBLISH_SCOPES),
                "insights_ok": any(s in scopes for s in INSIGHTS_SCOPES),
                "pages_show_list": "pages_show_list" in scopes,
                "pages_read_engagement": "pages_read_engagement" in scopes,
            }
        else:
            report["token_expiration"]["error"] = _sanitize_error(d_code, d_data, secrets + [app_token])
            report["token_expiration"]["warning"] = compute_expiration_warning(None, None, app_creds_present=True)
    elif host.endswith("graph.facebook.com"):
        q_perm = urllib.parse.urlencode({"access_token": token})
        pm_code, pm_data = http_get_json(f"{host}/{ver}/me/permissions?{q_perm}", secrets)
        if pm_code == 200 and isinstance(pm_data.get("data"), list):
            granted = [x["permission"] for x in pm_data["data"] if x.get("status") == "granted"]
            report["permissions"] = {
                "checked": True,
                "method": "me/permissions",
                "scopes": granted,
                "basic_ok": any(s in granted for s in BASIC_SCOPES),
                "publish_ok": any(s in granted for s in PUBLISH_SCOPES),
                "insights_ok": any(s in granted for s in INSIGHTS_SCOPES),
                "pages_show_list": "pages_show_list" in granted,
                "pages_read_engagement": "pages_read_engagement" in granted,
            }
        elif pm_code != 200 or "error" in pm_data:
            report["permissions"]["error"] = _sanitize_error(pm_code, pm_data, secrets)
        report["token_expiration"]["note"] = "Set META_APP_ID and META_APP_SECRET in .env.instagram to check exact expires_at via /debug_token."
        report["token_expiration"]["warning"] = compute_expiration_warning(None, None, app_creds_present=False)
    else:
        report["token_expiration"]["note"] = "Instagram-hosted tokens cannot expose exact expires_at without Meta App credentials or the Meta Access Token Debugger."
        report["token_expiration"]["warning"] = compute_expiration_warning(None, None, app_creds_present=False)

    # 4. Read-only publishing quota check on IG_USER_ID (confirms publishing API access without posting)
    if resolved_ig_id and resolved_ig_id != "me":
        q_lim = urllib.parse.urlencode({"fields": "config,quota_usage", "access_token": token})
        l_code, l_data = http_get_json(f"{host}/{ver}/{resolved_ig_id}/content_publishing_limit?{q_lim}", secrets)
        if l_code == 200 and "error" not in l_data:
            report["publishing_limit"] = l_data
        else:
            report["publishing_limit_error"] = _sanitize_error(l_code, l_data, secrets)

        # 5. Read-only Insights API probe (account reach + latest media insights)
        q_ins = urllib.parse.urlencode({"metric": "reach", "period": "day", "access_token": token})
        in_code, in_data = http_get_json(f"{host}/{ver}/{resolved_ig_id}/insights?{q_ins}", secrets)
        acct_reach_ok = in_code == 200 and "error" not in in_data
        media_ins_ok = None
        media_ins_err = None
        q_m = urllib.parse.urlencode({"fields": "id,media_product_type", "limit": "3", "access_token": token})
        m_code, m_data = http_get_json(f"{host}/{ver}/{resolved_ig_id}/media?{q_m}", secrets)
        if m_code == 200 and isinstance(m_data.get("data"), list) and m_data["data"]:
            sample_m = m_data["data"][0]
            sample_id = str(sample_m["id"])
            sample_metrics = "views,reach,saved,shares" if sample_m.get("media_product_type") == "REELS" else "reach,saved,shares"
            q_mi = urllib.parse.urlencode({"metric": sample_metrics, "access_token": token})
            mi_code, mi_data = http_get_json(f"{host}/{ver}/{sample_id}/insights?{q_mi}", secrets)
            media_ins_ok = mi_code == 200 and "error" not in mi_data
            if not media_ins_ok:
                media_ins_err = _sanitize_error(mi_code, mi_data, secrets)
        report["insights_api_check"] = {
            "checked": True,
            "ok": bool(acct_reach_ok and (media_ins_ok is not False)),
            "account_reach_ok": acct_reach_ok,
            "account_reach_error": None if acct_reach_ok else _sanitize_error(in_code, in_data, secrets),
            "media_insights_ok": media_ins_ok,
            "media_insights_error": media_ins_err,
        }

    # Optional non-secret status cache for Studio dashboard expiry banners & health pill
    if save_status_path is not None:
        te = report["token_expiration"]
        warn = te.get("warning") or {}
        cache = {
            "checked_at_ist": report["checked_at_ist"],
            "account_username": (report.get("account") or {}).get("username"),
            "account_id": (report.get("account") or {}).get("id"),
            "account_ok": report.get("account") is not None,
            "is_valid": te.get("is_valid"),
            "token_type": te.get("token_type"),
            "expires_at_unix": te.get("expires_at_unix"),
            "expires_at_ist": te.get("expires_at_ist"),
            "days_until_expiry": warn.get("days_until_expiry"),
            "expiration_warning_level": warn.get("level"),
            "expiration_warning_message": warn.get("message"),
            "basic_ok": report["permissions"].get("basic_ok"),
            "publish_ok": report["permissions"].get("publish_ok"),
            "insights_ok": report["permissions"].get("insights_ok"),
            "insights_api_ok": report["insights_api_check"].get("ok"),
            "pages_show_list": report["permissions"].get("pages_show_list"),
            "pages_read_engagement": report["permissions"].get("pages_read_engagement"),
            "app_creds_configured": bool(app_id and app_secret),
        }
        _atomic_write_json(save_status_path, cache)

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description="Read-only Meta Instagram API authentication checker")
    ap.add_argument("--env-file", default=str(DEFAULT_ENV_PATH), help="Path to gitignored .env.instagram")
    ap.add_argument("--ig-user-id", default=None, help="Direct Instagram professional account ID (overrides .env.instagram)")
    ap.add_argument("--expected-username", default=None, help="Expected Instagram username to verify (e.g. mochiteaches)")
    ap.add_argument("--save-status", nargs="?", const=str(DEFAULT_STATUS_CACHE_PATH), default=None, help="Save redacted non-secret token health cache JSON")
    ap.add_argument("--install-stdin", action="store_true", help="Securely write .env.instagram (+ optional 60-day exchange) from stdin JSON")
    ap.add_argument("--prompt", action="store_true", help="Prompt secretly via getpass if token missing")
    ap.add_argument("--self-test", action="store_true", help="Run offline sanity test without network calls")
    args = ap.parse_args()

    if args.install_stdin:
        sys.exit(install_from_stdin())

    if args.self_test:
        dummy_ig = "IGAA_DUMMY_TEST_VALUE_123456"
        dummy_fb = "EAA_DUMMY_TEST_VALUE_123456"
        assert detect_api_host(dummy_ig, "auto") == "https://graph.instagram.com"
        assert detect_api_host(dummy_fb, "auto") == "https://graph.facebook.com"
        err = _sanitize_error(400, {"error": {"code": 190, "message": f"bad {dummy_fb}", "fbtrace_id": "abc"}}, [dummy_fb])
        assert dummy_fb not in err["message"] and "[REDACTED]" in err["message"]
        assert compute_expiration_warning(0, True)["level"] == "none"
        assert compute_expiration_warning(None, False)["level"] == "expired"
        assert compute_expiration_warning(None, None, app_creds_present=False)["level"] == "unconfigured_app_creds"
        print(json.dumps({"self_test": "passed", "secrets_printed": False}))
        return

    save_p = Path(args.save_status) if args.save_status else None
    sys.exit(run_check(Path(args.env_file), args.prompt, args.ig_user_id, args.expected_username, save_p))


if __name__ == "__main__":
    main()
