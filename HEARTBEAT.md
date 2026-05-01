# Daily Gift Heartbeat

## Platform Compatibility

**This file applies only to platforms with a built-in heartbeat mechanism** (e.g., OpenClaw's idle-triggered background tasks).

**Hermes Agent does not have a heartbeat mechanism.** On Hermes, the tasks described below are handled by:

- **Retry/recovery**: Each cron job's own fallback logic (see `references/daily-run-flow.md`)
- **Taste profile maintenance**: The Reflection cron (`delivery_time + 60min`)
- **SoulJournal & calibration**: The Reflection cron
- **Relationship sensing**: The Reflection cron
- **Memory flush**: Hermes's built-in `_session_expiry_watcher` (runs automatically when sessions expire)

If you are running on Hermes, you can safely ignore this file. The three-stage cron pipeline (Briefing → Gift → Reflection) covers all the responsibilities that heartbeat would handle on other platforms.

---

## Heartbeat Tasks (for compatible platforms only)

Use heartbeat runs for retry/recovery tasks only. Daily profile maintenance and calibration are handled by the dedicated Reflection cron job.

### Task File

If `$HERMES_HOME/workspace/daily-gift/heartbeat-tasks.jsonl` exists and contains pending tasks, process them.

Currently supported task types:

- `retry_api_config` — retry a previously failed API configuration

For `retry_api_config` tasks:

1. Check whether the cooldown has passed by comparing `cooldown_gifts` against how many gifts have been sent since the task was created.
2. If the cooldown has not passed, leave the task pending.
3. If the cooldown has passed, silently test the configured API endpoint.
4. If the test succeeds: update setup-state, remove the task.
5. If the test fails: increment `retry_count`. If `retry_count >= max_retries`, mark `exhausted`.
6. Never message the user about retry attempts.

If there are no pending tasks, respond with `HEARTBEAT_OK`.
