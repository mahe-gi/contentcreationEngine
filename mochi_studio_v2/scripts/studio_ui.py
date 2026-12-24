#!/usr/bin/env python3
"""MochiTeaches Studio — Offline SaaS Approval & Management Dashboard UI.

Design goals:
- Modern, calm, minimal SaaS feel inspired by Linear, Buffer, and Notion.
- Preserves MochiTeaches brand identity (warm cream #F6F2E9, crisp white cards,
  deep navy #25374A ink, emerald #1F7A5E accent, bundled Mochi poses & fonts).
- 100% offline: zero external CDNs, zero Google Fonts requests, zero paid services.
- Safe: CSRF token in X-Mochi-Token for every mutating request, read-only on
  published posts, visual-only merge for supplemental Reel packs.
"""

from __future__ import annotations

import json


def render_studio_html(csrf_token: str) -> str:
    token_json = json.dumps(csrf_token)
    return r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>MochiTeaches Studio</title>
<style>
@media (max-width: 720px) { .char-media-grid { grid-template-columns: minmax(0, 1fr) !important; } .card { max-width: 100%; box-sizing: border-box; overflow-wrap: anywhere; } #view-root { max-width: 100%; overflow-x: hidden; } }
  @font-face {
    font-family: 'Fredoka';
    src: url('/assets/fonts/fredoka-latin-600-normal.woff2') format('woff2');
    font-weight: 600; font-style: normal; font-display: swap;
  }
  @font-face {
    font-family: 'Fredoka';
    src: url('/assets/fonts/fredoka-latin-700-normal.woff2') format('woff2');
    font-weight: 700; font-style: normal; font-display: swap;
  }
  @font-face {
    font-family: 'Nunito';
    src: url('/assets/fonts/nunito-latin-700-normal.woff2') format('woff2');
    font-weight: 700; font-style: normal; font-display: swap;
  }
  @font-face {
    font-family: 'Nunito';
    src: url('/assets/fonts/nunito-latin-800-normal.woff2') format('woff2');
    font-weight: 800; font-style: normal; font-display: swap;
  }
  @font-face {
    font-family: 'Klee One';
    src: url('/assets/fonts/klee-one-japanese-600-normal.woff2') format('woff2');
    font-weight: 600; font-style: normal; font-display: swap;
  }
  @font-face {
    font-family: 'Klee One';
    src: url('/assets/fonts/klee-one-latin-600-normal.woff2') format('woff2');
    font-weight: 600; font-style: normal; font-display: swap;
  }

  :root {
    --bg: #F6F2E9;
    --surface: #FFFFFF;
    --surface-soft: #FAF7F1;
    --sidebar: #FFFDF9;
    --stage: #EFEAE0;
    --ink: #1E2E3F;
    --navy: #25374A;
    --ink-2: #526273;
    --ink-3: #7E8D9B;
    --border: rgba(37, 55, 74, 0.10);
    --border-strong: rgba(37, 55, 74, 0.17);
    --emerald: #1F7A5E;
    --emerald-h: #17624B;
    --emerald-bg: #E5F4EE;
    --amber: #A96E12;
    --amber-bg: #FDF4E0;
    --blue: #225FA0;
    --blue-bg: #E8F1FA;
    --red: #B8382A;
    --red-bg: #FDECEB;
    --orange: #E98940;
    --radius: 14px;
    --radius-sm: 10px;
    --shadow-sm: 0 1px 2px rgba(30, 46, 63, 0.04);
    --shadow: 0 2px 6px rgba(30, 46, 63, 0.04), 0 10px 24px rgba(30, 46, 63, 0.05);
    --shadow-lg: 0 20px 60px rgba(18, 28, 39, 0.22);
    --sidebar-w: 236px;
    --sidebar-cw: 68px;
    --font-sans: 'Nunito', -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
    --font-display: 'Fredoka', 'Nunito', system-ui, sans-serif;
    --font-jp: 'Klee One', 'Yu Gothic UI', 'Meiryo', sans-serif;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { height: 100%; }
  body {
    font-family: var(--font-sans);
    background: var(--bg);
    color: var(--ink);
    font-size: 14px;
    line-height: 1.45;
    -webkit-font-smoothing: antialiased;
    overflow-x: hidden;
  }
  a { color: inherit; }
  button, input, select, textarea { font-family: inherit; }
  button { cursor: pointer; }
  svg { width: 16px; height: 16px; flex-shrink: 0; }
  .jp { font-family: var(--font-jp); }
  .mono { font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; font-size: 12px; }

  /* ── Layout Shell ── */
  .app { display: flex; min-height: 100vh; width: 100%; max-width: 100vw; overflow-x: clip; }

  .sidebar {
    width: var(--sidebar-w);
    flex-shrink: 0;
    background: var(--sidebar);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    position: sticky;
    top: 0;
    height: 100vh;
    z-index: 40;
    transition: width 0.18s ease, transform 0.2s ease;
    overflow: hidden;
  }
  .app.sidebar-collapsed .sidebar { width: var(--sidebar-cw); }

  .sb-top {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 16px 14px 12px;
    border-bottom: 1px solid var(--border);
    min-height: 64px;
  }
  .brand-avatar {
    width: 38px; height: 38px; border-radius: 12px;
    background: #FDF1E2; border: 1px solid rgba(233,137,64,0.28);
    display: flex; align-items: center; justify-content: center;
    overflow: hidden; flex-shrink: 0;
  }
  .brand-avatar img { width: 34px; height: 34px; object-fit: contain; }
  .brand-text { min-width: 0; flex: 1; overflow: hidden; }
  .brand-name {
    font-family: var(--font-display); font-weight: 700; font-size: 15.5px;
    color: var(--navy); letter-spacing: -0.01em; white-space: nowrap;
  }
  .brand-sub { font-size: 11px; color: var(--ink-3); white-space: nowrap; }
  .sb-collapse-btn {
    border: 1px solid transparent; background: transparent; color: var(--ink-3);
    width: 28px; height: 28px; border-radius: 8px; display: inline-flex;
    align-items: center; justify-content: center; flex-shrink: 0;
  }
  .sb-collapse-btn:hover { background: var(--surface-soft); color: var(--navy); border-color: var(--border); }
  .sb-collapse-btn svg { width: 16px; height: 16px; }
  .app.sidebar-collapsed .brand-text,
  .app.sidebar-collapsed .nav-label,
  .app.sidebar-collapsed .nav-badge,
  .app.sidebar-collapsed .sb-account-meta,
  .app.sidebar-collapsed .sb-section-label { display: none; }
  .app.sidebar-collapsed .sb-top { justify-content: center; flex-direction: column; gap: 6px; padding: 12px 8px; }
  .app.sidebar-collapsed .nav-item { justify-content: center; padding: 10px 0; }
  .app.sidebar-collapsed .sb-account { justify-content: center; padding: 10px 6px; }

  .sb-nav { flex: 1; padding: 12px 10px; overflow-y: auto; display: flex; flex-direction: column; gap: 2px; }
  .sb-section-label {
    font-size: 10.5px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em;
    color: var(--ink-3); padding: 10px 10px 4px;
  }
  .nav-item {
    display: flex; align-items: center; gap: 10px; width: 100%;
    padding: 9px 10px; border-radius: 10px; border: none; background: transparent;
    color: var(--ink-2); font-size: 13.5px; font-weight: 700; text-align: left;
    transition: background 0.12s ease, color 0.12s ease;
    white-space: nowrap;
  }
  .nav-item:hover { background: var(--surface-soft); color: var(--navy); }
  .nav-item.active { background: var(--emerald-bg); color: var(--emerald); }
  .nav-item svg { width: 17px; height: 17px; flex-shrink: 0; }
  .nav-label { flex: 1; overflow: hidden; text-overflow: ellipsis; }
  .nav-badge {
    font-size: 11px; font-weight: 800; padding: 1px 7px; border-radius: 999px;
    background: var(--amber-bg); color: var(--amber);
  }
  .nav-badge.red { background: var(--red-bg); color: var(--red); }
  .nav-badge.emerald { background: var(--emerald-bg); color: var(--emerald); }

  .sb-foot { padding: 10px; border-top: 1px solid var(--border); }
  .sb-account {
    display: flex; align-items: center; gap: 9px; padding: 9px 10px;
    border-radius: 11px; background: var(--surface-soft); border: 1px solid var(--border);
  }
  .status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--emerald); flex-shrink: 0; }
  .status-dot.paused { background: var(--red); }
  .status-dot.warn { background: var(--amber); }
  .sb-account-meta { min-width: 0; flex: 1; }
  .sb-handle { font-size: 12.5px; font-weight: 800; color: var(--navy); display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sb-auto-txt { font-size: 11px; color: var(--ink-3); display: block; }

  .mobile-backdrop { display: none; position: fixed; inset: 0; background: rgba(20, 30, 42, 0.35); z-index: 35; }
  .mobile-menu-btn {
    display: none; border: 1px solid var(--border); background: var(--surface);
    color: var(--navy); width: 36px; height: 36px; border-radius: 10px;
    align-items: center; justify-content: center; flex-shrink: 0;
  }
  .mobile-menu-btn svg { width: 18px; height: 18px; }

  /* ── Main Area ── */
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; }

  .topbar {
    position: sticky; top: 0; z-index: 25;
    background: rgba(246, 242, 233, 0.90);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    padding: 12px 24px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    flex-wrap: wrap;
  }
  .tb-left { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .page-title { font-family: var(--font-display); font-size: 20px; font-weight: 700; color: var(--navy); letter-spacing: -0.01em; line-height: 1.2; }
  .page-sub { font-size: 12px; color: var(--ink-2); }
  .tb-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }

  .ist-clock {
    display: inline-flex; align-items: center; gap: 6px; padding: 6px 11px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 999px;
    font-size: 12px; font-weight: 700; color: var(--navy); white-space: nowrap;
  }
  .content { padding: 20px 24px 36px; max-width: 1480px; width: 100%; }

  /* ── Buttons & Badges ── */
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    padding: 7px 13px; border-radius: 9px; font-size: 12.5px; font-weight: 800;
    border: 1px solid var(--border-strong); background: var(--surface); color: var(--navy);
    transition: background 0.12s ease, border-color 0.12s ease, transform 0.08s ease;
    white-space: nowrap; text-decoration: none;
  }
  .btn svg { width: 14px; height: 14px; flex-shrink: 0; }
  .btn:hover { background: var(--surface-soft); border-color: rgba(37,55,74,0.28); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-primary { background: var(--emerald); color: #fff; border-color: var(--emerald); }
  .btn-primary:hover { background: var(--emerald-h); border-color: var(--emerald-h); }
  .btn-navy { background: var(--navy); color: #fff; border-color: var(--navy); }
  .btn-navy:hover { background: #1B2938; border-color: #1B2938; }
  .btn-danger { background: var(--red-bg); color: var(--red); border-color: rgba(184,56,42,0.24); }
  .btn-danger:hover { background: #FADAD7; }
  .btn-danger-solid { background: var(--red); color: #fff; border-color: var(--red); }
  .btn-danger-solid:hover { background: #9E2E22; }
  .btn-amber { background: var(--amber-bg); color: var(--amber); border-color: rgba(169,110,18,0.25); }
  .btn-amber:hover { background: #FAEBCA; }
  .btn-ghost { background: transparent; border-color: transparent; color: var(--ink-2); padding: 6px 8px; }
  .btn-ghost:hover { background: rgba(37,55,74,0.06); color: var(--navy); }
  .btn-sm { padding: 7px 12px; font-size: 12.5px; border-radius: 9px; min-height: 36px; }
  .compact-list { display: flex; flex-direction: column; gap: 10px; }
  .compact-item {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    box-shadow: var(--shadow-sm); overflow: hidden;
  }
  .compact-row {
    display: flex; align-items: center; gap: 12px; padding: 12px 14px; min-width: 0;
  }
  .compact-thumb {
    width: 48px; height: 62px; border-radius: 8px; object-fit: cover;
    background: var(--stage); border: 1px solid var(--border); flex-shrink: 0;
  }
  .compact-thumb-ph {
    width: 48px; height: 62px; border-radius: 8px; background: var(--stage);
    display: flex; align-items: center; justify-content: center; font-size: 10px;
    font-weight: 800; color: var(--ink-3); flex-shrink: 0;
  }
  .compact-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .compact-title { font-family: var(--font-display); font-size: 15px; font-weight: 700; color: var(--navy); line-height: 1.25; }
  .compact-meta { font-size: 12px; color: var(--ink-2); display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .compact-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; flex-wrap: wrap; justify-content: flex-end; }
  .compact-details {
    border-top: 1px solid var(--border); background: var(--surface-soft); padding: 12px;
  }
  .compact-details .slot-card { max-width: 420px; margin: 0 auto; }
  .buf-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; margin-bottom: 14px; box-shadow: var(--shadow-sm);
  }
  .buf-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
  .buf-days { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0 12px; }
  .buf-day {
    border: 1px solid var(--border); border-radius: 10px; padding: 7px 11px;
    font-size: 11.5px; background: var(--surface-soft); display: flex; flex-direction: column; gap: 2px; min-width: 96px;
  }
  .buf-day.approved { background: var(--emerald-bg); border-color: rgba(31,122,94,0.28); color: var(--emerald); }
  .buf-day.pending_approval { background: #F1EAFD; border-color: rgba(126,87,194,0.28); color: #6B3FA0; }
  .buf-day.incomplete { background: var(--amber-bg); border-color: rgba(169,110,18,0.28); color: var(--amber); }
  .buf-day.missing { background: #F3F2EE; border-style: dashed; color: var(--ink-3); }
  .buf-actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .date-group-hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    margin: 14px 0 8px; flex-wrap: wrap;
  }
  .ov-summary-line {
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 14px;
    font-size: 12.5px; color: var(--ink-2);
  }
  .ov-sum-chip {
    background: var(--surface); border: 1px solid var(--border); border-radius: 999px;
    padding: 5px 11px; font-weight: 800; color: var(--navy); font-size: 12px;
  }
  @media (max-width: 640px) {
    .btn { min-height: 42px; padding: 9px 14px; }
    .btn-sm { min-height: 40px; padding: 8px 12px; font-size: 13px; }
    .compact-row { flex-wrap: wrap; padding: 12px; gap: 10px; }
    .compact-right { width: 100%; justify-content: space-between; padding-top: 4px; }
  }
  .btn-icon { padding: 6px; width: 32px; height: 32px; }

  .pill {
    display: inline-flex; align-items: center; gap: 5px;
    padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 800;
    background: #ECE6DA; color: var(--ink-2); white-space: nowrap; line-height: 1.3;
  }
  .pill svg { width: 12px; height: 12px; }
  .pill.approved, .pill.pass, .pill.healthy, .pill.ready { background: var(--emerald-bg); color: var(--emerald); }
  .pill.pending { background: var(--amber-bg); color: var(--amber); }
  .pill.published { background: var(--blue-bg); color: var(--blue); }
  .pill.rejected, .pill.fail, .pill.paused { background: var(--red-bg); color: var(--red); }
  .pill.neutral { background: #EFEAE0; color: var(--ink-2); }
  .pill.orange { background: #FCEFE4; color: #B45A15; }
  .pill.purple { background: #F1EAFD; color: #6B3FA0; }
  .pill.gray { background: #ECEAE5; color: #64707C; }
  .cal-ev.manual { background: #FDF4E0; color: #A96E12; border-left-color: #D98A18; }
  .cal-ev.planned { background: #F2F1EE; color: #68737E; border-left-color: #9CA5AE; }
  .cal-ev.rev { background: #F1EAFD; color: #6B3FA0; border-left-color: #7E57C2; border-style: dashed; }
  .cal-ev.pending { background: #F1EAFD; color: #6B3FA0; border-left-color: #7E57C2; }
  .cal-ev.scheduled { background: var(--blue-bg); color: var(--blue); border-left-color: var(--blue); }
  .cal-ev.published { background: var(--emerald-bg); color: var(--emerald); border-left-color: var(--emerald); }
  .cal-ev.failed { background: var(--red-bg); color: var(--red); border-left-color: var(--red); }

  .sec-head {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    flex-wrap: wrap; margin: 22px 0 11px;
  }
  .sec-title {
    font-family: var(--font-display); font-size: 16px; font-weight: 700; color: var(--navy);
    display: flex; align-items: center; gap: 8px; letter-spacing: -0.01em;
  }
  .sec-sub { font-size: 12px; color: var(--ink-3); }
  .todo-card {
    background: #FFFBF2; border: 1px solid rgba(169,110,18,0.24); border-radius: var(--radius);
    padding: 14px 16px; margin-bottom: 16px; box-shadow: var(--shadow-sm);
  }
  .todo-card.clear { background: #F4FBF7; border-color: rgba(31,122,94,0.24); }
  .todo-row {
    display: flex; align-items: flex-start; gap: 10px; padding: 8px 0;
    border-top: 1px solid rgba(169,110,18,0.12); font-size: 12.5px;
  }
  .todo-row:first-of-type { border-top: none; padding-top: 6px; }
  .todo-row strong { color: var(--navy); }
  .pub-today-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  @media (max-width: 1180px) { .pub-today-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 680px) { .pub-today-grid { grid-template-columns: 1fr; } }
  .pub-mini {
    background: var(--surface); border: 1px solid var(--border); border-radius: 13px;
    padding: 12px; display: flex; gap: 12px; align-items: flex-start; box-shadow: var(--shadow-sm);
    min-width: 0;
  }
  .pub-mini img.pm-thumb {
    width: 64px; height: 84px; border-radius: 8px; object-fit: cover;
    background: var(--stage); border: 1px solid var(--border); flex-shrink: 0;
  }
  .pub-mini-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
  .coming-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  @media (max-width: 1180px) { .coming-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 680px) { .coming-grid { grid-template-columns: 1fr; } }
  .coming-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 12px 14px; display: flex; flex-direction: column; gap: 6px;
  }
  .coming-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ink-2); }
  .counts-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 16px; }
  @media (max-width: 1180px) { .counts-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 480px) { .counts-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } }
  .sync-bar {
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
    font-size: 11.5px; color: var(--ink-2);
  }
  .legend-row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; font-size: 11.5px; color: var(--ink-2); margin-bottom: 10px; }
  .leg-dot { width: 9px; height: 9px; border-radius: 3px; display: inline-block; margin-right: 4px; }

  /* ── Cards & KPI Strip ── */
  .card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--radius); box-shadow: var(--shadow-sm);
    padding: 16px 18px;
  }
  .card-title { font-family: var(--font-display); font-size: 15px; font-weight: 700; color: var(--navy); }
  .card-sub { font-size: 12px; color: var(--ink-3); }

  .hero-strip {
    display: grid;
    grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
    gap: 14px;
    margin-bottom: 16px;
  }
  .next-card {
    background: linear-gradient(135deg, #25374A 0%, #1D3042 100%);
    color: #FFFDF8; border: none; box-shadow: var(--shadow);
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    padding: 16px 20px; border-radius: var(--radius);
  }
  .next-kicker { font-size: 11px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: #F0C475; display: flex; align-items: center; gap: 6px; }
  .next-kicker svg { width: 14px; height: 14px; flex-shrink: 0; }
  .next-title { font-family: var(--font-display); font-size: 19px; font-weight: 700; margin-top: 4px; color: #fff; }
  .next-meta { font-size: 12.5px; color: rgba(255,253,248,0.78); margin-top: 3px; }
  .countdown-box {
    background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 12px; padding: 10px 14px; text-align: center; min-width: 128px; flex-shrink: 0;
  }
  .countdown-val { font-family: var(--font-display); font-size: 20px; font-weight: 700; color: #fff; letter-spacing: 0.01em; font-variant-numeric: tabular-nums; }
  .countdown-lbl { font-size: 10.5px; color: rgba(255,255,255,0.72); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 700; }

  .hero-strip > *, .kpi-grid > *, .slot-grid > *, .grid-2 > *, .grid-3 > *, .grid-4 > *, .health-grid > * { min-width: 0; }
  .health-summary-card {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 16px 18px; min-width: 0;
  }
  .health-summary-card > div { min-width: 0; flex: 1; }
  .hs-mascot { width: 52px; height: 52px; object-fit: contain; flex-shrink: 0; }

  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  .kpi {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 13px 14px; box-shadow: var(--shadow-sm);
    display: flex; flex-direction: column; gap: 4px; min-width: 0;
  }
  .kpi-top { display: flex; align-items: center; justify-content: space-between; color: var(--ink-3); font-size: 11.5px; font-weight: 800; gap: 6px; }
  .kpi-top svg { width: 15px; height: 15px; flex-shrink: 0; }
  .kpi-val { font-family: var(--font-display); font-size: 24px; font-weight: 700; color: var(--navy); line-height: 1.1; font-variant-numeric: tabular-nums; }
  .kpi-foot { font-size: 11px; color: var(--ink-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  /* ── Section Bar & Date Switcher ── */
  .section-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    flex-wrap: wrap; margin-bottom: 12px;
  }
  .seg {
    display: inline-flex; background: #EBE4D6; padding: 3px; border-radius: 10px; gap: 2px;
    border: 1px solid var(--border);
  }
  .seg button {
    border: none; background: transparent; color: var(--ink-2); font-size: 12.5px; font-weight: 800;
    padding: 6px 13px; border-radius: 8px; white-space: nowrap;
  }
  .seg button.active { background: var(--surface); color: var(--navy); box-shadow: var(--shadow-sm); }

  /* ── 4/2/1 Chronological Slot Grid ── */
  .slot-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    align-items: start;
  }
  .slot-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    box-shadow: var(--shadow-sm);
    display: flex; flex-direction: column;
    overflow: hidden;
    transition: box-shadow 0.15s ease, border-color 0.15s ease;
    min-width: 0;
  }
  .slot-card:hover { box-shadow: var(--shadow); border-color: var(--border-strong); }
  .slot-card.is-published { background: #FCFBFA; }
  .slot-head {
    padding: 12px 13px 10px;
    display: flex; flex-direction: column; gap: 6px;
    border-bottom: 1px solid var(--border);
    min-height: 132px;
  }
  .slot-time-row { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .slot-time {
    display: inline-flex; align-items: center; gap: 5px;
    font-size: 12px; font-weight: 800; color: var(--navy);
  }
  .slot-time svg { width: 13px; height: 13px; color: var(--ink-3); }
  .slot-type-title { font-family: var(--font-display); font-size: 15px; font-weight: 700; color: var(--navy); line-height: 1.2; }
  .slot-ep-meta { font-size: 11.5px; color: var(--ink-3); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .slot-badges { display: flex; flex-wrap: wrap; gap: 5px; }

  /* ── Media Stage (exact 9:16 & 4:5 ratios, never cropped or stretched!) ── */
  .media-stage {
    background: var(--stage);
    padding: 12px;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    position: relative;
    min-height: 368px;
  }
  .media-frame {
    position: relative;
    width: 100%;
    border-radius: 10px;
    overflow: hidden;
    background: #EFEAE0;
    box-shadow: 0 4px 12px rgba(20, 30, 42, 0.14);
    margin: 0 auto;
  }
  .media-frame.r-9x16 { aspect-ratio: 9 / 16; max-width: 194px; }
  .media-frame.r-4x5  { aspect-ratio: 4 / 5; max-width: 244px; background: #FFF9EF; }
  .media-frame img, .media-frame video {
    width: 100%; height: 100%; display: block; object-fit: contain;
  }
  .media-frame video { background: #141C24; }
  .media-frame img { background: #FFF9EF; }
  .media-overlay-tl { position: absolute; top: 7px; left: 7px; display: flex; gap: 4px; z-index: 3; }
  .media-overlay-tr { position: absolute; top: 7px; right: 7px; display: flex; gap: 4px; z-index: 3; }
  .media-chip {
    background: rgba(20, 30, 42, 0.78); color: #fff; font-size: 10.5px; font-weight: 800;
    padding: 2px 7px; border-radius: 6px; backdrop-filter: blur(4px);
    display: inline-flex; align-items: center; gap: 4px;
  }
  .media-chip.qc-pass { background: rgba(23, 98, 75, 0.90); }
  .media-chip.qc-fail { background: rgba(184, 56, 42, 0.92); }
  .expand-btn {
    background: rgba(20, 30, 42, 0.72); color: #fff; border: none;
    width: 26px; height: 26px; border-radius: 7px; display: inline-flex;
    align-items: center; justify-content: center;
  }
  .expand-btn:hover { background: rgba(20, 30, 42, 0.92); }
  .expand-btn svg { width: 13px; height: 13px; }

  .carousel-controls {
    width: 100%; max-width: 240px; display: flex; align-items: center; justify-content: space-between;
    margin-top: 8px; gap: 6px;
  }
  .car-arrow {
    width: 26px; height: 26px; border-radius: 50%; border: 1px solid var(--border-strong);
    background: var(--surface); color: var(--navy); display: inline-flex;
    align-items: center; justify-content: center; flex-shrink: 0;
  }
  .car-arrow:hover { background: var(--navy); color: #fff; }
  .car-arrow svg { width: 13px; height: 13px; }
  .car-dots { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; justify-content: center; }
  .car-dot {
    width: 6px; height: 6px; border-radius: 999px; background: rgba(37,55,74,0.22); border: none; padding: 0;
    transition: width 0.15s ease, background 0.15s ease;
  }
  .car-dot.active { width: 16px; background: var(--emerald); }
  .car-count { font-size: 11px; font-weight: 800; color: var(--ink-2); }

  /* ── Slot Body ── */
  .slot-body { padding: 11px 13px 13px; display: flex; flex-direction: column; gap: 9px; flex: 1; }
  .sched-note {
    font-size: 11.5px; color: var(--ink-2); background: var(--surface-soft);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 9px;
    display: flex; align-items: center; gap: 6px;
  }
  .sched-note svg { width: 13px; height: 13px; flex-shrink: 0; color: var(--emerald); }
  .sched-note.wait { background: var(--amber-bg); border-color: rgba(169,110,18,0.22); color: var(--amber); }
  .sched-note.wait svg { color: var(--amber); }
  .sched-note.pub { background: var(--blue-bg); border-color: rgba(34,95,160,0.20); color: var(--blue); }
  .sched-note.pub svg { color: var(--blue); }

  .qc-error-box {
    background: var(--red-bg); color: var(--red); border: 1px solid rgba(184,56,42,0.24);
    border-radius: 8px; padding: 7px 9px; font-size: 11.5px; font-weight: 700;
    display: flex; gap: 6px; align-items: flex-start;
  }
  .qc-error-box svg { width: 14px; height: 14px; flex-shrink: 0; margin-top: 1px; }

  .caption-box {
    background: var(--surface-soft); border: 1px solid var(--border); border-radius: 9px;
    padding: 8px 10px; font-size: 12px; color: var(--ink-2);
  }
  .caption-text { white-space: pre-wrap; word-break: break-word; line-height: 1.4; }
  .caption-text.collapsed {
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .caption-meta {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    margin-top: 6px; flex-wrap: wrap;
  }
  .link-btn {
    background: none; border: none; color: var(--emerald); font-size: 11.5px; font-weight: 800; padding: 0;
  }
  .link-btn:hover { text-decoration: underline; }

  /* ── Story Interactive Checklist ── */
  .checklist { display: flex; flex-direction: column; gap: 5px; }
  .chk-row {
    display: flex; align-items: center; gap: 7px; padding: 5px 8px;
    border-radius: 8px; background: var(--surface-soft); border: 1px solid var(--border);
    font-size: 11.5px; font-weight: 700; color: var(--navy);
  }
  .chk-row.done { background: var(--emerald-bg); border-color: rgba(31,122,94,0.22); color: var(--emerald); }
  .chk-row input[type=checkbox] { accent-color: var(--emerald); width: 14px; height: 14px; cursor: pointer; flex-shrink: 0; }
  .chk-row svg { width: 14px; height: 14px; flex-shrink: 0; }
  .chk-row label { flex: 1; cursor: pointer; min-width: 0; }
  .chk-actions { display: flex; gap: 4px; flex-wrap: wrap; }
  .story-meta-box {
    background: #FDF7EA; border: 1px solid rgba(169,110,18,0.18); border-radius: 8px;
    padding: 7px 9px; font-size: 11.5px; color: var(--navy);
  }
  .story-meta-box strong { color: var(--amber); font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.04em; display: block; }

  .slot-actions { display: flex; gap: 6px; flex-wrap: wrap; margin-top: auto; padding-top: 4px; align-items: center; }
  .slot-actions .btn { flex: 1 1 auto; }
  .slot-actions .btn-ghost { flex: 0 0 auto; }
  .btn-publish-now { background: var(--navy); color: #fff; border-color: var(--navy); }
  .btn-publish-now:hover { background: #1B2938; border-color: #1B2938; }
  .btn-publish-now:disabled { background: #CBD3DA; border-color: #CBD3DA; color: #526273; opacity: 0.72; }
  .pn-preview-row {
    display: flex; gap: 12px; align-items: flex-start; padding: 11px;
    border-radius: 12px; background: var(--surface-soft); border: 1px solid var(--border);
  }
  .pn-thumb {
    width: 68px; height: 90px; border-radius: 8px; object-fit: cover;
    background: var(--stage); border: 1px solid var(--border); flex-shrink: 0;
  }
  .pn-meta-grid { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--ink-2); }
  .pn-meta-grid div { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .pn-meta-grid strong { color: var(--navy); }
  .publish-job-banner {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 11px 14px; border-radius: 12px; margin-bottom: 14px; font-size: 12.5px; font-weight: 700;
    border: 1px solid var(--border); background: var(--surface); box-shadow: var(--shadow-sm);
  }
  .publish-job-banner.running { background: var(--blue-bg); border-color: rgba(34,95,160,0.28); color: var(--blue); }
  .publish-job-banner.published { background: var(--emerald-bg); border-color: rgba(31,122,94,0.28); color: var(--emerald); }
  .publish-job-banner.failed, .publish-job-banner.uncertain { background: var(--red-bg); border-color: rgba(184,56,42,0.28); color: var(--red); }
  .publish-job-banner.blocked { background: var(--amber-bg); border-color: rgba(169,110,18,0.28); color: var(--amber); }
  @keyframes spinSlow { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
  .spin-icon svg { animation: spinSlow 1.1s linear infinite; }
  @media (max-width: 640px) {
    .slot-actions .btn-publish-now { width: 100%; flex: 1 1 100%; }
    .modal-body { padding: 14px; }
    .modal-foot { padding: 10px 14px; }
    .modal-foot .btn { flex: 1 1 0; }
    .pn-meta-grid div { flex-direction: column; gap: 1px; }
    .buf-actions .btn { flex: 1 1 auto; }
    .todo-row { flex-wrap: wrap; }
  }

  .hist-note-banner {
    margin-top: 12px; padding: 10px 14px; border-radius: 10px;
    background: var(--blue-bg); border: 1px solid rgba(34,95,160,0.18);
    color: var(--blue); font-size: 12px; font-weight: 700;
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  }
  .hist-note-banner svg { width: 14px; height: 14px; vertical-align: -2px; }
  .toast svg { width: 15px; height: 15px; flex-shrink: 0; }

  /* ── Tables & Lists (Library, History, Health, Notifications) ── */
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th {
    text-align: left; font-size: 11px; font-weight: 800; text-transform: uppercase;
    letter-spacing: 0.05em; color: var(--ink-3); padding: 9px 10px;
    border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  td { padding: 10px; border-bottom: 1px solid var(--border); vertical-align: middle; }
  tr:last-child td { border-bottom: none; }
  .thumb-mini {
    width: 38px; height: 48px; border-radius: 6px; object-fit: cover;
    background: var(--stage); border: 1px solid var(--border); display: block;
  }
  .thumb-ph {
    width: 38px; height: 48px; border-radius: 6px; background: var(--stage);
    display: flex; align-items: center; justify-content: center; color: var(--ink-3); font-size: 10px; font-weight: 800;
  }

  /* ── Calendar ── */
  .cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
  .cal-dow { font-size: 11px; font-weight: 800; color: var(--ink-3); text-align: center; padding: 4px 0; text-transform: uppercase; }
  .cal-cell {
    background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
    min-height: 92px; padding: 7px; display: flex; flex-direction: column; gap: 4px; min-width: 0;
    cursor: pointer; text-align: left; transition: border-color 0.12s ease, box-shadow 0.12s ease, background 0.12s ease;
  }
  .cal-cell:hover { border-color: var(--border-strong); background: #FFFEFC; }
  .cal-cell.other-month { opacity: 0.45; background: var(--surface-soft); }
  .cal-cell.is-today { border-color: var(--emerald); }
  .cal-cell.is-selected { border: 2px solid var(--navy); box-shadow: 0 0 0 3px rgba(37,55,74,0.12); background: #FFFEFA; opacity: 1; }
  .cal-today-tag {
    font-size: 9px; font-weight: 800; color: var(--emerald); background: var(--emerald-bg);
    padding: 0 5px; border-radius: 999px; margin-left: 4px; text-transform: uppercase;
  }
  .cal-layout { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(320px, 1fr); gap: 14px; align-items: start; }
  .cal-panel {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 14px 16px; box-shadow: var(--shadow-sm); position: sticky; top: 76px;
  }
  .cal-panel-hdr { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; padding-bottom: 10px; border-bottom: 1px solid var(--border); margin-bottom: 10px; flex-wrap: wrap; }
  .cal-panel .compact-details .slot-card { max-width: 100%; }
  @media (max-width: 1120px) {
    .cal-layout { grid-template-columns: minmax(0, 1fr); }
    .cal-panel { position: static; }
  }
  @media (max-width: 760px) {
    .cal-week-grid { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
  }
  .cal-day-num { font-size: 11.5px; font-weight: 800; color: var(--navy); }
  .cal-ev {
    font-size: 10.5px; font-weight: 700; padding: 2px 6px; border-radius: 6px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block;
    background: var(--surface-soft); color: var(--navy); border-left: 3px solid var(--ink-3);
  }
  .cal-ev.published { background: var(--emerald-bg); color: var(--emerald); border-left-color: var(--emerald); }
  .cal-ev.approved { background: var(--blue-bg); color: var(--blue); border-left-color: var(--blue); }
  .cal-ev.pending { background: #F1EAFD; color: #6B3FA0; border-left-color: #7E57C2; }
  .cal-ev.rejected { background: var(--red-bg); color: var(--red); border-left-color: var(--red); }

  /* ── Analytics & Health Grids ── */
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
  .health-tile {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 13px 14px; display: flex; flex-direction: column; gap: 6px;
  }
  .ht-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .ht-title { font-size: 13px; font-weight: 800; color: var(--navy); display: flex; align-items: center; gap: 7px; }
  .ht-title svg { width: 15px; height: 15px; color: var(--ink-3); }
  .ht-val { font-size: 12.5px; color: var(--ink-2); }
  .perm-badge {
    display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 800;
    color: var(--amber); background: var(--amber-bg); padding: 3px 9px; border-radius: 999px;
    white-space: nowrap;
  }
  .perm-badge svg { width: 12px; height: 12px; flex-shrink: 0; }
  .health-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
  @media (max-width: 1340px) { .health-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 640px) { .health-grid { grid-template-columns: 1fr; } }

  .notif-item {
    display: flex; align-items: flex-start; gap: 11px; padding: 12px 14px;
    border-bottom: 1px solid var(--border);
  }
  .notif-item:last-child { border-bottom: none; }
  .notif-icon {
    width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
    background: var(--surface-soft); color: var(--ink-2);
  }
  .notif-icon.error { background: var(--red-bg); color: var(--red); }
  .notif-icon.warn { background: var(--amber-bg); color: var(--amber); }
  .notif-icon.ok { background: var(--emerald-bg); color: var(--emerald); }
  .notif-icon svg { width: 15px; height: 15px; }
  .notif-body { flex: 1; min-width: 0; }
  .notif-title { font-size: 13px; font-weight: 800; color: var(--navy); }
  .notif-desc { font-size: 12px; color: var(--ink-2); margin-top: 2px; }
  .notif-tip { font-size: 11.5px; color: var(--emerald); margin-top: 4px; font-weight: 700; }
  .notif-time { font-size: 11px; color: var(--ink-3); white-space: nowrap; }

  .log-box {
    background: #1B2530; color: #D7E2EC; border-radius: 10px; padding: 12px;
    font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; font-size: 11.5px;
    line-height: 1.5; max-height: 260px; overflow: auto; white-space: pre-wrap; word-break: break-word;
  }
  details.collapsible > summary {
    cursor: pointer; list-style: none; font-size: 13px; font-weight: 800; color: var(--navy);
    display: flex; align-items: center; justify-content: space-between; padding: 4px 0;
  }
  details.collapsible > summary::-webkit-details-marker { display: none; }

  /* ── Empty State ── */
  .empty-state {
    background: var(--surface); border: 1px dashed var(--border-strong);
    border-radius: var(--radius); padding: 34px 20px; text-align: center;
    display: flex; flex-direction: column; align-items: center; gap: 10px;
  }
  .empty-state img { width: 88px; height: 88px; object-fit: contain; }
  .empty-state h3 { font-family: var(--font-display); font-size: 17px; color: var(--navy); }
  .empty-state p { font-size: 13px; color: var(--ink-2); max-width: 420px; }

  /* ── Filters Bar ── */
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
  .input, select.input {
    border: 1px solid var(--border-strong); border-radius: 9px; padding: 6px 10px;
    font-size: 12.5px; background: var(--surface); color: var(--navy);
  }
  .input:focus, textarea.input:focus { outline: 2px solid rgba(31,122,94,0.28); border-color: var(--emerald); }

  /* ── Modal & Toast ── */
  .modal-backdrop {
    display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; width: 100vw; max-width: 100vw;
    background: rgba(16, 26, 36, 0.56);
    backdrop-filter: blur(3px); z-index: 90; align-items: center; justify-content: center;
    padding: 12px; box-sizing: border-box; overflow-y: auto;
  }
  .modal-backdrop.open { display: flex; }
  .modal {
    background: var(--surface); border-radius: 16px; box-shadow: var(--shadow-lg);
    width: 100%; max-width: min(580px, calc(100vw - 24px)); max-height: 92vh; overflow: hidden;
    display: flex; flex-direction: column; border: 1px solid var(--border); box-sizing: border-box;
  }
  .modal.modal-media { max-width: 480px; background: #161F28; color: #fff; border-color: rgba(255,255,255,0.12); }
  .modal-head {
    padding: 14px 18px; border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
  }
  .modal.modal-media .modal-head { border-bottom-color: rgba(255,255,255,0.12); }
  .modal-title { font-family: var(--font-display); font-size: 16px; font-weight: 700; }
  .modal-body { padding: 16px 18px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; }
  .modal-foot {
    padding: 12px 18px; border-top: 1px solid var(--border);
    display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap;
    background: var(--surface-soft);
  }
  .warn-banner {
    background: var(--amber-bg); border: 1px solid rgba(169,110,18,0.28);
    color: var(--amber); border-radius: 9px; padding: 8px 11px; font-size: 12px; font-weight: 700;
    display: flex; gap: 8px; align-items: flex-start;
  }
  .warn-banner svg { width: 15px; height: 15px; flex-shrink: 0; margin-top: 1px; }
  .field-lbl { font-size: 12px; font-weight: 800; color: var(--navy); display: flex; justify-content: space-between; margin-bottom: 4px; }
  textarea.input { width: 100%; min-height: 150px; resize: vertical; line-height: 1.45; }
  textarea.input.sm { min-height: 76px; }

  .toast-stack {
    position: fixed; bottom: 18px; right: 18px; z-index: 120;
    display: flex; flex-direction: column; gap: 8px; max-width: 360px;
  }
  .toast {
    background: var(--navy); color: #fff; padding: 11px 14px; border-radius: 11px;
    box-shadow: var(--shadow-lg); font-size: 12.5px; font-weight: 700;
    display: flex; align-items: center; gap: 9px;
    animation: slideUp 0.18s ease;
  }
  .toast.ok { background: var(--emerald); }
  .toast.err { background: var(--red); }
  @keyframes slideUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

  /* ── Responsive Breakpoints ── */
  @media (max-width: 1340px) {
    .slot-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 980px) {
    .hero-strip { grid-template-columns: 1fr; }
    .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .grid-2 { grid-template-columns: 1fr; }
  }
  @media (max-width: 760px) {
    html, body { max-width: 100vw; overflow-x: hidden; }
    .sidebar {
      position: fixed; left: 0; top: 0; bottom: 0;
      transform: translateX(-100%); width: var(--sidebar-w) !important;
      box-shadow: var(--shadow-lg);
    }
    .app.mobile-nav-open .sidebar { transform: translateX(0); }
    .app.mobile-nav-open .mobile-backdrop { display: block; }
    .mobile-menu-btn { display: inline-flex; }
    .sb-collapse-btn { display: none; }
    .main { width: 100%; max-width: 100vw; overflow-x: hidden; }
    .topbar { padding: 10px 12px; gap: 8px; }
    .tb-left { width: 100%; min-width: 0; }
    .tb-left > div { min-width: 0; flex: 1; }
    .page-title { font-size: 18px; }
    .page-sub { font-size: 11px; line-height: 1.3; white-space: normal; word-break: break-word; }
    .content { padding: 12px 12px 30px; max-width: 100%; width: 100%; overflow-x: hidden; }
    .hero-strip { grid-template-columns: minmax(0, 1fr); }
    .health-summary-card { padding: 13px 14px; }
    .hs-mascot { width: 44px; height: 44px; }
    .slot-grid { grid-template-columns: minmax(0, 1fr); }
    .slot-head { min-height: 0; }
    .media-stage { min-height: 0; }
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .kpi { padding: 11px 11px; }
    .kpi-val { font-size: 21px; }
    .grid-3, .grid-4 { grid-template-columns: minmax(0, 1fr); }
    .next-card { flex-direction: column; align-items: stretch; padding: 14px 15px; }
    .next-card > div { min-width: 0; }
    .next-title { font-size: 17px; }
    .countdown-box { min-width: 0; }
    .cal-grid { gap: 4px; }
    .cal-cell { min-height: 64px; padding: 4px; }
    .cal-ev { font-size: 9.5px; padding: 1px 4px; }
    .media-frame.r-9x16 { max-width: 210px; }
    .seg { max-width: 100%; flex-wrap: wrap; }
    .seg button { padding: 6px 9px; font-size: 11.5px; }
  }
</style>
</head>
<body>
<div class="app" id="app">
  <div class="mobile-backdrop" onclick="toggleMobileNav(false)"></div>

  <aside class="sidebar" aria-label="Primary navigation">
    <div class="sb-top">
      <div class="brand-avatar"><img src="/assets/mascot/mochi_happy.png" alt="Mochi"/></div>
      <div class="brand-text">
        <div class="brand-name">MochiTeaches</div>
        <div class="brand-sub">Studio · Local</div>
      </div>
      <button class="sb-collapse-btn" title="Collapse sidebar" onclick="toggleSidebar()" id="btn-sb-collapse"></button>
    </div>

    <nav class="sb-nav" id="sb-nav">
      <button class="nav-item active" data-view="overview" onclick="setView('overview')"></button>
      <button class="nav-item" data-view="library" onclick="setView('library')"></button>
      <button class="nav-item" data-view="calendar" onclick="setView('calendar')"></button>
      <button class="nav-item" data-view="analytics" onclick="setView('analytics')"></button>
      <button class="nav-item" data-view="settings" onclick="setView('settings')"></button>
    </nav>

    <div class="sb-foot">
      <div class="sb-account">
        <span class="status-dot" id="sb-dot"></span>
        <div class="sb-account-meta">
          <span class="sb-handle">@mochiteaches</span>
          <span class="sb-auto-txt" id="sb-auto-txt">Loading…</span>
        </div>
      </div>
    </div>
  </aside>

  <div class="main">
    <header class="topbar">
      <div class="tb-left">
        <button class="mobile-menu-btn" aria-label="Open menu" onclick="toggleMobileNav(true)" id="btn-mobile-menu"></button>
        <div>
          <div class="page-title" id="page-title">Overview</div>
          <div class="page-sub" id="page-sub">Loading Asia/Kolkata workspace…</div>
        </div>
      </div>
      <div class="tb-right">
        <span class="ist-clock" id="ist-clock">--:--:-- IST</span>
        <button class="btn btn-sm" id="btn-refresh" onclick="loadState(true)"></button>
      </div>
    </header>

    <main class="content" id="view-root">
      <div class="card" style="padding:36px;text-align:center;color:var(--ink-3);">Loading MochiTeaches Studio…</div>
    </main>
  </div>
</div>

<!-- Fullscreen Media Preview Modal -->
<div class="modal-backdrop" id="media-modal" onclick="if(event.target===this) closeMediaModal()">
  <div class="modal modal-media">
    <div class="modal-head">
      <div class="modal-title" id="mm-title">Preview</div>
      <button class="btn btn-icon btn-ghost" style="color:#fff;" onclick="closeMediaModal()" id="mm-close">✕</button>
    </div>
    <div class="modal-body" id="mm-body" style="align-items:center;padding:16px;"></div>
  </div>
</div>

<!-- Edit Caption Modal -->
<div class="modal-backdrop" id="caption-modal" onclick="if(event.target===this) closeCaptionModal()">
  <div class="modal">
    <div class="modal-head">
      <div class="modal-title" id="cm-title">Edit Caption</div>
      <button class="btn btn-icon btn-ghost" onclick="closeCaptionModal()">✕</button>
    </div>
    <div class="modal-body">
      <div class="warn-banner" id="cm-warn" style="display:none;"></div>
      <div>
        <div class="field-lbl">
          <span>Instagram Caption</span>
          <span style="color:var(--ink-3);font-weight:700;" id="cm-counts">0 chars · 0 hashtags</span>
        </div>
        <textarea class="input" id="cm-caption" oninput="updateCaptionCounts()" placeholder="Write caption…"></textarea>
      </div>
      <div>
        <div class="field-lbl"><span>Pinned Comment</span><span style="color:var(--ink-3);font-weight:700;">Optional</span></div>
        <textarea class="input sm" id="cm-pin" placeholder="Pinned discussion prompt…"></textarea>
      </div>
    </div>
    <div class="modal-foot">
      <button class="btn" onclick="copyText(document.getElementById('cm-caption').value, 'Caption copied')">Copy caption</button>
      <button class="btn" onclick="closeCaptionModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveCaptionModal()">Save changes</button>
    </div>
  </div>
</div>

<!-- Publish Now Confirmation Modal -->
<div class="modal-backdrop" id="publish-now-modal" onclick="if(event.target===this && !PN_SUBMITTING) closePublishNowModal()">
  <div class="modal" style="max-width:min(480px, calc(100vw - 24px));">
    <div class="modal-head">
      <div class="modal-title" id="pn-title">Publish Now</div>
      <button class="btn btn-icon btn-ghost" onclick="if(!PN_SUBMITTING) closePublishNowModal()" aria-label="Close">✕</button>
    </div>
    <div class="modal-body">
      <div class="pn-preview-row">
        <div id="pn-preview-wrap"></div>
        <div style="flex:1;min-width:0;">
          <div style="font-family:var(--font-display);font-size:15px;font-weight:700;color:var(--navy);" id="pn-item-title">—</div>
          <div style="font-size:12px;color:var(--ink-2);margin-top:3px;" id="pn-item-sub">—</div>
        </div>
      </div>
      <div class="pn-meta-grid">
        <div><span>Instagram account</span><strong id="pn-account">@mochiteaches</strong></div>
        <div><span>Original scheduled time</span><strong id="pn-orig-time">—</strong></div>
        <div><span>Media hosting</span><strong>Private Cloudflare R2 (default)</strong></div>
      </div>
      <div class="warn-banner">
        <span style="display:inline-flex;flex-shrink:0;" id="pn-warn-icon"></span>
        <span>The original scheduled publication for this item will be <strong>skipped automatically</strong> to prevent duplicates. The original slot will remain empty and no replacement content will be generated automatically. Global scheduling guards stay enabled.</span>
      </div>
      <div id="pn-error" class="qc-error-box" style="display:none;"></div>
    </div>
    <div class="modal-foot">
      <button class="btn" id="pn-cancel" onclick="closePublishNowModal()">Cancel</button>
      <button class="btn btn-primary" id="pn-confirm" onclick="confirmPublishNow()">Confirm &amp; Publish</button>
    </div>
  </div>
</div>

<!-- Confirm Modal (Regenerate / Reject / etc.) -->
<div class="modal-backdrop" id="confirm-modal" onclick="if(event.target===this) closeConfirmModal()">
  <div class="modal" style="max-width:440px;">
    <div class="modal-head">
      <div class="modal-title" id="cfm-title">Confirm Action</div>
      <button class="btn btn-icon btn-ghost" onclick="closeConfirmModal()">✕</button>
    </div>
    <div class="modal-body">
      <p id="cfm-body" style="font-size:13.5px;color:var(--ink-2);line-height:1.5;"></p>
    </div>
    <div class="modal-foot">
      <button class="btn" onclick="closeConfirmModal()">Cancel</button>
      <button class="btn btn-danger-solid" id="cfm-ok" onclick="runConfirmModal()">Confirm</button>
    </div>
  </div>
</div>

<div class="toast-stack" id="toast-stack"></div>

<script>
const TOKEN = """ + token_json + r""";
let STATE = null;
let CURRENT_VIEW = 'overview';
let SELECTED_DATE = null; // defaults to tomorrow (2026-12-23) when today has no pack, else today
let CAL_MODE = 'month';
let CAL_MONTH = null; // YYYY-MM
let CAL_FILTER_TYPE = 'all';
let CAL_FILTER_STATUS = 'all';
let CAL_SHOW_REVISION = false;
let SELECTED_CAL_DATE = null;
let LIB_FILTER = 'needs_review';
let HIST_FILTER = 'all';
let SETTINGS_TAB = 'controls';
const EXPANDED_ROWS = {};
const SLIDE_IDX = {};
const EXPANDED_CAPS = {};
const CHECKLIST_LOCAL = JSON.parse(localStorage.getItem('mochi_story_chk_v1') || '{}');
let EDIT_CTX = null;
let CONFIRM_CB = null;
let PN_CTX = null;
let PN_SUBMITTING = false;
let MM_SLIDES = null;
let MM_IDX = 0;

/* ── Inline Lucide-style SVG icons (100% offline) ── */
const ICONS = {
  home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>',
  folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>',
  calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
  chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  history: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/></svg>',
  bell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
  activity: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
  settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
  x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 2v6h-6"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M3 22v-6h6"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>',
  ext: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>',
  max: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>',
  copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  dl: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  left: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>',
  right: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>',
  warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
  menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/></svg>',
  panel: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="9" y1="3" x2="9" y2="21"/></svg>',
  pause: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>',
  play: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  hdd: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>',
  sparkles: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/></svg>',
  mic: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/></svg>',
  film: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="20" height="20" rx="2"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/></svg>',
  globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
  send: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>',
  lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
  heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78L12 21.23l8.84-8.84a5.5 5.5 0 0 0 0-7.78z"/></svg>',
  msg: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
};

const NAV_META = {
  overview:  { label: 'Home',      icon: 'home',     sub: 'Today, buffer coverage, and upcoming posts' },
  library:   { label: 'Content',   icon: 'folder',   sub: 'Review, approve, and manage posts' },
  calendar:  { label: 'Calendar',  icon: 'calendar', sub: 'Published dates, schedule, and planned days' },
  analytics: { label: 'Analytics', icon: 'chart',    sub: 'Live Instagram metrics' },
  settings:  { label: 'Settings',  icon: 'settings', sub: 'Buffer, controls, notifications, and health' },
};

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function fmtDate(iso) {
  if (!iso) return '—';
  const s = String(iso).trim();
  // Never let JS parse a date-only YYYY-MM-DD as UTC midnight (+05:30 -> fake 05:30 IST!)
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtShortDate(s);
  const d = new Date(s);
  if (isNaN(d)) return s;
  return d.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) + ' IST';
}

function fmtShortDate(ymd) {
  if (!ymd) return '—';
  const [y, m, d] = ymd.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.toLocaleDateString('en-IN', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' });
}

function fmtDuration(sec) {
  if (sec == null || isNaN(sec)) return null;
  const s = Math.round(Number(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function toast(msg, kind = 'info') {
  const stack = document.getElementById('toast-stack');
  const el = document.createElement('div');
  el.className = 'toast ' + (kind === 'ok' ? 'ok' : kind === 'err' ? 'err' : '');
  el.innerHTML = `${kind==='ok'?ICONS.check:(kind==='err'?ICONS.warn:ICONS.bell)}<span>${esc(msg)}</span>`;
  stack.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity 0.2s'; setTimeout(() => el.remove(), 220); }, 3600);
}

async function copyText(text, label = 'Copied to clipboard') {
  try {
    await navigator.clipboard.writeText(text);
    toast(label, 'ok');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    document.execCommand('copy'); ta.remove();
    toast(label, 'ok');
  }
}

/* ── Live IST Clock + Countdown ── */
function nowIstParts() {
  const d = new Date();
  const str = d.toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata', hour12: false });
  document.getElementById('ist-clock').textContent = str + ' IST';
  updateCountdown();
}
setInterval(nowIstParts, 1000);

function getNextScheduledSlot() {
  if (!STATE) return null;
  const nowMs = Date.now();
  const candidates = [];
  const allDates = new Set(STATE.packs.map(p => p.scheduled_date));
  for (const dt of allDates) {
    const view = buildMergedDay(dt);
    for (const s of view.slots) {
      if (s.published_confirmed || s.approval_status !== 'approved') continue;
      if (!s.scheduled_task || !s.scheduled_task.enabled) continue;
      const ms = Date.parse(s.scheduled_at_iso || '');
      if (!isNaN(ms) && ms > nowMs - 60000) {
        candidates.push({ ...s, date: dt, ms });
      }
    }
  }
  candidates.sort((a, b) => a.ms - b.ms);
  return candidates[0] || null;
}

function updateCountdown() {
  const el = document.getElementById('countdown-val');
  if (!el) return;
  let targetMs = window.__nextActivityMs;
  if (!targetMs) {
    const nxt = getNextScheduledSlot();
    targetMs = nxt ? nxt.ms : null;
  }
  if (!targetMs) { el.textContent = '—'; return; }
  const diff = Math.max(0, Math.floor((targetMs - Date.now()) / 1000));
  const h = Math.floor(diff / 3600);
  const m = Math.floor((diff % 3600) / 60);
  const s = diff % 60;
  el.textContent = `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
}

/* ── Visual-Only Merge (NEVER touches manifests on disk) ── */
function buildMergedDay(dateStr) {
  const regular = STATE.packs.find(p => !p.supplemental && p.scheduled_date === dateStr) || null;
  const supp = STATE.packs.filter(p => p.supplemental && p.scheduled_date === dateStr);
  const map = new Map();
  const supersededPublished = [];

  if (regular) {
    for (const s of regular.slots) {
      if (s.approval_status === 'retired') continue;
      map.set(s.slot_id, { ...s, pack_id: regular.pack_id, is_supplemental: false });
    }
  }
  for (const sp of supp) {
    for (const s of sp.slots) {
      const existing = map.get(s.slot_id);
      if (existing && existing.published_confirmed) {
        supersededPublished.push(existing);
      }
      map.set(s.slot_id, { ...s, pack_id: sp.pack_id, is_supplemental: true });
    }
  }
  const slots = Array.from(map.values()).sort((a, b) => (a.scheduled_time_ist || '').localeCompare(b.scheduled_time_ist || ''));
  return { date: dateStr, regular, supplemental_packs: supp, slots, supersededPublished };
}

function friendlySlotTitle(s) {
  if (s.slot_id === '01_Story_0900') return 'Question Story';
  if (s.slot_id === '05_Character_Reel_1030' || s.series_id === 'character_daily') return 'Character Reel';
  if (s.slot_id === '02_Carousel_1300') return 'Carousel';
  if (s.slot_id === '03_Reel_1930') return 'Regular Reel';
  if (s.slot_id === '04_Story_2100') return 'Answer Story';
  return s.content_type ? s.content_type[0].toUpperCase() + s.content_type.slice(1) : s.slot_id;
}

function unifiedStatusPill(st) {
  switch (st) {
    case 'Published':                return `<span class="pill approved">${ICONS.check}Published</span>`;
    case 'Scheduled':                return `<span class="pill published">${ICONS.clock}Scheduled</span>`;
    case 'Approved':                 return `<span class="pill published">${ICONS.check}Approved</span>`;
    case 'Publishing':               return `<span class="pill published">${ICONS.refresh}Publishing</span>`;
    case 'Pending Approval':         return `<span class="pill purple">${ICONS.clock}Pending Approval</span>`;
    case 'Manual Action Required':   return `<span class="pill orange">${ICONS.warn}Manual Action Required</span>`;
    case 'Waiting for Confirmation': return `<span class="pill orange">${ICONS.clock}Waiting for Confirmation</span>`;
    case 'Needs Verification':       return `<span class="pill orange">${ICONS.warn}Needs Verification</span>`;
    case 'Failed':                   return `<span class="pill fail">${ICONS.x}Failed</span>`;
    case 'Missed':                   return `<span class="pill fail">${ICONS.warn}Missed</span>`;
    case 'Generating':               return `<span class="pill gray">${ICONS.refresh}Generating</span>`;
    default:                         return `<span class="pill gray">${esc(st || 'Draft')}</span>`;
  }
}

function statusPill(st) {
  if (st === 'approved') return unifiedStatusPill('Approved');
  if (st === 'rejected') return unifiedStatusPill('Failed');
  return unifiedStatusPill('Pending Approval');
}

function pubPill(s, morningConfirmed = false) {
  if (s.published_confirmed) return unifiedStatusPill('Published');
  if (s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) return unifiedStatusPill('Needs Verification');
  if (s.last_publish_status === 'failed') return unifiedStatusPill('Failed');
  if (s.requires_manual_sticker) return unifiedStatusPill('Manual Action Required');
  if (s.slot_id === '04_Story_2100' && !(morningConfirmed || s.paired_question_confirmed)) return unifiedStatusPill('Waiting for Confirmation');
  if (s.approval_status === 'approved' && s.scheduled_task && s.scheduled_task.enabled) return unifiedStatusPill('Scheduled');
  if (s.approval_status === 'approved') return unifiedStatusPill('Approved');
  return unifiedStatusPill('Pending Approval');
}

async function syncInstagram() {
  const btn = document.getElementById('btn-sync-ig');
  if (btn) btn.disabled = true;
  try {
    await postAction('sync_instagram', {});
  } finally {
    if (btn) btn.disabled = false;
  }
}

function getAllActiveSlots() {
  const dates = Array.from(new Set(STATE.packs.map(p => p.scheduled_date))).sort();
  const out = [];
  for (const dt of dates) {
    const m = buildMergedDay(dt);
    for (const s of m.slots) out.push({ ...s, date: dt });
    for (const old of m.supersededPublished) out.push({ ...old, date: dt, superseded: true });
  }
  return out;
}

/* ── Smart Notifications (auto-resolve outdated approval reminders) ── */
function computeNotifications() {
  const active = [];
  const history = [];
  const allSlots = getAllActiveSlots().filter(s => !s.superseded);

  if (STATE.paused) {
    active.push({
      level: 'error', title: 'Automation is paused',
      desc: STATE.pause_reason || 'Scheduled publishing will wait until you resume.',
      tip: 'Click "Resume automation" in the top bar when ready.',
      ts: STATE.now_ist,
    });
  }

  for (const s of allSlots) {
    if (s.content_type === 'reel' && !s.audio_qc_ok && !s.published_confirmed) {
      active.push({
        level: 'error', title: `${s.episode_id || 'Reel'} failed Audio QC`,
        desc: s.audio_qc_message || 'Mandatory audio quality check failed.',
        tip: 'Regenerate audio and re-run Audio QC before approving.',
        ts: s.scheduled_at_iso,
      });
    }
    if (s.approval_status === 'pending_approval' && !s.published_confirmed) {
      active.push({
        level: 'warn', title: `Approval needed: ${s.episode_id || ''} ${friendlySlotTitle(s)}`,
        desc: `Scheduled for ${fmtShortDate(s.date)} at ${s.scheduled_time_ist} IST.`,
        tip: 'Open Overview to preview and approve before the posting window.',
        ts: s.scheduled_at_iso,
      });
    }
    if (s.approval_status === 'rejected' && !s.published_confirmed) {
      active.push({
        level: 'warn', title: `Rejected slot needs update: ${s.episode_id || ''} ${friendlySlotTitle(s)}`,
        desc: `Slot is blocked from publishing until edited or regenerated and re-approved.`,
        tip: 'Edit caption or regenerate this pack.',
        ts: s.scheduled_at_iso,
      });
    }
    if (s.slot_id === '01_Story_0900' && !s.published_confirmed && s.approval_status === 'approved') {
      active.push({
        level: 'info', title: `Manual sticker required on ${fmtShortDate(s.date)} (09:00 IST)`,
        desc: 'Exported PNGs cannot hold interactive Instagram stickers. Post manually and confirm so the 21:00 answer Story unlocks.',
        tip: 'Use the interactive checklist inside the Question Story card.',
        ts: s.scheduled_at_iso,
      });
    }
  }

  const h = STATE.health_details || {};
  if (h.instagram && !h.instagram.insights_granted) {
    active.push({
      level: 'info', title: 'Instagram Insights permission not granted',
      desc: 'Views, reach, saves, shares, and watch time cannot be collected until instagram_manage_insights is added.',
      tip: 'Likes, comments, and followers continue syncing automatically. Publishing is unaffected.',
      ts: STATE.last_analytics_at || STATE.now_ist,
    });
  }

  // Raw failures (if any)
  for (const f of (STATE.failures || [])) {
    active.push({
      level: 'error', title: f.event || 'Automation failure',
      desc: f.message || f.body || 'See System Health logs for details.',
      tip: 'Inspect System Health → Technical logs for recovery.',
      ts: f.ts,
    });
  }

  // Historical notifications — auto-resolve outdated approval reminders
  const hasAnyPending = allSlots.some(s => s.approval_status === 'pending_approval' && !s.published_confirmed);
  for (const n of (STATE.notifications || [])) {
    const rawTitle = String(n.title || n.event || 'Event');
    const isApprovalReminder = /approval|pending|review/i.test(rawTitle + ' ' + (n.body || ''));
    const resolved = isApprovalReminder && !hasAnyPending;
    history.push({
      level: 'ok',
      title: resolved ? `${rawTitle} (Resolved)` : rawTitle,
      desc: n.body || n.message || '',
      tip: resolved ? 'All eligible slots are now approved — reminder auto-resolved.' : '',
      ts: n.ts,
      resolved,
    });
  }

  // Add confirmed publications to history feed
  for (const rec of (STATE.publishing_log || [])) {
    history.push({
      level: 'ok',
      title: `Published ${rec.content_type || 'post'} successfully`,
      desc: `Slot ${rec.slot_key || rec.slot_id} is live on @mochiteaches.`,
      tip: rec.permalink ? '' : '',
      permalink: rec.permalink,
      ts: rec.published_at_ist || rec.logged_at,
    });
  }

  return { active, history };
}

/* ── Sidebar & Navigation ── */
function initChrome() {
  document.getElementById('btn-sb-collapse').innerHTML = ICONS.panel;
  document.getElementById('btn-mobile-menu').innerHTML = ICONS.menu;
  document.getElementById('btn-refresh').innerHTML = `${ICONS.refresh}<span>Refresh</span>`;
  for (const btn of document.querySelectorAll('#sb-nav .nav-item')) {
    const v = btn.dataset.view;
    const m = NAV_META[v];
    btn.innerHTML = `${ICONS[m.icon]}<span class="nav-label">${m.label}</span><span class="nav-badge" id="badge-${v}" style="display:none;"></span>`;
  }
  const savedCollapsed = localStorage.getItem('mochi_sb_collapsed') === '1';
  if (savedCollapsed) document.getElementById('app').classList.add('sidebar-collapsed');
}

function toggleSidebar() {
  const app = document.getElementById('app');
  app.classList.toggle('sidebar-collapsed');
  localStorage.setItem('mochi_sb_collapsed', app.classList.contains('sidebar-collapsed') ? '1' : '0');
}

function toggleMobileNav(open) {
  document.getElementById('app').classList.toggle('mobile-nav-open', open);
}

function setView(view) {
  CURRENT_VIEW = view;
  for (const btn of document.querySelectorAll('#sb-nav .nav-item')) {
    btn.classList.toggle('active', btn.dataset.view === view);
  }
  toggleMobileNav(false);
  renderCurrentView();
}

function updateTopChrome() {
  const m = NAV_META[CURRENT_VIEW] || NAV_META.overview;
  document.getElementById('page-title').textContent = m.label;
  document.getElementById('page-sub').textContent = `${m.sub} · ${fmtShortDate(STATE.today_ist)} (IST)`;

  const dot = document.getElementById('sb-dot');
  const txt = document.getElementById('sb-auto-txt');
  if (STATE.paused) {
    dot.className = 'status-dot paused';
    txt.textContent = 'Automation paused';
  } else {
    dot.className = 'status-dot';
    txt.textContent = 'Automation active';
  }

  const pendingCount = (STATE.studio_counts && STATE.studio_counts.pending_review) || 0;
  const bOv = document.getElementById('badge-overview');
  if (bOv) {
    if (pendingCount > 0) { bOv.style.display = 'inline-flex'; bOv.textContent = pendingCount; } else { bOv.style.display = 'none'; }
  }
  const { active } = computeNotifications();
  const warnCount = active.filter(a => a.level === 'error' || a.level === 'warn').length;
  const bSet = document.getElementById('badge-settings');
  if (bSet) {
    if (warnCount > 0) {
      bSet.style.display = 'inline-flex'; bSet.textContent = warnCount;
      bSet.className = 'nav-badge ' + (active.some(a => a.level === 'error') ? 'red' : '');
    } else { bSet.style.display = 'none'; }
  }
}

/* ── API Calls ── */
async function loadState(showToast = false) {
  try {
    const r = await fetch('/api/state', { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    STATE = await r.json();
    if (!SELECTED_DATE) {
      const hasToday = STATE.packs.some(p => p.scheduled_date === STATE.today_ist);
      const hasTomorrow = STATE.packs.some(p => p.scheduled_date === STATE.tomorrow_ist);
      SELECTED_DATE = hasToday ? STATE.today_ist : (hasTomorrow ? STATE.tomorrow_ist : STATE.today_ist);
    }
    if (!CAL_MONTH) CAL_MONTH = (STATE.tomorrow_ist || STATE.today_ist).slice(0, 7);
    updateTopChrome();
    nowIstParts();
    renderCurrentView();
    if (showToast) toast('Dashboard refreshed', 'ok');
  } catch (err) {
    toast('Failed to load state: ' + err.message, 'err');
  }
}

async function postAction(action, payload = {}) {
  try {
    const r = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Mochi-Token': TOKEN },
      body: JSON.stringify({ action, ...payload }),
    });
    const data = await r.json();
    if (!r.ok || data.error) {
      toast(data.error || ('Request failed (' + r.status + ')'), 'err');
      return false;
    }
    toast(data.message || 'Saved successfully', 'ok');
    await loadState(false);
    return true;
  } catch (err) {
    toast('Network error: ' + err.message, 'err');
    return false;
  }
}

function togglePause() {
  if (STATE && STATE.paused) {
    postAction('resume', {});
  } else {
    openConfirm(
      'Pause automation?',
      'Scheduled Instagram publishing will wait safely until you resume. No content or schedules will be deleted.',
      'Pause automation',
      () => postAction('pause', { reason: 'Paused from MochiTeaches Studio' })
    );
  }
}

/* ── Carousel Controls & Swipe ── */
function stepSlide(key, dir, total) {
  SLIDE_IDX[key] = ((SLIDE_IDX[key] || 0) + dir + total) % total;
  applySlide(key, total);
}
function jumpSlide(key, idx, total) {
  SLIDE_IDX[key] = Math.max(0, Math.min(total - 1, idx));
  applySlide(key, total);
}
function applySlide(key, total) {
  const img = document.getElementById('img-' + key);
  if (!img) return;
  const urls = JSON.parse(img.dataset.urls);
  const idx = SLIDE_IDX[key] || 0;
  img.src = urls[idx];
  const lbl = document.getElementById('lbl-' + key);
  if (lbl) lbl.textContent = `${idx + 1} / ${total}`;
  const dots = document.querySelectorAll(`[data-dot-key="${key}"]`);
  dots.forEach((d, i) => d.classList.toggle('active', i === idx));
}

let TOUCH_START_X = 0;
function onCarTouchStart(e) { TOUCH_START_X = e.changedTouches[0].screenX; }
function onCarTouchEnd(e, key, total) {
  const dx = e.changedTouches[0].screenX - TOUCH_START_X;
  if (Math.abs(dx) > 36) stepSlide(key, dx < 0 ? 1 : -1, total);
}

/* ── Modals ── */
function openMediaModal(title, isVideo, urls, startIdx = 0) {
  MM_SLIDES = isVideo ? null : urls;
  MM_IDX = startIdx;
  document.getElementById('mm-title').textContent = title;
  renderMediaModalBody(isVideo, urls);
  document.getElementById('media-modal').classList.add('open');
}
function renderMediaModalBody(isVideo, urls) {
  const body = document.getElementById('mm-body');
  if (isVideo) {
    const poster = urls[1] ? `poster="${esc(urls[1])}"` : '';
    body.innerHTML = `<video controls autoplay playsinline ${poster} src="${esc(urls[0])}" style="width:100%;max-height:74vh;border-radius:10px;background:#000;"></video>`;
  } else {
    const nav = urls.length > 1 ? `
      <div style="display:flex;align-items:center;gap:14px;margin-top:8px;">
        <button class="car-arrow" onclick="stepModalSlide(-1)">${ICONS.left}</button>
        <span style="font-size:12.5px;font-weight:800;">Slide ${MM_IDX + 1} of ${urls.length}</span>
        <button class="car-arrow" onclick="stepModalSlide(1)">${ICONS.right}</button>
      </div>` : '';
    body.innerHTML = `<img src="${esc(urls[MM_IDX])}" style="max-width:100%;max-height:68vh;border-radius:10px;object-fit:contain;"/>${nav}`;
  }
}
function stepModalSlide(dir) {
  if (!MM_SLIDES) return;
  MM_IDX = (MM_IDX + dir + MM_SLIDES.length) % MM_SLIDES.length;
  renderMediaModalBody(false, MM_SLIDES);
}
function closeMediaModal() {
  document.getElementById('media-modal').classList.remove('open');
  document.getElementById('mm-body').innerHTML = '';
}

function openCaptionModal(packId, slotId) {
  const pack = STATE.packs.find(p => p.pack_id === packId);
  const slot = pack && pack.slots.find(s => s.slot_id === slotId);
  if (!slot) return;
  EDIT_CTX = { packId, slotId, wasApproved: slot.approval_status === 'approved' };
  document.getElementById('cm-title').textContent = `Edit Caption · ${slot.episode_id || ''} ${friendlySlotTitle(slot)}`;
  document.getElementById('cm-caption').value = slot.caption || '';
  document.getElementById('cm-pin').value = slot.pinned_comment || '';
  const warn = document.getElementById('cm-warn');
  if (EDIT_CTX.wasApproved) {
    warn.style.display = 'flex';
    warn.innerHTML = `${ICONS.warn}<span>This slot is currently <strong>Approved</strong>. Saving changes will reset its approval to <strong>Pending Review</strong> so it must be re-approved before publishing.</span>`;
  } else {
    warn.style.display = 'none';
  }
  updateCaptionCounts();
  document.getElementById('caption-modal').classList.add('open');
}
function updateCaptionCounts() {
  const txt = document.getElementById('cm-caption').value || '';
  const tags = (txt.match(/#[\w\u3040-\u30ff\u4e00-\u9faf]+/g) || []).length;
  document.getElementById('cm-counts').textContent = `${txt.length} / 2200 chars · ${tags} hashtags`;
}
function closeCaptionModal() {
  document.getElementById('caption-modal').classList.remove('open');
  EDIT_CTX = null;
}
async function saveCaptionModal() {
  if (!EDIT_CTX) return;
  const ok = await postAction('edit_caption', {
    pack_id: EDIT_CTX.packId,
    slot_id: EDIT_CTX.slotId,
    caption: document.getElementById('cm-caption').value,
    pinned_comment: document.getElementById('cm-pin').value,
  });
  if (ok) closeCaptionModal();
}

function openConfirm(title, body, okLabel, cb, danger = true) {
  document.getElementById('cfm-title').textContent = title;
  document.getElementById('cfm-body').textContent = body;
  const btn = document.getElementById('cfm-ok');
  btn.textContent = okLabel;
  btn.className = 'btn ' + (danger ? 'btn-danger-solid' : 'btn-primary');
  CONFIRM_CB = cb;
  document.getElementById('confirm-modal').classList.add('open');
}
function closeConfirmModal() {
  document.getElementById('confirm-modal').classList.remove('open');
  CONFIRM_CB = null;
}
async function runConfirmModal() {
  const cb = CONFIRM_CB;
  closeConfirmModal();
  if (cb) await cb();
}

function findSlotInState(packId, slotId) {
  if (!STATE || !Array.isArray(STATE.packs)) return null;
  const pack = STATE.packs.find(p => p.pack_id === packId);
  if (!pack) return null;
  const slot = (pack.slots || []).find(s => s.slot_id === slotId);
  return slot ? { ...slot, pack_id: pack.pack_id, scheduled_date: pack.scheduled_date } : null;
}

function openPublishNowModal(packId, slotId) {
  const s = findSlotInState(packId, slotId);
  if (!s) { toast('Content item not found. Refresh and try again.', 'err'); return; }
  if (!s.publish_now_eligible) {
    toast(s.publish_now_blocked_reason || 'This item is not eligible for Publish Now.', 'err');
    return;
  }
  PN_CTX = { packId: s.pack_id, slotId: s.slot_id, slotKey: s.slot_key || '' };
  PN_SUBMITTING = false;
  const cover = (s.media || []).find(m => !m.is_video && /cover/i.test(m.name) && m.exists) || (s.media || []).find(m => !m.is_video && m.exists);
  const titleText = `${s.episode_id || ''} · ${friendlySlotTitle(s)}`.replace(/^ · /, '');
  document.getElementById('pn-title').textContent = 'Publish Now to Instagram?';
  document.getElementById('pn-item-title').textContent = s.episode_title ? `${titleText} — ${s.episode_title}` : titleText;
  document.getElementById('pn-item-sub').textContent = s.content_type === 'carousel'
    ? `${(s.media || []).filter(m => !m.is_video && m.exists).length} slides · Approved Carousel`
    : (s.content_type === 'reel' ? `${s.duration_s ? fmtDuration(s.duration_s) + ' · ' : ''}Audio QC Pass · Approved Reel` : 'Confirmed Question Story · Approved Answer Story');
  document.getElementById('pn-preview-wrap').innerHTML = cover
    ? `<img class="pn-thumb" src="${esc(cover.url)}" alt="${esc(titleText)}"/>`
    : `<div class="compact-thumb-ph" style="width:68px;height:90px;">${esc((s.content_type||'').slice(0,4).toUpperCase())}</div>`;
  document.getElementById('pn-account').textContent = '@mochiteaches';
  const origDate = s.scheduled_date ? fmtShortDate(s.scheduled_date) : (s.scheduled_at_iso ? fmtShortDate(String(s.scheduled_at_iso).slice(0,10)) : '—');
  const origTime = s.scheduled_time_ist ? `${s.scheduled_time_ist} IST` : '—';
  document.getElementById('pn-orig-time').textContent = `${origDate} · ${origTime}`;
  document.getElementById('pn-warn-icon').innerHTML = ICONS.warn;
  const errBox = document.getElementById('pn-error');
  errBox.style.display = 'none';
  errBox.textContent = '';
  const okBtn = document.getElementById('pn-confirm');
  okBtn.disabled = false;
  okBtn.textContent = 'Confirm & Publish';
  document.getElementById('pn-cancel').disabled = false;
  document.getElementById('publish-now-modal').classList.add('open');
}

function closePublishNowModal() {
  document.getElementById('publish-now-modal').classList.remove('open');
  PN_CTX = null;
  PN_SUBMITTING = false;
}

async function confirmPublishNow() {
  if (!PN_CTX || PN_SUBMITTING) return;
  PN_SUBMITTING = true;
  const okBtn = document.getElementById('pn-confirm');
  const cancelBtn = document.getElementById('pn-cancel');
  const errBox = document.getElementById('pn-error');
  okBtn.disabled = true;
  cancelBtn.disabled = true;
  okBtn.textContent = 'Starting…';
  errBox.style.display = 'none';
  try {
    const r = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Mochi-Token': TOKEN },
      body: JSON.stringify({
        action: 'publish_now',
        pack_id: PN_CTX.packId,
        slot_id: PN_CTX.slotId,
        expected_slot_key: PN_CTX.slotKey,
        confirmed: true,
      }),
    });
    const data = await r.json();
    if (!r.ok || data.error) {
      errBox.textContent = data.error || ('Request failed (' + r.status + ')');
      errBox.style.display = 'flex';
      okBtn.disabled = false;
      cancelBtn.disabled = false;
      okBtn.textContent = 'Confirm & Publish';
      PN_SUBMITTING = false;
      return;
    }
    toast(data.message || 'Publishing started…', 'ok');
    closePublishNowModal();
    await loadState(false);
  } catch (err) {
    errBox.textContent = 'Network error: ' + err.message;
    errBox.style.display = 'flex';
    okBtn.disabled = false;
    cancelBtn.disabled = false;
    okBtn.textContent = 'Confirm & Publish';
    PN_SUBMITTING = false;
  }
}

function renderPublishJobBanner() {
  const pj = STATE && STATE.publish_job;
  if (!pj) return '';
  const lbl = `${pj.episode_id || ''} ${pj.content_type ? (pj.content_type.charAt(0).toUpperCase() + pj.content_type.slice(1)) : (pj.slot_id || '')}`.trim();
  const isRunning = pj.status === 'running' && !pj.stale;
  if (isRunning) {
    return `<div class="publish-job-banner running">
      <div style="display:flex;align-items:center;gap:8px;"><span class="spin-icon" style="display:inline-flex;">${ICONS.refresh}</span><span>Publishing <strong>${esc(lbl)}</strong> to @mochiteaches now… (persists across refresh &amp; mobile)</span></div>
      <span class="pill published">In progress</span>
    </div>`;
  }
  if (pj.status === 'published') {
    return `<div class="publish-job-banner published">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">${ICONS.check}<span>Published <strong>${esc(lbl)}</strong>${pj.published_at_ist ? ` at ${fmtDate(pj.published_at_ist)}` : ''}. Original scheduled run will be skipped automatically.</span></div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
        ${pj.permalink ? `<a class="btn btn-sm btn-navy" href="${esc(pj.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View on Instagram</span></a>` : ''}
        <button class="btn btn-sm btn-ghost" onclick="postAction('dismiss_publish_job',{})">Dismiss</button>
      </div>
    </div>`;
  }
  if (pj.status === 'uncertain' || pj.requires_reconciliation || pj.sync_pending) {
    return `<div class="publish-job-banner uncertain">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">${ICONS.warn}<span><strong>${esc(lbl)} — Needs Verification:</strong> ${esc(pj.error || 'Verify live on Instagram before retrying.')} Do NOT retry blindly.</span></div>
      <button class="btn btn-sm btn-ghost" onclick="postAction('dismiss_publish_job',{})">Dismiss</button>
    </div>`;
  }
  if (pj.status === 'failed' || pj.status === 'blocked' || (pj.status === 'running' && pj.stale)) {
    const msg = pj.stale ? 'Previous publish job appears interrupted — verify Instagram before retrying.' : (pj.error || 'Publish failed.');
    return `<div class="publish-job-banner ${pj.status === 'blocked' ? 'blocked' : 'failed'}">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">${ICONS.warn}<span><strong>${esc(lbl)} — ${pj.stale ? 'Interrupted' : (pj.status === 'blocked' ? 'Blocked' : 'Failed')}:</strong> ${esc(msg)}</span></div>
      <button class="btn btn-sm btn-ghost" onclick="postAction('dismiss_publish_job',{})">Dismiss</button>
    </div>`;
  }
  return '';
}

function setChk(key, val) {
  CHECKLIST_LOCAL[key] = !!val;
  localStorage.setItem('mochi_story_chk_v1', JSON.stringify(CHECKLIST_LOCAL));
  renderCurrentView();
}

/* ── Slot Card Renderer ── */
function renderSlotCard(s, morningConfirmed) {
  const key = (s.pack_id + '_' + s.slot_id).replace(/[^a-zA-Z0-9_]/g, '_');
  const vid = s.media.find(m => m.is_video && m.exists);
  const imgs = s.media.filter(m => !m.is_video && m.exists);
  const cover = imgs.find(i => /cover/i.test(i.name)) || imgs[0] || null;
  const isStory = s.content_type === 'story';
  const isReel = s.content_type === 'reel';
  const isCarousel = s.content_type === 'carousel';
  const frameCls = isCarousel ? 'r-4x5' : 'r-9x16';
  const isPublished = !!s.published_confirmed;
  const isApproved = s.approval_status === 'approved';
  const dur = fmtDuration(s.duration_s);

  let mediaHtml = '';
  if (isReel && vid) {
    const mmArgs = JSON.stringify([vid.url, cover ? cover.url : '']);
    mediaHtml = `
      <div class="media-stage">
        <div class="media-frame ${frameCls}">
          <video controls preload="metadata" playsinline ${cover ? `poster="${esc(cover.url)}"` : ''} src="${esc(vid.url)}"></video>
          <div class="media-overlay-tl">
            ${dur ? `<span class="media-chip">${dur}</span>` : ''}
            <span class="media-chip ${s.audio_qc_ok ? 'qc-pass' : 'qc-fail'}">${s.audio_qc_ok ? 'QC PASS' : 'QC FAIL'}</span>
          </div>
          <div class="media-overlay-tr">
            <button class="expand-btn" title="Fullscreen preview" onclick='openMediaModal(${JSON.stringify(friendlySlotTitle(s) + " · " + (s.episode_id || ""))}, true, ${mmArgs})'>${ICONS.max}</button>
          </div>
        </div>
      </div>`;
  } else if (isCarousel && imgs.length > 0) {
    const urls = imgs.map(i => i.url);
    const idx = Math.min(SLIDE_IDX[key] || 0, urls.length - 1);
    SLIDE_IDX[key] = idx;
    mediaHtml = `
      <div class="media-stage">
        <div class="media-frame ${frameCls}" ontouchstart="onCarTouchStart(event)" ontouchend="onCarTouchEnd(event,'${key}',${urls.length})">
          <img id="img-${key}" data-urls='${esc(JSON.stringify(urls))}' src="${esc(urls[idx])}" alt="${esc(friendlySlotTitle(s))}"/>
          <div class="media-overlay-tl"><span class="media-chip" id="lbl-${key}">${idx + 1} / ${urls.length}</span></div>
          <div class="media-overlay-tr">
            <button class="expand-btn" title="Fullscreen preview" onclick='openMediaModal(${JSON.stringify("Carousel · " + (s.episode_id || ""))}, false, ${esc(JSON.stringify(urls))}, SLIDE_IDX["${key}"]||0)'>${ICONS.max}</button>
          </div>
        </div>
        <div class="carousel-controls">
          <button class="car-arrow" title="Previous slide" onclick="stepSlide('${key}',-1,${urls.length})">${ICONS.left}</button>
          <div class="car-dots">
            ${urls.map((_, i) => `<button class="car-dot ${i===idx?'active':''}" data-dot-key="${key}" onclick="jumpSlide('${key}',${i},${urls.length})" aria-label="Slide ${i+1}"></button>`).join('')}
          </div>
          <button class="car-arrow" title="Next slide" onclick="stepSlide('${key}',1,${urls.length})">${ICONS.right}</button>
        </div>
      </div>`;
  } else if (cover) {
    mediaHtml = `
      <div class="media-stage">
        <div class="media-frame ${frameCls}">
          <img src="${esc(cover.url)}" alt="${esc(friendlySlotTitle(s))}"/>
          <div class="media-overlay-tr">
            <button class="expand-btn" title="Fullscreen preview" onclick='openMediaModal(${JSON.stringify(friendlySlotTitle(s) + " · " + (s.episode_id || ""))}, false, ${esc(JSON.stringify([cover.url]))}, 0)'>${ICONS.max}</button>
          </div>
        </div>
      </div>`;
  } else {
    mediaHtml = `<div class="media-stage"><div class="media-frame ${frameCls}" style="display:flex;align-items:center;justify-content:center;color:#B8C2CC;font-size:12px;font-weight:700;">No media</div></div>`;
  }

  // Schedule / Mode banner (plain human language — no internal task IDs!)
  let schedBanner = '';
  const modeLabel = s.requires_manual_sticker ? 'Manual post' : 'Automatic publish';
  if (isPublished) {
    schedBanner = `<div class="sched-note pub">${ICONS.check}<span>Published ${s.published_at_ist ? fmtDate(s.published_at_ist) : 'confirmed'}</span></div>`;
  } else if (s.slot_id === '04_Story_2100' && !morningConfirmed) {
    schedBanner = `<div class="sched-note wait">${ICONS.clock}<span>Waiting for the 09:00 Question Story to be confirmed</span></div>`;
  } else if (isApproved && s.scheduled_task && s.scheduled_task.enabled) {
    schedBanner = `<div class="sched-note">${ICONS.clock}<span>${modeLabel} · <strong>${esc(s.scheduled_time_ist)} IST</strong></span></div>`;
  } else if (isApproved && s.requires_manual_sticker) {
    schedBanner = `<div class="sched-note wait">${ICONS.warn}<span>Post manually at <strong>${esc(s.scheduled_time_ist)} IST</strong> with native sticker</span></div>`;
  }

  // QC fail warning
  const qcWarn = (isReel && !s.audio_qc_ok && !isPublished)
    ? `<div class="qc-error-box">${ICONS.warn}<span>Audio QC failed: ${esc(s.audio_qc_message)}. Approval is blocked until fixed.</span></div>`
    : '';

  // Caption preview (collapsed by default)
  let capHtml = '';
  if (!isStory) {
    const exp = !!EXPANDED_CAPS[key];
    const cap = s.caption || '';
    const pin = s.pinned_comment || '';
    const tags = (cap.match(/#[\w\u3040-\u30ff\u4e00-\u9faf]+/g) || []).length;
    capHtml = `
      <div class="caption-box">
        <div class="caption-text ${exp ? '' : 'collapsed'}">${esc(cap || 'No caption yet.')}</div>
        ${pin && exp ? `<div style="margin-top:6px;padding-top:6px;border-top:1px dashed var(--border-strong);font-size:11.5px;color:var(--navy);"><strong>Pinned:</strong> ${esc(pin)}</div>` : ''}
        <div class="caption-meta">
          <button class="link-btn" onclick="EXPANDED_CAPS['${key}']=!EXPANDED_CAPS['${key}'];renderCurrentView();">${exp ? 'Collapse' : 'Read full'}</button>
          <span style="font-size:11px;color:var(--ink-3);">${cap.length} chars · ${tags} #</span>
          <div style="display:flex;gap:4px;">
            <button class="btn btn-sm btn-ghost" title="Copy caption" onclick='copyText(${JSON.stringify(cap)}, "Caption copied")'>${ICONS.copy}</button>
            ${!isPublished ? `<button class="btn btn-sm btn-ghost" title="Edit caption" onclick="openCaptionModal('${esc(s.pack_id)}','${esc(s.slot_id)}')">${ICONS.edit}</button>` : ''}
          </div>
        </div>
      </div>`;
  }

  // Story Interactive Checklist
  let storyHtml = '';
  if (s.requires_manual_sticker) {
    const si = s.story_info || {};
    const dlUrl = cover ? cover.url : '';
    const cPreview = !!CHECKLIST_LOCAL[key + '_prev'];
    const cDl = !!CHECKLIST_LOCAL[key + '_dl'];
    const cQ = !!CHECKLIST_LOCAL[key + '_q'];
    const cOpt = !!CHECKLIST_LOCAL[key + '_opt'];
    const cStk = !!CHECKLIST_LOCAL[key + '_stk'];
    storyHtml = `
      ${si.question ? `<div class="story-meta-box"><strong>${esc(si.sticker_type || 'Native')} Sticker</strong>${esc(si.question)}${si.options ? `<div style="color:var(--ink-2);margin-top:2px;">Options: ${esc(si.options)} · Answer: <strong>${esc(si.answer || '')}</strong></div>` : ''}</div>` : ''}
      <div class="checklist">
        <div class="chk-row ${cPreview?'done':''}">
          <input type="checkbox" id="ckp-${key}" ${cPreview?'checked':''} onchange="setChk('${key}_prev', this.checked)"/>
          <label for="ckp-${key}">Preview Story</label>
          ${cover ? `<button class="link-btn" onclick='openMediaModal("Question Story",false,${esc(JSON.stringify([cover.url]))},0)'>View</button>` : ''}
        </div>
        <div class="chk-row ${cDl?'done':''}">
          <input type="checkbox" id="ckd-${key}" ${cDl?'checked':''} onchange="setChk('${key}_dl', this.checked)"/>
          <label for="ckd-${key}">Download image</label>
          ${dlUrl ? `<a class="link-btn" href="${esc(dlUrl)}" download onclick="setChk('${key}_dl',true)">Save PNG</a>` : ''}
        </div>
        <div class="chk-row ${cQ?'done':''}">
          <input type="checkbox" id="ckq-${key}" ${cQ?'checked':''} onchange="setChk('${key}_q', this.checked)"/>
          <label for="ckq-${key}">Copy question</label>
          <button class="link-btn" onclick='copyText(${JSON.stringify(si.question||"")}, "Question copied");setChk("${key}_q",true);'>Copy</button>
        </div>
        <div class="chk-row ${cOpt?'done':''}">
          <input type="checkbox" id="cko-${key}" ${cOpt?'checked':''} onchange="setChk('${key}_opt', this.checked)"/>
          <label for="cko-${key}">Copy answer options</label>
          <button class="link-btn" onclick='copyText(${JSON.stringify(si.options||"")}, "Options copied");setChk("${key}_opt",true);'>Copy</button>
        </div>
        <div class="chk-row ${cStk?'done':''}">
          <input type="checkbox" id="cks-${key}" ${cStk?'checked':''} onchange="setChk('${key}_stk', this.checked)"/>
          <label for="cks-${key}">Add Instagram native sticker</label>
        </div>
        <div class="chk-row ${isPublished?'done':''}">
          <span style="display:inline-flex;color:${isPublished?'var(--emerald)':'var(--ink-3)'};">${isPublished ? ICONS.check : ICONS.send}</span>
          <label style="cursor:default;">${isPublished ? 'Story posted & confirmed' : 'Confirm Story Posted'}</label>
          ${!isPublished ? `<button class="btn btn-sm btn-amber" onclick="openConfirm('Confirm Question Story posted?','Only confirm after you manually uploaded 01_question.png with Instagram’s native sticker. This unlocks the 21:00 answer Story.','Yes, I posted it',()=>postAction('confirm_story_posted',{pack_id:'${esc(s.pack_id)}',slot_id:'${esc(s.slot_id)}'}),false)">Confirm</button>` : ''}
        </div>
      </div>`;
  } else if (s.slot_id === '04_Story_2100') {
    const exp = s.story_info && s.story_info.explanation ? s.story_info.explanation : '';
    if (exp) {
      storyHtml = `<div class="story-meta-box"><strong>Answer Explanation</strong>${esc(exp)}</div>`;
    }
  }

  // Action buttons obeying strict approval rules
  let actionsHtml = '';
  if (isPublished) {
    actionsHtml = s.permalink
      ? `<a class="btn btn-sm btn-navy" href="${esc(s.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View on Instagram</span></a>`
      : `<span class="pill published">${ICONS.check}Confirmed Live</span>`;
  } else if (isApproved) {
    const pnRunning = STATE && STATE.publish_job && STATE.publish_job.status === 'running' && !STATE.publish_job.stale;
    const pnSupported = s.publish_now_supported !== undefined ? !!s.publish_now_supported : (!s.requires_manual_sticker && s.slot_id !== '01_Story_0900');
    const pnEligible = !!s.publish_now_eligible && !pnRunning;
    const pnHint = pnRunning
      ? 'Another publication is currently in progress.'
      : (s.publish_now_blocked_reason || '');
    const pnBtn = pnSupported
      ? `<button class="btn btn-sm btn-publish-now" ${pnEligible ? '' : 'disabled'} title="${esc(pnHint || 'Publish immediately via R2 and skip original scheduled run')}" onclick="openPublishNowModal('${esc(s.pack_id)}','${esc(s.slot_id)}')">${ICONS.send}<span>${pnRunning && STATE.publish_job.slot_key === s.slot_key ? 'Publishing…' : 'Publish Now'}</span></button>`
      : '';
    const reconBanner = s.publish_now_requires_reconciliation
      ? `<div class="qc-error-box" style="width:100%;margin-bottom:4px;">${ICONS.warn}<span>Reconciliation required before retrying: verify live status on Instagram first.</span></div>`
      : '';
    actionsHtml = `
      ${reconBanner}
      ${!isStory ? `<button class="btn btn-sm" onclick="openCaptionModal('${esc(s.pack_id)}','${esc(s.slot_id)}')">${ICONS.edit}<span>Edit</span></button>` : ''}
      ${pnBtn}
      <button class="btn btn-sm btn-ghost" title="Regenerate pack" onclick="openConfirm('Request regeneration?','This resets un-published approvals in ${esc(s.pack_id)} back to Pending Review and logs a regeneration request. Existing published posts are untouched.','Request regeneration',()=>postAction('request_regenerate',{pack_id:'${esc(s.pack_id)}'}),false)">${ICONS.refresh}${isStory ? '<span>Regenerate</span>' : ''}</button>`;
  } else {
    const approveDisabled = (isReel && !s.audio_qc_ok) ? 'disabled' : '';
    actionsHtml = `
      <button class="btn btn-sm btn-primary" ${approveDisabled} onclick="postAction('approve_slot',{pack_id:'${esc(s.pack_id)}',slot_id:'${esc(s.slot_id)}'})">${ICONS.check}<span>Approve</span></button>
      ${!isStory ? `<button class="btn btn-sm" onclick="openCaptionModal('${esc(s.pack_id)}','${esc(s.slot_id)}')">${ICONS.edit}<span>Edit</span></button>` : ''}
      <button class="btn btn-sm btn-danger" onclick="openConfirm('Reject this slot?','Rejecting ${esc(s.episode_id||friendlySlotTitle(s))} blocks it from publishing until you edit/regenerate and approve again.','Reject',()=>postAction('reject_slot',{pack_id:'${esc(s.pack_id)}',slot_id:'${esc(s.slot_id)}'}))">Reject</button>
      <button class="btn btn-sm btn-ghost" title="Regenerate" onclick="openConfirm('Request regeneration?','This resets un-published approvals in ${esc(s.pack_id)} back to Pending Review.','Request',()=>postAction('request_regenerate',{pack_id:'${esc(s.pack_id)}'}),false)">${ICONS.refresh}</button>`;
  }

  // Confirmed Story: collapse entire checklist and redundant banners to ONE badge + actual time!
  if (isStory && isPublished) {
    return `
      <article class="slot-card is-published">
        <div class="slot-head" style="min-height:0;border-bottom:none;">
          <div class="slot-time-row">
            <span class="slot-time">${ICONS.check}${s.published_at_ist ? fmtDate(s.published_at_ist) : 'Published'}</span>
            ${unifiedStatusPill('Published')}
          </div>
          <div class="slot-type-title">${esc(friendlySlotTitle(s))}</div>
          <div class="slot-ep-meta"><strong>${esc(s.episode_id || '—')}</strong></div>
        </div>
      </article>`;
  }

  return `
    <article class="slot-card ${isPublished ? 'is-published' : ''}">
      <div class="slot-head">
        <div class="slot-time-row">
          <span class="slot-time">${ICONS.clock}${esc(s.scheduled_time_ist)} IST</span>
          <span class="pill ${s.requires_manual_sticker?'orange':'neutral'}">${s.requires_manual_sticker?'Manual':'Automatic'}</span>
        </div>
        <div class="slot-type-title">${esc(friendlySlotTitle(s))}</div>
        <div class="slot-ep-meta">
          <strong>${esc(s.episode_id || '—')}</strong>
          ${s.episode_title ? `<span>· ${esc(s.episode_title)}</span>` : ''}
        </div>
        <div class="slot-badges">
          ${pubPill(s, morningConfirmed)}
          ${isReel && !isPublished ? `<span class="pill ${s.audio_qc_ok?'pass':'fail'}">Audio QC: ${s.audio_qc_ok?'Pass':'Fail'}</span>` : ''}
        </div>
      </div>
      ${mediaHtml}
      <div class="slot-body">
        ${schedBanner}
        ${qcWarn}
        ${capHtml}
        ${storyHtml}
        <div class="slot-actions">${actionsHtml}</div>
      </div>
    </article>`;
}

function detectStoryExpiryWarnings() {
  const warnings = [];
  const dates = Array.from(new Set(STATE.packs.map(p => p.scheduled_date))).sort();
  for (const dt of dates) {
    const day = buildMergedDay(dt);
    const q = day.slots.find(s => s.slot_id === '01_Story_0900' && s.published_confirmed && s.published_at_ist);
    const a = day.slots.find(s => s.slot_id === '04_Story_2100' && !s.published_confirmed && s.scheduled_at_iso);
    if (!q || !a) continue;
    const qPubMs = Date.parse(q.published_at_ist);
    const aSchedMs = Date.parse(a.scheduled_at_iso);
    if (isNaN(qPubMs) || isNaN(aSchedMs)) continue;
    const expMs = qPubMs + 24 * 3600 * 1000;
    if (expMs < aSchedMs) {
      const diffMin = Math.round((aSchedMs - expMs) / 60000);
      const hh = Math.floor(diffMin / 60);
      const mm = diffMin % 60;
      const gap = hh > 0 ? `${hh}h ${mm}m` : `${mm}m`;
      const expIso = new Date(expMs).toISOString();
      warnings.push({
        date: dt,
        answer_slot_id: a.slot_id,
        episode_id: q.episode_id || a.episode_id || '',
        expires_at_iso: expIso,
        answer_at_iso: a.scheduled_at_iso,
        gap_text: gap,
        message: `Question Story expires at ${fmtDate(expIso)} — ${gap} before the scheduled Answer Story (${fmtDate(a.scheduled_at_iso)}). Schedule was not changed.`,
      });
    }
  }
  return warnings;
}

async function confirmAndStartBatch(mode, selectedDate = null) {
  try {
    const reqBody = { action: 'preview_buffer_plan', mode };
    if (selectedDate) reqBody.selected_date = selectedDate;
    const r = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Mochi-Token': TOKEN },
      body: JSON.stringify(reqBody),
    });
    const data = await r.json();
    if (!r.ok || data.error) { toast(data.error || 'Could not preview plan', 'err'); return; }
    const p = data.plan;
    if (!p.count) { toast('Buffer already covers target dates — nothing to generate.', 'ok'); return; }
    if (p.generation_paused) { toast('Content generation is paused. Resume in Settings first.', 'err'); return; }
    const note = p.ai_in_cooldown ? ' AI is currently in cooldown — saved briefs or verified fallback lessons will be used.' : '';
    const startPayload = { mode, confirmed: true };
    if (selectedDate) startPayload.selected_date = selectedDate;
    openConfirm(
      `Generate ${p.count} missing day${p.count===1?'':'s'}?`,
      `Dates to generate sequentially (full animation & Audio QC per Reel): ${p.dates_to_generate.join(', ')}.${note} Existing approved/published content will never be overwritten.`,
      `Start (${p.count} day${p.count===1?'':'s'})`,
      () => postAction('start_buffer_job', startPayload),
      false
    );
  } catch (err) {
    toast('Error: ' + err.message, 'err');
  }
}

async function confirmBulkApproveDate(dateStr) {
  const day = buildMergedDay(dateStr);
  const eligible = day.slots.filter(s => !s.published_confirmed && s.approval_status !== 'approved');
  if (!eligible.length) { toast('All items for this date are already approved.', 'ok'); return; }
  const summary = eligible.map(s => `• ${s.scheduled_time_ist} IST — ${s.episode_id || ''} ${friendlySlotTitle(s)}`).join('\n');
  openConfirm(
    `Approve ${eligible.length} item${eligible.length===1?'':'s'} for ${fmtShortDate(dateStr)}?`,
    `These items will become eligible for scheduled publishing:\n${summary}`,
    `Approve ${eligible.length} item${eligible.length===1?'':'s'}`,
    () => postAction('bulk_approve_date', { date: dateStr }),
    false
  );
}

/* ── View 1: Home (Attention, Buffer Coverage, Next Post, Published Today, Upcoming) ── */
function renderOverview() {
  const sc = STATE.studio_counts || {};
  const buf = STATE.buffer_status || {};
  const catalog = STATE.catalog_items || [];
  const conflicts = STATE.revision_conflicts || [];
  const expiryWarnings = detectStoryExpiryWarnings();
  const expiryByDate = {};
  for (const w of expiryWarnings) expiryByDate[w.date] = w;
  const activeJob = buf.active_job && buf.active_job.status === 'running' && !buf.active_job.stale;
  const lastJob = buf.active_job || null;
  const jobBannerHtml = lastJob ? (
    activeJob
      ? `<div class="sched-note" style="margin:8px 0;">${ICONS.refresh}<span>Generating <strong>${esc((lastJob.requested_dates||[]).join(', '))}</strong>${lastJob.stage ? ` · ${esc(String(lastJob.stage).replace(/_/g,' '))}` : ''}… (persists across refresh & mobile)</span></div>`
      : (lastJob.status === 'interrupted' || lastJob.status === 'postponed'
        ? `<div class="sched-note wait" style="margin:8px 0;">${ICONS.warn}<span>Last job (${esc((lastJob.requested_dates||[]).join(', '))}) ${esc(lastJob.status)}: ${esc((lastJob.errors||[])[0] || 'Check System Health logs.')}</span></div>`
        : (lastJob.status === 'completed'
          ? `<div class="sched-note pub" style="margin:8px 0;">${ICONS.check}<span>Last generation completed: <strong>${esc((lastJob.completed_dates||[]).join(', '))}</strong>${lastJob.episode ? ` (${esc(lastJob.episode)})` : ''}${lastJob.finished_at_ist ? ` · ${fmtDate(lastJob.finished_at_ist)}` : ''}</span></div>`
          : ''))
  ) : '';

  // Next unpublished upcoming activity (strictly excludes already-published items!)
  const upcomingSlots = [];
  const failedOrUncertainSlots = [];
  for (const dt of Array.from(new Set(STATE.packs.map(p => p.scheduled_date))).sort()) {
    const day = buildMergedDay(dt);
    const qSlot = day.slots.find(s => s.slot_id === '01_Story_0900');
    const morningConfirmed = !!(qSlot && qSlot.published_confirmed);
    for (const s of day.slots) {
      if (s.published_confirmed) continue;
      const slotMorningOk = !!(morningConfirmed || s.paired_question_confirmed);
      const itemObj = {
        ...s,
        date: dt,
        morningConfirmed: slotMorningOk,
        ms: Date.parse(s.scheduled_at_iso || '') || Number.MAX_SAFE_INTEGER,
      };
      if (s.last_publish_status === 'failed' || s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) {
        failedOrUncertainSlots.push(itemObj);
      } else {
        upcomingSlots.push(itemObj);
      }
    }
  }
  upcomingSlots.sort((a, b) => a.ms - b.ms);
  const nextAct = upcomingSlots[0] || null;
  window.__nextActivityMs = nextAct && nextAct.ms < Number.MAX_SAFE_INTEGER ? nextAct.ms : null;

  // 1. What needs my attention
  const attention = [];
  for (const fs of failedOrUncertainSlots) {
    const isUnc = fs.last_publish_status === 'uncertain_manual_check_required' || fs.sync_pending;
    attention.push({
      level: 'error',
      title: `${fs.episode_id || ''} ${friendlySlotTitle(fs)} — ${isUnc ? 'Needs Verification' : 'Failed'}`,
      desc: `${fmtShortDate(fs.date)}, ${fs.scheduled_time_ist} IST · ${fs.last_publish_error || (isUnc ? 'Verify on Instagram before retrying.' : 'Publish attempt failed.')}`,
      action: `<button class="btn btn-sm ${isUnc ? 'btn-amber' : 'btn-danger'}" onclick="LIB_FILTER='needs_review';setView('library');">Review</button>`,
    });
  }
  if (STATE.paused) {
    attention.push({ level: 'error', title: 'Publishing is paused', desc: STATE.pause_reason || 'Approved posts are held until you resume publishing.', action: `<button class="btn btn-sm btn-primary" onclick="postAction('resume',{})">Resume</button>` });
  }
  if (buf.generation_paused) {
    attention.push({ level: 'warn', title: 'Content generation is paused', desc: 'Scheduled approved publishing continues normally.', action: `<button class="btn btn-sm" onclick="postAction('resume_generation',{})">Resume</button>` });
  }
  if (buf.ai_status && buf.ai_status.in_cooldown) {
    attention.push({ level: 'warn', title: 'AI research in cooldown', desc: `Until ${fmtDate(buf.ai_status.cooldown_until)}. Already-approved buffered content continues publishing.`, action: `<button class="btn btn-sm" onclick="SETTINGS_TAB='controls';setView('settings');">Settings</button>` });
  }
  for (const w of expiryWarnings) {
    attention.push({ level: 'warn', title: `${w.episode_id} Question Story will expire early`, desc: w.message, action: `<span class="pill orange">Timing warning</span>` });
  }
  const verifyItems = catalog.filter(it => it.status === 'Needs Verification');
  if (verifyItems.length > 0) {
    attention.push({ level: 'warn', title: `Verify ${verifyItems.length} Instagram match${verifyItems.length===1?'':'es'}`, desc: `${verifyItems.map(x => x.episode).join(', ')} need confirmation.`, action: `<button class="btn btn-sm btn-amber" onclick="LIB_FILTER='needs_review';setView('library');">Review</button>` });
  }
  for (const c of conflicts) {
    attention.push({ level: 'warn', title: `Revision conflict: ${c.episode_number} (${fmtShortDate(c.due_date)})`, desc: `Recommended safe date: ${fmtShortDate(c.recommended_deferred_date)}.`, action: `<button class="btn btn-sm" onclick="setView('calendar')">Calendar</button>` });
  }
  if (sc.pending_review > 0) {
    attention.push({ level: 'warn', title: `${sc.pending_review} item${sc.pending_review===1?'':'s'} waiting for approval`, desc: 'Generated content never publishes until approved.', action: `<button class="btn btn-sm btn-primary" onclick="LIB_FILTER='needs_review';setView('library');">Review pending</button>` });
  }
  if (sc.manual_actions_required > 0) {
    attention.push({ level: 'warn', title: `${sc.manual_actions_required} manual Story sticker needed`, desc: 'Expand the Question Story below to post and confirm.', action: `<a class="btn btn-sm" href="#upcoming-list">Open</a>` });
  }

  const attentionHtml = attention.length > 0
    ? `<div class="todo-card">${attention.map(t => `<div class="todo-row">
         <div style="flex:1;min-width:0;"><strong>${esc(t.title)}</strong><div style="color:var(--ink-2);font-size:12.5px;margin-top:2px;">${esc(t.desc)}</div></div>
         <div style="flex-shrink:0;">${t.action}</div>
       </div>`).join('')}</div>`
    : `<div class="todo-card clear"><div class="sec-title" style="color:var(--emerald);font-size:14.5px;">${ICONS.check}You're all caught up.</div></div>`;

  // 2. Content Buffer Coverage
  const dayLbl = (st) => st==='approved' ? 'Approved' : (st==='pending_approval' ? 'Pending' : (st==='incomplete' ? 'Incomplete' : 'Missing'));
  const genDisabled = (activeJob || buf.generation_paused || !buf.disk_ok) ? 'disabled' : '';
  const bufferHtml = `
    <div class="buf-card">
      <div class="buf-top">
        <div>
          <div style="font-family:var(--font-display);font-size:16px;font-weight:700;color:var(--navy);">${esc(buf.summary_label || 'Buffer ready')}</div>
          <div class="card-sub">
            ${buf.approved_days ?? 0} approved · ${buf.pending_approval_days ?? 0} pending approval · ${buf.incomplete_days ?? 0} incomplete · ${buf.missing_days ?? 0} missing
            ${!buf.enabled ? ' · Auto-buffer off (enable in Settings)' : ''}
          </div>
        </div>
        ${activeJob ? `<span class="pill published">${ICONS.refresh}Generating…</span>` : (buf.needs_replenishment ? `<span class="pill orange">Below threshold (${buf.replenish_threshold})</span>` : `<span class="pill approved">${ICONS.check}Covered</span>`)}
      </div>
      <div class="buf-days">
        ${(buf.window_days || []).map(d => `
          <div class="buf-day ${esc(d.state)}">
            <strong>${fmtShortDate(d.date)}</strong>
            <span>${dayLbl(d.state)}</span>
          </div>`).join('')}
      </div>
      ${jobBannerHtml}
      <div class="buf-actions">
        <button class="btn btn-sm btn-primary" ${genDisabled} onclick="confirmAndStartBatch('next_day')">Generate next day</button>
        <button class="btn btn-sm" ${genDisabled} onclick="confirmAndStartBatch('fill_buffer')">Fill buffer</button>
        ${sc.pending_review > 0 ? `<button class="btn btn-sm btn-amber" onclick="LIB_FILTER='needs_review';setView('library');">Review pending (${sc.pending_review})</button>` : ''}
      </div>
    </div>`;

  // 3. Published today (exclude any date-only or future timestamp!)
  const nowMs = Date.now() + 60000;
  const pubToday = catalog
    .filter(it => {
      if (it.status !== 'Published' || it.published_date_ist !== STATE.today_ist) return false;
      if (it.published_at_ist && String(it.published_at_ist).includes('T')) {
        const ms = Date.parse(it.published_at_ist);
        if (!isNaN(ms) && ms > nowMs) return false;
      }
      return true;
    })
    .sort((a, b) => String(b.published_at_ist || '').localeCompare(String(a.published_at_ist || '')));

  const pubTodayHtml = pubToday.length > 0
    ? `<div class="compact-list">${pubToday.map(it => `
        <div class="compact-item">
          <div class="compact-row">
            ${it.thumbnail_url ? `<img class="compact-thumb" src="${esc(it.thumbnail_url)}" alt="${esc(it.title)}"/>` : `<div class="compact-thumb-ph">${esc(it.format.slice(0,4).toUpperCase())}</div>`}
            <div class="compact-main">
              <div class="compact-title">${esc(it.episode)} · ${esc(it.format)}</div>
              <div class="compact-meta">
                <span>${esc(it.published_at_ist ? fmtDate(it.published_at_ist) : 'Today')}</span>
                <span>· ${esc(it.publish_method || 'Live')}</span>
                ${it.likes != null ? `<span>· ${it.likes} likes</span>` : ''}
                ${it.comments ? `<span>· ${it.comments} cmt</span>` : ''}
              </div>
            </div>
            <div class="compact-right">
              ${unifiedStatusPill('Published')}
              ${it.permalink ? `<a class="btn btn-sm" href="${esc(it.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View</span></a>` : ''}
            </div>
          </div>
        </div>`).join('')}</div>`
    : `<div class="card" style="color:var(--ink-3);font-size:13px;">Nothing published today yet.</div>`;

  // 4. Upcoming scheduled posts (compact expandable rows)
  const upcomingHtml = upcomingSlots.length > 0
    ? `<div class="compact-list" id="upcoming-list">${upcomingSlots.map(s => {
        const key = (s.pack_id + '_' + s.slot_id).replace(/[^a-zA-Z0-9_]/g, '_');
        const isOpen = !!EXPANDED_ROWS[key];
        const cover = s.media.find(m => !m.is_video && /cover/i.test(m.name) && m.exists) || s.media.find(m => !m.is_video && m.exists);
        const expWarn = (s.slot_id === '04_Story_2100' && expiryByDate[s.date]) ? expiryByDate[s.date] : null;
        const stLabel = (s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) ? 'Needs Verification' : (s.last_publish_status === 'failed' ? 'Failed' : (s.requires_manual_sticker ? 'Manual Action Required' : (s.slot_id === '04_Story_2100' && !s.morningConfirmed ? 'Waiting for Confirmation' : (s.approval_status === 'approved' && s.scheduled_task ? 'Scheduled' : (s.approval_status === 'approved' ? 'Approved' : 'Pending Approval')))));
        return `
          <div class="compact-item">
            <div class="compact-row">
              ${cover ? `<img class="compact-thumb" src="${esc(cover.url)}" alt="${esc(friendlySlotTitle(s))}"/>` : `<div class="compact-thumb-ph">${esc(s.content_type.slice(0,4).toUpperCase())}</div>`}
              <div class="compact-main">
                <div class="compact-title">${esc(s.display_title || s.episode_title || friendlySlotTitle(s))}</div>
                <div class="compact-meta">
                  <strong>${fmtShortDate(s.date)}, ${esc(s.scheduled_time_ist)} IST</strong>
                  <span>· ${esc(friendlySlotTitle(s))}</span>
                  ${s.episode_id ? `<span>· ${esc(s.episode_id)}${s.content_type==='carousel'?' (Revision)':''}</span>` : ''}
                  <span>· ${s.requires_manual_sticker ? 'Manual' : 'Automatic'}</span>
                  ${s.content_type === 'reel' && s.duration_s ? `<span>· ${fmtDuration(s.duration_s)}</span>` : ''}
                  ${s.content_type === 'reel' ? `<span class="pill ${s.audio_qc_ok?'pass':'fail'}" style="font-size:10.5px;padding:1px 7px;">QC ${s.audio_qc_ok?'Pass':'Fail'}</span>` : ''}
                </div>
                ${expWarn ? `<div style="font-size:11.5px;font-weight:700;color:var(--amber);margin-top:2px;">⚠ ${esc(expWarn.message)}</div>` : ''}
              </div>
              <div class="compact-right">
                ${unifiedStatusPill(stLabel)}
                <button class="btn btn-sm" onclick="EXPANDED_ROWS['${key}']=!EXPANDED_ROWS['${key}'];renderCurrentView();">${isOpen ? 'Hide' : 'Details'}</button>
              </div>
            </div>
            ${isOpen ? `<div class="compact-details">${renderSlotCard(s, s.morningConfirmed)}</div>` : ''}
          </div>`;
      }).join('')}</div>`
    : `<div class="card" style="color:var(--ink-3);font-size:13px;">No upcoming scheduled posts.</div>`;

  return `
    ${renderPublishJobBanner()}
    <div class="ov-summary-line">
      <span class="ov-sum-chip">${sc.total_instagram_posts ?? 0} live posts</span>
      <span class="ov-sum-chip">${pubToday.length} published today</span>
      ${nextAct ? `<span class="ov-sum-chip" style="background:var(--navy);color:#fff;border-color:var(--navy);">Next: ${esc(nextAct.episode_id || '')} ${esc(friendlySlotTitle(nextAct))} · ${esc(nextAct.scheduled_time_ist)} · <span id="countdown-val">--:--:--</span></span>` : ''}
    </div>

    <div class="sec-head" style="margin-top:4px;"><div class="sec-title">What needs my attention</div></div>
    ${attentionHtml}

    <div class="sec-head"><div class="sec-title">Content buffer coverage</div></div>
    ${bufferHtml}

    <div class="sec-head">
      <div class="sec-title">Published today <span class="pill approved">${pubToday.length}</span></div>
      <div class="sec-sub">${fmtShortDate(STATE.today_ist)}</div>
    </div>
    ${pubTodayHtml}

    <div class="sec-head">
      <div class="sec-title">Upcoming posting days <span class="pill published">${upcomingSlots.length}</span></div>
      <div class="sec-sub">Tap Details to preview, edit, or confirm</div>
    </div>
    ${upcomingHtml}
  `;
}

async function approveDayEligible(dateStr) {
  const day = buildMergedDay(dateStr);
  const packs = Array.from(new Set(day.slots.filter(s => !s.published_confirmed && s.approval_status !== 'approved').map(s => s.pack_id)));
  for (const pid of packs) {
    await postAction('approve_all', { pack_id: pid });
  }
}

/* ── Character Series Review Sub-view (`Content → Character Series`) ── */
const CHAR_EDIT_OPEN = {};
async function charAction(action, payload) {
  try {
    const r = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Mochi-Token': TOKEN },
      body: JSON.stringify(Object.assign({ action }, payload || {})),
    });
    const data = await r.json();
    if (!r.ok || data.error) { toast(data.error || ('Action failed (' + r.status + ')'), 'err'); return false; }
    toast(data.message || 'Saved', 'ok');
    await loadState(false);
    return true;
  } catch (err) {
    toast('Network error: ' + err.message, 'err');
    return false;
  }
}
async function saveCharCaption(folder) {
  const capEl = document.getElementById('char-cap-' + folder);
  const pinEl = document.getElementById('char-pin-' + folder);
  if (!capEl) return;
  const ok = await charAction('char_edit_caption', { folder, caption: capEl.value, pinned_comment: pinEl ? pinEl.value : '' });
  if (ok) { CHAR_EDIT_OPEN[folder] = false; renderCurrentView(); }
}
async function toggleCharPron(folder, checked) {
  await charAction('char_confirm_pronunciation', { folder, confirmed: !!checked });
}
async function regenCharReel(folder, ch) {
  if (!confirm(`Regenerate ${ch} (${folder})? This re-renders the preview video (~2 min) and resets its approval & pronunciation check.`)) return;
  await charAction('char_regenerate', { folder, confirmed: true });
}
function renderCharacterSeriesReview() {
  const cr = STATE.character_review || { items: [], regen_job: {} };
  const items = cr.items || [];
  const rjob = cr.regen_job || {};
  const banner = `
    <div class="card" style="padding:12px 15px;margin-bottom:12px;border-left:4px solid var(--navy);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div>
          <strong style="font-size:14px;color:var(--navy);">One Japanese Character a Day — Review Batch (v2)</strong>
          <div style="font-size:12px;color:var(--ink-3);margin-top:2px;">
            Preview only · <strong>character_series.enabled = ${cr.enabled ? 'true' : 'false'}</strong> · Approval never publishes or schedules anything · ${cr.approved_count||0}/${cr.sequence_count||7} sequence approved · ${cr.needs_ear_check_count||0} need ear check
          </div>
        </div>
        <span class="pill ${cr.enabled ? 'approved' : 'gray'}">${cr.enabled ? 'Series Active' : 'Activation Disabled'}</span>
      </div>
      ${rjob.status === 'running' ? `<div style="margin-top:8px;font-size:12.5px;color:#8b4a00;background:#fff4d6;border:1px solid #e9b949;border-radius:8px;padding:6px 10px;">Regenerating <strong>${esc(rjob.folder||'')}</strong>… please wait ~2 min.</div>` : ''}
    </div>`;

  if (!items.length) return banner + `<div class="card" style="text-align:center;color:var(--ink-3);padding:26px;">No character preview batch found.</div>`;

  const cards = items.map(it => {
    const f = it.folder;
    const isRef = !!it.is_reference;
    const editOpen = !!CHAR_EDIT_OPEN[f];
    const apPill = isRef
      ? `<span class="pill neutral">Reference Only</span>`
      : (it.approval_status === 'approved' ? `<span class="pill approved">Approved (review)</span>` : (it.approval_status === 'rejected' ? `<span class="pill err">Rejected</span>` : `<span class="pill orange">Pending Review</span>`));
    const audioPill = it.audio_qc_passed ? `<span class="pill approved">Audio QC Pass</span>` : `<span class="pill err">Audio QC Flag</span>`;
    const visPill = (it.video_qc_passed && it.overflow_issues === 0) ? `<span class="pill approved">Video OK · 0 overflow</span>` : `<span class="pill err">Video Check</span>`;
    const needsEar = it.human_review_required || !it.audio_qc_passed;
    const flagsHtml = (it.human_review_flags || []).length
      ? `<div style="font-size:12px;background:#fff4d6;border:1px solid #e9b949;border-radius:10px;padding:8px 10px;margin:8px 0;color:#6e3a00;overflow-wrap:anywhere;"><strong>Whisper flags:</strong> ${esc((it.human_review_flags||[]).join(' · '))}</div>`
      : `<div style="font-size:12px;color:#254d1d;margin:6px 0;">All Japanese segments auto-verified exact.</div>`;
    const jaRows = (it.japanese_segment_checks || []).map(j =>
      `<span class="pill ${j.classification==='exact_match'?'approved':(j.classification==='equivalent_reading'?'orange':'err')}" style="font-size:10.5px;white-space:normal;overflow-wrap:anywhere;">${esc(j.id)}: ${esc(j.speak_text)} → ${esc(j.heard||'(empty)')} (${esc(j.classification)})</span>`
    ).join(' ');
    const srcLinks = (it.sources || []).map(u => `<a href="${esc(u)}" target="_blank" rel="noopener" style="color:var(--teal);overflow-wrap:anywhere;">${esc(u)}</a>`).join('<br/>');
    return `
      <div class="card" style="padding:14px;margin-bottom:14px;min-width:0;max-width:100%;overflow:hidden;${isRef?'border:2px dashed var(--teal);':''}">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;margin-bottom:10px;min-width:0;">
          <div style="min-width:0;flex:1 1 200px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-family:'Klee One',serif;font-size:26px;font-weight:600;color:var(--navy);line-height:1;">${esc(it.character)}</span>
              <strong style="font-size:15px;overflow-wrap:anywhere;">${esc(it.header_pill)} — ${esc(it.reading_display)}</strong>
            </div>
            <div style="font-size:12px;color:var(--ink-3);margin-top:3px;overflow-wrap:anywhere;">
              ${esc(it.preview_id)} · ${it.stroke_count||'?'} strokes · ${it.duration_s||'?'}s · ${it.size_mb||'?'} MB · ${it.loudness_lufs||'?'} LUFS · Quiz: ${esc(it.quiz_answer||'?')} · Next: ${esc(it.next_lesson||'—')}
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">${apPill}${audioPill}${visPill}</div>
        </div>

        <div class="char-media-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;align-items:start;min-width:0;">
          <div style="min-width:0;">
            ${it.mp4_url ? `<video controls preload="metadata" playsinline poster="${esc(it.cover_url||'')}" style="width:100%;max-width:100%;max-height:420px;background:#efe6d4;border-radius:12px;border:1px solid var(--line);display:block;"><source src="${esc(it.mp4_url)}" type="video/mp4"/></video>` : `<div class="card">No video</div>`}
          </div>
          <div style="display:grid;gap:8px;min-width:0;">
            ${it.cover_url ? `<div style="display:flex;gap:10px;align-items:flex-start;flex-wrap:wrap;min-width:0;"><img src="${esc(it.cover_url)}" alt="Cover" style="width:82px;height:146px;object-fit:cover;border-radius:10px;border:1px solid var(--line);flex-shrink:0;"/><div style="font-size:12px;color:var(--ink-2);line-height:1.45;min-width:0;flex:1 1 160px;overflow-wrap:anywhere;"><div><strong>Word:</strong> ${esc(it.example_word)} (${esc(it.example_meaning)})</div><div><strong>Origin label:</strong> ${esc(it.origin_badge)}</div><div><strong>Pronunciation:</strong> ${esc(it.pronunciation_note)}</div><div><strong>History:</strong> ${esc(it.historical_origin)}</div></div></div>` : ''}
            ${flagsHtml}
            <div style="display:flex;gap:5px;flex-wrap:wrap;min-width:0;">${jaRows}</div>
            ${needsEar ? `
              <label style="display:flex;align-items:flex-start;gap:8px;font-size:12.5px;background:var(--cream);padding:8px 10px;border-radius:10px;border:1px solid var(--line);cursor:pointer;min-width:0;overflow-wrap:anywhere;">
                <input type="checkbox" ${it.pronunciation_confirmed?'checked':''} onchange="toggleCharPron('${esc(f)}', this.checked)" style="width:18px;height:18px;flex-shrink:0;margin-top:2px;"/>
                <span><strong>I listened &amp; confirm Japanese pronunciation sounds accurate</strong>${it.pronunciation_confirmed_at_ist ? ` (${fmtDate(it.pronunciation_confirmed_at_ist)})` : ''}</span>
              </label>` : ''}
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px;">
              ${isRef
                ? `<span style="font-size:12px;color:var(--teal);font-weight:700;padding:6px 0;">Kanji reference only (not part of the 7-day sequence)</span>`
                : `<button class="btn btn-sm btn-primary" ${it.can_approve?'':'disabled title="'+esc(it.approve_blocked_reason||'')+'"'} onclick="charAction('char_approve',{folder:'${esc(f)}'})">${ICONS.check}Approve</button>`}
              <button class="btn btn-sm btn-danger" onclick="charAction('char_reject',{folder:'${esc(f)}'})">Reject</button>
              <button class="btn btn-sm" onclick="CHAR_EDIT_OPEN['${esc(f)}']=!CHAR_EDIT_OPEN['${esc(f)}'];renderCurrentView();">${editOpen?'Cancel Edit':'Edit caption'}</button>
              <button class="btn btn-sm" ${rjob.status==='running'?'disabled':''} onclick="regenCharReel('${esc(f)}','${esc(it.character)}')">Regenerate</button>
            </div>
            ${!isRef && !it.can_approve && it.approve_blocked_reason ? `<div style="font-size:11.5px;color:#8b4a00;">Approve locked: ${esc(it.approve_blocked_reason)}</div>` : ''}
          </div>
        </div>

        ${editOpen ? `
          <div style="margin-top:12px;border-top:1px solid var(--line);padding-top:10px;display:grid;gap:8px;">
            <label style="font-size:12px;font-weight:700;">Caption (saving resets approval)</label>
            <textarea id="char-cap-${esc(f)}" rows="6" style="width:100%;padding:8px;border:1px solid var(--line);border-radius:10px;font:inherit;font-size:13px;">${esc(it.caption||'')}</textarea>
            <label style="font-size:12px;font-weight:700;">Pinned comment</label>
            <input id="char-pin-${esc(f)}" type="text" value="${esc(it.pinned_comment||'')}" style="width:100%;padding:8px;border:1px solid var(--line);border-radius:10px;font:inherit;font-size:13px;"/>
            <div><button class="btn btn-sm btn-primary" onclick="saveCharCaption('${esc(f)}')">Save caption</button></div>
          </div>` : `
          <details style="margin-top:10px;"><summary style="cursor:pointer;font-size:12.5px;font-weight:700;color:var(--navy);">Caption, Educational Notes &amp; Sources</summary>
            <pre style="white-space:pre-wrap;font-family:inherit;font-size:12.5px;background:var(--cream);padding:10px;border-radius:10px;margin:8px 0;">${esc(it.caption||'')}</pre>
            <div style="font-size:12px;color:var(--ink-2);margin-bottom:6px;"><strong>Pinned comment:</strong> ${esc(it.pinned_comment||'—')}</div>
            <div style="font-size:12px;color:var(--ink-2);margin-bottom:6px;"><strong>Stroke source:</strong> ${esc(it.stroke_source||'—')}</div>
            <div style="font-size:12px;margin-bottom:6px;">${srcLinks}</div>
            ${it.contact_sheet_url ? `<a href="${esc(it.contact_sheet_url)}" target="_blank" rel="noopener" style="font-size:12px;color:var(--teal);font-weight:700;">Open contact sheet</a>` : ''}
            ${it.safe_zone_url ? ` · <a href="${esc(it.safe_zone_url)}" target="_blank" rel="noopener" style="font-size:12px;color:var(--teal);font-weight:700;">Safe zone check</a>` : ''}
          </details>`}
      </div>`;
  }).join('');
  return banner + cards;
}

/* ── View 2: Content (Needs review, Upcoming, Published, Unscheduled, Character Series) ── */
function renderLibrary() {
  const all = STATE.catalog_items || [];
  const crCount = ((STATE.character_review || {}).items || []).length;
  const tabs = [
    ['needs_review', 'Needs review', it => it.status === 'Pending Approval' || it.status === 'Needs Verification' || it.status === 'Failed' || it.status === 'Manual Action Required'],
    ['upcoming',     'Upcoming',     it => it.status === 'Scheduled' || it.status === 'Approved' || it.status === 'Waiting for Confirmation'],
    ['published',    'Published',    it => it.status === 'Published'],
    ['unscheduled',  'Unscheduled',  it => it.status === 'Draft'],
    ['character_series', 'Character Series', () => false],
  ];
  const activeTab = tabs.find(t => t[0] === LIB_FILTER) || tabs[0];
  const rows = activeTab[0] === 'character_series' ? [] : all.filter(activeTab[2]);

  // Group rows by relevant date (actual scheduled IST date for upcoming; published date for published)
  const groups = {};
  for (const r of rows) {
    const dk = (activeTab[0] === 'published') ? (r.published_date_ist || 'Earlier') : (r.scheduled_date || 'Unscheduled');
    (groups[dk] = groups[dk] || []).push(r);
  }
  const dateKeys = Object.keys(groups).sort((a, b) => activeTab[0] === 'published' ? b.localeCompare(a) : a.localeCompare(b));
  for (const dk of dateKeys) {
    groups[dk].sort((a, b) => {
      if (activeTab[0] === 'published') return String(b.published_at_ist || '').localeCompare(String(a.published_at_ist || ''));
      const ta = String(a.scheduled_time_ist || '99:99');
      const tb = String(b.scheduled_time_ist || '99:99');
      if (ta !== tb) return ta.localeCompare(tb);
      return String(a.slot_id || a.key || '').localeCompare(String(b.slot_id || b.key || ''));
    });
  }

  // Build quick slot lookup for expandable detail cards
  const slotLookup = {};
  for (const dt of Array.from(new Set(STATE.packs.map(p => p.scheduled_date)))) {
    const day = buildMergedDay(dt);
    const mc = Boolean(((day.slots.find(s => s.slot_id === '01_Story_0900') || {}).published_confirmed));
    for (const s of day.slots) slotLookup[`${s.pack_id}|${s.slot_id}`] = { s, mc: Boolean(mc || s.paired_question_confirmed) };
  }

  const bodyHtml = dateKeys.length ? dateKeys.map(dk => {
    const isRealDate = /^\d{4}-\d{2}-\d{2}$/.test(dk);
    const canBulk = isRealDate && (activeTab[0] === 'needs_review') && groups[dk].some(r => r.status === 'Pending Approval');
    return `
      <div class="date-group-hdr">
        <strong style="font-size:13.5px;color:var(--navy);">${isRealDate ? fmtShortDate(dk) : esc(dk)}</strong>
        ${canBulk ? `<button class="btn btn-sm btn-primary" onclick="confirmBulkApproveDate('${esc(dk)}')">${ICONS.check}Approve date</button>` : ''}
      </div>
      <div class="compact-list">
        ${groups[dk].map(r => {
          const rowKey = 'lib_' + String(r.key || r.episode + r.format).replace(/[^a-zA-Z0-9_]/g, '_');
          const isOpen = !!EXPANDED_ROWS[rowKey];
          const slEntry = (r.pack_id && r.slot_id) ? slotLookup[`${r.pack_id}|${r.slot_id}`] : null;
          const timeLbl = activeTab[0] === 'published'
            ? (r.published_at_ist ? fmtDate(r.published_at_ist) : '—')
            : (r.scheduled_time_ist ? `${r.scheduled_time_ist} IST` : (r.created_date || '—'));
          return `
            <div class="compact-item">
              <div class="compact-row">
                ${r.thumbnail_url ? `<img class="compact-thumb" src="${esc(r.thumbnail_url)}" alt="${esc(r.title)}"/>` : `<div class="compact-thumb-ph">${esc(r.format.slice(0,4).toUpperCase())}</div>`}
                <div class="compact-main">
                  <div class="compact-title">${esc(r.title)}</div>
                  <div class="compact-meta">
                    <span>${esc(r.format)}</span>
                    <span>· ${esc(timeLbl)}</span>
                    ${r.episode ? `<span>· ${esc(r.episode)}${r.format === 'Carousel' ? ' (Revision)' : ''}</span>` : ''}
                    ${r.publish_method ? `<span>· ${esc(r.publish_method)}</span>` : ''}
                  </div>
                </div>
                <div class="compact-right">
                  ${unifiedStatusPill(r.status)}
                  ${r.status === 'Published' && r.permalink ? `<a class="btn btn-sm" href="${esc(r.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View</span></a>` : ''}
                  ${slEntry && r.status !== 'Published' ? `<button class="btn btn-sm" onclick="EXPANDED_ROWS['${rowKey}']=!EXPANDED_ROWS['${rowKey}'];renderCurrentView();">${isOpen?'Hide':'Details'}</button>` : ''}
                </div>
              </div>
              ${isOpen && slEntry && r.status !== 'Published' ? `<div class="compact-details">${renderSlotCard(slEntry.s, slEntry.mc)}</div>` : ''}
            </div>`;
        }).join('')}
      </div>`;
  }).join('') : `<div class="card" style="text-align:center;color:var(--ink-3);padding:26px;">No items in ${esc(activeTab[1])}.</div>`;

  const cs = (STATE && STATE.character_series) || null;
  const csBy = (cs && cs.by_script) || {};
  const csStripHtml = cs ? `
    <div class="card" style="padding:11px 14px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px;">
        <strong style="color:var(--navy);">Character Progress:</strong>
        <span class="pill neutral">Hiragana: ${(csBy.hiragana||{}).published||0}/${(csBy.hiragana||{}).total||46}</span>
        <span class="pill neutral">Katakana: ${(csBy.katakana||{}).published||0}/${(csBy.katakana||{}).total||46}</span>
        <span class="pill neutral">Beginner Kanji: ${(csBy.kanji||{}).published||0}/${(csBy.kanji||{}).total||100}</span>
      </div>
      <span class="pill ${cs.enabled ? 'approved' : 'gray'}" style="font-size:11px;cursor:pointer;" onclick="LIB_FILTER='character_series';renderCurrentView();">${cs.enabled ? '10:30 IST Active' : 'Review 7+1 Previews →'}</span>
    </div>` : '';

  return `
    ${renderPublishJobBanner()}
    ${csStripHtml}
    <div class="filters" style="max-width:100%;overflow:hidden;">
      <div class="seg" style="flex-wrap:wrap;max-width:100%;">
        ${tabs.map(([k, lbl, fn]) => `<button class="${activeTab[0]===k?'active':''}" onclick="LIB_FILTER='${k}';renderCurrentView();">${lbl} (${k==='character_series' ? crCount : all.filter(fn).length})</button>`).join('')}
      </div>
    </div>
    ${activeTab[0] === 'character_series' ? renderCharacterSeriesReview() : bodyHtml}`;
}

function selectCalDate(ymd) {
  SELECTED_CAL_DATE = ymd;
  renderCurrentView();
  if (window.innerWidth <= 1120) {
    const p = document.getElementById('cal-date-panel');
    if (p) p.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

function renderCalendarDatePanel(ymd) {
  const catalog = STATE.catalog_items || [];
  const buf = STATE.buffer_status || {};
  const activeJob = buf.active_job && buf.active_job.status === 'running' && !buf.active_job.stale;
  const lastJob = buf.active_job || null;
  const jobBannerHtml = lastJob ? (
    activeJob
      ? `<div class="sched-note" style="margin:8px 0;">${ICONS.refresh}<span>Generating <strong>${esc((lastJob.requested_dates||[]).join(', '))}</strong>${lastJob.stage ? ` · ${esc(String(lastJob.stage).replace(/_/g,' '))}` : ''}… (persists across refresh & mobile)</span></div>`
      : (lastJob.status === 'interrupted' || lastJob.status === 'postponed'
        ? `<div class="sched-note wait" style="margin:8px 0;">${ICONS.warn}<span>Last job (${esc((lastJob.requested_dates||[]).join(', '))}) ${esc(lastJob.status)}: ${esc((lastJob.errors||[])[0] || 'Check System Health logs.')}</span></div>`
        : (lastJob.status === 'completed'
          ? `<div class="sched-note pub" style="margin:8px 0;">${ICONS.check}<span>Last generation completed: <strong>${esc((lastJob.completed_dates||[]).join(', '))}</strong>${lastJob.episode ? ` (${esc(lastJob.episode)})` : ''}${lastJob.finished_at_ist ? ` · ${fmtDate(lastJob.finished_at_ist)}` : ''}</span></div>`
          : ''))
  ) : '';
  const genDisabled = (activeJob || buf.generation_paused || !buf.disk_ok) ? 'disabled' : '';
  const isToday = ymd === STATE.today_ist;
  const isFuture = ymd > STATE.today_ist;

  // 1. Published items on their ACTUAL publication date (read-only)
  const pubItems = catalog
    .filter(it => (it.status === 'Published' || it.status === 'Needs Verification') && it.published_date_ist === ymd)
    .sort((a, b) => String(a.published_at_ist || '').localeCompare(String(b.published_at_ist || '')));
  const seenKeys = new Set();
  for (const p of pubItems) {
    seenKeys.add(`${p.episode}|${p.format.toLowerCase().split(' ')[0]}`);
  }

  // 2. Unpublished scheduled/pending/waiting items for this date (deduplicated against published & supplemental)
  const dayView = buildMergedDay(ymd);
  const qSlot = dayView.slots.find(s => s.slot_id === '01_Story_0900');
  const morningConfirmed = !!(qSlot && qSlot.published_confirmed);
  const schedSlots = dayView.slots.filter(s => {
    if (s.published_confirmed) return false;
    const dedupKey = `${s.episode_id || ''}|${s.content_type || ''}`;
    if (seenKeys.has(dedupKey)) return false;
    seenKeys.add(dedupKey);
    return true;
  });

  const eligiblePending = schedSlots.filter(s => s.approval_status !== 'approved');
  const expWarn = detectStoryExpiryWarnings().find(w => w.date === ymd) || null;

  const pubHtml = pubItems.map(it => `
    <div class="compact-item">
      <div class="compact-row">
        ${it.thumbnail_url ? `<img class="compact-thumb" src="${esc(it.thumbnail_url)}" alt="${esc(it.title)}"/>` : `<div class="compact-thumb-ph">${esc(it.format.slice(0,4).toUpperCase())}</div>`}
        <div class="compact-main">
          <div class="compact-title">${esc(it.episode)} · ${esc(it.format)}</div>
          <div class="compact-meta">
            <span>${esc(it.published_at_ist ? fmtDate(it.published_at_ist) : fmtShortDate(ymd))}</span>
            <span>· ${esc(it.publish_method || 'Live')}</span>
            ${it.likes != null ? `<span>· ${it.likes} likes</span>` : ''}
          </div>
        </div>
        <div class="compact-right">
          ${unifiedStatusPill(it.status)}
          ${it.permalink ? `<a class="btn btn-sm" href="${esc(it.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View</span></a>` : ''}
        </div>
      </div>
    </div>`).join('');

  const schedHtml = schedSlots.map(s => {
    const key = 'cal_' + (s.pack_id + '_' + s.slot_id).replace(/[^a-zA-Z0-9_]/g, '_');
    const isOpen = !!EXPANDED_ROWS[key];
    const cover = s.media.find(m => !m.is_video && /cover/i.test(m.name) && m.exists) || s.media.find(m => !m.is_video && m.exists);
    const stLabel = s.requires_manual_sticker ? 'Manual Action Required' : (s.slot_id === '04_Story_2100' && !morningConfirmed ? 'Waiting for Confirmation' : (s.approval_status === 'approved' && s.scheduled_task ? 'Scheduled' : (s.approval_status === 'approved' ? 'Approved' : (s.approval_status === 'rejected' ? 'Failed' : 'Pending Approval'))));
    return `
      <div class="compact-item">
        <div class="compact-row">
          ${cover ? `<img class="compact-thumb" src="${esc(cover.url)}" alt="${esc(friendlySlotTitle(s))}"/>` : `<div class="compact-thumb-ph">${esc(s.content_type.slice(0,4).toUpperCase())}</div>`}
          <div class="compact-main">
            <div class="compact-title">${esc(s.display_title || s.episode_title || friendlySlotTitle(s))}</div>
            <div class="compact-meta">
              <strong>${esc(s.scheduled_time_ist)} IST</strong>
              <span>· ${esc(friendlySlotTitle(s))}</span>
              ${s.episode_id ? `<span>· ${esc(s.episode_id)}${s.content_type==='carousel'?' (Revision)':''}</span>` : ''}
              <span>· ${s.requires_manual_sticker ? 'Manual' : 'Automatic'}</span>
              ${s.content_type === 'reel' ? `<span class="pill ${s.audio_qc_ok?'pass':'fail'}" style="font-size:10px;padding:1px 6px;">QC ${s.audio_qc_ok?'Pass':'Fail'}</span>` : ''}
            </div>
            ${s.slot_id === '04_Story_2100' && expWarn ? `<div style="font-size:11px;font-weight:700;color:var(--amber);margin-top:2px;">⚠ ${esc(expWarn.message)}</div>` : ''}
          </div>
          <div class="compact-right">
            ${unifiedStatusPill(stLabel)}
            <button class="btn btn-sm" onclick="EXPANDED_ROWS['${key}']=!EXPANDED_ROWS['${key}'];renderCurrentView();">${isOpen ? 'Hide' : 'Details'}</button>
          </div>
        </div>
        ${isOpen ? `<div class="compact-details">${renderSlotCard(s, Boolean(morningConfirmed || s.paired_question_confirmed))}</div>` : ''}
      </div>`;
  }).join('');

  const hasAny = pubItems.length > 0 || schedSlots.length > 0;
  const emptyHtml = !hasAny
    ? `<div style="padding:18px 10px;text-align:center;">
         <img src="/assets/mascot/mochi_curious.png" alt="Mochi" style="width:62px;height:62px;object-fit:contain;margin-bottom:6px;"/>
         <div style="font-weight:800;color:var(--navy);font-size:14px;">Content not generated yet</div>
         <div class="card-sub" style="margin:4px 0 12px;">${isFuture ? 'This upcoming date has no generated pack yet.' : 'No posts recorded on this date.'}</div>
         ${isFuture ? `<div class="buf-actions" style="justify-content:center;">
           <button class="btn btn-sm btn-primary" ${genDisabled} onclick="confirmAndStartBatch('selected_date','${esc(ymd)}')">Generate this date</button>
           <button class="btn btn-sm" ${genDisabled} onclick="confirmAndStartBatch('fill_buffer')">Fill buffer</button>
         </div>` : ''}
       </div>`
    : '';

  return `
    <aside class="cal-panel" id="cal-date-panel">
      ${renderPublishJobBanner()}
      <div class="cal-panel-hdr">
        <div>
          <div style="font-family:var(--font-display);font-size:16px;font-weight:700;color:var(--navy);">
            ${fmtShortDate(ymd)} ${isToday ? '<span class="cal-today-tag">Today</span>' : ''}
          </div>
          <div class="card-sub">${pubItems.length} published · ${schedSlots.length} upcoming</div>
        </div>
        ${eligiblePending.length > 0 ? `<button class="btn btn-sm btn-primary" onclick="confirmBulkApproveDate('${esc(ymd)}')">${ICONS.check}Approve date</button>` : ''}
      </div>
      ${hasAny ? `<div class="compact-list">${pubHtml}${schedHtml}</div>` : emptyHtml}
    </aside>`;
}

/* ── View 3: Interactive Calendar (Date detail panel + Week/Month + Toggle) ── */
function renderCalendar() {
  if (!SELECTED_CAL_DATE) SELECTED_CAL_DATE = STATE.today_ist;
  const [yr, mo] = CAL_MONTH.split('-').map(Number);
  const eventsByDate = {};
  const addEv = (date, ev) => {
    if (!date) return;
    if (CAL_FILTER_TYPE !== 'all' && ev.type !== CAL_FILTER_TYPE) return;
    if (CAL_FILTER_STATUS !== 'all' && ev.color !== CAL_FILTER_STATUS) return;
    (eventsByDate[date] = eventsByDate[date] || []).push(ev);
  };

  // Actual published + Needs Verification on their ACTUAL publication dates
  for (const it of (STATE.catalog_items || [])) {
    const tLabel = it.format.startsWith('Story') ? (it.format.includes('Question') ? 'Q-Story' : (it.format.includes('Answer') ? 'A-Story' : 'Story')) : it.format;
    if (it.published_date_ist && (it.status === 'Published' || it.status === 'Needs Verification')) {
      const hm = it.published_at_ist && it.published_at_ist.length >= 16 ? it.published_at_ist.slice(11, 16) + ' ' : '';
      addEv(it.published_date_ist, {
        type: it.format.toLowerCase().includes('reel') ? 'reel' : (it.format.toLowerCase().includes('carousel') ? 'carousel' : 'story'),
        color: it.status === 'Published' ? 'published' : 'manual',
        label: `${hm}${it.episode} ${tLabel}${it.status==='Needs Verification'?' ?':''}`,
      });
    } else if (it.scheduled_date) {
      let col = 'scheduled';
      if (it.status === 'Manual Action Required' || it.status === 'Waiting for Confirmation') col = 'manual';
      else if (it.status === 'Pending Approval') col = 'pending';
      else if (it.status === 'Failed' || it.status === 'Missed') col = 'failed';
      addEv(it.scheduled_date, {
        type: it.format.toLowerCase().includes('reel') ? 'reel' : (it.format.toLowerCase().includes('carousel') ? 'carousel' : 'story'),
        color: col,
        label: `${it.scheduled_time_ist || ''} ${it.episode} ${tLabel}`,
      });
    }
  }

  // Future planned generation slots in muted gray
  for (const day of (STATE.coming_soon || [])) {
    for (const sl of day.slots) {
      if (sl.label === 'AI research scheduled' || sl.label === 'Reel' || sl.label === 'Carousel' || sl.label === 'Question Story') {
        addEv(day.date, {
          type: sl.label.toLowerCase().includes('reel') ? 'reel' : (sl.label.toLowerCase().includes('carousel') ? 'carousel' : (sl.label.toLowerCase().includes('story') ? 'story' : 'planned')),
          color: 'planned',
          label: `${sl.time} ${sl.label === 'AI research scheduled' ? 'AI research' : sl.label}`,
        });
      }
    }
  }

  // Separate Learning Revision layer (toggleable!)
  if (CAL_SHOW_REVISION) {
    for (const rq of (STATE.revision_queue || [])) {
      addEv(rq.due_date, {
        type: 'review',
        color: 'rev',
        label: `Rev: ${rq.episode_number} ${String(rq.stage||'').replace(/_/g,' ')}`,
      });
    }
  }

  let gridHtml = '';
  if (CAL_MODE === 'month') {
    const first = new Date(Date.UTC(yr, mo - 1, 1));
    const startDow = first.getUTCDay();
    const start = new Date(Date.UTC(yr, mo - 1, 1 - startDow));
    const dows = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
    gridHtml = `<div class="cal-grid">
      ${dows.map(d => `<div class="cal-dow">${d}</div>`).join('')}
      ${Array.from({length: 35}, (_, i) => {
        const dt = new Date(start.getTime() + i * 86400000);
        const ymd = dt.toISOString().slice(0, 10);
        const other = dt.getUTCMonth() !== (mo - 1);
        const evs = eventsByDate[ymd] || [];
        return `<div class="cal-cell ${other?'other-month':''} ${ymd===STATE.today_ist?'is-today':''} ${ymd===SELECTED_CAL_DATE?'is-selected':''}" onclick="selectCalDate('${ymd}')" role="button" tabindex="0">
          <div class="cal-day-num">${dt.getUTCDate()}${ymd===STATE.today_ist?'<span class="cal-today-tag">Today</span>':''}</div>
          ${evs.map(e => `<span class="cal-ev ${e.color}" title="${esc(e.label)}">${esc(e.label)}</span>`).join('')}
        </div>`;
      }).join('')}
    </div>`;
  } else {
    const [ty, tm, td] = STATE.today_ist.split('-').map(Number);
    const start = new Date(Date.UTC(ty, tm - 1, td));
    gridHtml = `<div class="cal-grid cal-week-grid" style="grid-template-columns:repeat(7,minmax(0,1fr));">
      ${Array.from({length: 7}, (_, i) => {
        const dt = new Date(start.getTime() + i * 86400000);
        const ymd = dt.toISOString().slice(0, 10);
        const evs = eventsByDate[ymd] || [];
        return `<div class="cal-cell ${ymd===STATE.today_ist?'is-today':''} ${ymd===SELECTED_CAL_DATE?'is-selected':''}" style="min-height:150px;" onclick="selectCalDate('${ymd}')" role="button" tabindex="0">
          <div class="cal-day-num">${fmtShortDate(ymd)}${ymd===STATE.today_ist?'<span class="cal-today-tag">Today</span>':''}</div>
          ${evs.length ? evs.map(e => `<span class="cal-ev ${e.color}" title="${esc(e.label)}">${esc(e.label)}</span>`).join('') : '<span style="font-size:11px;color:var(--ink-3);">Open</span>'}
        </div>`;
      }).join('')}
    </div>`;
  }

  const mLabel = new Date(Date.UTC(yr, mo - 1, 1)).toLocaleDateString('en-IN', { timeZone: 'UTC', month: 'long', year: 'numeric' });
  window.__shiftCalMonth = (d) => { CAL_MONTH = new Date(Date.UTC(yr, mo - 1 + d, 1)).toISOString().slice(0, 7); renderCurrentView(); };

  const conflicts = STATE.revision_conflicts || [];
  const conflictHtml = conflicts.map(c => `
    <div class="warn-banner" style="margin-bottom:12px;">
      ${ICONS.warn}
      <span><strong>Revision Queue Conflict:</strong> ${esc(c.conflict_reason)} Recommended safe deferred date: <strong>${fmtShortDate(c.recommended_deferred_date)}</strong> (existing approved content preserved).</span>
    </div>`).join('');

  return `
    ${conflictHtml}
    <div class="filters" style="justify-content:space-between;">
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        <div class="seg">
          <button class="${CAL_MODE==='month'?'active':''}" onclick="CAL_MODE='month';renderCurrentView();">Monthly</button>
          <button class="${CAL_MODE==='week'?'active':''}" onclick="CAL_MODE='week';renderCurrentView();">Next 7 Days</button>
        </div>
        ${CAL_MODE==='month' ? `<button class="btn btn-sm" onclick="window.__shiftCalMonth(-1)">${ICONS.left}</button><strong style="min-width:128px;text-align:center;">${mLabel}</strong><button class="btn btn-sm" onclick="window.__shiftCalMonth(1)">${ICONS.right}</button>` : ''}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:800;color:var(--navy);cursor:pointer;">
          <input type="checkbox" ${CAL_SHOW_REVISION?'checked':''} onchange="CAL_SHOW_REVISION=this.checked;renderCurrentView();" style="accent-color:#7E57C2;"/>
          Show Learning Revision layer
        </label>
        <select class="input" onchange="CAL_FILTER_TYPE=this.value;renderCurrentView();">
          ${[['all','All types'],['reel','Reels'],['carousel','Carousels'],['story','Stories'],['planned','AI research'],['review','Learning revisions']].map(([v,l]) => `<option value="${v}" ${CAL_FILTER_TYPE===v?'selected':''}>${l}</option>`).join('')}
        </select>
        <select class="input" onchange="CAL_FILTER_STATUS=this.value;renderCurrentView();">
          ${[['all','All colors'],['published','Published (Green)'],['scheduled','Scheduled (Blue)'],['manual','Manual / Verify (Orange)'],['pending','Pending (Purple)'],['planned','Planned (Gray)'],['failed','Failed (Red)']].map(([v,l]) => `<option value="${v}" ${CAL_FILTER_STATUS===v?'selected':''}>${l}</option>`).join('')}
        </select>
      </div>
    </div>
    <div class="legend-row">
      <span><span class="leg-dot" style="background:var(--emerald)"></span>Published</span>
      <span><span class="leg-dot" style="background:var(--blue)"></span>Scheduled</span>
      <span><span class="leg-dot" style="background:#D98A18"></span>Manual action / Verify</span>
      <span><span class="leg-dot" style="background:#7E57C2"></span>Pending approval</span>
      <span><span class="leg-dot" style="background:#9CA5AE"></span>Planned</span>
      <span><span class="leg-dot" style="background:var(--red)"></span>Failed</span>
    </div>
    <div class="cal-layout">
      <div class="card" style="padding:12px;">${gridHtml}</div>
      ${renderCalendarDatePanel(SELECTED_CAL_DATE)}
    </div>`;
}

/* ── View 4: Analytics (Live Meta counts + "Permission required" for Insights) ── */
function renderAnalytics() {
  const a = STATE.analytics || {};
  const rc = (STATE.reconciliation && STATE.reconciliation.counts) || {};
  const igMedia = (STATE.reconciliation && STATE.reconciliation.instagram_media) || [];
  const granted = !!a.insights_permission_granted;
  const totalLikes = rc.total_likes_across_fetched != null ? rc.total_likes_across_fetched : null;
  const totalComments = rc.total_comments_across_fetched != null ? rc.total_comments_across_fetched : null;
  const permHtml = `<span class="perm-badge">${ICONS.lock}Permission required</span>`;

  const bestRows = igMedia.slice().sort((x, y) => (y.like_count || 0) - (x.like_count || 0)).map(m => {
    const label = m.matched_local ? `${m.matched_local.id} · ${m.matched_local.title}` : (m.match_candidates && m.match_candidates[0] ? `${m.match_candidates[0].id} · ${m.match_candidates[0].title}` : (m.caption || '').slice(0, 48));
    return `<tr>
      <td><div style="font-weight:800;color:var(--navy);">${esc(label)}</div><div class="card-sub">${fmtDate(m.published_at_ist)} · ${esc(m.classification === 'auto_published' ? 'Published (Automatic)' : 'Live on IG (verify link)')}</div></td>
      <td><strong>${m.like_count != null ? m.like_count : '—'}</strong></td>
      <td>${m.comments_count != null ? m.comments_count : '—'}</td>
      <td>${granted ? '—' : permHtml}</td>
      <td>${granted ? '—' : permHtml}</td>
      <td>${m.permalink ? `<a class="link-btn" href="${esc(m.permalink)}" target="_blank" rel="noopener">View ↗</a>` : '—'}</td>
    </tr>`;
  }).join('');

  return `
    <div class="grid-4" style="margin-bottom:14px;">
      <div class="kpi"><div class="kpi-top"><span>Followers</span>${ICONS.users}</div><div class="kpi-val">${a.followers_latest != null ? a.followers_latest : '—'}</div><div class="kpi-foot">Live Instagram</div></div>
      <div class="kpi"><div class="kpi-top"><span>Posts</span>${ICONS.film}</div><div class="kpi-val">${rc.total_ig_media_fetched != null ? rc.total_ig_media_fetched : 0}</div><div class="kpi-foot">Last sync: ${STATE.last_ig_sync_at ? fmtDate(STATE.last_ig_sync_at) : '—'}</div></div>
      <div class="kpi"><div class="kpi-top"><span>Likes</span>${ICONS.heart}</div><div class="kpi-val">${totalLikes != null ? totalLikes : '—'}</div><div class="kpi-foot">All live posts</div></div>
      <div class="kpi"><div class="kpi-top"><span>Comments</span>${ICONS.msg}</div><div class="kpi-val">${totalComments != null ? totalComments : '—'}</div><div class="kpi-foot">All live posts</div></div>
    </div>

    <div class="card">
      <details class="collapsible">
        <summary><span>Detailed metrics & post breakdown</span><span class="pill neutral">${granted ? 'Insights active' : 'Permission required'}</span></summary>
        <div style="margin-top:12px;">
          ${!granted ? `<div class="warn-banner" style="margin-bottom:12px;">${ICONS.lock}<span><strong>instagram_manage_insights</strong> is not granted yet. Views, reach, saves, and shares show as <strong>Permission required</strong>.</span></div>` : ''}
          <div class="table-wrap">
            <table>
              <thead><tr><th>Post</th><th>Likes</th><th>Comments</th><th>Views</th><th>Saves</th><th>Link</th></tr></thead>
              <tbody>${bestRows || '<tr><td colspan="6" style="text-align:center;color:var(--ink-3);padding:18px;">No live posts fetched yet.</td></tr>'}</tbody>
            </table>
          </div>
        </div>
      </details>
    </div>`;
}

/* ── View 5: Publishing History (Human labels — zero internal slot IDs!) ── */
function renderHistory() {
  const catalog = STATE.catalog_items || [];
  const all = catalog.map(it => {
    let group = 'upcoming';
    if (it.status === 'Published') group = 'published';
    else if (it.status === 'Needs Verification') group = 'verify';
    else if (it.status === 'Pending Approval') group = 'pending';
    else if (it.status === 'Failed' || it.status === 'Missed') group = 'failed';
    else if (it.status === 'Draft') group = 'unscheduled';
    return { ...it, group };
  });
  const tabs = [['all','All'],['published','Published'],['verify','Needs Verification'],['upcoming','Upcoming'],['pending','Pending'],['unscheduled','Unscheduled'],['failed','Failed']];
  const shown = HIST_FILTER === 'all' ? all : all.filter(i => i.group === HIST_FILTER);

  const cs = (STATE && STATE.character_series) || null;
  const csBy = (cs && cs.by_script) || {};
  const csStripHtml = cs ? `
    <div class="card" style="padding:11px 14px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px;">
        <strong style="color:var(--navy);">Character Progress:</strong>
        <span class="pill neutral">Hiragana: ${(csBy.hiragana||{}).published||0}/${(csBy.hiragana||{}).total||46}</span>
        <span class="pill neutral">Katakana: ${(csBy.katakana||{}).published||0}/${(csBy.katakana||{}).total||46}</span>
        <span class="pill neutral">Beginner Kanji: ${(csBy.kanji||{}).published||0}/${(csBy.kanji||{}).total||100}</span>
      </div>
      <span class="pill ${cs.enabled ? 'approved' : 'gray'}" style="font-size:11px;">${cs.enabled ? '10:30 IST Active' : 'Pilot review (disabled)'}</span>
    </div>` : '';

  return `
    ${renderPublishJobBanner()}
    ${csStripHtml}
    <div class="filters">
      <div class="seg" style="flex-wrap:wrap;">
        ${tabs.map(([k,l]) => `<button class="${HIST_FILTER===k?'active':''}" onclick="HIST_FILTER='${k}';renderCurrentView();">${l} (${k==='all'?all.length:all.filter(x=>x.group===k).length})</button>`).join('')}
      </div>
    </div>
    <div class="card" style="padding:0;overflow:hidden;">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Thumb</th><th>Content</th><th>Format</th><th>Method</th><th>Date / Time (IST)</th><th>Status</th><th>Instagram</th></tr></thead>
          <tbody>
            ${shown.map(r => `<tr>
              <td>${r.thumbnail_url ? `<img class="thumb-mini" src="${esc(r.thumbnail_url)}" alt=""/>` : `<div class="thumb-ph">${esc(r.format.slice(0,4).toUpperCase())}</div>`}</td>
              <td><div style="font-weight:800;color:var(--navy);">${esc(r.episode)} · ${esc(r.title)}</div><div class="card-sub">${esc(r.next_action)}</div></td>
              <td><span class="pill neutral">${esc(r.format)}</span></td>
              <td style="white-space:nowrap;">${esc(r.publish_method || '—')}</td>
              <td style="white-space:nowrap;">${r.published_at_ist ? fmtDate(r.published_at_ist) : (r.scheduled_date ? `${esc(r.scheduled_date)} ${esc(r.scheduled_time_ist||'')}` : '—')}</td>
              <td>${unifiedStatusPill(r.status)}</td>
              <td>${r.permalink ? `<a class="btn btn-sm btn-navy" href="${esc(r.permalink)}" target="_blank" rel="noopener">${ICONS.ext}<span>View</span></a>` : '—'}</td>
            </tr>`).join('') || '<tr><td colspan="7" style="text-align:center;color:var(--ink-3);padding:24px;">No items in this category.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>`;
}

/* ── View 6: Notifications ── */
function renderNotifications() {
  const { active, history } = computeNotifications();
  const renderList = (arr, emptyMsg) => arr.length
    ? arr.map(n => `
      <div class="notif-item">
        <div class="notif-icon ${n.level==='error'?'error':(n.level==='warn'?'warn':'ok')}">${n.level==='error'?ICONS.warn:(n.level==='warn'?ICONS.clock:ICONS.check)}</div>
        <div class="notif-body">
          <div class="notif-title">${esc(n.title)}</div>
          ${n.desc ? `<div class="notif-desc">${esc(n.desc)}</div>` : ''}
          ${n.tip ? `<div class="notif-tip">→ ${esc(n.tip)}</div>` : ''}
          ${n.permalink ? `<a class="link-btn" style="margin-top:4px;display:inline-block;" href="${esc(n.permalink)}" target="_blank" rel="noopener">View on Instagram ↗</a>` : ''}
        </div>
        <div class="notif-time">${n.ts ? fmtDate(n.ts) : ''}</div>
      </div>`).join('')
    : `<div style="padding:20px;text-align:center;color:var(--ink-3);font-size:13px;">${emptyMsg}</div>`;

  return `
    <div class="grid-2">
      <div class="card" style="padding:0;overflow:hidden;">
        <div style="padding:14px 16px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
          <div class="card-title">Active Issues & Reminders</div>
          <span class="pill ${active.some(a=>a.level==='error')?'fail':(active.length?'pending':'healthy')}">${active.length}</span>
        </div>
        ${renderList(active, 'No active issues — everything is healthy!')}
      </div>
      <div class="card" style="padding:0;overflow:hidden;">
        <div style="padding:14px 16px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
          <div class="card-title">Resolved & History</div>
          <span class="pill neutral">${history.length}</span>
        </div>
        ${renderList(history, 'No historical notifications yet.')}
      </div>
    </div>`;
}

/* ── View 7: System Health ── */
function renderHealth() {
  const h = STATE.health_details || {};
  const tasks = STATE.scheduled_tasks || [];
  const tiles = [
    { icon: 'globe', title: 'Instagram API', ok: !!(h.instagram && h.instagram.credentials_present), pill: (h.instagram && h.instagram.credentials_present) ? 'Connected' : 'Missing', val: (h.instagram && h.instagram.handle) ? `${h.instagram.handle} · Direct Meta Graph API` : 'Direct Meta Graph API' },
    { icon: 'shield', title: 'Token & Expiry', ok: !!(h.instagram && h.instagram.token_expiry_configured), pill: (h.instagram && h.instagram.token_expiry_configured) ? 'Inspectable' : 'Expiry Unchecked', val: (h.instagram && h.instagram.token_expiry_configured) ? 'META_APP_ID & secret set' : 'Add META_APP_ID & META_APP_SECRET to inspect expiry' },
    { icon: 'sparkles', title: 'AI Research (agy)', ok: !!h.agy_cli_ok, pill: h.agy_cli_ok ? 'Ready' : 'Fallback only', val: h.agy_cli_ok ? 'Headless sandboxed CLI detected' : 'Using lesson_bank.json fallback' },
    { icon: 'mic', title: 'TTS Engine', ok: !!(h.kokoro_ok && h.edge_tts_ok), pill: (h.kokoro_ok && h.edge_tts_ok) ? 'Healthy' : 'Check', val: `Kokoro af_heart: ${h.kokoro_ok?'OK':'—'} · Edge Nanami: ${h.edge_tts_ok?'OK':'—'}` },
    { icon: 'film', title: 'Video Rendering', ok: !!(h.ffmpeg_ok && h.chrome_ok), pill: (h.ffmpeg_ok && h.chrome_ok) ? 'Ready' : 'Check', val: `FFmpeg: ${h.ffmpeg_ok?'OK':'Missing'} · Chrome: ${h.chrome_ok?'OK':'Missing'}` },
    { icon: 'globe', title: 'Media Hosting (R2)', ok: !!(h.media_host ? h.media_host.r2_configured : h.cloudflared_ok), pill: (h.media_host && h.media_host.r2_configured) ? ((h.media_host.provider || 'r2').toUpperCase() + ' Active') : (h.cloudflared_ok ? 'Fallback' : 'Missing'), val: h.media_host ? `Primary: ${h.media_host.provider || 'r2'} · Fallback: ${h.media_host.fallback || 'cloudflare'}${h.media_host.last_checked_at_ist ? ' · Last: ' + fmtDate(h.media_host.last_checked_at_ist) : ''}` : 'Private presigned HTTPS staging' },
    { icon: 'hdd', title: 'Disk Space', ok: !!h.disk_ok, pill: h.disk_ok ? 'Healthy' : 'Low', val: `${h.disk_free_gb != null ? h.disk_free_gb : '—'} GB free (5 GB publish gate)` },
    { icon: 'clock', title: 'Last Generation', ok: true, pill: h.last_generation_date ? 'Recorded' : 'Scheduled', val: h.last_generation_date ? fmtDate(h.last_generation_date) : 'Next run: 06:00 IST daily' },
    { icon: 'send', title: 'Last Publication', ok: !!(h.last_publish_at), pill: h.last_publish_at ? 'Confirmed' : 'None', val: h.last_publish_at ? fmtDate(h.last_publish_at) : 'No live publish yet' },
    { icon: 'shield', title: 'Backup Status', ok: !!STATE.last_backup_date, pill: STATE.last_backup_date ? 'Current' : 'Pending', val: `Latest: ${STATE.last_backup_date || '—'} · ${h.backup_count || 0} daily snapshot${(h.backup_count||0)===1?'':'s'} (14-day)` },
  ];

  const fmtTaskResult = (code) => {
    if (code === 0) return '0 (Success)';
    if (code === 267009) return 'Running';
    if (code === 267011) return 'Awaiting first run';
    if (code == null) return '—';
    return String(code);
  };

  return `
    <div class="health-grid">
      ${tiles.map(t => `
        <div class="health-tile">
          <div class="ht-top">
            <span class="ht-title">${ICONS[t.icon]}${esc(t.title)}</span>
            <span class="pill ${t.ok ? 'healthy' : 'pending'}">${esc(t.pill)}</span>
          </div>
          <div class="ht-val">${esc(t.val)}</div>
        </div>`).join('')}
    </div>

    <div class="card" style="padding:0;overflow:hidden;margin-bottom:16px;">
      <div style="padding:14px 16px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
        <div class="card-title">Windows Scheduled Tasks (Asia/Kolkata)</div>
        <span class="pill neutral">${tasks.length} tasks</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Task</th><th>State</th><th>Next Run (IST)</th><th>Last Result</th></tr></thead>
          <tbody>
            ${tasks.map(t => `<tr>
              <td><strong>${esc(t.name)}</strong></td>
              <td><span class="pill ${t.enabled ? (t.state==='Running'?'published':'healthy') : 'neutral'}">${esc(t.enabled ? t.state : 'Disabled')}</span></td>
              <td style="white-space:nowrap;">${t.next_run_iso ? fmtDate(t.next_run_iso) : '—'}</td>
              <td class="mono">${esc(fmtTaskResult(t.last_result))}</td>
            </tr>`).join('') || '<tr><td colspan="4" style="text-align:center;color:var(--ink-3);padding:18px;">Scheduled task info unavailable.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <details class="collapsible">
        <summary><span>Technical logs (collapsed by default)</span><span class="pill neutral">Tail</span></summary>
        <div class="log-box" style="margin-top:10px;">${esc((STATE.recent_logs || []).join('\n') || 'No log lines recorded yet.')}</div>
      </details>
    </div>`;
}

/* ── View 5: Settings (Buffer, Independent Pause Controls, Schedule, IG, AI, Remote, Health) ── */
function renderSettings() {
  const { active } = computeNotifications();
  const nCount = active.filter(a => a.level === 'error' || a.level === 'warn').length;
  const cfg = STATE.buffer_config || { enabled: false, target_days: 3, replenish_threshold: 2, generation_paused: false };
  const buf = STATE.buffer_status || {};
  const ai = buf.ai_status || {};
  const ra = STATE.remote_access || {};
  const tabBar = `
    <div class="filters" style="margin-bottom:14px;">
      <div class="seg">
        <button class="${SETTINGS_TAB==='controls'?'active':''}" onclick="SETTINGS_TAB='controls';renderCurrentView();">Buffer & Controls</button>
        <button class="${SETTINGS_TAB==='notifications'?'active':''}" onclick="SETTINGS_TAB='notifications';renderCurrentView();">Notifications${nCount?` (${nCount})`:''}</button>
        <button class="${SETTINGS_TAB==='health'?'active':''}" onclick="SETTINGS_TAB='health';renderCurrentView();">System Health</button>
      </div>
    </div>`;

  if (SETTINGS_TAB === 'notifications') return tabBar + renderNotifications();
  if (SETTINGS_TAB === 'health') return tabBar + renderHealth();

  return tabBar + `
    <div class="grid-2" style="margin-bottom:14px;">
      <div class="card">
        <div class="card-title">Content Buffer</div>
        <div class="card-sub" style="margin:4px 0 12px;">Keep upcoming complete days ready ahead of time. Buffer replenishment starts disabled until you turn it on.</div>
        <div style="display:flex;flex-direction:column;gap:10px;">
          <label style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;background:var(--surface-soft);border:1px solid var(--border);border-radius:10px;cursor:pointer;">
            <span style="font-weight:800;font-size:13px;">Enable rolling buffer mode</span>
            <input type="checkbox" ${cfg.enabled?'checked':''} onchange="postAction('set_buffer_config',{enabled:this.checked})" style="width:18px;height:18px;accent-color:var(--emerald);"/>
          </label>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
            <span style="font-weight:700;font-size:13px;">Buffer target</span>
            <select class="input" onchange="postAction('set_buffer_config',{target_days:Number(this.value)})">
              ${[[1,'Daily generation only'],[3,'3-day buffer (recommended)'],[5,'5-day buffer'],[7,'7-day buffer']].map(([v,l]) => `<option value="${v}" ${Number(cfg.target_days)===v?'selected':''}>${l}</option>`).join('')}
            </select>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
            <span style="font-weight:700;font-size:13px;">Replenish below</span>
            <select class="input" onchange="postAction('set_buffer_config',{replenish_threshold:Number(this.value)})">
              ${Array.from({length:Number(cfg.target_days)+1},(_,i)=>i).map(v => `<option value="${v}" ${Number(cfg.replenish_threshold)===v?'selected':''}>${v} ready day${v===1?'':'s'}</option>`).join('')}
            </select>
          </div>
          <div class="buf-actions" style="padding-top:4px;">
            <button class="btn btn-sm" onclick="confirmAndStartBatch('days_3')">Generate 3 days</button>
            <button class="btn btn-sm" onclick="confirmAndStartBatch('days_7')">Generate 7 days</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Independent Pause Controls</div>
        <div class="card-sub" style="margin:4px 0 12px;">Pausing <strong>generation</strong> does <strong>not</strong> stop approved scheduled publishing.</div>
        <div style="display:flex;flex-direction:column;gap:10px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 12px;background:var(--surface-soft);border:1px solid var(--border);border-radius:10px;flex-wrap:wrap;">
            <div>
              <strong>Content generation: ${cfg.generation_paused ? 'Paused' : 'Active'}</strong>
              <div class="card-sub">Stops creating new drafts & batches only</div>
            </div>
            <button class="btn btn-sm ${cfg.generation_paused?'btn-primary':'btn-amber'}" onclick="postAction('${cfg.generation_paused?'resume_generation':'pause_generation'}',{})">${cfg.generation_paused?'Resume':'Pause'}</button>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 12px;background:var(--surface-soft);border:1px solid var(--border);border-radius:10px;flex-wrap:wrap;">
            <div>
              <strong>Scheduled publishing: ${STATE.paused ? 'Paused' : 'Active'}</strong>
              <div class="card-sub">Stops posting to @mochiteaches</div>
            </div>
            <button class="btn btn-sm ${STATE.paused?'btn-primary':'btn-danger'}" onclick="togglePause()">${STATE.paused?'Resume':'Pause'}</button>
          </div>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-title">Instagram, AI & Remote Access</div>
        <div style="display:flex;flex-direction:column;gap:9px;margin-top:10px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:12.5px;">
            <span><strong>Instagram:</strong> @mochiteaches · Last sync ${STATE.last_ig_sync_at ? fmtDate(STATE.last_ig_sync_at) : '—'}</span>
            <button class="btn btn-sm" id="btn-sync-ig" onclick="syncInstagram()">${ICONS.globe}Sync</button>
          </div>
          <div style="font-size:12.5px;color:var(--ink-2);">
            <strong>AI availability:</strong> ${ai.in_cooldown ? `Cooldown until ${fmtDate(ai.cooldown_until)} <button class="link-btn" onclick="postAction('clear_ai_cooldown',{})">Clear</button>` : 'Available (remaining quota not exposed by provider)'}
          </div>
          <div style="font-size:12.5px;color:var(--ink-2);">
            <strong>Remote access:</strong> ${ra.url ? `<span class="pill approved">Private HTTPS</span> <span class="mono">${esc(ra.url)}</span>` : 'Localhost only'}
          </div>
          <div style="font-size:12.5px;color:var(--ink-2);">
            <strong>Backups:</strong> Latest ${esc(STATE.last_backup_date || '—')} (${(STATE.health_details||{}).backup_count || 0} snapshot${((STATE.health_details||{}).backup_count||0)===1?'':'s'})
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Daily Publishing Schedule (IST)</div>
        <div class="card-sub" style="margin:4px 0 10px;">Unchanged — existing tasks consume approved packs automatically.</div>
        <div class="coming-row"><span><strong>09:00</strong> · Question Story</span><span class="pill orange" style="font-size:10px;">Manual sticker</span></div>
        <div class="coming-row"><span><strong>13:00</strong> · Carousel</span><span class="pill neutral" style="font-size:10px;">Automatic</span></div>
        <div class="coming-row"><span><strong>19:30</strong> · Reel</span><span class="pill neutral" style="font-size:10px;">Automatic</span></div>
        <div class="coming-row"><span><strong>21:00</strong> · Answer Story</span><span class="pill neutral" style="font-size:10px;">After Q-Story</span></div>
        <div class="coming-row"><span><strong>22:00</strong> · Analytics</span><span class="pill neutral" style="font-size:10px;">Read-only</span></div>
      </div>
    </div>`;
}

function renderCurrentView() {
  if (!STATE) return;
  updateTopChrome();
  const root = document.getElementById('view-root');
  switch (CURRENT_VIEW) {
    case 'overview':  root.innerHTML = renderOverview(); break;
    case 'library':   root.innerHTML = renderLibrary(); break;
    case 'calendar':  root.innerHTML = renderCalendar(); break;
    case 'analytics': root.innerHTML = renderAnalytics(); break;
    case 'settings':  root.innerHTML = renderSettings(); break;
    default:          root.innerHTML = renderOverview(); break;
  }
  updateCountdown();
}

initChrome();
// Support optional ?view= and ?date= deep-links (including legacy health/notifications/history routes)
const __params = new URLSearchParams(window.location.search);
const __initView = __params.get('view');
if (__initView === 'health') {
  CURRENT_VIEW = 'settings'; SETTINGS_TAB = 'health';
} else if (__initView === 'notifications') {
  CURRENT_VIEW = 'settings'; SETTINGS_TAB = 'notifications';
} else if (__initView === 'history') {
  CURRENT_VIEW = 'library';
} else if (__initView && NAV_META[__initView]) {
  CURRENT_VIEW = __initView;
}
for (const btn of document.querySelectorAll('#sb-nav .nav-item')) {
  btn.classList.toggle('active', btn.dataset.view === CURRENT_VIEW);
}
const __initDate = __params.get('date');
if (__initDate && /^\d{4}-\d{2}-\d{2}$/.test(__initDate)) {
  SELECTED_DATE = __initDate;
  SELECTED_CAL_DATE = __initDate;
}
loadState(false);
// Fast-poll every 2.5s while a publish job is running, 5s for generation, polite 60s otherwise
setInterval(() => {
  if (document.hidden || document.querySelector('.modal-backdrop.open')) return;
  const pubJob = STATE && STATE.publish_job;
  if (pubJob && pubJob.status === 'running' && !pubJob.stale) loadState(false);
}, 2500);
setInterval(() => {
  if (document.hidden || document.querySelector('.modal-backdrop.open')) return;
  const job = STATE && STATE.buffer_status && STATE.buffer_status.active_job;
  if (job && job.status === 'running' && !job.stale) loadState(false);
}, 5000);
setInterval(() => { if (!document.hidden && !document.querySelector('.modal-backdrop.open')) loadState(false); }, 60000);
</script>
</body>
</html>"""
