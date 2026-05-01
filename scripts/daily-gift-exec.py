#!/usr/bin/env python3
"""
Daily Gift — Exec Script (Cron 2 pre-script)

Runs before the Gift cron job (delivery_time).
Reads today-briefing.json produced by Cron 1.

Three output paths:
  SKIP       → "SKIP: {reason}" — cron session sends a brief warm skip message
  SEND       → briefing JSON verbatim — cron session starts at Stage 2
  FALLBACK   → "BRIEFING_MISSING" + rough context dump — cron session
               does full workflow (Stage 1 → Stage 4, including Format Selection)

All paths derive from HERMES_HOME or ~/.hermes/. No hardcoded
usernames, agent names, or platforms.
"""

import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ── Path resolution ──────────────────────────────────────────

HERMES_HOME = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")).expanduser()
DB_PATH = HERMES_HOME / "state.db"
WORKSPACE = HERMES_HOME / "workspace" / "daily-gift"
BRIEFING_PATH = WORKSPACE / "today-briefing.json"

# ── Timezone helper ──────────────────────────────────────────

def _get_timezone():
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
        tz_name = ss.get("timezone", "")
        tz_map = {
            "Asia/Shanghai": timezone(timedelta(hours=8)),
            "Asia/Tokyo": timezone(timedelta(hours=9)),
            "US/Eastern": timezone(timedelta(hours=-5)),
            "US/Pacific": timezone(timedelta(hours=-8)),
            "Europe/London": timezone(timedelta(hours=0)),
            "Europe/Berlin": timezone(timedelta(hours=1)),
            "UTC": timezone.utc,
        }
        return tz_map.get(tz_name, timezone.utc)
    except Exception:
        return timezone.utc


def _today_str(tz):
    return datetime.now(tz).strftime("%Y-%m-%d")


# ── Truncation (shared with briefing.py) ─────────────────────

def _truncate_message(text):
    if not text:
        return ""
    text = re.sub(r"```[\s\S]*?```", "[code block]", text)
    text = re.sub(r"(https?://\S+\s*){3,}", lambda m: f"[{len(m.group().split())} links]", text)
    length = len(text)
    if length <= 200:
        return text
    elif length <= 600:
        return text[:400] + "..."
    else:
        return text[:300] + " [...] " + text[-100:]


# ── Fallback: rough context dump ─────────────────────────────

def fallback_dump(tz):
    """When briefing is missing, provide ~4K rough context so the
    Gift Cron can run the full workflow by itself (degraded mode)."""
    today = _today_str(tz)
    lines = []
    lines.append("=" * 60)
    lines.append("BRIEFING_MISSING — Fallback context for full-mode execution")
    lines.append("=" * 60)
    lines.append("")

    # Conversations
    if DB_PATH.exists():
        try:
            conn = sqlite3.connect(str(DB_PATH), timeout=5)
            cursor = conn.execute("""
                SELECT m.role, m.content, m.timestamp
                FROM messages m
                JOIN sessions s ON m.session_id = s.id
                WHERE s.source IN ('telegram', 'cli', 'discord', 'slack', 'whatsapp', 'signal')
                  AND s.started_at > strftime('%s', ?)
                  AND m.role IN ('user', 'assistant')
                  AND m.content IS NOT NULL AND m.content != ''
                ORDER BY m.timestamp ASC
            """, (today,))
            msgs = []
            for role, content, ts in cursor:
                label = "User" if role == "user" else "Agent"
                time_str = datetime.fromtimestamp(ts, tz).strftime("%H:%M")
                msgs.append(f"[{time_str}] {label}: {_truncate_message(content)}")
            conn.close()

            lines.append(f"## Today's Conversations ({today}, {len(msgs)} messages)")
            lines.append("")
            # Take most recent 25 if too many
            if len(msgs) > 25:
                lines.append(f"[...{len(msgs)-25} earlier messages omitted...]")
                msgs = msgs[-25:]
            lines.extend(msgs)
        except Exception as e:
            lines.append(f"(DB error: {e})")
    else:
        lines.append("(No conversations — state.db not found)")

    lines.append("")

    # Gift history summary
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
        gifts = ss.get("recent_gifts", [])
        lines.append("## Gift History")
        lines.append("")
        for g in gifts[-10:]:  # last 10 for brevity
            date = g.get("sent_at", "?")[:10]
            cd = g.get("content_direction", "?")
            vs = g.get("visual_style", "?")
            cf = g.get("concept_family", "?")
            summary = g.get("summary", "?")[:60]
            lines.append(f'[{date}] {cd}/{vs}/{cf} "{summary}"')

        hint = ss.get("next_run_hint")
        if hint:
            lines.append("")
            lines.append("next_run_hint:")
            lines.append(json.dumps(hint, ensure_ascii=False, indent=2))
    except Exception:
        lines.append("(setup-state.json not readable)")

    lines.append("")

    # Taste profile summary
    try:
        tp = json.loads((WORKSPACE / "user-taste-profile.json").read_text("utf-8"))
        summary = {}
        for key in ["layer1_identity", "identity", "layer2_current_state", "current_state"]:
            if key in tp:
                summary[key] = tp[key]
        lines.append("## Taste Profile")
        lines.append(json.dumps(summary, ensure_ascii=False, indent=2))
    except Exception:
        pass

    return "\n".join(lines)


# ── Main ─────────────────────────────────────────────────────

def main():
    tz = _get_timezone()

    # Try to read briefing
    if not BRIEFING_PATH.exists():
        print(fallback_dump(tz))
        return

    try:
        briefing = json.loads(BRIEFING_PATH.read_text("utf-8"))
    except (json.JSONDecodeError, Exception):
        print(fallback_dump(tz))
        return

    # Validate briefing has required fields
    decision = briefing.get("decision")
    if not decision:
        print(fallback_dump(tz))
        return

    # Check briefing is from today (stale briefing = treat as missing)
    today = _today_str(tz)
    briefing_date = briefing.get("date", "")
    if briefing_date != today:
        print(fallback_dump(tz))
        return

    # Route based on decision
    if decision == "SKIP":
        reason = briefing.get("skip_reason", "no reason given")
        skip_type = briefing.get("skip_type", "unknown")
        print(f"SKIP: {reason} (type: {skip_type})")
    elif decision == "SEND":
        # Pass briefing through verbatim
        print(json.dumps(briefing, ensure_ascii=False, indent=2))
    else:
        # Unknown decision — fallback
        print(fallback_dump(tz))


if __name__ == "__main__":
    main()
