#!/usr/bin/env python3
"""
Daily Gift — Briefing Context Collector (Cron 1 pre-script)

Runs before the Briefing cron job (delivery_time - 30min).
Collects today's conversations, gift history, recent memories,
and FTS5 keyword-recalled history fragments. Outputs structured
context (~6-8K chars) for the Briefing LLM to make editorial
judgment.

This script does formatting and retrieval only — no judgment.
Judgment is the LLM's job.

All paths derive from HERMES_HOME or ~/.hermes/. No hardcoded
usernames, agent names, or platforms.
"""

import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ── Path resolution ──────────────────────────────────────────

HERMES_HOME = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")).expanduser()
DB_PATH = HERMES_HOME / "state.db"
WORKSPACE = HERMES_HOME / "workspace" / "daily-gift"
MEMORY_DIR = HERMES_HOME / "memory"
SOUL_PATH = HERMES_HOME / "SOUL.md"
USER_PATH = HERMES_HOME / "USER.md"

# ── Config ───────────────────────────────────────────────────

SECTION1_BUDGET = 4000   # today's conversations
SECTION2_BUDGET = 1200   # gift history
SECTION3_BUDGET = 1200   # recent 7 days memory
SECTION4_BUDGET = 1000   # FTS5 recalled memories
SECTION5_BUDGET = 600    # taste profile + next_run_hint
TOTAL_BUDGET = 8000

RECENT_HOURS_PROTECT = 2  # protect last N hours from aggressive truncation
FTS5_TOP_KEYWORDS = 10
FTS5_TOP_RESULTS = 5

# ── Timezone helper ──────────────────────────────────────────

def _get_timezone():
    """Read timezone from setup-state, fall back to UTC."""
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
        tz_name = ss.get("timezone", "")
        # Common mapping
        tz_map = {
            "Asia/Shanghai": timezone(timedelta(hours=8)),
            "Asia/Tokyo": timezone(timedelta(hours=9)),
            "US/Eastern": timezone(timedelta(hours=-5)),
            "US/Pacific": timezone(timedelta(hours=-8)),
            "Europe/London": timezone(timedelta(hours=0)),
            "Europe/Berlin": timezone(timedelta(hours=1)),
            "UTC": timezone.utc,
        }
        return tz_map.get(tz_name, timezone.utc), tz_name
    except Exception:
        return timezone.utc, "UTC"


def _today_str(tz):
    return datetime.now(tz).strftime("%Y-%m-%d")


def _yesterday_str(tz):
    return (datetime.now(tz) - timedelta(days=1)).strftime("%Y-%m-%d")


# ── Text helpers ─────────────────────────────────────────────

def _truncate_message(text, tier="auto"):
    """Smart tiered truncation for a single message."""
    if not text:
        return ""
    # Strip code blocks
    text = re.sub(r"```[\s\S]*?```", "[code block]", text)
    # Strip consecutive URLs
    text = re.sub(r"(https?://\S+\s*){3,}", lambda m: f"[{len(m.group().split())} links]", text)

    length = len(text)
    if length <= 200:
        return text
    elif length <= 600:
        return text[:400] + "..."
    else:
        return text[:300] + " [...] " + text[-100:]


def _count_chars(lines):
    return sum(len(l) for l in lines)


# ── Stop words (minimal, bilingual) ─────────────────────────

_STOP_EN = set("the a an is are was were be been being have has had do does did will would shall should may might can could i me my we our you your he she it they them their this that these those and or but if then else for in on at to from by with as of not no".split())
_STOP_ZH = set("的 了 在 是 我 你 他 她 它 们 这 那 有 就 不 也 都 会 能 要 可以 什么 怎么 吗 呢 啊 吧 嗯 好 对 没 很 和 与 或 但 但是 因为 所以 如果 虽然 而且 还 又 再 已经 正在 可能 应该 比较 非常 一个 一些".split())
_STOP = _STOP_EN | _STOP_ZH


def _extract_keywords(messages, top_n=FTS5_TOP_KEYWORDS):
    """Extract top N non-stopword terms from messages."""
    counter = Counter()
    for msg in messages:
        content = msg.get("content", "")
        # Tokenize: split on whitespace and punctuation for English,
        # character-level bigrams for Chinese
        # Simple approach: split on non-alphanumeric (works for mixed text)
        words = re.findall(r"[\w\u4e00-\u9fff]{2,}", content.lower())
        for w in words:
            if w not in _STOP and not w.isdigit() and len(w) >= 2:
                counter[w] += 1
    # Only keep words appearing 2+ times
    return [w for w, c in counter.most_common(top_n * 2) if c >= 2][:top_n]


# ── Section 1: Today's conversations ────────────────────────

def section_today_conversations(today, tz):
    """Fetch all today's user+assistant messages from state.db."""
    if not DB_PATH.exists():
        return "(state.db not found — no conversation data)\n"

    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=5)
        cursor = conn.execute("""
            SELECT m.role, m.content, m.timestamp
            FROM messages m
            JOIN sessions s ON m.session_id = s.id
            WHERE s.source IN ('telegram', 'cli', 'discord', 'slack', 'whatsapp', 'signal')
              AND s.started_at > strftime('%s', ?)
              AND m.role IN ('user', 'assistant')
              AND m.content IS NOT NULL
              AND m.content != ''
            ORDER BY m.timestamp ASC
        """, (today,))

        messages = []
        raw_messages = []  # for keyword extraction
        now_ts = datetime.now(tz).timestamp()
        protect_ts = now_ts - (RECENT_HOURS_PROTECT * 3600)

        for role, content, ts in cursor:
            raw_messages.append({"role": role, "content": content, "ts": ts})
            label = "User" if role == "user" else "Agent"
            time_str = datetime.fromtimestamp(ts, tz).strftime("%H:%M")
            truncated = _truncate_message(content)
            messages.append({
                "line": f"[{time_str}] {label}: {truncated}",
                "ts": ts,
                "protected": ts >= protect_ts,
            })
        conn.close()

        if not messages:
            return "(No conversations today)\n", []

        # Budget enforcement
        lines = [m["line"] for m in messages]
        total = _count_chars(lines)

        if total > SECTION1_BUDGET:
            # Compress oldest messages first, protect recent ones
            result = []
            budget_left = SECTION1_BUDGET
            # First pass: add all protected messages
            protected = [m for m in messages if m["protected"]]
            unprotected = [m for m in messages if not m["protected"]]

            protected_cost = _count_chars([m["line"] for m in protected])
            unprotected_budget = SECTION1_BUDGET - protected_cost

            if unprotected_budget < 200:
                # Even protected messages exceed budget; trim from oldest protected
                for m in messages:
                    if budget_left <= 0:
                        break
                    line = m["line"]
                    if len(line) > budget_left:
                        line = line[:budget_left] + "..."
                    result.append(line)
                    budget_left -= len(line)
            else:
                # Trim unprotected messages to fit
                kept = 0
                trimmed_unprotected = []
                # Take from most recent unprotected backward
                for m in reversed(unprotected):
                    cost = len(m["line"])
                    if kept + cost <= unprotected_budget:
                        trimmed_unprotected.insert(0, m["line"])
                        kept += cost
                    else:
                        break
                if len(trimmed_unprotected) < len(unprotected):
                    skipped = len(unprotected) - len(trimmed_unprotected)
                    result.append(f"[...{skipped} earlier messages omitted...]")
                result.extend(trimmed_unprotected)
                result.extend([m["line"] for m in protected])

            output = "\n".join(result) + "\n"
        else:
            output = "\n".join(lines) + "\n"

        return output, raw_messages

    except Exception as e:
        return f"(DB error: {e})\n", []


# ── Section 2: Gift history ─────────────────────────────────

def section_gift_history():
    """All recent_gifts as one-line summaries + next_run_hint."""
    try:
        ss = json.loads((WORKSPACE / "setup-state.json").read_text("utf-8"))
    except Exception:
        return "(setup-state.json not found)\n"

    lines = []
    # One-line gift summaries
    gifts = ss.get("recent_gifts", [])
    for g in gifts:
        date = g.get("sent_at", "?")[:10]
        cd = g.get("content_direction", "?")
        vs = g.get("visual_style", "?")
        cf = g.get("concept_family", "?")
        summary = g.get("summary", "?")[:60]
        lines.append(f'[{date}] {cd}/{vs}/{cf} "{summary}"')

    lines.append("")
    lines.append(f"gift_mode: {ss.get('gift_mode', '?')}")
    lines.append(f"last_outcome: {ss.get('last_run_outcome', '?')}")

    hint = ss.get("next_run_hint")
    if hint:
        lines.append("")
        lines.append("next_run_hint:")
        lines.append(json.dumps(hint, ensure_ascii=False, indent=2))

    return "\n".join(lines) + "\n"


# ── Section 3: Recent 7 days memory ─────────────────────────

def section_recent_memories(today, tz):
    """Last 7 days of memory files, SoulJournal-biased."""
    lines = []
    for i in range(7):
        date = (datetime.now(tz) - timedelta(days=i)).strftime("%Y-%m-%d")
        path = MEMORY_DIR / f"{date}.md"
        if not path.exists():
            continue
        try:
            content = path.read_text("utf-8").strip()
            if not content:
                continue
            if len(content) <= 500:
                lines.append(f"### {date}")
                lines.append(content)
            else:
                # Take last 500 chars (SoulJournal/calibration at end)
                lines.append(f"### {date} (tail)")
                lines.append("..." + content[-500:])
            lines.append("")
        except Exception:
            continue

    return "\n".join(lines) + "\n" if lines else "(No memory files in last 7 days)\n"


# ── Section 4: FTS5 keyword recall ──────────────────────────

def section_recalled_memories(keywords, today):
    """Search state.db FTS5 index for historically relevant messages."""
    if not keywords or not DB_PATH.exists():
        return "(No keywords to recall or DB unavailable)\n"

    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=5)

        # Check if FTS5 table exists
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]

        fts_table = None
        for t in tables:
            if "fts" in t.lower() and "message" in t.lower():
                fts_table = t
                break

        if not fts_table:
            conn.close()
            return "(FTS5 index not available)\n"

        # Build OR query from keywords
        query_terms = " OR ".join(f'"{kw}"' for kw in keywords[:FTS5_TOP_KEYWORDS])

        results = conn.execute(f"""
            SELECT m.role, m.content, datetime(m.timestamp, 'unixepoch', 'localtime') as ts,
                   s.started_at
            FROM {fts_table} fts
            JOIN messages m ON fts.rowid = m.id
            JOIN sessions s ON m.session_id = s.id
            WHERE {fts_table} MATCH ?
              AND s.source IN ('telegram', 'cli', 'discord', 'slack', 'whatsapp', 'signal')
              AND s.started_at < strftime('%s', ?)
              AND m.role IN ('user', 'assistant')
            ORDER BY rank
            LIMIT ?
        """, (query_terms, today, FTS5_TOP_RESULTS)).fetchall()

        conn.close()

        if not results:
            return "(No matching historical messages found)\n"

        lines = []
        for role, content, ts, _ in results:
            label = "User" if role == "user" else "Agent"
            date = ts[:10] if ts else "?"
            truncated = content[:200] + "..." if len(content) > 200 else content
            truncated = re.sub(r"```[\s\S]*?```", "[code block]", truncated)
            lines.append(f"[{date}] {label}: {truncated}")

        return "\n".join(lines) + "\n"

    except Exception as e:
        return f"(FTS5 recall error: {e})\n"


# ── Section 5: Taste profile ────────────────────────────────

def section_taste_profile():
    """Layer 1 + Layer 2 summary from taste profile."""
    path = WORKSPACE / "user-taste-profile.json"
    try:
        if not path.exists():
            return "(No taste profile yet)\n"
        data = json.loads(path.read_text("utf-8"))
        summary = {}
        for key in ["layer1_identity", "identity", "layer2_current_state", "current_state"]:
            if key in data:
                summary[key] = data[key]
        return json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    except Exception as e:
        return f"(Taste profile error: {e})\n"


# ── Section 6: File paths ───────────────────────────────────

def section_file_paths():
    """Output paths for LLM to read directly."""
    lines = []
    if SOUL_PATH.exists():
        lines.append(f"- SOUL.md: {SOUL_PATH}")
    else:
        lines.append("- SOUL.md: (not found)")
    if USER_PATH.exists():
        lines.append(f"- USER.md: {USER_PATH}")
    else:
        lines.append("- USER.md: (not found)")
    return "\n".join(lines) + "\n"


# ── Main ─────────────────────────────────────────────────────

def main():
    tz, tz_name = _get_timezone()
    today = _today_str(tz)

    print("=" * 60)
    print(f"BRIEFING CONTEXT — {today} ({tz_name})")
    print("=" * 60)
    print()

    # Section 1
    print(f"## Today's Conversations ({today})")
    print()
    conv_output, raw_messages = section_today_conversations(today, tz)
    print(conv_output)

    # Section 2
    print("## Gift History")
    print()
    print(section_gift_history())

    # Section 3
    print("## Recent Memories (last 7 days)")
    print()
    print(section_recent_memories(today, tz))

    # Section 4
    keywords = _extract_keywords(raw_messages) if raw_messages else []
    if keywords:
        print(f"## Recalled Memories (keywords: {', '.join(keywords[:5])}...)")
    else:
        print("## Recalled Memories")
    print()
    print(section_recalled_memories(keywords, today))

    # Section 5
    print("## Taste Profile (Layer 1 + 2)")
    print()
    print(section_taste_profile())

    # Section 6
    print("## Personality Files (read these directly)")
    print()
    print(section_file_paths())


if __name__ == "__main__":
    main()
