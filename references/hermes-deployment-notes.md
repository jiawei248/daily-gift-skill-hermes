# Hermes Cron Deployment Notes

When running on Hermes (not OpenClaw), cron jobs execute in **isolated sessions** without main-agent context. This file documents the architecture and required adaptations.

## Architecture: Three-Stage Cron Pipeline

Hermes daily runs use three independent cron jobs instead of a single main-session trigger:

| Cron | Time | Pre-Script | Role |
|---|---|---|---|
| **Briefing** | `delivery_time - 30min` | `daily-gift-briefing.py` | Stage 1: Editorial Judgment |
| **Gift** | `delivery_time` | `daily-gift-exec.py` | Stage 2 → Stage 4 + Format Selection + Delivery |
| **Reflection** | `delivery_time + 60min` | `daily-gift-reflection.py` | Long-term maintenance |

See `references/daily-run-flow.md` for complete pipeline documentation.

## Key Differences from OpenClaw

### 1. No Main-Session Context

Hermes cron runs in isolated sessions — no access to today's conversations, no main-agent context window.

**Solution**: Each cron job has a pre-script (Python) that reads `state.db` and local files, outputting structured context that gets injected into the cron agent's prompt. The Briefing script provides the richest context (~6-8K chars including FTS5 keyword recall of relevant history).

### 2. No Heartbeat Mechanism

Hermes does not have OpenClaw's idle-triggered heartbeat. All maintenance tasks (taste profile, SoulJournal, relationship sensing, next_run_hint) are handled by the dedicated Reflection cron.

Hermes does have `_session_expiry_watcher` which flushes memories when sessions expire — this is a bonus context source but not relied upon.

### 3. Skill Name Resolution

Hermes resolves skills by **directory name** (`daily-gift` with hyphen), NOT the `name:` field in SKILL.md frontmatter.

When registering cron jobs, use: `skills: ["daily-gift"]`

**Symptom of mismatch**: `"skill(s) not found and were skipped"` in cron output.

### 4. Model Selection

This skill is complex — 350+ line SKILL.md, 15+ reference files, multi-stage reasoning workflow.

Cron jobs should inherit the user's current Hermes agent/runtime default model. Do not hardcode a provider-specific model slug in reusable examples; if the local cron API requires an explicit `model`, copy the active agent model from Hermes config at setup time.

Use a model capable of long-context multi-step reasoning. Lightweight models may return empty responses or drop required workflow steps.

### 5. Output Hygiene

Cron final response is delivered **directly** to the user. The cron prompt MUST include explicit rules:
- No internal reasoning or thinking process
- No file paths, JSON, or variable checks
- Only the gift + delivery message, or a brief 1-2 sentence warm skip message when no gift is sent
- Delivery messages must match SOUL.md personality and use the user's dominant language

### 6. Empty Responses Count as Success

Hermes marks cron runs as `last_status: "ok"` even when the response is empty. Always check actual output files at `~/.hermes/cron/output/<job_id>/` to verify real success.

### 7. Briefing Fallback

If Cron 1 (Briefing) fails for any reason, Cron 2 (Gift) automatically detects the missing `today-briefing.json` and falls back to the full workflow (Stage 1 → Stage 4, including Format Selection) using rough context from its own pre-script. Quality is lower but functionality is preserved.

## User-Agnostic Design

All cron prompts and pre-scripts are **user-agnostic**:
- No hardcoded usernames, agent nicknames, languages, or platform references
- Personality comes from `SOUL.md` (read by the LLM at runtime)
- Timezone and config come from `setup-state.json`
- Pre-scripts use generic labels ("User" / "Agent") for conversation roles
- The LLM adapts language, tone, and naming from SOUL.md context
