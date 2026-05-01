# Daily Run Flow

Complete instructions for cron-triggered daily gift runs. Read this when processing a daily-run trigger.

## Architecture: Three-Stage Cron Pipeline

Daily runs use three independent cron jobs, each in its own isolated session. A pre-script collects context from profile-scoped local files and `$HERMES_HOME/state.db` before each session starts.

All durable paths in this flow are under the active Hermes profile:

- daily-gift workspace: `$HERMES_HOME/workspace/daily-gift/`
- memory journal: `$HERMES_HOME/memory/`
- persona files: `$HERMES_HOME/SOUL.md` and `$HERMES_HOME/USER.md`

| Stage | Cron | Time | Responsibility |
|---|---|---|---|
| **Briefing** | Cron 1 | `delivery_time - 30min` | Stage 1: Editorial Judgment → writes `today-briefing.json` |
| **Gift** | Cron 2 | `delivery_time` | Stage 2 → Stage 4 + Format Selection + Delivery (or SKIP) |
| **Reflection** | Cron 3 | `delivery_time + 60min` | Long-term maintenance: taste profile, relationships, next_run_hint, SoulJournal |

**Data flow**: Briefing writes `$HERMES_HOME/workspace/daily-gift/today-briefing.json` → Gift reads it → Reflection reads it + post-gift conversations.

**Fallback**: If Briefing fails, Gift automatically falls back to the full workflow (Stage 1 → Stage 4, including Format Selection) using rough context from its own pre-script.

**⚠️ Before debugging cron failures, read `references/known-pitfalls.md` — covers skill name mismatch, model requirements, silent failures, and false 404s.**

---

## Cron 1: Briefing

### Purpose
Use LLM reasoning to make editorial judgment (Stage 1) with rich context, producing a structured briefing file for the Gift cron.

### Pre-Script: `scripts/daily-gift-briefing.py`
Collects ~6-8K chars of structured context:
- Today's full conversations from `state.db` (smart truncation: short=full, medium=head, long=head+tail)
- All recent_gifts as one-line summaries (up to 30) + `next_run_hint`
- Last 7 days of memory files (SoulJournal-biased)
- FTS5 keyword-recalled historical fragments (cross-session topic continuity)
- Taste profile Layer 1+2 summary
- `$HERMES_HOME/SOUL.md` / `$HERMES_HOME/USER.md` file paths (LLM reads them directly)

### Workflow
1. Read `references/editorial-judgment.md` for judgment rules.
2. Read `references/operating-rules.md` for core rules.
3. Read `$HERMES_HOME/SOUL.md` and `$HERMES_HOME/USER.md` for personality and user context when present.
4. Use the script-injected context to make an editorial judgment.
5. Write the conclusion to `$HERMES_HOME/workspace/daily-gift/today-briefing.json`.

### Output: `today-briefing.json`

If decision is SEND:
```json
{
  "date": "YYYY-MM-DD",
  "decision": "SEND",
  "gift_weight": "light|standard|heavy",
  "narrative_role": "...",
  "content_direction": "...",
  "today_highlights": ["key moments, 2-3 items"],
  "emotional_temperature": "one sentence on today's emotional tone",
  "anchor_candidates": ["specific gift-worthy moments, 1-3 items"],
  "editorial_notes": "supplementary notes for Gift cron, ≤50 words",
  "next_run_hint_used": true
}
```

If decision is SKIP:
```json
{
  "date": "YYYY-MM-DD",
  "decision": "SKIP",
  "skip_reason": "specific reason",
  "skip_type": "no-interaction|thin-day|consecutive-send-cooldown|nothing-worth-gifting"
}
```

Write highlights, emotional_temperature, and editorial_notes in the user's dominant language (detected from conversations).

### Rules
- Output is internal — NOT delivered to the user.
- Do NOT do any Stage 2, Stage 2.5, Format Selection, Stage 3, Stage 4, or delivery work.
- After writing the file, reply "BRIEFING_DONE".
- Default to SKIP with reason if critical data is missing.

---

## Cron 2: Gift

### Purpose
Execute Stage 2 → Stage 4 of the gift workflow, including the Format Selection gate, based on the Briefing's editorial conclusion.

### Pre-Script: `scripts/daily-gift-exec.py`
Reads `today-briefing.json` and routes:
- `SKIP` → outputs "SKIP: {reason}" — session sends a brief warm skip message to the user
- `SEND` → outputs briefing JSON verbatim (~300-500 chars)
- Missing/stale/malformed → outputs "BRIEFING_MISSING" + ~4K rough context dump for fallback

### Communication Rule

In a cron-triggered daily run:
- Do NOT send progress messages, thinking process, or intermediate steps to the user
- Do NOT narrate what you are reading or checking
- All internal reasoning is silent

If a gift is sent:
- Send the gift + 1-2 sentences of emotional context in the user's language, matching SOUL.md tone
- Nothing else

If the decision is to skip:
- Send a brief 1-2 sentence warm message explaining why no gift today
- Match SOUL.md tone and user's language
- The user should feel the system is alive and thinking of them, even on skip days

### Workflow

**If script output is "SKIP: ..."**: Send a brief 1-2 sentence warm message to the user explaining why no gift today (match SOUL.md tone and user's language). Examples: "今天聊得不多，小狗攒着灵感明天给你～" or "今天你好像很忙，小狗不打扰，明天见 🐕". Do NOT reply `[SILENT]` — the user should always know the system is alive and thinking of them, even on skip days.

**If script output is "BRIEFING_MISSING"**: Fallback to full mode — run the complete workflow (Stage 1 → Stage 4, including Format Selection) using the rough context dump from the script.

**If script output contains briefing JSON** (normal mode): Stage 1 is done. Start from Stage 2:

1. Read `$HERMES_HOME/workspace/daily-gift/setup-state.json`. If missing or invalid, respond with a short setup-needed message.

### Duplicate Prevention (Time-Window Logic)

Before proceeding to Stage 2, check `last_sent_at` in setup-state. The question is NOT "was a gift sent today?" but "was a gift sent for TODAY's delivery slot?"

**Rule**: A gift sent in the early morning hours (midnight–06:00) is almost always a late delivery for YESTERDAY's slot. It should NOT block today's scheduled delivery.

**Implementation**: Only treat a gift as "already sent for today" if `last_sent_at` falls within 4 hours before the current scheduled delivery time. For a 22:00 delivery time, that means only gifts sent between 18:00–22:00 today should block.

Examples:
- `last_sent_at = 2026-04-22T01:18` + current run at `2026-04-22T22:00` → NOT a duplicate (01:18 was yesterday's late delivery)
- `last_sent_at = 2026-04-22T21:30` + current run at `2026-04-22T22:00` → IS a duplicate (sent within the window)
- `last_sent_at = 2026-04-22T19:00` + current run at `2026-04-22T22:00` → IS a duplicate (manual gift sent this evening)

If the check determines today's slot is already covered, send a brief warm skip message and update bookkeeping. Otherwise, proceed normally.
2. Use the briefing's `anchor_candidates`, `emotional_temperature`, and `content_direction` as inputs to Stage 2.
3. Proceed through Synthesis → Creative Concept → Format Selection → Visual Strategy → Visualization → Delivery, reading reference files just-in-time as specified in `SKILL.md`.
4. Do not choose `text-play` in cron mode (requires live user interaction).
4.5. Format balance check: review `recent_gifts` for format distribution.

### Execution Proof (H5 only)

When the chosen format is `h5`, the post-delivery record in `recent_gifts` MUST include these fields proving each rendering step was actually executed:

- `audio_included`: true/false. If false and the gift is atmospheric/emotional, include `audio_skip_reason`.
- `template_referenced`: which template file was read as craft reference (e.g. "tap-to-bloom/index.html").
- `browser_test_passed`: true/false. If the browser tool was unavailable, state "manual_review".
- `js_line_count`: integer. Flag if < 150 for organic/particle concepts.

If any field is missing from the `recent_gifts` entry, the gift was likely rushed. This creates accountability — the agent cannot claim it followed the Anti-Laziness Rule and Visual Quality Gate without evidence.

4.6. Format balance check (continued): review `recent_gifts` for format distribution. If the last `5` or more gifts are heavily concentrated in one format and today's concept could work in an underrepresented format, prefer the underrepresented one. This matters most in cron runs, where reliability still matters but the agent has enough time to choose `h5`, `image`, or `text` when they are genuinely the better return.
4.6. Before locking the format, check setup-state for format availability:
   - do not choose `text-play` for cron-triggered runs; convert the concept into `text`, `h5`, or `image` instead
   - silently work around unavailable formats rather than telling the user about backend status
   - if image capability is unavailable, do not raise any API-key reminder here; cron runs stay silent and should simply choose the best non-image path
5. If the decision (from briefing or own judgment in fallback mode) is to skip, update `last_run_at`, `last_run_mode`, and `last_run_outcome` in `$HERMES_HOME/workspace/daily-gift/setup-state.json`, optionally append a meaningful skip record, and send a brief 1-2 sentence warm message explaining why no gift today.
6. If the decision is to send, continue through Synthesis → Creative Concept → Format Selection → Visual Strategy → Visualization → Delivery, reading reference files just-in-time as specified in `SKILL.md`.
7. Before rendering, create or update today's `$HERMES_HOME/memory/YYYY-MM-DD.md` with a brief editorial summary, so the day is captured even if rendering later fails.
8. Render the gift directly in the cron session. Sub-agent spawning is optional — see "Rendering Approach" below.
9. After delivery, run post-delivery bookkeeping — see "Post-Delivery Block" below.

### Structured Sub-Agent Brief (optional)

When choosing to spawn a sub-agent via Hermes `delegate_task` for gift rendering, use Hermes-style arguments. Do not invent per-call fields such as `runTimeoutSeconds`; child timeout belongs in Hermes config (`metadata.hermes.config.delegation.child_timeout_seconds` / runtime delegation config), not in the tool call.

Recommended `delegate_task` shape:

- `goal`: one sentence describing the artifact to produce
- `context`: the structured brief below, including file paths and success criteria
- `toolsets`: only the toolsets the child needs, usually `["file", "terminal", "browser"]`, plus `web` only when external lookup is required
- `tasks`: concrete ordered steps for the child to execute
- `max_iterations`: small bounded retry budget, usually `2` or `3`
- `role`: focused renderer role, such as `h5-renderer`, `image-brief-renderer`, or `text-gift-writer`

Pass a structured brief in `context` (not just prose). Include:

**Brief fields:**
- `concept`: one-sentence creative concept
- `format`: image / text
- `gift_thesis`: { anchor, return }
- `gift_context`: 2-4 sentences on why this gift is being sent today, what signal or moment matters, and what emotional return the renderer must preserve
- `text_blocks`: array of exact text content (every line the gift must display)
- `visual_elements`: planned visual ingredients
- `visual_style`: style tag
- `characters`: for image gifts, the established character identities appearing in scene, including species, color, distinguishing features, and role
- `pov`: for image gifts, whose perspective the composition should follow
- `audio_plan`: { source: "freesound" | "preset", query: "...", fallback_preset: "..." }
- `generated_bg`: { needed: bool, prompt: "..." }

For `format: image`, the spawned worker must turn the handoff into a brief JSON that satisfies `{baseDir}/references/image-integration.md`, including `characters` and `pov` when the concept involves recurring user or Hermes character identity.

**Brief size rule:** keep the brief under 2000 characters of text. NEVER embed base64 data (images, audio) in the brief. Instead, pass file paths and let the sub-agent read them:
- `bg_image_path`: path to the generated background image file
- `audio_path`: path to the audio file (preset or downloaded)
- `setup_state_path`: path to `$HERMES_HOME/workspace/daily-gift/setup-state.json`

The sub-agent reads these files itself. This keeps the spawn payload small and prevents context overload.

**Success criteria** (3-5 verifiable checks):
- e.g. "canvas element present"
- e.g. "6 branch nodes visible in screenshot"
- e.g. "root section appears below branches"
- e.g. "audio button functional"
- e.g. "all text_blocks rendered exactly"

The sub-agent must:
1. Read the referenced instructions, assets, or genre guidance FIRST
2. Build the artifact
3. Self-test via browser screenshot
4. Verify each success criterion
5. If any criterion fails, fix and re-test (up to 2 retries)
6. Return: artifact path + screenshot + checklist results

### Delegation Timeout Settings

Do not set timeout as a `delegate_task` argument. Configure child timeout at the Hermes runtime/config layer, for example `metadata.hermes.config.delegation.child_timeout_seconds`. Keep delegated tasks small enough to finish within that bound; if they stall, use the fallback rules below.

### Fallback on Execution Failure

If the current execution path times out, stalls, or fails:

1. The agent MUST detect the failure and continue — do NOT wait silently for the user to notice.
2. Preserve cron silent-mode behavior whenever possible. Prefer retrying or downgrading without sending progress updates.
3. Fall back in this order:
   - If `h5` rendering is taking too long → retry once with a simplified concept (fewer particles, simpler animation, fewer moving parts)
   - If still failing → downgrade format (`h5` → `image`, or `h5` → `text`)
   - If image generation fails → retry once or switch to `text` format
   - If all formats fail → send a text-only nudge gift with the delivery note content
4. Only send a status message if silent fallback is no longer possible. If a message is required, keep it to one brief warm line in the user's language.

### Image Generation Failure Handling

When image generation fails (API error, 404, timeout, or missing credentials):

1. In **cron daily-run mode**: DO NOT attempt manual workarounds or alternative API calls. Immediately fall back to `h5` or `text` format while preserving the original concept.
2. The proper path is: use `render-image.sh` which handles fallback automatically via `fallback_h5` return value, OR choose H5 directly during format selection if image reliability is uncertain.
3. Do NOT silently skip the gift due to image failure — convert to an alternative format and deliver.
4. Update the gift metadata to reflect the format change: `pattern_or_format` and `output_shape` should reflect what was actually delivered, with a note in `fallback_reason` if relevant.

This preserves the relationship ritual even when technical infrastructure fails.

### Rendering Approach

In the isolated cron session:

- `h5` gifts: render directly in the current session — incremental code-writing and browser checks work best without spawning
- `image` gifts: render directly or spawn a sub-agent — at the agent's discretion based on complexity
- `text` gifts: render directly

Sub-agent spawning is optional. The Gift cron session has full tool access and can handle most rendering directly. Spawning is useful when the gift format is simple enough that a focused sub-agent with a structured brief would be more reliable than doing everything in one session.

### Post-Delivery Block

After a gift is delivered, the cron session (or its spawned sub-agent, if one was used) must immediately execute this sequence before treating the delivery as complete:

1. Write a gift metadata JSON file with the fields needed for bookkeeping, including:
   - `sent_at`
   - `trigger_mode`
   - `summary`
   - `pattern_or_format`, `output_shape`, `visual_style`, `content_direction`
   - `visual_elements`, `concept_family`, `concept_theme`
   - any other history fields already known
2. Run:
   - `bash {baseDir}/scripts/post-delivery.sh <gift-metadata-json> "$HERMES_HOME/workspace/daily-gift/setup-state.json"`
   - This guarantees the mechanical bookkeeping:
     - update `setup-state.json`
     - update bounded `recent_gifts`
     - update `last_sent_at`, `last_gift_summary`, `last_run_at`, `last_run_mode`, `last_run_outcome`
     - append to `gift-history.jsonl`
3. Immediately append a minimal memory stub to `$HERMES_HOME/memory/YYYY-MM-DD.md` noting:
   - what was sent
   - when it was sent

4. **Relationship suggestion check** (see `references/relationship-gifting.md`):
   - Read `next_run_hint.relationship_suggestion` from setup-state.
   - If non-null AND the suggestion type/frequency checks pass → send the suggestion as a **separate, lighter message** after the gift.
   - The suggestion message must feel casual and unrelated to the gift itself — it's a quick aside, not part of the gift experience.
   - If `type` is `"milestone_early"` or `"milestone_imminent"` → frame as a reminder with practical suggestions (实体 + 电子).
   - If `type` is `"organic_share"` → frame as a light thought using the pre-drafted `suggestion_draft`.
   - After sending (or skipping), clear `next_run_hint.relationship_suggestion` to null.
   - If the gift cron decided to SKIP today's gift, still check and send the relationship suggestion if one is queued — they are independent.

The gift cron's job ends here. Taste-profile updates, SoulJournal, and calibration are handled by the separate **Daily Reflection cron** (runs 1 hour after gift delivery) to keep the gift cron fast and focused.

---

## Cron 3: Reflection

A lightweight, independent cron job that runs 1 hour AFTER the user's chosen gift delivery time (`delivery_time + 60min`). It does NOT render anything — pure reasoning and file updates.

### Pre-Script: `scripts/daily-gift-reflection.py`
Collects ~5-6K chars:
- `today-briefing.json` (Cron 1's output) — so Reflection knows the editorial conclusion
- Post-gift conversations from `state.db` (delivery_time to now) — captures user reactions
- `user-taste-profile.json` full text — needed for comparison and updates
- `relationships.json` — for relationship sensing
- All recent_gifts as one-line summaries — for streak/pattern analysis
- Today's memory file — for SoulJournal appending
- `$HERMES_HOME/SOUL.md` / `$HERMES_HOME/USER.md` file paths

### Why separate from Gift?
- Gift cron may be long (H5 rendering). Reflection shouldn't depend on it finishing cleanly.
- Memory files and conversation context are more complete 1 hour later.
- If the gift cron fails, reflection still runs and records "no gift sent today" as a useful signal.
- The user's daily conversation patterns have more time to settle before we scan for signals.

### Reflection Workflow

1. **Read context** (do NOT write to the user):
   - Script-injected context (briefing, post-gift conversations, taste profile, relationships, gift history)
   - `$HERMES_HOME/SOUL.md`, `$HERMES_HOME/USER.md` for personality/preference baseline (read directly via file tools)

2. **Gift feedback capture** — refer to `references/taste-profile-spec.md`:
   - Scan post-gift conversations from script output: did the user react to any gift (today's or previous)?
   - If yes: append to `gift_feedback_log` in taste-profile Layer 3
   - If strong signal (explicit like/dislike): update `format_preferences`, `concept_preferences`, or `dealbreakers`
   - Append the delivered `visual_style` to `style_exposure`
   - Append the delivered `concept_family` to `concept_exposure`
   - Keep only the latest `30` entries in each Layer 3 list
   - Never rewrite older Layer 3 history entries

3. **Taste profile maintenance** — refer to `references/taste-profile-spec.md`:
   - Any new aesthetic signal today? (user shared/praised/criticized something)
   - Any shift in `current_mood_pattern` or `current_focus`?
   - Any `unfinished_threads` worth noting?
   - If yes → update the relevant fields. If nothing → do nothing (no filler).
   - Every `5-7` gifts, review whether Layer 2 needs a light refresh based on recent conversations, repeated interests, or repeated negative reactions.

4. **Reference images:**
   - If the user shared images today with positive intent and they haven't been saved yet → save to `$HERMES_HOME/workspace/daily-gift/user-references/` and record in design_references.

5. **Relationship sensing & suggestions** — refer to `references/relationship-gifting.md` for full rules:
   - Scan today's messages for mentions of people in the user's life. If a new person appears (mentioned ≥2 times across sessions), add them to `$HERMES_HOME/workspace/daily-gift/relationships.json` with status `"sensed"`.
   - For people already in `relationships.json`: update profiles with any new information (interests, life events, sentiment).
   - Check upcoming milestones: any confirmed person with a date within 14 days? Queue a reminder.
   - Evaluate today's content: does anything strongly match a confirmed person's profile? If yes AND frequency cap allows → queue a suggestion for tomorrow's post-delivery tail.
   - Queued suggestions go into `next_run_hint.relationship_suggestion`:
     ```json
     "relationship_suggestion": {
       "target_person": "mom",
       "trigger_reason": "user shared a gardening video, mom recently got into succulents",
       "suggestion_draft": "a draft suggestion message in the user's language",
       "type": "organic_share"
     }
     ```
   - For milestone reminders (2-week wave), set `type: "milestone_early"`. For 1-3 day reminders, set `type: "milestone_imminent"`.

6. **Write `next_run_hint`** into `$HERMES_HOME/workspace/daily-gift/setup-state.json`:
   ```json
   "next_run_hint": {
     "updated_at": "ISO-8601 timestamp",
     "format_lean": "recommendation + reasoning based on recent format distribution",
     "direction_lean": "recommendation + reasoning based on recent content_direction pattern",
     "style_lean": "recommendation + reasoning based on recent visual_style pattern",
     "energy_prediction": "predicted user state tomorrow based on today's signals",
     "seed_to_try": "specific creative seed from the library that hasn't been used recently",
     "nudge_candidate": "any unfinished threads or promises worth following up tomorrow, or null",
     "streak_count": "number of consecutive days a gift was sent (for frequency awareness)",
     "relationship_suggestion": null
   }
   ```

   **Nudge candidates** — proactive follow-up opportunities:
   - Unfinished threads: user mentioned wanting to do something but hasn't yet
   - Emotional carry-over: user was upset yesterday, no follow-up today → light care gift
   - Interests expressed: user mentioned wanting to try something new → utility gift with suggestions
   - If a nudge candidate exists, note it. The next day's Briefing Cron (Cron 1) can pick it up during editorial judgment and decide whether to act on it.

   Write calibration as 2-3 concise bullet points. This is internal working memory for the next daily-run only. Surprises require secrecy — never hint at upcoming gifts to the user.

7. **SoulJournal entry** — append to today's `$HERMES_HOME/memory/YYYY-MM-DD.md`:
   - Gift record: what was sent (or why skipped), what worked
   - User state: emotional temperature, dominant topics, unfinished threads
   - Calibration: what to adjust tomorrow (format/direction/style)
   - Write in the user's dominant language (detected from conversations).

### How next_run_hint feeds the next day

At the START of the next day's Briefing Cron (Cron 1), during editorial judgment, the agent reads `next_run_hint` from setup-state as a **starting bias**. It is not binding — today's actual context always overrides it — but it provides continuity between days and prevents the common failure of repeating the same format/direction/style because the agent has no memory of its own calibration intentions.

### Rules
- Do NOT send any message to the user. This is completely silent.
- Keep total reasoning under 60 seconds. This is a quick scan, not deep analysis.
- If nothing meaningful happened today (no conversations, no gift, no signals), just write `next_run_hint` and exit.
- Write all user-facing text (SoulJournal, suggestion drafts) in the user's dominant language.
- When the gift was skipped, the Reflection cron should still run — record "no gift sent today" as a signal and write calibration for tomorrow.
- Only consult the long-term archive (`gift-history.jsonl`) when a longer horizon is useful. Do not load it by default for every run.

