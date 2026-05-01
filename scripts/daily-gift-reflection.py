#!/usr/bin/env python3
"""
Daily Gift — Reflection Context Collector (Cron 3 pre-script)

Runs before the Reflection cron job (delivery_time + 60min).
Collects: briefing output, post-gift conversations, full taste
profile, relationships, recent gifts, and today's memory file.
Outputs ~5-6K structured context for the Reflection LLM.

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
MEMORY_DIR = HERMES_HOME / "memory"
BRIEFING_PATH = WORKSPACE / "today-briefing.json"
SOUL_PATH = HERMES_HOME / "SOUL.md"
USER_PATH = HERMES_HOME / "USER.md"

# ── Timezone helper ──────────────────────────────────────────

def _get_timezone_and_delivery():
    """Return (tz, delivery_time_local) from setup-state."""
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
        tz_name = ss.get("timezone", "")
        delivery = ss.get("delivery_time_local", "22:00")
        tz_map = {
            "Asia/Shanghai": timezone(timedelta(hours=8)),
            "Asia/Tokyo": timezone(timedelta(hours=9)),
            "US/Eastern": timezone(timedelta(hours=-5)),
            "US/Pacific": timezone(timedelta(hours=-8)),
            "Europe/London": timezone(timedelta(hours=0)),
            "Europe/Berlin": timezone(timedelta(hours=1)),
            "UTC": timezone.utc,
        }
        return tz_map.get(tz_name, timezone.utc), tz_name, delivery
    except Exception:
        return timezone.utc, "UTC", "22:00"


def _today_str(tz):
    return datetime.now(tz).strftime("%Y-%m-%d")


# ── Text helpers ─────────────────────────────────────────────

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


def _read_file_safe(path, max_chars=None):
    try:
        p = Path(path)
        if p.exists():
            content = p.read_text("utf-8").strip()
            if max_chars and len(content) > max_chars:
                return content[:max_chars] + f"\n... [truncated, {len(content)} chars total]"
            return content
    except Exception:
        pass
    return None


# ── Main ─────────────────────────────────────────────────────

def main():
    tz, tz_name, delivery_time = _get_timezone_and_delivery()
    today = _today_str(tz)

    print("=" * 60)
    print(f"REFLECTION CONTEXT — {today} ({tz_name})")
    print("=" * 60)
    print()

    # 1. Briefing output
    print("## Briefing Result")
    print()
    briefing = _read_file_safe(BRIEFING_PATH)
    if briefing:
        print(briefing)
    else:
        print("(No briefing file found — Cron 1 may not have run)")
    print()

    # 2. Post-gift conversations (delivery_time to now)
    print(f"## Post-Gift Conversations (after {delivery_time})")
    print()
    if DB_PATH.exists():
        try:
            # Calculate delivery timestamp for today
            h, m = map(int, delivery_time.split(":"))
            delivery_dt = datetime.now(tz).replace(hour=h, minute=m, second=0, microsecond=0)
            delivery_ts = delivery_dt.timestamp()

            conn = sqlite3.connect(str(DB_PATH), timeout=5)
            cursor = conn.execute("""
                SELECT m.role, m.content, m.timestamp
                FROM messages m
                JOIN sessions s ON m.session_id = s.id
                WHERE s.source IN ('telegram', 'cli', 'discord', 'slack', 'whatsapp', 'signal')
                  AND m.timestamp > ?
                  AND m.role IN ('user', 'assistant')
                  AND m.content IS NOT NULL AND m.content != ''
                ORDER BY m.timestamp ASC
            """, (delivery_ts,))

            msgs = []
            for role, content, ts in cursor:
                label = "User" if role == "user" else "Agent"
                time_str = datetime.fromtimestamp(ts, tz).strftime("%H:%M")
                msgs.append(f"[{time_str}] {label}: {_truncate_message(content)}")
            conn.close()

            if msgs:
                print(f"({len(msgs)} messages)")
                print("\n".join(msgs))
            else:
                print("(No post-gift conversations)")
        except Exception as e:
            print(f"(DB error: {e})")
    else:
        print("(state.db not found)")
    print()

    # 3. Taste profile (full)
    print("## Taste Profile (full)")
    print()
    tp = _read_file_safe(WORKSPACE / "user-taste-profile.json", max_chars=2000)
    if tp:
        print(tp)
    else:
        print("(No taste profile)")
    print()

    # 4. Relationships
    print("## Relationships")
    print()
    rel = _read_file_safe(WORKSPACE / "relationships.json", max_chars=800)
    if rel:
        print(rel)
    else:
        print("(No relationships file)")
    print()

    # 5. Gift history (single-line summaries)
    print("## Gift History")
    print()
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
        gifts = ss.get("recent_gifts", [])
        for g in gifts:
            date = g.get("sent_at", "?")[:10]
            cd = g.get("content_direction", "?")
            vs = g.get("visual_style", "?")
            cf = g.get("concept_family", "?")
            summary = g.get("summary", "?")[:60]
            print(f'[{date}] {cd}/{vs}/{cf} "{summary}"')

        hint = ss.get("next_run_hint")
        if hint:
            print()
            print("next_run_hint:")
            print(json.dumps(hint, ensure_ascii=False, indent=2))
    except Exception:
        print("(setup-state.json not readable)")
    print()

    # 6. Today's memory file
    print("## Today's Memory")
    print()
    mem = _read_file_safe(MEMORY_DIR / f"{today}.md", max_chars=1500)
    if mem:
        print(mem)
    else:
        print("(No memory file for today)")
    print()

    # 7. File paths for LLM to read
    print("## Personality Files (read these directly)")
    print()
    if SOUL_PATH.exists():
        print(f"- SOUL.md: {SOUL_PATH}")
    if USER_PATH.exists():
        print(f"- USER.md: {USER_PATH}")


if __name__ == "__main__":
    main()
