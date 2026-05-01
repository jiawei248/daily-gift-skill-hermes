# Known Pitfalls — Daily Gift Cron

Operational lessons learned from debugging cron failures. Updated for the three-stage cron pipeline (Briefing → Gift → Reflection).

## 1. Cron Skill Name Must Use Directory Name (Hyphen)

The skill directory is `daily-gift` (hyphen) but the SKILL.md `name` field historically used `daily_gift` (underscore). Cron jobs' `skills` array **must use `daily-gift`** (the directory name).

Using `daily_gift` causes `skill(s) not found and were skipped` — the cron agent runs without any skill instructions and produces empty or broken output.

- Correct: `skills: ["daily-gift"]`
- Wrong: `skills: ["daily_gift"]`

## 2. Model Complexity Requirements

This skill is extremely complex (350+ line SKILL.md, 10+ reference files to read just-in-time, multi-stage workflow). Lightweight or mid-tier models **cannot handle it**:

- **Kimi K2.5**: Returns empty responses. Cannot follow multi-stage instructions.
- **Smaller models**: May hallucinate API endpoints, producing 404 errors.

Use a frontier model capable of long-context multi-step reasoning:
- ✅ Claude Opus 4.6 (confirmed working)
- ✅ GPT-4o (expected to work)
- ❌ Kimi K2.5 (confirmed failing)

## 3. Cron "ok" Status ≠ Content Produced

The cron system marks `last_status: ok` even when the agent response is empty. Always check the actual output file to verify:

```bash
# Check latest output
ls -lt ~/.hermes/cron/output/<job_id>/
# Read the response section
tail -20 ~/.hermes/cron/output/<job_id>/<latest>.md
```

An empty `## Response` section means the agent failed silently.

## 4. Image API 404 May Be a Skill-Loading Failure

When the skill fails to load (pitfall #1), the agent has no instructions and may hallucinate random API endpoints, producing 404 errors that look like API issues but are actually skill-loading failures.

**Diagnostic order:**
1. First check if the skill loaded (look for "skill(s) not found" in the cron output)
2. Then check if the model is capable enough (look for empty response)
3. Only then investigate actual API/network issues

## 5. Timeout with Slow Models

The cron idle timeout is 600 seconds. Complex gift generation with slow models (Kimi K2.5 took 1182s) will be killed. Symptoms: `TimeoutError: Cron job idle for Xs (limit 600s)`.

Solution: Use a faster frontier model, or simplify the cron prompt.

## 6. Telegram Delivery DNS Errors

Occasional `httpx.ConnectError: [Errno 8] nodename nor servname provided` on delivery. This is a transient network issue — the gift was generated but couldn't be delivered. The gift file still exists locally and can be manually sent.

## 7. Stale Briefing File

`today-briefing.json` persists across days. The Gift cron's pre-script (`daily-gift-exec.py`) checks the `date` field — if it doesn't match today, the file is treated as missing and fallback mode activates. However, if timezones are misconfigured, a stale briefing from yesterday could pass the date check. Ensure `timezone` in `setup-state.json` matches the actual cron execution environment.

## 8. Onboarding May Create Only 2 of 3 Required Crons

The three-stage pipeline requires Briefing + Gift + Reflection cron jobs. However, onboarding has historically created only Gift + Reflection, missing the Briefing cron entirely. This causes:

- Gift cron's pre-script (`daily-gift-exec.py`) finds no `today-briefing.json` or a stale one → falls back to rough context mode every day
- Editorial quality is lower because the full Stage 1 reasoning never runs
- The agent in fallback mode may make bad skip/send decisions

**Diagnosis**: Run `cronjob list` and count daily-gift-related jobs. If only 2 exist, the Briefing cron is missing.

**Fix**: Create the Briefing cron (delivery_time - 30min, script: `daily-gift-briefing.py`, deliver: local, skills: `["daily-gift"]`) and add `briefing_cron_id` + `briefing_time_local` to setup-state.json.

**Prevention**: `setup-flow.md` now has a mandatory Cron Completeness Verification step. After creating crons, list them and confirm all 3 exist before completing setup.

## 9. Old Cron Scripts vs New Three-Stage Scripts

When upgrading from the original two-cron setup, the Gift cron may still reference the old `daily-gift-context.py` script instead of the new `daily-gift-exec.py`. Similarly, Reflection may use `daily-gift-reflection-context.py` instead of `daily-gift-reflection.py`.

**Symptoms**: Gift cron runs but doesn't respect briefing decisions; uses rough context dump every time even when briefing exists.

**Fix**: Update each cron job's `script` field to the correct filename, and ensure the new scripts are **copied** (not symlinked — see pitfall #13) into `~/.hermes/scripts/`:
```bash
cd ~/.hermes/scripts
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-briefing.py .
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-exec.py .
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-reflection.py .
chmod +x daily-gift-briefing.py daily-gift-exec.py daily-gift-reflection.py
```

## 10. Duplicate Prevention: Early-Morning Sends Block Same-Day Delivery

If a gift is sent after midnight (e.g. 01:18) as a late delivery for yesterday, the Gift cron at 22:00 sees `last_sent_at` on today's date and skips, thinking it already sent today's gift.

**Root cause**: The old logic compared `last_sent_at`'s date against today's date — a simple calendar-day check.

**Fix**: Use time-window logic instead. Only treat a gift as "already sent for today" if `last_sent_at` falls within 4 hours before the scheduled delivery time. For a 22:00 delivery, only 18:00–22:00 same-day gifts should block. A 01:18 send is yesterday's late delivery and should not block.

This is now documented in `daily-run-flow.md` under "Duplicate Prevention (Time-Window Logic)" and baked into the Gift cron prompt.

## 11. Silent Skips Leave User Confused

The original design had the Gift cron reply `[SILENT]` on skip days. This means the user receives nothing — no gift, no explanation. Over consecutive skip days, the user may think the system is broken.

**Fix**: On skip, send a brief 1-2 sentence warm message explaining why (e.g. "今天聊得不多，小狗攒着灵感明天给你～"). This is now the standard behavior in `daily-run-flow.md` and the Gift cron prompt.

## 12. Image Model Default: Gemini Flash Has Weak Photographic Realism

The original default image model (`google/gemini-3.1-flash-image-preview`) produces images with strong "AI feel" — perfect symmetry, uniform textures, pseudo-glyphs instead of real text, objects fused into surfaces, global illumination with no identifiable light source.

**Fix**: Default model changed to `openai/gpt-5.4-image-2` with fallback chain: gpt-5.4-image-2 → gpt-image-1 → gemini-3.1-flash. Setup-state now includes `fallback_models` array. `render-image.sh` auto-injects genre-specific "realism booster" prompts and tries fallback models automatically.

**Key realism principles** (added to `image-integration.md` and all genre files):
- Specify a real camera/phone in photographic prompts ("shot on iPhone 15 Pro")
- Every scene needs one identifiable light source with consistent shadows
- Objects must have physical weight, material texture, and interaction with surfaces
- Composition should feel slightly off-center, human, not algorithmic
- NOT about making things look old/grungy — about making them look real

## 13. Symlinked Scripts Blocked by Path Traversal Guard

The cron scheduler (`cron/scheduler.py`) resolves script paths with `.resolve()`, which follows symlinks to their real target. If scripts in `~/.hermes/scripts/` are **symlinks** pointing to the skill directory (e.g. `~/.hermes/skills/openclaw-imports/daily-gift/scripts/`), the resolved path is outside `~/.hermes/scripts/` and gets blocked:

```
Blocked: script path resolves outside the scripts directory (/Users/.../.hermes/scripts): 'daily-gift-briefing.py'
```

**Fix**: Copy scripts instead of symlinking:
```bash
cd ~/.hermes/scripts
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-briefing.py .
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-exec.py .
cp ~/.hermes/skills/openclaw-imports/daily-gift/scripts/daily-gift-reflection.py .
chmod +x daily-gift-briefing.py daily-gift-exec.py daily-gift-reflection.py
```

**Caveat**: Copied scripts won't auto-update when the skill is updated. After skill updates that change pre-scripts, re-copy them.

**Upstream fix**: `cron/scheduler.py` line ~383 uses `path.resolve()` which follows symlinks. A fix could check that the symlink source (not target) is within scripts_dir, or use `path.absolute()` instead of `path.resolve()`.

## 14. Three Scripts Must Be Executable

The three pre-scripts (`daily-gift-briefing.py`, `daily-gift-exec.py`, `daily-gift-reflection.py`) live in the skill's `scripts/` directory. Setup should `chmod +x` them along with the shell scripts. If a pre-script fails to execute, the cron session gets no context — Briefing will default to SKIP, Gift will enter fallback mode, Reflection will have limited data.
