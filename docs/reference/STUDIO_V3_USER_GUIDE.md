# MochiTeaches Studio V3 — Daily User Guide

> Simple, Calendar-first, mobile-friendly guide for reviewing and approving `@mochiteaches` content.
> - **Local PC:** `http://127.0.0.1:4788/`
> - **Private Mobile (Tailscale):** `https://example-host.tailnet.ts.net/`
> - **Previous UI (instant rollback):** `http://127.0.0.1:4788/?ui=legacy` (or click **Open Previous UI →** inside the sidebar or Settings → Advanced & rollback)

---

## 1. Your 3-Tab Navigation
- **Calendar** *(opens by default)* — Pick any date, review all chronological daily slots, approve, edit captions, play videos, inspect Carousel slides, or generate missing days.
- **Analytics** — Real Instagram performance (`followers`, `likes`, `comments`, synced post count, and `Published Content` table). Metrics requiring Meta's `instagram_manage_insights` permission are transparently labelled instead of fabricated.
- **Settings** — 6 clean collapsible sections: *Content automation & buffer*, *Publishing & schedule*, *System health*, *Notifications & failures*, *Account & remote access*, and *Advanced & rollback*.

---

- **Final Daily Routine (`Asia/Kolkata`, Effective `2026-12-25` — 16 Posts/Week):**
  - **Mon–Fri:** **2 cards** — `10:30 AM` Character Reel (`CHxxx`) + `7:30 PM` Interesting Japanese Reel (`EPxxx`).
  - **Saturday:** **3 cards** — `10:30 AM` Character Reel + `1:00 PM` Character Revision Carousel + `7:30 PM` Interesting Japanese Reel.
  - **Sunday:** **3 cards** — `10:30 AM` Character Reel + `1:00 PM` Beginner/N5 Quiz Carousel + `7:30 PM` Interesting Japanese Reel.
  - **Stories (`09:00` / `21:00`) & Weekday Carousels:** Disabled/held from `2026-12-25` (historical files & `2026-12-24` stay preserved). See [BEGINNER_N5_CURRICULUM.md](BEGINNER_N5_CURRICULUM.md).

---

## 3. Useful Controls Inside Calendar
- **Today / Tomorrow / ‹ / › / Month** — Jump quickly between dates. You can also bookmark or share direct links such as `?view=calendar&date=2026-12-25`.
- **Generate this date / Generate week…** — Opens a confirmation modal listing the exact missing future dates. Existing or approved dates are **never** overwritten. A persistent progress banner stays visible across refreshes and devices while generating.
- **Post now** *(inside expanded eligible approved cards)* — Available for approved **Reels**, **Carousels**, and confirmed-pair **Answer Stories** (never for manual native-sticker Question Stories). Shows a confirmation dialog warning that the original scheduled run will be skipped to prevent duplicates.
- **Character Series (`10:30 AM IST`, ACTIVE from `2026-12-25`)** — Appears directly inside every posting date alongside your 4 regular items (**5 cards total**, chronologically sorted `09:00` → `10:30` → `13:00` → `19:30` → `21:00`). You can play video/audio, check Audio/Video QC, confirm flagged Japanese pronunciation ear checks, edit captions, **Approve**, **Post now** (when approved & eligible), **Reject**, or **Regenerate**. **`CH003` (`う`)** remains blocked until resolved/confirmed. **`山`** stays separate via the **Reference: 山** button.
- **Approve date (N)** — Lists ALL 5 daily items for the exact selected date, approving only eligible items and clearly showing why any others are excluded (*Already approved*, *Published*, *Audio QC failed*, *Pronunciation review required*, *Needs reconciliation*).

---

## 4. What Status Badges Mean
- **Pending review** *(purple)* — Generated and waiting for your approval.
- **Partially approved** *(blue)* — Some slots approved, others still pending.
- **Approved / Scheduled** *(green)* — Approved and ready for its scheduled IST run (or **Manual post** for Question Story).
- **Published / Live** *(green)* — Already live on Instagram (read-only).
- **Waiting for Q-Story** *(amber)* — Answer Story is waiting for you to confirm the matching morning Question Story.
- **Needs attention / Publish failed / QC Flag / Needs verification** *(red)* — Never auto-retries uncertain outcomes. Check the message inside the expanded card before taking action.
- **Empty / Missing** *(grey dot)* — No content pack generated yet for that date.

---

## 5. Rolling Back to the Previous UI (V2)
If you ever prefer the earlier 5-tab interface:
- Open `http://127.0.0.1:4788/?ui=legacy` or `https://example-host.tailnet.ts.net/?ui=legacy` (instant, zero restart needed).
- Or restore `approval_dashboard.py` from `backups/studio_v3_baseline_2026-12-24_102645/`.
