#!/usr/bin/env python3
"""MochiTeaches Studio V3 — Calendar-First, Mobile-First Frontend.

Reuses 100% of existing backend APIs (/api/state, /api/action, /media/,
/character-media/, /assets/) with zero duplicate databases and zero weakening
of approval, QC, lock, CSRF, or publishing safeguards.

Previous frontend (`studio_ui.py`) remains preserved at `/?ui=legacy`.
"""

from __future__ import annotations

import json


def render_studio_v3_html(csrf_token: str) -> str:
    tok_js = json.dumps(csrf_token)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<title>MochiTeaches Studio</title>
<style>
  @font-face {{ font-family:"Fredoka"; src:url("/assets/fonts/fredoka-latin-700-normal.woff2") format("woff2"); font-weight:700; font-display:swap; }}
  @font-face {{ font-family:"Nunito"; src:url("/assets/fonts/nunito-latin-700-normal.woff2") format("woff2"); font-weight:700; font-display:swap; }}
  @font-face {{ font-family:"Nunito"; src:url("/assets/fonts/nunito-latin-800-normal.woff2") format("woff2"); font-weight:800; font-display:swap; }}
  @font-face {{ font-family:"Klee One"; src:url("/assets/fonts/klee-one-japanese-600-normal.woff2") format("woff2"); font-weight:600; font-display:swap; unicode-range:U+3000-9FFF,U+FF00-FFEF; }}

  :root {{
    --bg:#F7F3E9; --card:#FFFFFF; --soft:#F2ECE0; --line:#E5DEC9;
    --navy:#1E2E3F; --ink:#22303F; --muted:#5C6C7D;
    --green:#2F6B55; --green-bg:#E6F2EC;
    --purple:#5D4A8A; --purple-bg:#EFEBF8;
    --blue:#2B5E8C; --blue-bg:#E7F0F9;
    --amber:#9B5D00; --amber-bg:#FFF2D6;
    --red:#B33426; --red-bg:#FBEAE7;
    --gray:#5D6770; --gray-bg:#EEF0F2;
    --r-card:16px; --r-sm:10px; --shadow:0 1px 3px rgba(30,46,63,.06), 0 4px 16px rgba(30,46,63,.04);
  }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:100%; max-width:100%; overflow-x:hidden; background:var(--bg); color:var(--ink); font-family:"Nunito",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; -webkit-font-smoothing:antialiased; }}
  .jp {{ font-family:"Klee One","Yu Gothic UI","Meiryo",serif; font-weight:600; }}
  button,select,input,textarea {{ font:inherit; color:inherit; }}
  button {{ cursor:pointer; background:none; border:none; }}
  button:disabled {{ opacity:.48; cursor:not-allowed; }}
  :focus-visible {{ outline:2.5px solid var(--green); outline-offset:2px; }}

  /* Shell layout */
  .app {{ display:grid; grid-template-columns:224px minmax(0,1fr); min-height:100vh; width:100%; max-width:100%; }}
  .sidebar {{ position:sticky; top:0; height:100vh; background:#FFFDFA; border-right:1px solid var(--line); padding:18px 14px; display:flex; flex-direction:column; gap:18px; }}
  .brand {{ display:flex; align-items:center; gap:10px; padding:4px 6px; }}
  .brand-ava {{ width:38px; height:38px; border-radius:12px; background:var(--soft); border:1px solid var(--line); object-fit:cover; flex-shrink:0; }}
  .brand-name {{ font-family:"Fredoka",sans-serif; font-size:17px; color:var(--navy); line-height:1.1; }}
  .brand-sub {{ font-size:11.5px; color:var(--muted); }}
  .nav {{ display:flex; flex-direction:column; gap:4px; }}
  .nav-btn {{ display:flex; align-items:center; gap:10px; padding:11px 12px; border-radius:12px; font-weight:800; font-size:14px; color:var(--muted); text-align:left; min-height:44px; transition:background .15s,color .15s; }}
  .nav-btn:hover {{ background:var(--soft); color:var(--navy); }}
  .nav-btn.active {{ background:var(--green-bg); color:var(--green); }}
  .side-foot {{ margin-top:auto; padding:10px; background:var(--soft); border-radius:12px; font-size:11.5px; color:var(--muted); line-height:1.45; }}
  .side-foot strong {{ color:var(--navy); }}

  .main {{ min-width:0; width:100%; padding:18px 24px 96px; }}
  .topbar {{ display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:14px; flex-wrap:wrap; }}
  .topbar-brand {{ display:none; align-items:center; gap:8px; }}
  .page-title {{ font-family:"Fredoka",sans-serif; font-size:21px; color:var(--navy); line-height:1.15; }}
  .page-sub {{ font-size:12.5px; color:var(--muted); }}
  .top-right {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .clock {{ font-size:12px; font-weight:800; color:var(--muted); padding:6px 10px; background:var(--card); border:1px solid var(--line); border-radius:999px; white-space:nowrap; }}

  /* Buttons & Pills */
  .btn {{ display:inline-flex; align-items:center; justify-content:center; gap:6px; padding:9px 14px; border-radius:10px; border:1px solid var(--line); background:var(--card); color:var(--navy); font-weight:800; font-size:13px; min-height:40px; white-space:nowrap; transition:background .14s,border-color .14s,transform .08s; }}
  .btn:hover:not(:disabled) {{ background:var(--soft); border-color:#CFC5AA; }}
  .btn:active:not(:disabled) {{ transform:scale(.98); }}
  .btn-sm {{ padding:6px 11px; font-size:12.5px; min-height:36px; border-radius:9px; }}
  .btn-primary {{ background:var(--green); border-color:var(--green); color:#fff; }}
  .btn-primary:hover:not(:disabled) {{ background:#265845; border-color:#265845; }}
  .btn-danger {{ color:var(--red); border-color:#E7BDB7; background:#FFF8F7; }}
  .btn-danger:hover:not(:disabled) {{ background:var(--red-bg); }}
  .btn-subtle {{ background:var(--soft); border-color:transparent; }}

  .pill {{ display:inline-flex; align-items:center; gap:5px; padding:3px 9px; border-radius:999px; font-size:11.5px; font-weight:800; line-height:1.25; white-space:nowrap; }}
  .pill.green {{ background:var(--green-bg); color:var(--green); }}
  .pill.purple {{ background:var(--purple-bg); color:var(--purple); }}
  .pill.blue {{ background:var(--blue-bg); color:var(--blue); }}
  .pill.amber {{ background:var(--amber-bg); color:var(--amber); }}
  .pill.red {{ background:var(--red-bg); color:var(--red); }}
  .pill.gray {{ background:var(--gray-bg); color:var(--gray); }}

  .card {{ background:var(--card); border:1px solid var(--line); border-radius:var(--r-card); box-shadow:var(--shadow); padding:15px; min-width:0; max-width:100%; }}
  .banner {{ border-radius:14px; padding:11px 14px; margin-bottom:12px; display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; font-size:13px; border:1px solid var(--line); background:var(--card); }}
  .banner.warn {{ background:var(--amber-bg); border-color:#E8C984; color:#6D4200; }}
  .banner.info {{ background:var(--blue-bg); border-color:#B6CFE6; color:#1E4569; }}
  .banner.ok {{ background:var(--green-bg); border-color:#B5D6C7; color:#1E4F3D; }}
  .banner.err {{ background:var(--red-bg); border-color:#E5B8B1; color:#7E2218; }}

  /* Calendar Controls & Strip */
  .cal-bar {{ display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:10px; }}
  .chip-row {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; min-width:0; }}
  .chip {{ padding:7px 12px; border-radius:999px; border:1px solid var(--line); background:var(--card); font-size:12.5px; font-weight:800; color:var(--muted); min-height:36px; white-space:nowrap; }}
  .chip.active {{ background:var(--navy); border-color:var(--navy); color:#fff; }}

  .date-strip {{ display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:6px; margin-bottom:12px; }}
  .day-tile {{ display:flex; flex-direction:column; align-items:center; gap:3px; padding:9px 4px; border-radius:13px; border:1.5px solid var(--line); background:var(--card); min-width:0; min-height:68px; text-align:center; transition:border-color .14s,background .14s; }}
  .day-tile:hover {{ border-color:#C7BCA0; }}
  .day-tile.sel {{ border-color:var(--green); background:#F1F8F5; box-shadow:0 0 0 2px rgba(47,107,85,.14); }}
  .day-tile.today .dt-num {{ color:var(--green); }}
  .dt-dow {{ font-size:10.5px; font-weight:800; color:var(--muted); text-transform:uppercase; }}
  .dt-num {{ font-family:"Fredoka",sans-serif; font-size:17px; color:var(--navy); line-height:1.1; }}
  .dt-dot {{ width:7px; height:7px; border-radius:50%; background:#BCC4CC; }}
  .dt-dot.green {{ background:var(--green); }} .dt-dot.purple {{ background:var(--purple); }}
  .dt-dot.blue {{ background:var(--blue); }} .dt-dot.amber {{ background:#D28600; }}
  .dt-dot.red {{ background:var(--red); }} .dt-dot.dark {{ background:#1B4736; }}
  .dt-lbl {{ font-size:9.5px; font-weight:800; color:var(--muted); line-height:1.1; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}

  /* Monthly grid */
  .month-wrap {{ margin-bottom:14px; }}
  .month-hdr {{ display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px; }}
  .month-grid {{ display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:4px; }}
  .m-dow {{ text-align:center; font-size:10.5px; font-weight:800; color:var(--muted); padding-bottom:4px; }}
  .m-cell {{ border:1px solid var(--line); border-radius:10px; min-height:54px; padding:5px 4px; display:flex; flex-direction:column; align-items:center; gap:3px; background:var(--card); min-width:0; }}
  .m-cell.empty {{ border-color:transparent; background:transparent; min-height:0; }}
  .m-cell.sel {{ border:2px solid var(--green); background:#F1F8F5; }}
  .m-cell.today .m-num {{ color:var(--green); font-weight:900; }}
  .m-num {{ font-size:12.5px; font-weight:800; color:var(--navy); }}
  .m-tag {{ font-size:9px; font-weight:800; padding:1px 4px; border-radius:4px; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}

  /* Calendar main split on desktop */
  .cal-layout {{ display:grid; grid-template-columns:minmax(0,1fr) 310px; gap:16px; align-items:start; }}
  .day-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; margin-bottom:12px; }}
  .day-title {{ font-family:"Fredoka",sans-serif; font-size:20px; color:var(--navy); }}
  .day-meta {{ display:flex; gap:8px; flex-wrap:wrap; font-size:12.5px; color:var(--muted); margin-top:4px; }}
  .day-actions {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}

  /* Content cards */
  .slot-list {{ display:flex; flex-direction:column; gap:10px; }}
  .slot-card {{ background:var(--card); border:1px solid var(--line); border-radius:15px; box-shadow:var(--shadow); overflow:hidden; min-width:0; }}
  .slot-card.missing {{ background:#FCFBF7; border-style:dashed; }}
  .slot-head {{ width:100%; padding:11px 13px; display:flex; align-items:center; gap:11px; text-align:left; min-width:0; }}
  .slot-head:hover {{ background:#FAF7F0; }}
  .thumb {{ width:50px; height:66px; border-radius:9px; object-fit:cover; background:var(--soft); border:1px solid var(--line); flex-shrink:0; }}
  .thumb-ph {{ width:50px; height:66px; border-radius:9px; background:var(--soft); border:1px dashed #CBC1A8; display:flex; align-items:center; justify-content:center; font-size:10px; font-weight:800; color:var(--muted); flex-shrink:0; text-align:center; padding:2px; }}
  .slot-info {{ flex:1 1 auto; min-width:0; }}
  .slot-top {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; font-size:11.5px; font-weight:800; color:var(--muted); }}
  .slot-title {{ font-size:14.5px; font-weight:800; color:var(--navy); line-height:1.25; margin-top:2px; overflow-wrap:anywhere; }}
  .slot-sub {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:5px; }}
  .slot-right {{ display:flex; flex-direction:column; align-items:flex-end; gap:5px; flex-shrink:0; }}
  .chev {{ font-size:11px; font-weight:800; color:var(--green); }}

  .slot-body {{ border-top:1px solid var(--line); padding:13px; background:#FFFEFC; display:grid; gap:12px; }}
  .body-grid {{ display:grid; grid-template-columns:minmax(0,260px) minmax(0,1fr); gap:14px; align-items:start; }}
  .media-box {{ background:var(--soft); border:1px solid var(--line); border-radius:12px; overflow:hidden; position:relative; }}
  .media-box video {{ display:block; width:100%; max-height:420px; background:#19232E; }}
  .media-box img {{ display:block; width:100%; max-height:420px; object-fit:contain; cursor:zoom-in; }}
  .slide-nav {{ display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 10px; background:#fff; border-top:1px solid var(--line); font-size:12.5px; font-weight:800; color:var(--navy); }}
  .cap-box {{ background:var(--soft); border:1px solid var(--line); border-radius:11px; padding:10px 12px; font-size:13px; line-height:1.48; white-space:pre-wrap; overflow-wrap:anywhere; color:var(--ink); }}
  .cap-clamp {{ display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }}
  .action-row {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; }}
  .meta-line {{ font-size:12px; color:var(--muted); overflow-wrap:anywhere; line-height:1.45; }}

  /* Character compact card */
  .char-cta {{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; padding:12px 14px; background:linear-gradient(135deg,#FFFDFA,#F3EFE4); border:1px solid var(--line); border-radius:14px; margin-bottom:12px; }}
  .char-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; margin-top:12px; }}

  /* Analytics */
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(145px,1fr)); gap:10px; margin-bottom:14px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:13px 14px; }}
  .kpi-lbl {{ font-size:11.5px; font-weight:800; color:var(--muted); }}
  .kpi-val {{ font-family:"Fredoka",sans-serif; font-size:24px; color:var(--navy); margin-top:4px; }}
  .kpi-note {{ font-size:11px; color:var(--muted); margin-top:2px; }}
  .table-wrap {{ overflow-x:auto; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th,td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ font-size:11.5px; color:var(--muted); text-transform:uppercase; font-weight:800; }}

  /* Settings collapsible */
  details.set-sec {{ background:var(--card); border:1px solid var(--line); border-radius:15px; margin-bottom:10px; overflow:hidden; }}
  details.set-sec > summary {{ padding:14px 16px; cursor:pointer; font-weight:800; font-size:14.5px; color:var(--navy); display:flex; align-items:center; justify-content:space-between; list-style:none; min-height:48px; }}
  details.set-sec > summary::-webkit-details-marker {{ display:none; }}
  .set-body {{ border-top:1px solid var(--line); padding:14px 16px; display:grid; gap:10px; font-size:13px; }}
  .kv-row {{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; padding:8px 10px; background:var(--soft); border-radius:10px; }}
  .log-box {{ background:#1D2833; color:#E3ECF4; font-family:ui-monospace,Consolas,monospace; font-size:11.5px; padding:12px; border-radius:10px; max-height:240px; overflow:auto; white-space:pre-wrap; overflow-wrap:anywhere; }}

  /* Modals */
  .modal-bg {{ position:fixed; inset:0; background:rgba(24,36,48,.52); display:none; align-items:center; justify-content:center; padding:14px; z-index:200; }}
  .modal-bg.open {{ display:flex; }}
  .modal {{ width:min(520px,100%); max-height:90vh; overflow-y:auto; background:#fff; border-radius:18px; border:1px solid var(--line); box-shadow:0 20px 50px rgba(0,0,0,.22); padding:18px; display:grid; gap:12px; }}
  .modal-title {{ font-family:"Fredoka",sans-serif; font-size:19px; color:var(--navy); }}
  .modal-foot {{ display:flex; justify-content:flex-end; gap:8px; flex-wrap:wrap; padding-top:6px; border-top:1px solid var(--line); }}
  textarea.edit-ta, input.edit-in {{ width:100%; border:1.5px solid var(--line); border-radius:11px; padding:10px 12px; font-size:13.5px; line-height:1.45; background:#FFFEFC; }}
  textarea.edit-ta:focus, input.edit-in:focus {{ border-color:var(--green); outline:none; }}

  .zoom-bg {{ position:fixed; inset:0; background:rgba(12,18,24,.92); display:none; align-items:center; justify-content:center; z-index:260; padding:16px; }}
  .zoom-bg.open {{ display:flex; }}
  .zoom-bg img {{ max-width:100%; max-height:92vh; border-radius:12px; object-fit:contain; }}

  /* Mobile bottom nav & toast */
  .bottom-nav {{ display:none; position:fixed; bottom:0; left:0; right:0; background:#FFFDFA; border-top:1px solid var(--line); padding:6px 10px calc(6px + env(safe-area-inset-bottom)); z-index:120; justify-content:space-around; }}
  .bnav-btn {{ flex:1; display:flex; flex-direction:column; align-items:center; gap:2px; padding:6px 4px; border-radius:10px; font-size:11.5px; font-weight:800; color:var(--muted); min-height:46px; justify-content:center; }}
  .bnav-btn.active {{ color:var(--green); background:var(--green-bg); }}
  .toast {{ position:fixed; bottom:74px; left:50%; transform:translateX(-50%); background:var(--navy); color:#fff; padding:10px 16px; border-radius:999px; font-size:13px; font-weight:700; z-index:300; max-width:min(92vw,460px); text-align:center; display:none; box-shadow:0 8px 24px rgba(0,0,0,.22); }}
  .toast.show {{ display:block; }} .toast.err {{ background:var(--red); }} .toast.ok {{ background:var(--green); }}

  /* Responsive breakpoints */
  @media (max-width:1100px) {{
    .cal-layout {{ grid-template-columns:minmax(0,1fr); }}
    .side-month {{ display:none; }}
  }}
  @media (max-width:860px) {{
    .app {{ grid-template-columns:minmax(0,1fr); }}
    .sidebar {{ display:none; }}
    .desktop-hdr {{ display:none !important; }}
    .topbar-brand {{ display:flex; }}
    .bottom-nav {{ display:flex; }}
    .main {{ padding:12px 12px 88px; }}
    .body-grid {{ grid-template-columns:minmax(0,1fr); }}
  }}
  @media (max-width:480px) {{
    .day-tile {{ min-height:60px; padding:7px 2px; }}
    .dt-num {{ font-size:15px; }}
    .dt-lbl {{ font-size:8.5px; }}
    .slot-head {{ padding:10px; gap:9px; }}
    .thumb,.thumb-ph {{ width:44px; height:58px; }}
    .slot-title {{ font-size:13.5px; }}
    .btn {{ padding:8px 11px; font-size:12.5px; }}
    .m-cell {{ min-height:44px; padding:4px 2px; }}
    .m-tag {{ display:none; }}
    .chip {{ padding:6px 10px; font-size:12px; }}
    .char-grid {{ grid-template-columns:minmax(0,1fr); }}
  }}
</style>
</head>
<body>
<div class="app">
  <aside class="sidebar" aria-label="Primary navigation">
    <div class="brand">
      <img class="brand-ava" src="/assets/mascot/happy.png" alt="Mochi" onerror="this.style.display='none'"/>
      <div><div class="brand-name">MochiTeaches</div><div class="brand-sub">Studio V3 · @mochiteaches</div></div>
    </div>
    <nav class="nav">
      <button class="nav-btn" id="nav-calendar" onclick="goView('calendar')">Calendar</button>
      <button class="nav-btn" id="nav-analytics" onclick="goView('analytics')">Analytics</button>
      <button class="nav-btn" id="nav-settings" onclick="goView('settings')">Settings</button>
    </nav>
    <div class="side-foot">
      <div><strong>Timezone:</strong> Asia/Kolkata (IST)</div>
      <div id="side-status" style="margin-top:4px;">Loading…</div>
      <div style="margin-top:8px;"><a href="/?ui=legacy" style="color:var(--green);font-weight:800;text-decoration:none;">Open Previous UI →</a></div>
    </div>
  </aside>

  <main class="main">
    <header class="topbar">
      <div class="topbar-brand">
        <img class="brand-ava" style="width:32px;height:32px;border-radius:10px;" src="/assets/mascot/happy.png" alt="Mochi" onerror="this.style.display='none'"/>
        <div><div class="page-title" id="top-title">Calendar</div><div class="page-sub" id="top-sub">Review &amp; approve by date (IST)</div></div>
      </div>
      <div class="desktop-hdr" style="display:flex;flex-direction:column;">
        <div class="page-title" id="top-title-d">Calendar</div>
        <div class="page-sub" id="top-sub-d">Select a date to review your daily Japanese lessons (IST)</div>
      </div>
      <div class="top-right">
        <span class="clock" id="ist-clock">--:-- IST</span>
        <button class="btn btn-sm" onclick="refreshState(false)" aria-label="Refresh">Refresh</button>
      </div>
    </header>

    <div id="global-banners"></div>
    <div id="view-root"><div class="card" style="text-align:center;color:var(--muted);padding:34px;">Loading MochiTeaches Studio…</div></div>
  </main>
</div>

<nav class="bottom-nav" aria-label="Mobile navigation">
  <button class="bnav-btn" id="bnav-calendar" onclick="goView('calendar')">Calendar</button>
  <button class="bnav-btn" id="bnav-analytics" onclick="goView('analytics')">Analytics</button>
  <button class="bnav-btn" id="bnav-settings" onclick="goView('settings')">Settings</button>
</nav>

<div id="modal-bg" class="modal-bg" role="dialog" aria-modal="true" onclick="if(event.target===this)closeModal()">
  <div class="modal" id="modal-content"></div>
</div>
<div id="zoom-bg" class="zoom-bg" onclick="this.classList.remove('open')"><img id="zoom-img" alt="Fullscreen preview"/></div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>

<script>
const TOKEN = {tok_js};
let STATE = null;
let VIEW = 'calendar';
let SEL_DATE = '';
let MONTH_Y = 2026;
let MONTH_M = 11; // 0-indexed (Dec = 11)
let SHOW_MONTH_MOBILE = false;
let SHOW_CHAR_PANEL = false;
let CHAR_PANEL_ONLY_REF = false;
let EXPANDED = {{}};
let CAP_FULL = {{}};
let SLIDE_IDX = {{}};
let CHAR_EDIT = {{}};
let ANA_FILTER = 'all';
let POLL_TIMER = null;
let BUSY_ACTION = false;
let NET_ERR = null;

function esc(s) {{
  return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}}
function toast(msg, kind = '') {{
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show' + (kind ? ' ' + kind : '');
  clearTimeout(window.__tTimer);
  window.__tTimer = setTimeout(() => el.classList.remove('show'), 3600);
}}
function updateClock() {{
  try {{
    const s = new Intl.DateTimeFormat('en-GB', {{ timeZone:'Asia/Kolkata', hour:'2-digit', minute:'2-digit', hour12:false }}).format(new Date());
    document.getElementById('ist-clock').textContent = s + ' IST';
  }} catch (_) {{}}
}}
updateClock();
setInterval(updateClock, 15000);

function friendlyError(raw) {{
  const s = String(raw || '');
  if (/failed to fetch|networkerror/i.test(s)) return 'Connection lost — check Wi-Fi or Tailscale, then tap Refresh.';
  if (/busy|already running/i.test(s)) return 'Another task is currently running. Wait a moment and try again.';
  if (/csrf|token/i.test(s)) return 'Session expired — refresh the page and try again.';
  return s || 'Something went wrong. No changes were assumed.';
}}
async function apiPost(action, payload) {{
  if (BUSY_ACTION) {{ toast('Please wait for the current action…'); return null; }}
  BUSY_ACTION = true;
  try {{
    const r = await fetch('/api/action', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json', 'X-Mochi-Token': TOKEN }},
      body: JSON.stringify(Object.assign({{ action }}, payload || {{}})),
    }});
    let data = {{}};
    try {{ data = await r.json(); }} catch (_) {{}}
    if (!r.ok || data.error) {{
      toast(friendlyError(data.error || ('Server error (' + r.status + ')')), 'err');
      return null;
    }}
    if (data.message) toast(data.message, 'ok');
    await refreshState(true);
    return data;
  }} catch (err) {{
    toast(friendlyError(err.message), 'err');
    return null;
  }} finally {{
    BUSY_ACTION = false;
  }}
}}
async function copyText(txt, label) {{
  try {{
    await navigator.clipboard.writeText(String(txt || ''));
    toast((label || 'Copied') + ' to clipboard', 'ok');
  }} catch (_) {{
    const ta = document.createElement('textarea');
    ta.value = String(txt || '');
    document.body.appendChild(ta); ta.select();
    try {{ document.execCommand('copy'); toast((label || 'Copied') + ' to clipboard', 'ok'); }}
    catch (__) {{ toast('Copy blocked by browser — select text manually.', 'err'); }}
    ta.remove();
  }}
}}
function stopAllMedia() {{
  document.querySelectorAll('video').forEach(v => {{ try {{ v.pause(); }} catch (_) {{}} }});
}}
document.addEventListener('play', e => {{
  if (e.target && e.target.tagName === 'VIDEO') {{
    document.querySelectorAll('video').forEach(v => {{ if (v !== e.target) try {{ v.pause(); }} catch (_) {{}} }});
  }}
}}, true);
document.addEventListener('keydown', e => {{
  if (e.key === 'Escape') {{ closeModal(); document.getElementById('zoom-bg').classList.remove('open'); }}
}});

function openZoom(url) {{
  if (!url) return;
  document.getElementById('zoom-img').src = url;
  document.getElementById('zoom-bg').classList.add('open');
}}
function openModal(htmlStr) {{
  document.getElementById('modal-content').innerHTML = htmlStr;
  document.getElementById('modal-bg').classList.add('open');
}}
function closeModal() {{
  document.getElementById('modal-bg').classList.remove('open');
}}

function syncUrl() {{
  const p = new URLSearchParams(window.location.search);
  p.set('view', VIEW);
  if (VIEW === 'calendar' && SEL_DATE) p.set('date', SEL_DATE);
  else p.delete('date');
  window.history.replaceState(null, '', '?' + p.toString());
}}
function goView(v) {{
  stopAllMedia();
  VIEW = v;
  syncUrl();
  renderAll();
  window.scrollTo({{ top: 0, behavior: 'instant' }});
}}
function selectDate(ds) {{
  if (!/^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(ds)) return;
  stopAllMedia();
  SEL_DATE = ds;
  const parts = ds.split('-').map(Number);
  MONTH_Y = parts[0]; MONTH_M = parts[1] - 1;
  SHOW_CHAR_PANEL = false;
  syncUrl();
  renderAll();
}}
function addDays(ds, n) {{
  const [y,m,d] = ds.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m-1, d + n));
  return dt.toISOString().slice(0, 10);
}}
function fmtFullDate(ds) {{
  const [y,m,d] = ds.split('-').map(Number);
  return new Intl.DateTimeFormat('en-GB', {{ timeZone:'UTC', weekday:'long', day:'numeric', month:'long' }}).format(new Date(Date.UTC(y,m-1,d)));
}}
function fmtDow(ds) {{
  const [y,m,d] = ds.split('-').map(Number);
  return new Intl.DateTimeFormat('en-GB', {{ timeZone:'UTC', weekday:'short' }}).format(new Date(Date.UTC(y,m-1,d)));
}}
function fmtTime12(hm) {{
  if (!hm || !hm.includes(':')) return hm || '—';
  const [h,m] = hm.split(':').map(Number);
  const ap = h >= 12 ? 'PM' : 'AM';
  const h12 = ((h + 11) % 12) + 1;
  return `${{h12}}:${{String(m).padStart(2,'0')}} ${{ap}}`;
}}
function fmtTsIST(iso) {{
  if (!iso || !String(iso).includes('T')) return '—';
  try {{
    return new Intl.DateTimeFormat('en-GB', {{ timeZone:'Asia/Kolkata', day:'numeric', month:'short', hour:'2-digit', minute:'2-digit', hour12:false }}).format(new Date(iso)) + ' IST';
  }} catch (_) {{ return String(iso); }}
}}

/* ── Derive clean merged slots per date (actual scheduled date, never collapsed by source EP!) ── */
function getMergedDay(ds) {{
  const packs = (STATE.packs || []).filter(p => p.scheduled_date === ds);
  const bySlotId = {{}};
  let qConfirmed = false;
  for (const p of packs) {{
    if (p.paired_question_confirmed) qConfirmed = true;
    for (const s of (p.slots || [])) {{
      if (s.retired) continue;
      if (s.slot_id === '01_Story_0900' && s.published_confirmed) qConfirmed = true;
      const enriched = Object.assign({{}}, s, {{ pack_id: p.pack_id, pack_date: p.scheduled_date, paired_q: Boolean(p.paired_question_confirmed) }});
      // Prefer supplemental pack for the same slot_id (e.g., Dec 23 EP006 Reel & EP005 Stories)
      if (!bySlotId[s.slot_id] || p.supplemental || (!bySlotId[s.slot_id].published_confirmed && s.published_confirmed)) {{
        bySlotId[s.slot_id] = enriched;
      }}
    }}
  }}
  const pol = STATE.content_policy || {{}};
  const polEff = ((pol.content_strategy || {{}}).effective_date) || '9999-12-31';
  const underPolicy = ds >= polEff;
  const heldSlots = [];
  for (const s of Object.values(bySlotId)) {{
    if (underPolicy && s.held_by_policy) heldSlots.push(s);
  }}
  const slots = Object.values(bySlotId).filter(s => !(underPolicy && s.held_by_policy)).sort((a, b) => {{
    const ta = String(a.scheduled_time_ist || '99:99');
    const tb = String(b.scheduled_time_ist || '99:99');
    if (ta !== tb) return ta.localeCompare(tb);
    return String(a.slot_id || '').localeCompare(String(b.slot_id || ''));
  }});
  const dowIdx = new Date(ds + 'T00:00:00Z').getUTCDay(); // 0=Sun, 6=Sat
  const weekendRevType = underPolicy ? (dowIdx === 6 ? 'character_revision' : (dowIdx === 0 ? 'beginner_n5_quiz' : null)) : null;
  const hasWeeklyCarousel = slots.some(s => s.content_type === 'carousel' && s.is_weekly_revision);
  const cs = STATE.character_series || {{}};
  const crItems = ((STATE.character_review || {{}}).items || []);
  const hasCharSlot = slots.some(s => s.slot_id === '05_Character_Reel_1030');
  const regSlots = slots.filter(s => s.slot_id !== '05_Character_Reel_1030');
  const charRealSlot = slots.find(s => s.slot_id === '05_Character_Reel_1030') || null;
  const charPreview = (!cs.enabled && !hasCharSlot)
    ? (crItems.find(it => !it.is_reference && it.proposed_date === ds) || null)
    : null;
  if (charPreview) {{
    slots.push(charPreviewToSlot(charPreview));
    slots.sort((a, b) => {{
      const ta = String(a.scheduled_time_ist || '99:99');
      const tb = String(b.scheduled_time_ist || '99:99');
      if (ta !== tb) return ta.localeCompare(tb);
      return String(a.slot_id || '').localeCompare(String(b.slot_id || ''));
    }});
  }}
  const prodSlots = slots.filter(s => !s.is_char_preview);
  const actDate = String(cs.activation_date || '9999-12-31');
  const charExpected = !!cs.enabled && ds >= actDate;
  const expectedCount = underPolicy ? (weekendRevType ? 3 : 2) : (charExpected ? 5 : 4);

  let approved = 0, pending = 0, published = 0, failed = 0, verify = 0;
  for (const s of prodSlots) {{
    if (s.published_confirmed) published++;
    else if (s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) verify++;
    else if (s.last_publish_status === 'failed' || s.approval_status === 'rejected' || (s.content_type === 'reel' && s.audio_qc_ok === false)) failed++;
    else if (s.approval_status === 'approved') approved++;
    else pending++;
  }}

  const bufJob = (STATE.buffer_status || {{}}).active_job;
  const isGenNow = bufJob && bufJob.status === 'running' && !bufJob.stale &&
    ((bufJob.remaining_dates || []).includes(ds) || (bufJob.requested_dates || []).includes(ds));
  const pubJob = STATE.publish_job || {{}};
  const isPubNow = pubJob.status === 'running' && pubJob.pack_id && packs.some(p => p.pack_id === pubJob.pack_id);

  let status = 'Missing', tone = 'gray', shortLbl = 'Missing';
  if (isPubNow) {{ status = 'Publishing'; tone = 'blue'; shortLbl = 'Pub…'; }}
  else if (isGenNow) {{ status = 'Generating'; tone = 'blue'; shortLbl = 'Gen…'; }}
  else if (failed > 0 || verify > 0) {{ status = 'Needs attention'; tone = 'red'; shortLbl = 'Attn'; }}
  else if (prodSlots.length === 0) {{ status = 'Missing'; tone = 'gray'; shortLbl = 'Empty'; }}
  else if (published === prodSlots.length) {{ status = 'Published'; tone = 'dark'; shortLbl = 'Live'; }}
  else if (approved + published === prodSlots.length && prodSlots.length >= (underPolicy ? 2 : 4) && (!charExpected || hasCharSlot) && (!underPolicy || !weekendRevType || hasWeeklyCarousel)) {{ status = 'Approved'; tone = 'green'; shortLbl = 'Ready'; }}
  else if (approved + published > 0 && pending > 0) {{ status = 'Partially approved'; tone = 'blue'; shortLbl = `${{approved+published}}/${{prodSlots.length}}`; }}
  else if (pending > 0) {{ status = 'Pending review'; tone = 'purple'; shortLbl = 'Review'; }}
  else if (approved + published > 0) {{ status = 'Partially approved'; tone = 'blue'; shortLbl = `${{approved+published}}/${{expectedCount}}`; }}

  return {{ ds, slots, regSlots, prodSlots, heldSlots, underPolicy, weekendRevType, hasWeeklyCarousel, expectedCount, hasCharSlot, charRealSlot, charPreview, charExpected, qConfirmed, approved, pending, published, failed, verify, status, tone, shortLbl, charEnabled: !!cs.enabled }};
}}

function charScriptLabel(st) {{
  const s = String(st || '').toLowerCase();
  if (s === 'hiragana') return 'Hiragana';
  if (s === 'katakana') return 'Katakana';
  if (s === 'kanji') return 'Kanji';
  return st || 'Character';
}}
function charPreviewToSlot(it) {{
  const sc = charScriptLabel(it.script_type);
  const ex = it.example_word ? (it.example_word + (it.example_meaning ? ' (' + it.example_meaning + ')' : '')) : '';
  const title = `Learn ${{sc}} ${{it.character}}${{ex ? ' — ' + ex : ''}}`;
  const media = [];
  if (it.cover_url) media.push({{ name: 'cover.png', url: it.cover_url, is_video: false, exists: true }});
  if (it.mp4_url) media.push({{ name: 'upload_ready.mp4', url: it.mp4_url, is_video: true, exists: true }});
  return {{
    is_char_preview: true,
    pack_id: 'char_preview|' + it.folder,
    pack_date: it.proposed_date || '',
    slot_id: '05_Character_Reel_1030',
    slot_key: '',
    content_type: 'reel',
    scheduled_time_ist: it.proposed_time_ist || '10:30',
    display_title: title,
    episode_id: '',
    duration_s: it.duration_s || null,
    caption: it.caption || '',
    pinned_comment: it.pinned_comment || '',
    media,
    audio_qc_ok: !!it.audio_qc_passed,
    audio_qc_message: (it.human_review_flags || []).join(' · '),
    approval_status: it.approval_status === 'approved' ? 'approved' : (it.approval_status === 'rejected' ? 'rejected' : 'pending_approval'),
    published_confirmed: false,
    publish_now_eligible: false,
    character_meta: it,
  }};
}}

function friendlySlotType(s) {{
  if (s.slot_id === '05_Character_Reel_1030') return 'Character Reel';
  if (s.content_type === 'reel') return 'Regular Reel';
  if (s.content_type === 'carousel') return 'Carousel';
  if (s.slot_id === '01_Story_0900') return 'Question Story';
  if (s.slot_id === '04_Story_2100') return 'Answer Story';
  return 'Story';
}}
function friendlySlotTitle(s) {{
  if (s.content_type === 'story' && s.story_info && s.story_info.question) {{
    const q = String(s.story_info.question).trim();
    if (s.slot_id === '04_Story_2100' && !/^answer:/i.test(q)) return 'Answer: ' + q;
    return q;
  }}
  const t = String(s.display_title || s.episode_title || '').trim();
  if (t && !t.startsWith('car_') && !t.startsWith('st_')) return t;
  if (s.story_info && s.story_info.question) return s.story_info.question;
  return friendlySlotType(s) + (s.episode_id ? ' · ' + s.episode_id : '');
}}
function slotStateBadge(s, day) {{
  if (s.is_char_preview) {{
    const it = s.character_meta || {{}};
    if (it.approval_status === 'approved') return ['Approved (preview)', 'green'];
    if (it.approval_status === 'rejected') return ['Rejected', 'red'];
    if ((it.human_review_required || !it.audio_qc_passed) && !it.pronunciation_confirmed) return ['Ear check needed', 'amber'];
    return ['Pending review', 'purple'];
  }}
  if (s.published_confirmed) return ['Published', 'green'];
  if (s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) return ['Needs verification', 'red'];
  if (s.last_publish_status === 'failed') return ['Publish failed', 'red'];
  if (s.content_type === 'reel' && s.audio_qc_ok === false) return ['QC failed', 'red'];
  if (s.requires_human_pronunciation_review && !s.pronunciation_confirmed) return ['Ear check needed', 'amber'];
  if (s.approval_status === 'rejected') return ['Rejected', 'red'];
  if (s.slot_id === '04_Story_2100' && !(day.qConfirmed || s.paired_q)) return ['Waiting for Q-Story', 'amber'];
  if (s.approval_status === 'approved') return [s.slot_id === '01_Story_0900' ? 'Manual post' : 'Scheduled', 'green'];
  return ['Pending review', 'purple'];
}}

/* ── Global persistent job banners ── */
function renderBanners() {{
  const parts = [];
  if (NET_ERR) parts.push(`<div class="banner err"><span>${{esc(NET_ERR)}}</span><button class="btn btn-sm" onclick="refreshState(false)">Retry</button></div>`);
  if (STATE.paused) parts.push(`<div class="banner warn"><span><strong>Publishing paused:</strong> ${{esc(STATE.pause_reason || 'Paused by user')}}</span><button class="btn btn-sm" onclick="apiPost('resume',{{}})">Resume</button></div>`);
  const bj = (STATE.buffer_status || {{}}).active_job;
  if (bj && bj.status === 'running' && !bj.stale) {{
    const req = (bj.requested_dates || []).length;
    const done = (bj.completed_dates || []).length;
    const cur = (bj.remaining_dates || [])[0] || '';
    parts.push(`<div class="banner info"><span><strong>Generating day ${{Math.min(done+1,req||1)}} of ${{req||1}}</strong>${{cur ? ' · ' + esc(fmtFullDate(cur)) : ''}}${{bj.stage ? ' · ' + esc(bj.stage.replace(/_/g,' ')) : ''}}</span><span class="pill blue">Running</span></div>`);
  }} else if (bj && bj.status === 'interrupted') {{
    parts.push(`<div class="banner err"><span><strong>Generation interrupted:</strong> ${{esc((bj.errors||[])[0] || bj.last_error_type || 'Check Settings → System Health')}}</span><button class="btn btn-sm" onclick="goView('settings')">Details</button></div>`);
  }}
  const pj = STATE.publish_job;
  if (pj && pj.status === 'running') {{
    parts.push(`<div class="banner info"><span><strong>Publishing now:</strong> ${{esc(pj.slot_label || pj.slot_id || '')}}…</span><span class="pill blue">Working</span></div>`);
  }} else if (pj && pj.status === 'published') {{
    parts.push(`<div class="banner ok"><span>Published ${{esc(pj.slot_label || pj.slot_id || '')}}${{pj.published_at_ist ? ' · ' + fmtTsIST(pj.published_at_ist) : ''}}</span><div style="display:flex;gap:6px;">${{pj.permalink ? `<a class="btn btn-sm btn-primary" href="${{esc(pj.permalink)}}" target="_blank" rel="noopener">View on Instagram</a>` : ''}}<button class="btn btn-sm" onclick="apiPost('dismiss_publish_job',{{}})">Dismiss</button></div></div>`);
  }} else if (pj && pj.status === 'failed') {{
    parts.push(`<div class="banner err"><span><strong>Publish failed:</strong> ${{esc(pj.error || 'Check Instagram before retrying.')}}</span><button class="btn btn-sm" onclick="apiPost('dismiss_publish_job',{{}})">Dismiss</button></div>`);
  }}
  const crj = (STATE.character_review || {{}}).regen_job;
  if (crj && crj.status === 'running') {{
    parts.push(`<div class="banner info"><span><strong>Regenerating Character preview:</strong> ${{esc(crj.folder || '')}} (~2 min)…</span><span class="pill blue">Running</span></div>`);
  }}
  return parts.join('');
}}

/* ── Calendar View ── */
function renderMonthCard() {{
  const first = new Date(Date.UTC(MONTH_Y, MONTH_M, 1));
  const lastDay = new Date(Date.UTC(MONTH_Y, MONTH_M + 1, 0)).getUTCDate();
  const lead = (first.getUTCDay() + 6) % 7; // Monday first
  const monthName = new Intl.DateTimeFormat('en-GB', {{ timeZone:'UTC', month:'long', year:'numeric' }}).format(first);
  const cells = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d => `<div class="m-dow">${{d}}</div>`);
  for (let i = 0; i < lead; i++) cells.push('<div class="m-cell empty"></div>');
  for (let dayNum = 1; dayNum <= lastDay; dayNum++) {{
    const ds = `${{MONTH_Y}}-${{String(MONTH_M+1).padStart(2,'0')}}-${{String(dayNum).padStart(2,'0')}}`;
    const dObj = getMergedDay(ds);
    const isSel = ds === SEL_DATE;
    const isToday = ds === STATE.today_ist;
    const tagBg = dObj.tone==='green'||dObj.tone==='dark'?'var(--green-bg)':(dObj.tone==='purple'?'var(--purple-bg)':(dObj.tone==='blue'?'var(--blue-bg)':(dObj.tone==='red'?'var(--red-bg)':'var(--gray-bg)')));
    const tagFg = dObj.tone==='green'||dObj.tone==='dark'?'var(--green)':(dObj.tone==='purple'?'var(--purple)':(dObj.tone==='blue'?'var(--blue)':(dObj.tone==='red'?'var(--red)':'var(--gray)')));
    cells.push(`<button class="m-cell ${{isSel?'sel':''}} ${{isToday?'today':''}}" onclick="selectDate('${{ds}}')" aria-label="${{ds}} ${{dObj.status}}">
      <span class="m-num">${{dayNum}}</span>
      <span class="dt-dot ${{dObj.tone}}"></span>
      ${{dObj.status !== 'Missing' ? `<span class="m-tag" style="background:${{tagBg}};color:${{tagFg}};">${{esc(dObj.shortLbl)}}</span>` : ''}}
    </button>`);
  }}
  return `<div class="card month-wrap">
    <div class="month-hdr">
      <button class="btn btn-sm" onclick="shiftMonth(-1)" aria-label="Previous month">‹</button>
      <strong style="font-size:14px;color:var(--navy);">${{esc(monthName)}}</strong>
      <button class="btn btn-sm" onclick="shiftMonth(1)" aria-label="Next month">›</button>
    </div>
    <div class="month-grid">${{cells.join('')}}</div>
  </div>`;
}}
function shiftMonth(delta) {{
  MONTH_M += delta;
  if (MONTH_M < 0) {{ MONTH_M = 11; MONTH_Y--; }}
  if (MONTH_M > 11) {{ MONTH_M = 0; MONTH_Y++; }}
  renderAll();
}}

function renderSlotCard(s, day) {{
  const key = s.pack_id + '|' + s.slot_id;
  const open = !!EXPANDED[key];
  const [stLabel, stTone] = slotStateBadge(s, day);
  const typeLbl = friendlySlotType(s);
  const titleLbl = friendlySlotTitle(s);
  const imgs = (s.media || []).filter(m => !m.is_video && m.exists);
  const vid = (s.media || []).find(m => m.is_video && m.exists);
  const cover = imgs.find(m => /cover/i.test(m.name)) || imgs[0] || null;
  const slides = s.content_type === 'carousel' ? imgs : [];
  const cap = String(s.caption || '').trim();
  const hashCount = (cap.match(/#\\w+/g) || []).length;
  const capExp = !!CAP_FULL[key];

  let mediaHtml = '';
  if (open) {{
    if (vid) {{
      mediaHtml = `<div class="media-box"><video controls preload="none" playsinline poster="${{esc(cover ? cover.url : '')}}"><source src="${{esc(vid.url)}}" type="video/mp4"/></video>${{s.duration_s ? `<div class="slide-nav"><span>Reel video · ${{Math.round(s.duration_s)}}s</span><a href="${{esc(vid.url)}}" download style="color:var(--green);text-decoration:none;">Download</a></div>` : ''}}</div>`;
    }} else if (slides.length) {{
      const idx = Math.max(0, Math.min(slides.length - 1, SLIDE_IDX[key] || 0));
      const cur = slides[idx];
      mediaHtml = `<div class="media-box"><img src="${{esc(cur.url)}}" alt="Slide ${{idx+1}}" onclick="openZoom('${{esc(cur.url)}}')"/><div class="slide-nav"><button class="btn btn-sm" ${{idx===0?'disabled':''}} onclick="SLIDE_IDX['${{key}}']=${{idx-1}};renderAll()">‹ Prev</button><span>${{idx+1}} / ${{slides.length}}</span><button class="btn btn-sm" ${{idx>=slides.length-1?'disabled':''}} onclick="SLIDE_IDX['${{key}}']=${{idx+1}};renderAll()">Next ›</button></div></div>`;
    }} else if (cover) {{
      mediaHtml = `<div class="media-box"><img src="${{esc(cover.url)}}" alt="${{esc(titleLbl)}}" onclick="openZoom('${{esc(cover.url)}}')"/><div class="slide-nav"><span>Story image</span><a href="${{esc(cover.url)}}" download style="color:var(--green);text-decoration:none;">Download image</a></div></div>`;
    }}
  }}

  const stInfo = s.story_info || {{}};
  const storyHelper = (s.slot_id === '01_Story_0900') ? `
    <div class="meta-line" style="background:var(--amber-bg);padding:9px 11px;border-radius:10px;color:#6E4200;">
      <strong>Manual native sticker required:</strong> Upload the image in Instagram, add the <strong>${{esc(stInfo.sticker_type || 'Quiz/Poll')}}</strong> sticker, then tap <em>Confirm posted</em>.
      ${{stInfo.question ? `<div style="margin-top:5px;"><strong>Q:</strong> ${{esc(stInfo.question)}} ${{stInfo.options ? `<br/><strong>Options:</strong> ${{esc(stInfo.options)}}` : ''}}</div>` : ''}}
      ${{stInfo.question ? `<div style="margin-top:6px;"><button class="btn btn-sm" onclick='copyText(${{JSON.stringify((stInfo.question||"") + (stInfo.options?"\\n"+stInfo.options:""))}}, "Question & options")'>Copy question &amp; options</button></div>` : ''}}
    </div>` : '';

  const actions = [];
    const isRef = !!s.is_char_preview;
    const isRealChar = !isRef && (s.slot_id === '05_Character_Reel_1030' || s.series_id === 'character_daily');
    const cm = s.character_meta || {{}};
    const needsCharEar = isRef && (cm.human_review_required || !cm.audio_qc_passed);
    const needsRealCharEar = isRealChar && !s.published_confirmed && (s.requires_human_pronunciation_review || s.audio_qc_ok === false);
    if (isRef) {{
      actions.push(`<button class="btn btn-sm btn-primary" ${{cm.can_approve?'':'disabled title="'+esc(cm.approve_blocked_reason||'')+'"'}} onclick="apiPost('char_approve',{{folder:'${{esc(cm.folder)}}'}})">Approve</button>`);
      actions.push(`<button class="btn btn-sm btn-danger" onclick="apiPost('char_reject',{{folder:'${{esc(cm.folder)}}'}})">Reject</button>`);
      actions.push(`<button class="btn btn-sm" onclick="openCharCaptionModal('${{esc(cm.folder)}}')">Edit caption</button>`);
      actions.push(`<button class="btn btn-sm" onclick="confirmCharRegen('${{esc(cm.folder)}}','${{esc(cm.character)}}')">Regenerate</button>`);
    }} else if (s.published_confirmed) {{
      if (s.permalink) actions.push(`<a class="btn btn-sm btn-primary" href="${{esc(s.permalink)}}" target="_blank" rel="noopener">View on Instagram</a>`);
      actions.push(`<span class="meta-line">Read-only · Published ${{fmtTsIST(s.published_at_ist)}}</span>`);
    }} else {{
      if (s.slot_id === '01_Story_0900' && s.approval_status === 'approved') {{
        actions.push(`<button class="btn btn-sm btn-primary" onclick="apiPost('confirm_story_posted',{{pack_id:'${{esc(s.pack_id)}}',slot_id:'${{esc(s.slot_id)}}'}})">Confirm posted</button>`);
      }}
      const blockedByEar = isRealChar && s.requires_human_pronunciation_review && !s.pronunciation_confirmed;
      if (s.approval_status !== 'approved' && s.last_publish_status !== 'uncertain_manual_check_required' && !(s.content_type==='reel' && s.audio_qc_ok===false)) {{
        actions.push(`<button class="btn btn-sm btn-primary" ${{blockedByEar?'disabled title="Confirm pronunciation review first"':''}} onclick="apiPost('approve_slot',{{pack_id:'${{esc(s.pack_id)}}',slot_id:'${{esc(s.slot_id)}}'}})">Approve</button>`);
      }}
      if (s.publish_now_eligible && s.slot_id !== '01_Story_0900') {{
        actions.push(`<button class="btn btn-sm btn-subtle" onclick="openPublishNowModal('${{esc(s.pack_id)}}','${{esc(s.slot_id)}}')">Post now</button>`);
      }}
      if (s.approval_status !== 'rejected') {{
        actions.push(`<button class="btn btn-sm btn-danger" onclick="apiPost('reject_slot',{{pack_id:'${{esc(s.pack_id)}}',slot_id:'${{esc(s.slot_id)}}'}})">Reject</button>`);
      }}
      if (s.content_type !== 'story' || cap) {{
        actions.push(`<button class="btn btn-sm" onclick="openCaptionModal('${{esc(s.pack_id)}}','${{esc(s.slot_id)}}')">Edit caption</button>`);
      }}
      if (s.approval_status === 'pending_approval' || s.approval_status === 'rejected' || s.last_publish_status === 'failed') {{
        actions.push(`<button class="btn btn-sm" onclick="confirmRegenPack('${{esc(s.pack_id)}}')">Regenerate</button>`);
      }}
    }}

  const qcChip = isRef
    ? `<span class="pill ${{cm.audio_qc_passed?'green':'red'}}">${{cm.audio_qc_passed?'Audio QC Pass':'Audio QC Flag'}}</span><span class="pill ${{cm.video_qc_passed&&cm.overflow_issues===0?'green':'red'}}">${{cm.video_qc_passed&&cm.overflow_issues===0?'Video OK':'Video check'}}</span>`
    : (isRealChar
      ? `<span class="pill ${{s.audio_qc_ok?'green':'red'}}">${{s.audio_qc_ok?'Audio QC Pass':'Audio QC Flag'}}</span>${{s.video_qc_passed!=null?`<span class="pill ${{s.video_qc_passed&&!(s.overflow_issues>0)?'green':'red'}}">${{s.video_qc_passed&&!(s.overflow_issues>0)?'Video OK':'Video check'}}</span>`:''}}`
      : (s.content_type === 'reel'
        ? `<span class="pill ${{s.audio_qc_ok?'green':'red'}}">${{s.audio_qc_ok?'QC Pass':'QC Flag'}}</span>`
        : ''));
  const charMetaRow = isRef
    ? `<span class="pill gray">Preview — not scheduled</span><span class="meta-line" style="font-weight:700;"><span class="jp">${{esc(cm.character)}}</span> · ${{esc(charScriptLabel(cm.script_type))}}</span>`
    : (isRealChar
      ? `<span class="meta-line" style="font-weight:700;">${{esc(s.episode_id||'')}}${{s.character?` · <span class="jp">${{esc(s.character)}}</span>`:''}}${{s.script_type?` · ${{esc(charScriptLabel(s.script_type))}}`:''}}</span>`
      : '');
  const charDetailBlock = isRef ? `
    <div class="meta-line" style="background:var(--soft);padding:8px 10px;border-radius:10px;">
      <strong>Preview — not scheduled.</strong> Proposed 10:30 AM IST slot for <strong>${{esc(cm.proposed_date||'')}}</strong> · Series disabled (no CH number allocated, nothing queued).
      <div style="margin-top:4px;"><strong>Reading:</strong> ${{esc(cm.reading_display)}} · <strong>Strokes:</strong> ${{cm.stroke_count||'?'}} · <strong>Word:</strong> ${{esc(cm.example_word)}} (${{esc(cm.example_meaning)}})</div>
      ${{cm.origin_badge ? `<div><strong>Note:</strong> ${{esc(cm.origin_badge)}}${{cm.pronunciation_note?' · '+esc(cm.pronunciation_note):''}}</div>` : ''}}
    </div>
    ${{(cm.human_review_flags||[]).length ? `<div class="banner warn" style="margin:0;padding:8px 10px;font-size:12px;"><span>Ear check: ${{esc(cm.human_review_flags.join(' · '))}}</span></div>` : ''}}
    ${{needsCharEar ? `<label style="display:flex;align-items:flex-start;gap:8px;font-size:12.5px;background:var(--soft);padding:8px 10px;border-radius:10px;cursor:pointer;">
      <input type="checkbox" ${{cm.pronunciation_confirmed?'checked':''}} onchange="apiPost('char_confirm_pronunciation',{{folder:'${{esc(cm.folder)}}',confirmed:this.checked}})" style="width:18px;height:18px;flex-shrink:0;margin-top:2px;"/>
      <span>I listened &amp; confirm Japanese pronunciation is accurate</span>
    </label>` : ''}}` : (isRealChar ? `
    <div class="meta-line" style="background:var(--soft);padding:8px 10px;border-radius:10px;">
      <strong>Reading:</strong> ${{esc(s.reading_display||'—')}} · <strong>Strokes:</strong> ${{s.stroke_count||'?'}} · <strong>Word:</strong> ${{esc(s.example_word||'—')}}${{s.example_meaning?` (${{esc(s.example_meaning)}})`:''}}
      ${{s.origin_badge ? `<div><strong>Note:</strong> ${{esc(s.origin_badge)}}${{s.pronunciation_note?' · '+esc(s.pronunciation_note):''}}</div>` : ''}}
    </div>
    ${{(s.human_review_flags||[]).length ? `<div class="banner warn" style="margin:0;padding:8px 10px;font-size:12px;"><span>Ear check: ${{esc(s.human_review_flags.join(' · '))}}</span></div>` : ''}}
    ${{needsRealCharEar ? `<label style="display:flex;align-items:flex-start;gap:8px;font-size:12.5px;background:var(--soft);padding:8px 10px;border-radius:10px;cursor:pointer;">
      <input type="checkbox" ${{s.pronunciation_confirmed?'checked':''}} onchange="apiPost('char_confirm_pronunciation_slot',{{pack_id:'${{esc(s.pack_id)}}',slot_id:'${{esc(s.slot_id)}}',confirmed:this.checked}})" style="width:18px;height:18px;flex-shrink:0;margin-top:2px;"/>
      <span>I listened &amp; confirm Japanese pronunciation is accurate</span>
    </label>` : ''}}` : '');

  return `<article class="slot-card">
    <button class="slot-head" onclick="EXPANDED['${{key}}']=!EXPANDED['${{key}}'];stopAllMedia();renderAll();" aria-expanded="${{open}}">
      ${{cover ? `<img class="thumb" src="${{esc(cover.url)}}" alt="${{esc(typeLbl)}}"/>` : `<div class="thumb-ph">${{esc(typeLbl.slice(0,5))}}</div>`}}
      <div class="slot-info">
        <div class="slot-top"><span>${{fmtTime12(s.scheduled_time_ist)}} IST${{isRef?' (proposed)':''}}</span><span>·</span><span>${{esc(typeLbl)}}</span></div>
        <div class="slot-title">${{esc(titleLbl)}}</div>
        <div class="slot-sub">
          ${{charMetaRow}}
          ${{!isRef && !isRealChar && s.episode_id ? `<span style="font-size:11.5px;font-weight:700;color:var(--muted);">${{esc(s.episode_id)}}${{s.content_type==='carousel'?' · Revision':''}}</span>` : ''}}
          ${{qcChip}}
        </div>
      </div>
      <div class="slot-right">
        <span class="pill ${{stTone}}">${{esc(stLabel)}}</span>
        <span class="chev">${{open ? 'Hide ▲' : 'Review ▼'}}</span>
      </div>
    </button>
    ${{open ? `<div class="slot-body">
      <div class="body-grid">
        <div>${{mediaHtml || '<div class="meta-line">Preview unavailable</div>'}}</div>
        <div style="display:grid;gap:10px;min-width:0;">
          ${{charDetailBlock}}
          ${{!isRef && s.last_publish_error ? `<div class="banner err" style="margin:0;"><span>${{esc(s.last_publish_error)}}</span></div>` : ''}}
          ${{!isRef && s.last_publish_status==='uncertain_manual_check_required' ? `<div class="banner warn" style="margin:0;"><span>Outcome uncertain — verify live on Instagram before retrying.</span></div>` : ''}}
          ${{!isRef && s.content_type==='reel' && s.audio_qc_message && !s.audio_qc_ok ? `<div class="banner err" style="margin:0;"><span>Audio QC: ${{esc(s.audio_qc_message)}}</span></div>` : ''}}
          ${{storyHelper}}
          ${{cap ? `<div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:5px;flex-wrap:wrap;">
              <strong style="font-size:12.5px;color:var(--navy);">Caption ${{hashCount ? `· ${{hashCount}} hashtags` : ''}}</strong>
              <button class="btn btn-sm" onclick='copyText(${{JSON.stringify(cap)}}, "Caption")'>Copy caption</button>
            </div>
            <div class="cap-box ${{capExp?'':'cap-clamp'}}">${{esc(cap)}}</div>
            ${{cap.length > 140 ? `<button class="btn btn-sm" style="margin-top:4px;border:none;padding:2px 4px;color:var(--green);" onclick="CAP_FULL['${{key}}']=!CAP_FULL['${{key}}'];renderAll();">${{capExp?'Show less':'Read full caption'}}</button>` : ''}}
          </div>` : ''}}
          ${{s.pinned_comment ? `<div class="meta-line"><strong>Pinned comment:</strong> ${{esc(s.pinned_comment)}}</div>` : ''}}
          <div class="action-row">${{actions.join('')}}</div>
        </div>
      </div>
    </div>` : ''}}
  </article>`;
}}

function renderCharReviewPanel() {{
  const cr = STATE.character_review || {{ items: [] }};
  const allItems = cr.items || [];
  const items = CHAR_PANEL_ONLY_REF ? allItems.filter(it => it.is_reference) : allItems;
  if (!items.length) return `<div class="card" style="margin-bottom:14px;">No Character Series previews found.</div>`;
  const cards = items.map(it => {{
    const f = it.folder;
    const isRef = !!it.is_reference;
    const needsEar = it.human_review_required || !it.audio_qc_passed;
    const stTone = isRef ? 'blue' : (it.approval_status === 'approved' ? 'green' : (it.approval_status === 'rejected' ? 'red' : 'purple'));
    const stLbl = isRef ? 'Reference only' : (it.approval_status === 'approved' ? 'Approved (preview)' : (it.approval_status === 'rejected' ? 'Rejected' : 'Pending review'));
    return `<div class="card" style="display:grid;gap:10px;${{isRef?'border-style:dashed;border-color:var(--blue);':''}}">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:10px;">
          <span class="jp" style="font-size:28px;color:var(--navy);line-height:1;">${{esc(it.character)}}</span>
          <div><strong style="font-size:14px;">${{esc(it.header_pill)}}</strong><div class="meta-line">${{esc(it.reading_display)}} · ${{it.stroke_count||'?'}} strokes</div></div>
        </div>
        <span class="pill ${{stTone}}">${{stLbl}}</span>
      </div>
      <div class="media-box"><video controls preload="none" playsinline poster="${{esc(it.cover_url||'')}}"><source src="${{esc(it.mp4_url||'')}}" type="video/mp4"/></video></div>
      <div class="meta-line"><strong>Word:</strong> ${{esc(it.example_word)}} (${{esc(it.example_meaning)}})${{it.proposed_date ? ` · <strong>Proposed:</strong> <button style="color:var(--green);font-weight:800;text-decoration:underline;" onclick="selectDate('${{esc(it.proposed_date)}}')">${{esc(it.proposed_date)}}</button>` : ''}}<br/><strong>Note:</strong> ${{esc(it.origin_badge)}} · ${{esc(it.pronunciation_note)}}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <span class="pill ${{it.audio_qc_passed?'green':'red'}}">${{it.audio_qc_passed?'Audio QC Pass':'Audio QC Flag'}}</span>
        <span class="pill ${{it.video_qc_passed&&it.overflow_issues===0?'green':'red'}}">${{it.video_qc_passed&&it.overflow_issues===0?'Video OK':'Video check'}}</span>
      </div>
      ${{(it.human_review_flags||[]).length ? `<div class="banner warn" style="margin:0;padding:7px 10px;font-size:12px;"><span>Ear check: ${{esc(it.human_review_flags.join(' · '))}}</span></div>` : ''}}
      ${{needsEar ? `<label style="display:flex;align-items:flex-start;gap:8px;font-size:12.5px;background:var(--soft);padding:8px 10px;border-radius:10px;cursor:pointer;">
        <input type="checkbox" ${{it.pronunciation_confirmed?'checked':''}} onchange="apiPost('char_confirm_pronunciation',{{folder:'${{esc(f)}}',confirmed:this.checked}})" style="width:18px;height:18px;flex-shrink:0;margin-top:2px;"/>
        <span>I listened &amp; confirm Japanese pronunciation is accurate</span>
      </label>` : ''}}
      <div class="action-row">
        ${{isRef ? '' : `<button class="btn btn-sm btn-primary" ${{it.can_approve?'':'disabled title="'+esc(it.approve_blocked_reason||'')+'"'}} onclick="apiPost('char_approve',{{folder:'${{esc(f)}}'}})">Approve</button>`}}
        <button class="btn btn-sm btn-danger" onclick="apiPost('char_reject',{{folder:'${{esc(f)}}'}})">Reject</button>
        <button class="btn btn-sm" onclick="openCharCaptionModal('${{esc(f)}}')">Edit caption</button>
        <button class="btn btn-sm" onclick="confirmCharRegen('${{esc(f)}}','${{esc(it.character)}}')">Regenerate</button>
      </div>
    </div>`;
  }}).join('');
  return `<div class="card" style="margin-bottom:14px;">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
      <div>
        <strong style="font-size:15.5px;color:var(--navy);">${{CHAR_PANEL_ONLY_REF ? 'Reference Video — 山 (Kanji)' : 'Character Series Review (v2 Previews)'}}</strong>
        <div class="meta-line">${{CHAR_PANEL_ONLY_REF ? 'Reference-only benchmark — never part of the 7-day sequence or scheduled dates.' : `Independent preview approvals · character_series.enabled = false · Never schedules or publishes · ${{cr.approved_count||0}}/${{cr.sequence_count||7}} sequence approved`}}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-sm" onclick="CHAR_PANEL_ONLY_REF=!CHAR_PANEL_ONLY_REF;renderAll();">${{CHAR_PANEL_ONLY_REF?'Show all 7 + 山':'Only 山 reference'}}</button>
        <button class="btn btn-sm" onclick="stopAllMedia();SHOW_CHAR_PANEL=false;renderAll();">Close</button>
      </div>
    </div>
    <div class="char-grid">${{cards}}</div>
  </div>`;
}}

function renderCalendarView() {{
  const today = STATE.today_ist;
  const tomorrow = STATE.tomorrow_ist;
  const stripDates = [];
  for (let i = 0; i < 7; i++) stripDates.push(addDays(today, i));
  const stripHtml = stripDates.map(ds => {{
    const dObj = getMergedDay(ds);
    const num = Number(ds.slice(8, 10));
    return `<button class="day-tile ${{ds===SEL_DATE?'sel':''}} ${{ds===today?'today':''}}" onclick="selectDate('${{ds}}')" aria-label="${{ds}} ${{dObj.status}}">
      <span class="dt-dow">${{ds===today?'Today':fmtDow(ds)}}</span>
      <span class="dt-num">${{num}}</span>
      <span class="dt-dot ${{dObj.tone}}"></span>
      <span class="dt-lbl">${{esc(dObj.shortLbl)}}</span>
    </button>`;
  }}).join('');

  const day = getMergedDay(SEL_DATE);
  const eligibleApprove = day.prodSlots.filter(s => !s.published_confirmed && s.approval_status !== 'approved' && !(s.content_type==='reel' && s.audio_qc_ok===false) && !(s.requires_human_pronunciation_review && !s.pronunciation_confirmed) && s.last_publish_status !== 'uncertain_manual_check_required' && !s.sync_pending);
  const cr = STATE.character_review || {{}};
  const cs = STATE.character_series || {{}};

  // Build 7-day buffer coverage summary (tomorrow .. +7 days)
  const buf7 = [];
  for (let i = 1; i <= 7; i++) buf7.push(getMergedDay(addDays(today, i)));

  // Build chronological active slots + weekend planned revision Carousel placeholder (no Story/weekday Carousel clutter!)
  const slotCards = [];
  let wkInserted = false;
  for (const s of day.slots) {{
    if (day.weekendRevType && !day.hasWeeklyCarousel && !wkInserted && String(s.scheduled_time_ist || '') > '13:00') {{
      const wLbl = day.weekendRevType === 'character_revision' ? 'Saturday Character Revision Carousel' : 'Sunday Beginner/N5 Quiz Carousel';
      slotCards.push(`<div class="slot-card missing" style="padding:11px 13px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div class="slot-info">
          <div class="slot-top"><span>1:00 PM IST</span><span>·</span><span>Weekly Carousel</span><span class="pill blue">Planned</span></div>
          <div class="slot-title" style="font-size:13.5px;">${{wLbl}}</div>
          <div class="meta-line" style="margin-top:2px;">Built after Friday evening's confirmed published lessons (06:00 fallback).</div>
        </div>
      </div>`);
      wkInserted = true;
    }}
    slotCards.push(renderSlotCard(s, day));
  }}
  if (day.weekendRevType && !day.hasWeeklyCarousel && !wkInserted) {{
    const wLbl = day.weekendRevType === 'character_revision' ? 'Saturday Character Revision Carousel' : 'Sunday Beginner/N5 Quiz Carousel';
    slotCards.push(`<div class="slot-card missing" style="padding:11px 13px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
      <div class="slot-info">
        <div class="slot-top"><span>1:00 PM IST</span><span>·</span><span>Weekly Carousel</span><span class="pill blue">Planned</span></div>
        <div class="slot-title" style="font-size:13.5px;">${{wLbl}}</div>
        <div class="meta-line" style="margin-top:2px;">Awaiting confirmed published lessons from this week.</div>
      </div>
    </div>`);
  }}
  const reg7 = buf7.filter(d => d.prodSlots.some(s => s.slot_id === '03_Reel_1930')).length;
  const ch7 = buf7.filter(d => d.hasCharSlot).length;
  const app7 = buf7.filter(d => d.status === 'Approved' || d.status === 'Published').length;
  const curCov = STATE.curriculum_coverage || {{}};
  const chCov = curCov.characters || {{}};

  const regularEmptyPrompt = day.regSlots.length === 0 ? `
    <div class="card" style="text-align:center;padding:22px 16px;display:grid;gap:10px;justify-items:center;background:#FCFBF7;border-style:dashed;">
      <strong style="font-size:15px;color:var(--navy);">No regular 4-slot pack generated for ${{esc(fmtFullDate(SEL_DATE))}}</strong>
      <div class="meta-line">Existing approved dates will never be overwritten.</div>
      <div class="action-row" style="justify-content:center;">
        ${{SEL_DATE >= today ? `<button class="btn btn-primary" onclick="openGenModal('selected_date','${{SEL_DATE}}')">Generate this date</button>` : ''}}
        <button class="btn" onclick="openGenModal('days_7')">Fill 7-day buffer</button>
      </div>
    </div>` : '';
  const emptyState = slotCards.join('') + regularEmptyPrompt;

  return `
    <div class="cal-bar">
      <div class="chip-row">
        <button class="chip ${{SEL_DATE===today?'active':''}}" onclick="selectDate('${{today}}')">Today</button>
        <button class="chip ${{SEL_DATE===tomorrow?'active':''}}" onclick="selectDate('${{tomorrow}}')">Tomorrow</button>
        <button class="chip" onclick="selectDate(addDays('${{SEL_DATE}}',-1))" aria-label="Previous day">‹</button>
        <button class="chip" onclick="selectDate(addDays('${{SEL_DATE}}',1))" aria-label="Next day">›</button>
        <button class="chip ${{SHOW_MONTH_MOBILE?'active':''}}" onclick="SHOW_MONTH_MOBILE=!SHOW_MONTH_MOBILE;renderAll();">${{SHOW_MONTH_MOBILE?'Hide month':'Month'}}</button>
      </div>
      <div class="chip-row">
        <button class="btn btn-sm" onclick="openGenModal('fill_buffer')">Generate week…</button>
      </div>
    </div>

    <div class="date-strip">${{stripHtml}}</div>
    ${{SHOW_MONTH_MOBILE ? renderMonthCard() : ''}}

    <div class="char-cta">
      <div style="min-width:0;">
        <strong style="font-size:14px;color:var(--navy);">Beginner + N5 Active · 16 posts/week (2 daily Reels + Sat/Sun Carousels)</strong>
        <div class="meta-line">Next 7 days: Character <strong>${{ch7}}/7</strong> · Regular <strong>${{reg7}}/7</strong> · Fully approved <strong>${{app7}}/7</strong> · Hira <strong>${{chCov.hiragana_published||0}}/${{chCov.hiragana_total||46}}</strong> · Kata <strong>${{chCov.katakana_published||0}}/${{chCov.katakana_total||46}}</strong> · Kanji <strong>${{chCov.kanji_character_published||0}}/${{chCov.kanji_total||100}}</strong></div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-sm" onclick="stopAllMedia();if(SHOW_CHAR_PANEL&&CHAR_PANEL_ONLY_REF){{SHOW_CHAR_PANEL=false;}}else{{CHAR_PANEL_ONLY_REF=true;SHOW_CHAR_PANEL=true;}}renderAll();">${{(SHOW_CHAR_PANEL&&CHAR_PANEL_ONLY_REF)?'Hide 山 reference':'Reference: 山'}}</button>
      </div>
    </div>
    ${{SHOW_CHAR_PANEL ? renderCharReviewPanel() : ''}}

    <div class="cal-layout">
      <div>
        <div class="card" style="margin-bottom:12px;">
          <div class="day-head">
            <div style="min-width:0;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="day-title">${{esc(fmtFullDate(SEL_DATE))}}</span>
                <span class="pill ${{day.tone==='dark'?'green':day.tone}}">${{esc(day.status)}}</span>
              </div>
              <div class="day-meta">
                <span><strong>${{day.prodSlots.length}}</strong> content item${{day.prodSlots.length===1?'':'s'}}</span>
                <span>· Approved: <strong>${{day.approved}}</strong></span>
                <span>· Pending: <strong>${{day.pending}}</strong></span>
                ${{day.published ? `<span>· Published: <strong>${{day.published}}</strong></span>` : ''}}
                ${{!day.charEnabled && day.charPreview ? `<span>· Character Reel: <strong>Preview — not scheduled</strong></span>` : ''}}
              </div>
            </div>
            <div class="day-actions">
              ${{eligibleApprove.length ? `<button class="btn btn-primary" onclick="openApproveDateModal('${{SEL_DATE}}')">Approve date (${{eligibleApprove.length}})</button>` : ''}}
              ${{day.regSlots.length > 0 && day.regSlots.length < 4 && SEL_DATE >= today ? `<button class="btn btn-sm" onclick="openGenModal('selected_date','${{SEL_DATE}}')">Generate missing</button>` : ''}}
            </div>
          </div>
          <div class="slot-list">${{emptyState}}</div>
        </div>
      </div>
      <aside class="side-month">${{renderMonthCard()}}</aside>
    </div>`;
}}

/* ── Analytics View ── */
function fmtDurMs(ms) {{
  if (ms == null || isNaN(ms)) return '—';
  const s = Number(ms) / 1000;
  if (s >= 3600) return `${{(s / 3600).toFixed(1)}}h`;
  if (s >= 60) return `${{(s / 60).toFixed(1)}}m`;
  return `${{s.toFixed(1)}}s`;
}}
function fmtMetric(v) {{
  return v != null && v !== '' ? Number(v).toLocaleString('en-IN') : '—';
}}
function renderAnalyticsView() {{
  const an = STATE.analytics || {{}};
  const sum = an.summary || {{}};
  const fg = sum.follower_growth || {{}};
  const tot = sum.totals || {{}};
  const sc = sum.series_comparison || {{}};
  const charSt = sc.character_daily || {{ count: 0 }};
  const regSt = sc.regular || {{ count: 0 }};
  const topics = sum.topic_performance || [];
  const recs = sum.recommendations || [];
  const tok = STATE.token_status || {{}};
  const recon = STATE.reconciliation || {{}};
  const insightsOk = !!(sum.insights_permission_granted || an.insights_permission_granted);

  const reels = sum.reels || [];
  const carousels = sum.carousels || [];
  const allPosts = [...reels, ...carousels];
  const filtered = allPosts.filter(p => ANA_FILTER === 'all' || (ANA_FILTER === 'reel' && p.content_type === 'reel') || (ANA_FILTER === 'carousel' && p.content_type === 'carousel'));
  const latestFollowers = fg.latest != null ? fg.latest : an.followers_latest;
  const fgNote = fg.net_change != null ? `${{fg.net_change >= 0 ? '+' : ''}}${{fg.net_change}} since ${{esc(fg.since_date || '')}}` : '@mochiteaches';

  const tokWarn = ['expiring_soon','critical','expired'].includes(tok.expiration_warning_level)
    ? `<div class="banner ${{tok.expiration_warning_level==='expiring_soon'?'info':''}}" style="${{tok.expiration_warning_level!=='expiring_soon'?'background:#FDF0EE;border-color:#EBC3BC;color:#8F2D1E;':''}}"><span><strong>Meta token ${{esc(tok.expiration_warning_level.replace('_',' '))}}:</strong> ${{esc(tok.expiration_warning_message || 'Renew your token locally.')}}</span></div>`
    : '';

  const fgSeries = (fg.series || []);
  const fgMax = Math.max(1, ...fgSeries.map(x => Number(x.followers_count) || 0));
  const fgBlock = fgSeries.length
    ? `<div style="display:grid;gap:6px;margin-top:8px;">${{fgSeries.slice(-7).map(x => {{
        const pct = Math.max(8, Math.round(((Number(x.followers_count) || 0) / fgMax) * 100));
        return `<div style="display:grid;grid-template-columns:86px 1fr 48px;gap:8px;align-items:center;font-size:12px;">
          <span style="color:var(--muted);">${{esc(x.date_ist || '')}}</span>
          <div style="background:var(--soft);border-radius:999px;height:10px;overflow:hidden;"><div style="width:${{pct}}%;height:100%;background:var(--green);border-radius:999px;"></div></div>
          <strong style="text-align:right;color:var(--navy);">${{fmtMetric(x.followers_count)}}</strong>
        </div>`;
      }}).join('')}}</div>`
    : `<div class="meta-line" style="margin-top:6px;">Daily follower history starts recording after the next 22:00 IST analytics sync (real data only).</div>`;

  const seriesRow = (s) => `<tr>
    <td><strong>${{esc(s.label || '')}}</strong></td>
    <td>${{s.count || 0}}</td>
    <td>${{fmtMetric(s.avg_views)}}</td>
    <td>${{fmtMetric(s.avg_reach)}}</td>
    <td>${{fmtMetric(s.avg_saves)}}</td>
    <td>${{fmtMetric(s.avg_likes)}}</td>
    <td>${{fmtDurMs(s.avg_watch_time_ms)}}</td>
  </tr>`;

  return `
    ${{tokWarn}}
    ${{!insightsOk ? `<div class="banner info"><span><strong>Basic metrics active:</strong> Views, reach, saves, shares &amp; watch time require the <code>instagram_manage_insights</code> Meta permission. Publishing &amp; generation are unaffected.</span></div>` : ''}}
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-lbl">Followers</div><div class="kpi-val">${{fmtMetric(latestFollowers)}}</div><div class="kpi-note">${{fgNote}}</div></div>
      <div class="kpi"><div class="kpi-lbl">Views</div><div class="kpi-val">${{fmtMetric(tot.views)}}</div><div class="kpi-note">${{insightsOk ? 'Real Insights total' : 'Permission req.'}}</div></div>
      <div class="kpi"><div class="kpi-lbl">Reach</div><div class="kpi-val">${{fmtMetric(tot.reach)}}</div><div class="kpi-note">${{insightsOk ? 'Across Reels &amp; Carousels' : 'Permission req.'}}</div></div>
      <div class="kpi"><div class="kpi-lbl">Likes</div><div class="kpi-val">${{fmtMetric(tot.likes)}}</div><div class="kpi-note">Published feed posts</div></div>
      <div class="kpi"><div class="kpi-lbl">Comments</div><div class="kpi-val">${{fmtMetric(tot.comments)}}</div><div class="kpi-note">Published feed posts</div></div>
      <div class="kpi"><div class="kpi-lbl">Saves</div><div class="kpi-val">${{fmtMetric(tot.saves)}}</div><div class="kpi-note">${{insightsOk ? 'High-value learning signal' : 'Permission req.'}}</div></div>
      <div class="kpi"><div class="kpi-lbl">Shares</div><div class="kpi-val">${{fmtMetric(tot.shares)}}</div><div class="kpi-note">${{insightsOk ? 'Organic discovery signal' : 'Permission req.'}}</div></div>
      <div class="kpi"><div class="kpi-lbl">Avg watch time</div><div class="kpi-val">${{fmtDurMs(tot.avg_watch_time_ms)}}</div><div class="kpi-note">${{tot.total_watch_time_ms != null ? 'Total: ' + fmtDurMs(tot.total_watch_time_ms) : (insightsOk ? 'Reels only' : 'Permission req.')}}</div></div>
    </div>

    <div class="card" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <strong style="font-size:15px;color:var(--navy);">Follower Growth</strong>
        <span class="meta-line">Last sync: ${{fmtTsIST(an.last_collected_at || STATE.last_analytics_at)}}</span>
      </div>
      ${{fgBlock}}
    </div>

    <div class="card" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        <strong style="font-size:15px;color:var(--navy);">Character Reel vs Regular Reel</strong>
        <span class="pill ${{sc.comparison_ready ? 'green' : 'gray'}}">${{sc.comparison_ready ? 'Active comparison' : 'Awaiting CH001'}}</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Series</th><th>Posts</th><th>Avg Views</th><th>Avg Reach</th><th>Avg Saves</th><th>Avg Likes</th><th>Avg Watch</th></tr></thead>
          <tbody>${{seriesRow(charSt)}}${{seriesRow(regSt)}}</tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        <strong style="font-size:15px;color:var(--navy);">Best-Performing Japanese Topics</strong>
        <span class="pill ${{sum.data_status==='sufficient_data'?'green':'gray'}}">${{esc(sum.data_status || 'insufficient_data')}} (${{sum.sample_count || 0}}/${{sum.minimum_samples_for_trend || 3}})</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Topic / Category</th><th>Posts</th><th>Avg Views</th><th>Avg Saves</th><th>Avg Likes</th><th>Avg Watch</th></tr></thead>
          <tbody>${{topics.map(t => `<tr>
            <td><strong>${{esc(t.category)}}</strong></td>
            <td>${{t.count}}</td>
            <td>${{fmtMetric(t.avg_views)}}</td>
            <td>${{fmtMetric(t.avg_saves)}}</td>
            <td>${{fmtMetric(t.avg_likes)}}</td>
            <td>${{fmtDurMs(t.avg_watch_time_ms)}}</td>
          </tr>`).join('') || '<tr><td colspan="6" style="color:var(--muted);">No published topic metrics yet.</td></tr>'}}</tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
        <strong style="font-size:15px;color:var(--navy);">Individual Reel &amp; Carousel Performance</strong>
        <div class="chip-row">
          <button class="chip ${{ANA_FILTER==='all'?'active':''}}" onclick="ANA_FILTER='all';renderAll()">All (${{allPosts.length}})</button>
          <button class="chip ${{ANA_FILTER==='reel'?'active':''}}" onclick="ANA_FILTER='reel';renderAll()">Reels (${{reels.length}})</button>
          <button class="chip ${{ANA_FILTER==='carousel'?'active':''}}" onclick="ANA_FILTER='carousel';renderAll()">Carousels (${{carousels.length}})</button>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Title</th><th>Type</th><th>Views</th><th>Reach</th><th>Likes</th><th>Cmt</th><th>Saves</th><th>Shares</th><th>Watch</th><th></th></tr></thead>
          <tbody>${{filtered.map(it => {{
            const m = it.metrics || {{}};
            const lbl = it.content_type === 'reel' ? (it.series === 'character_daily' ? 'Character Reel' : 'Reel') : 'Carousel';
            return `<tr>
              <td><strong>${{esc(it.title || it.episode_id || 'Post')}}</strong><div class="meta-line">${{esc(it.episode_id || '')}}${{it.published_at_ist ? ' · ' + fmtTsIST(it.published_at_ist) : ''}}</div></td>
              <td><span class="pill gray">${{esc(lbl)}}</span></td>
              <td>${{fmtMetric(m.views)}}</td>
              <td>${{fmtMetric(m.reach)}}</td>
              <td>${{fmtMetric(m.likes)}}</td>
              <td>${{fmtMetric(m.comments)}}</td>
              <td>${{fmtMetric(m.saves)}}</td>
              <td>${{fmtMetric(m.shares)}}</td>
              <td>${{fmtDurMs(m.avg_watch_time_ms)}}</td>
              <td>${{it.permalink ? `<a class="btn btn-sm" href="${{esc(it.permalink)}}" target="_blank" rel="noopener">View</a>` : ''}}</td>
            </tr>`;
          }}).join('') || '<tr><td colspan="10" style="color:var(--muted);">No published items in this filter.</td></tr>'}}</tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        <strong style="font-size:15px;color:var(--navy);">Weekly Growth Recommendations</strong>
        <span class="meta-line">Auto-updates daily 22:00 &amp; Sun 22:30 IST</span>
      </div>
      <ul style="margin:0;padding-left:18px;display:grid;gap:6px;font-size:13px;line-height:1.48;">
        ${{recs.map(r => `<li>${{esc(r)}}</li>`).join('') || '<li style="color:var(--muted);">Recommendations populate after analytics collection.</li>'}}
      </ul>
      <div class="meta-line" style="margin-top:8px;">Real Instagram API data only — <code>—</code> indicates a metric not yet available or unsupported for that post type.</div>
    </div>`;
}}

/* ── Settings View (6 clean collapsible sections) ── */
function renderSettingsView() {{
  const cfg = STATE.buffer_config || {{}};
  const h = STATE.health_details || {{}};
  const mh = h.media_host || {{}};
  const ra = STATE.remote_access || {{}};
  const cs = STATE.character_series || {{}};
  const csBy = cs.by_script || {{}};
  const tasks = STATE.scheduled_tasks || [];
  const notifs = STATE.notifications || [];
  const fails = STATE.failures || [];

  return `
    <details class="set-sec" open>
      <summary><span>Content automation &amp; buffer</span><span class="pill ${{cfg.generation_paused?'amber':'green'}}">${{cfg.generation_paused?'Paused':'Active'}}</span></summary>
      <div class="set-body">
        <div class="kv-row"><span><strong>Regular generation</strong></span><button class="btn btn-sm" onclick="apiPost('${{cfg.generation_paused?'resume_generation':'pause_generation'}}',{{}})">${{cfg.generation_paused?'Resume generation':'Pause generation'}}</button></div>
        <div class="kv-row"><span><strong>Rolling buffer mode</strong></span><label style="display:flex;align-items:center;gap:8px;font-weight:700;"><input type="checkbox" ${{cfg.enabled?'checked':''}} onchange="apiPost('set_buffer_config',{{enabled:this.checked}})" style="width:18px;height:18px;"/> Enabled</label></div>
        <div class="kv-row"><span><strong>Buffer target</strong></span><select class="btn btn-sm" onchange="apiPost('set_buffer_config',{{target_days:Number(this.value)}})">${{[[1,'Daily only'],[3,'3 days'],[5,'5 days'],[7,'7 days']].map(([v,l]) => `<option value="${{v}}" ${{Number(cfg.target_days)===v?'selected':''}}>${{l}}</option>`).join('')}}</select></div>
        <div class="action-row">
          <button class="btn btn-sm btn-primary" onclick="openGenModal('next_day')">Generate next missing day</button>
          <button class="btn btn-sm" onclick="openGenModal('days_3')">Generate 3 days</button>
          <button class="btn btn-sm" onclick="openGenModal('days_7')">Fill 7-day buffer</button>
        </div>
      </div>
    </details>

    <details class="set-sec">
      <summary><span>Publishing &amp; schedule</span><span class="pill ${{STATE.paused?'amber':'green'}}">${{STATE.paused?'Paused':'Active'}}</span></summary>
      <div class="set-body">
        <div class="kv-row"><span><strong>Scheduled publishing</strong></span><button class="btn btn-sm" onclick="apiPost('${{STATE.paused?'resume':'pause'}}',{{}})">${{STATE.paused?'Resume publishing':'Pause publishing'}}</button></div>
        <div class="kv-row"><span><strong>Weekly schedule (IST)</strong></span><span>10:30 Character · 19:30 Interesting JP · Sat/Sun 13:00 Quiz</span></div>
        <div class="kv-row"><span><strong>Stories (09:00 / 21:00)</strong></span><span class="pill gray">Disabled (history preserved)</span></div>
        <div class="kv-row"><span><strong>Character Series (10:30 IST)</strong></span><span class="pill ${{cs.enabled?'green':'gray'}}">${{cs.enabled?'Enabled':'Disabled (review only)'}}</span></div>
      </div>
    </details>

    <details class="set-sec">
      <summary><span>Curriculum &amp; held legacy items</span><span class="pill green">Beginner + N5</span></summary>
      <div class="set-body">
        ${{(() => {{
          const cc = STATE.curriculum_coverage || {{}};
          const byC = cc.by_category || {{}};
          const heldCnt = (STATE.packs || []).reduce((acc, p) => acc + (p.slots || []).filter(s => s.held_by_policy).length, 0);
          return `
            <div class="kv-row"><span><strong>Active levels</strong></span><span>${{esc((cc.active_levels||['foundation','n5']).join(' + '))}} (N4–N1 locked)</span></div>
            <div class="kv-row"><span><strong>Objectives</strong></span><span>${{cc.total_objectives||0}} total · ${{cc.verified_objectives||0}} verified · ${{cc.seeded_objectives||0}} seeded · ${{cc.published_taught_objectives||0}} taught</span></div>
            <div class="kv-row"><span><strong>Held legacy items</strong></span><span>${{heldCnt}} future Story/Carousel slots held (files &amp; history preserved)</span></div>
            <div class="meta-line">${{Object.entries(byC).map(([k,v]) => `<strong>${{esc(k)}}:</strong> ${{v.published_taught}}/${{v.total}} taught (${{v.verified}} ver)`).join(' · ')}}</div>
            <div class="meta-line">${{esc(cc.disclaimer||'')}}</div>`;
        }})()}}
      </div>
    </details>

    <details class="set-sec">
      <summary><span>System health</span><span class="pill ${{h.overall_ok?'green':'amber'}}">${{h.overall_ok?'Healthy':'Check'}}</span></summary>
      <div class="set-body">
        <div class="kv-row"><span><strong>Windows Scheduled Tasks</strong></span><span>${{h.tasks_ready_count||0}}/${{h.tasks_total_count||tasks.length}} ready/running</span></div>
        <div class="kv-row"><span><strong>Media hosting</strong></span><span>${{esc((mh.provider||'r2').toUpperCase())}} (fallback: ${{esc(mh.fallback||'cloudflare')}})</span></div>
        <div class="kv-row"><span><strong>Disk free space</strong></span><span>${{h.disk_free_gb != null ? h.disk_free_gb + ' GB' : '—'}}</span></div>
        <div class="kv-row"><span><strong>Tools</strong></span><span>FFmpeg: ${{h.ffmpeg_ok?'OK':'—'}} · Chrome: ${{h.chrome_ok?'OK':'—'}} · agy: ${{h.agy_cli_ok?'OK':'—'}}</span></div>
        <div class="kv-row"><span><strong>Last backup</strong></span><span>${{esc(STATE.last_backup_date||'—')}} (${{h.backup_count||0}} snapshots)</span></div>
      </div>
    </details>

    <details class="set-sec">
      <summary><span>Notifications &amp; failures</span><span class="pill ${{fails.length?'amber':'gray'}}">${{fails.length}} recent</span></summary>
      <div class="set-body">
        ${{notifs.slice(0,8).map(n => `<div class="kv-row" style="align-items:flex-start;"><div><strong>${{esc(n.title||n.event||'Notice')}}</strong><div class="meta-line">${{esc(n.message||'')}}</div></div><span class="meta-line">${{fmtTsIST(n.ts)}}</span></div>`).join('') || '<div class="meta-line">No recent notifications.</div>'}}
      </div>
    </details>

    <details class="set-sec">
      <summary><span>Account &amp; remote access</span><span class="pill green">Private</span></summary>
      <div class="set-body">
        <div class="kv-row"><span><strong>Instagram</strong></span><span>@mochiteaches · ${{((h.instagram||{{}}).credentials_present)?'Connected':'Check credentials'}}</span></div>
        <div class="kv-row"><span><strong>Token expiry</strong></span><span>${{esc(((STATE.token_status||{{}}).expires_at_ist) || 'Set META_APP_ID/SECRET to track')}}</span></div>
        <div class="kv-row"><span><strong>Private Tailscale URL</strong></span><span>${{ra.url ? esc(ra.url) : 'Localhost only'}}</span></div>
        <div class="kv-row"><span><strong>Analytics sync</strong></span><button class="btn btn-sm" onclick="apiPost('sync_instagram',{{}})">Sync Instagram</button></div>
      </div>
    </details>

    <details class="set-sec">
      <summary><span>Advanced &amp; rollback</span><span class="pill gray">Tools</span></summary>
      <div class="set-body">
        <div class="kv-row"><span><strong>Character curriculum</strong></span><span>Hiragana ${{(csBy.hiragana||{{}}).published||0}}/${{(csBy.hiragana||{{}}).total||46}} · Katakana ${{(csBy.katakana||{{}}).published||0}}/${{(csBy.katakana||{{}}).total||46}} · Kanji ${{(csBy.kanji||{{}}).published||0}}/${{(csBy.kanji||{{}}).total||100}}</span></div>
        <div class="kv-row"><span><strong>Previous Studio UI (V2)</strong></span><a class="btn btn-sm" href="/?ui=legacy">Open Previous UI →</a></div>
        <details><summary style="cursor:pointer;font-weight:700;font-size:12.5px;color:var(--muted);">Diagnostic logs (collapsed)</summary><div class="log-box" style="margin-top:8px;">${{esc((STATE.recent_logs||[]).join('\\n') || 'No logs available.')}}</div></details>
      </div>
    </details>`;
}}

/* ── Confirmation & Editor Modals ── */
function findSlot(packId, slotId) {{
  const p = (STATE.packs || []).find(x => x.pack_id === packId);
  return p ? (p.slots || []).find(s => s.slot_id === slotId) : null;
}}
function openCaptionModal(packId, slotId) {{
  const s = findSlot(packId, slotId);
  if (!s) return;
  openModal(`
    <div class="modal-title">Edit Caption — ${{esc(friendlySlotTitle(s))}}</div>
    <div class="meta-line">Japanese characters, emoji, and line breaks are preserved. Saving resets approval for fresh review.</div>
    <label style="font-size:12.5px;font-weight:800;">Caption</label>
    <textarea id="m-cap" class="edit-ta" rows="7">${{esc(s.caption||'')}}</textarea>
    <label style="font-size:12.5px;font-weight:800;">Pinned comment</label>
    <input id="m-pin" class="edit-in" type="text" value="${{esc(s.pinned_comment||'')}}"/>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveSlotCaption('${{esc(packId)}}','${{esc(slotId)}}')">Save caption</button>
    </div>`);
}}
async function saveSlotCaption(packId, slotId) {{
  const cap = document.getElementById('m-cap').value;
  const pin = document.getElementById('m-pin').value;
  const res = await apiPost('edit_caption', {{ pack_id: packId, slot_id: slotId, caption: cap, pinned_comment: pin }});
  if (res) closeModal();
}}
function openCharCaptionModal(folder) {{
  const it = ((STATE.character_review||{{}}).items||[]).find(x => x.folder === folder);
  if (!it) return;
  openModal(`
    <div class="modal-title">Edit Caption — ${{esc(it.character)}} (${{esc(it.header_pill)}})</div>
    <div class="meta-line">Saving resets this preview's approval for fresh review.</div>
    <label style="font-size:12.5px;font-weight:800;">Caption</label>
    <textarea id="m-ccap" class="edit-ta" rows="7">${{esc(it.caption||'')}}</textarea>
    <label style="font-size:12.5px;font-weight:800;">Pinned comment</label>
    <input id="m-cpin" class="edit-in" type="text" value="${{esc(it.pinned_comment||'')}}"/>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveCharCap('${{esc(folder)}}')">Save caption</button>
    </div>`);
}}
async function saveCharCap(folder) {{
  const res = await apiPost('char_edit_caption', {{ folder, caption: document.getElementById('m-ccap').value, pinned_comment: document.getElementById('m-cpin').value }});
  if (res) closeModal();
}}
function openApproveDateModal(ds) {{
  const day = getMergedDay(ds);
  const inc = day.prodSlots.filter(s => !s.published_confirmed && s.approval_status !== 'approved' && !(s.content_type==='reel' && s.audio_qc_ok===false) && !(s.requires_human_pronunciation_review && !s.pronunciation_confirmed) && s.last_publish_status !== 'uncertain_manual_check_required' && !s.sync_pending);
  const exc = day.prodSlots.filter(s => !inc.includes(s));
  const excReason = (s) => {{
    if (s.published_confirmed) return 'Published';
    if (s.approval_status === 'approved') return 'Already approved';
    if (s.last_publish_status === 'uncertain_manual_check_required' || s.sync_pending) return 'Needs reconciliation';
    if (s.content_type === 'reel' && s.audio_qc_ok === false) return 'Audio QC failed';
    if (s.requires_human_pronunciation_review && !s.pronunciation_confirmed) return 'Pronunciation review required';
    return 'Excluded';
  }};
  const expectedKeys = inc.map(s => s.pack_id + '|' + s.slot_id);
  openModal(`
    <div class="modal-title">Approve ${{esc(fmtFullDate(ds))}}?</div>
    <div class="meta-line">Only the exact eligible items listed below for <strong>${{ds}}</strong> will be approved. Other dates are never affected.</div>
    <div style="display:grid;gap:6px;">
      ${{inc.map(s => `<div class="kv-row"><span><strong>${{esc(friendlySlotType(s))}}</strong> · ${{esc(friendlySlotTitle(s))}}</span><span class="pill green">Approve</span></div>`).join('')}}
      ${{exc.map(s => `<div class="kv-row"><span>${{esc(friendlySlotType(s))}} · ${{esc(friendlySlotTitle(s))}}</span><span class="pill ${{s.published_confirmed||s.approval_status==='approved'?'gray':'amber'}}">${{esc(excReason(s))}}</span></div>`).join('')}}
    </div>
    ${{!day.charEnabled && day.charPreview ? `<div class="meta-line">Note: Character Series preview (${{esc(day.charPreview.character)}}) is reviewed separately.</div>` : ''}}
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick='confirmApproveDate(${{JSON.stringify(ds)}}, ${{JSON.stringify(expectedKeys)}})'>Confirm approval (${{inc.length}})</button>
    </div>`);
}}
async function confirmApproveDate(ds, expectedKeys) {{
  const res = await apiPost('bulk_approve_date', {{ date: ds, expected_slot_keys: expectedKeys }});
  if (res) closeModal();
}}
function openPublishNowModal(packId, slotId) {{
  const s = findSlot(packId, slotId);
  if (!s) return;
  openModal(`
    <div class="modal-title">Post Now to @mochiteaches?</div>
    <div class="meta-line"><strong>${{esc(friendlySlotTitle(s))}}</strong><br/>Original schedule: ${{esc(s.pack_date||'')}} · ${{fmtTime12(s.scheduled_time_ist)}} IST</div>
    <div class="banner warn" style="margin:0;"><span>Publishing early will automatically skip the original scheduled run to prevent duplicates.</span></div>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="confirmPublishNow('${{esc(packId)}}','${{esc(slotId)}}','${{esc(s.slot_key||'')}}')">Confirm &amp; Publish</button>
    </div>`);
}}
async function confirmPublishNow(packId, slotId, slotKey) {{
  const res = await apiPost('publish_now', {{ pack_id: packId, slot_id: slotId, expected_slot_key: slotKey, confirmed: true }});
  if (res) closeModal();
}}
function confirmRegenPack(packId) {{
  openModal(`
    <div class="modal-title">Request Regeneration?</div>
    <div class="meta-line">Unpublished items in <strong>${{esc(packId)}}</strong> will be reset to Pending review so fresh content can be approved. Existing published posts are untouched.</div>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-danger" onclick="apiPost('request_regenerate',{{pack_id:'${{esc(packId)}}'}}).then(r=>{{if(r)closeModal();}})">Reset for regeneration</button>
    </div>`);
}}
function confirmCharRegen(folder, ch) {{
  openModal(`
    <div class="modal-title">Regenerate ${{esc(ch)}} Preview?</div>
    <div class="meta-line">Re-renders this single preview Reel (~2 min) and resets its approval &amp; pronunciation ear check.</div>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="apiPost('char_regenerate',{{folder:'${{esc(folder)}}',confirmed:true}}).then(r=>{{if(r)closeModal();}})">Start regeneration</button>
    </div>`);
}}
async function openGenModal(mode, selectedDate) {{
  const planRes = await apiPost('preview_buffer_plan', {{ mode, selected_date: selectedDate || null }});
  if (!planRes || !planRes.plan) return;
  const pl = planRes.plan;
  const dates = pl.dates || [];
  if (!dates.length) {{ toast('Those dates already have content generated.', 'ok'); return; }}
  openModal(`
    <div class="modal-title">Generate Missing Content?</div>
    <div class="meta-line">Exact dates to generate (existing/approved dates are skipped automatically):</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;">${{dates.map(d => `<span class="pill blue">${{esc(d)}}</span>`).join('')}}</div>
    <div class="meta-line">Character Series is disabled and will not be generated in this job.</div>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="apiPost('start_buffer_job',{{mode:'${{esc(mode)}}',selected_date:${{selectedDate?JSON.stringify(selectedDate):'null'}},confirmed:true}}).then(r=>{{if(r)closeModal();}})">Start generation (${{dates.length}} day${{dates.length===1?'':'s'}})</button>
    </div>`);
}}

function renderAll() {{
  if (!STATE) return;
  const labels = {{ calendar: ['Calendar', 'Review & approve by date (IST)'], analytics: ['Analytics', 'Actual Instagram performance'], settings: ['Settings', 'Automation, health & controls'] }};
  const [t, s] = labels[VIEW] || labels.calendar;
  ['top-title','top-title-d'].forEach(id => document.getElementById(id).textContent = t);
  ['top-sub','top-sub-d'].forEach(id => document.getElementById(id).textContent = s);
  ['calendar','analytics','settings'].forEach(v => {{
    document.getElementById('nav-'+v).classList.toggle('active', VIEW===v);
    document.getElementById('bnav-'+v).classList.toggle('active', VIEW===v);
  }});
  document.getElementById('side-status').textContent = (STATE.paused ? 'Publishing paused' : 'Automation active') + ' · ' + ((STATE.character_series||{{}}).enabled ? 'Char active' : 'Char disabled');
  document.getElementById('global-banners').innerHTML = renderBanners();
  const root = document.getElementById('view-root');
  root.innerHTML = VIEW === 'analytics' ? renderAnalyticsView() : (VIEW === 'settings' ? renderSettingsView() : renderCalendarView());
}}

async function refreshState(silent) {{
  try {{
    const r = await fetch('/api/state', {{ cache: 'no-store' }});
    if (!r.ok) throw new Error('Dashboard temporarily unavailable (HTTP ' + r.status + ')');
    STATE = await r.json();
    NET_ERR = null;
    if (!SEL_DATE) {{
      const qp = new URLSearchParams(window.location.search);
      const d = qp.get('date');
      SEL_DATE = (d && /^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(d)) ? d : STATE.today_ist;
      const parts = SEL_DATE.split('-').map(Number);
      MONTH_Y = parts[0]; MONTH_M = parts[1] - 1;
    }}
    renderAll();
    schedulePoll();
  }} catch (err) {{
    NET_ERR = friendlyError(err.message);
    if (!silent) toast(NET_ERR, 'err');
    if (STATE) document.getElementById('global-banners').innerHTML = renderBanners();
  }}
}}
function schedulePoll() {{
  clearTimeout(POLL_TIMER);
  const bj = ((STATE||{{}}).buffer_status||{{}}).active_job;
  const pj = (STATE||{{}}).publish_job;
  const crj = ((STATE||{{}}).character_review||{{}}).regen_job;
  const active = (bj && bj.status==='running' && !bj.stale) || (pj && pj.status==='running') || (crj && crj.status==='running');
  POLL_TIMER = setTimeout(() => refreshState(true), active ? 3000 : 25000);
}}

// Initialize from URL deep-link
(function init() {{
  const p = new URLSearchParams(window.location.search);
  const v = p.get('view');
  if (v === 'analytics' || v === 'settings' || v === 'calendar') VIEW = v;
  else VIEW = 'calendar';
  refreshState(false);
}})();
</script>
</body>
</html>"""
