# Relationship Gifting

This module extends daily-gift from "给用户送礼" to "帮用户经营重要关系"。

The agent passively learns about important people in the user's life through conversation, and offers lightweight gifting suggestions at natural moments.

## Core Principles

1. **Never feel like a CRM.** This is not contact management. It's a friend who remembers the people you care about.
2. **Passive first, active later.** The agent listens and remembers before it ever suggests anything.
3. **Evidence-based suggestions.** Every suggestion must cite something the user actually said. Never guess blindly.
4. **Soft language, always.** Use possibility words (可能、也许、说不定), never certainty. The agent is offering a thought, not issuing a task.
5. **Respect silence.** If the user doesn't respond to a suggestion, that IS the response. Move on.

## Relationship Lifecycle

### Stage 1: Passive Sensing

During the reflection cron, scan today's messages for relationship signals:

- Direct mentions: "我妈说...", "今天和小A吃饭", "男朋友又..."
- Emotional context: complaints, gratitude, missing someone, excitement about someone
- Shared content that clearly involves another person

At this stage:
- Record an internal note in `relationships.json` with status `"sensed"`
- Include: approximate relationship type, name/nickname used, context of first mention
- Do NOT notify the user. Do NOT suggest anything. Just listen.

### Stage 2: Light-Touch Confirmation

Wait for a **natural trigger point** — a moment where suggesting feels organic, not forced:

- User shares something that genuinely fits someone they've mentioned
- A relevant holiday is approaching for that relationship type
- User expresses a sentiment about that person ("好久没见我妈了")

At this point, the agent may say something like:

> "你上次提到妈妈喜欢多肉植物，最近刚好看到你分享的那个小花园的内容，说不定她会觉得挺有意思的，要不要做个小东西发给她？"

Key rules for this message:
- **Must cite specific evidence** the user previously shared (不能凭空编)
- **Use soft possibility language**: 说不定、也许、可能会喜欢、不知道她会不会...
- **Frame as a thought, not a recommendation**: "我想到..." not "我建议你..."
- **Keep it short** — one sentence of context + one sentence of suggestion, max
- **Never guilt-trip**: no "你好久没联系她了" or "她可能在等你"

If the user responds positively → person moves to status `"confirmed"`, agent may ask:
> "对了，她生日是什么时候来着？我帮你记着，到时候提前提醒你"

If the user ignores or declines → set `declined_count += 1`. See Decay Mechanism below.

### Stage 3: Gradual Enrichment

Once a person is confirmed, their profile grows passively from future conversations:

- "我妈最近迷上养多肉" → interests update
- "她不喜欢太花哨的东西" → aesthetic preference
- "她下周要去日本玩" → life context
- "妈妈今年60了" → age/birthday inference

The agent NEVER asks the user to sit down and fill in a profile. Information comes naturally or not at all.

The only thing the agent may proactively ask (once, at confirmation time):
- Birthday date (if not already known)
- One other date that matters for this relationship (anniversary, etc.)

Everything else: passive accumulation only.

### Stage 4: Active Service

Once a person has status `"confirmed"` + enough profile data:

**A) Milestone Reminders (automatic)**

Two-wave structure:

| Timing | Content |
|---|---|
| 2 weeks before | "再过两周就是妈妈生日了。根据她喜欢xxx，实体礼物的话，也许可以考虑xxx / xxx / xxx？如果你想的话，我也可以做一个电子的xxx给她。" |
| 1-3 days before | "妈妈生日后天就到啦。需要我帮忙做点什么吗？" |

Milestone types:
- Birthdays (must be user-provided date)
- Relationship-inferred holidays (see Auto-Inferred Holidays table)

**B) Occasional Sharing Suggestions (organic)**

When today's user content happens to match someone's profile well:
- Frequency cap: **max 1-2 times per week across ALL relationships combined**
- Only when match quality is genuinely high (not forced)
- Placed AFTER the user's own daily gift, as a separate lightweight aside
- Format: brief, casual, one thought — not a formal proposal

**C) Manual-Trigger Gift Flow**

If the user says yes to a suggestion → enters manual gift flow but with modifications:
- `taste_profile` = the recipient's profile, not the user's
- `tone` = the relationship dynamic between user and recipient
- `content_source` = shared memories, inside jokes, things the user has mentioned about this person
- Format bias: 回忆展示 / 创意回忆录 / 回忆小游戏 / 照片拼贴 / 时间线 tend to work well for gifts-to-others
- Delivery: generate the artifact → give to user → user sends it themselves (agent never sends directly to the other person)

## Auto-Inferred Holidays

Based on relationship type, the agent automatically knows to remind for:

| Relationship | Auto-remind holidays |
|---|---|
| 母亲 | 母亲节 (5月第2个周日) |
| 父亲 | 父亲节 (6月第3个周日) |
| 伴侣/恋人 | 情人节 (2.14)、七夕、520 |
| 老师/导师 | 教师节 (9.10) |
| 闺蜜/好友 | — (only birthday) |

The agent does NOT need to ask about these. If the relationship type is known, the holiday is known.

Dates the agent DOES need to ask:
- The person's birthday
- Relationship-specific anniversaries (恋爱纪念日, 结婚纪念日, etc.)

## Data Structure

File: `$HERMES_HOME/workspace/daily-gift/relationships.json`

```json
{
  "max_capacity": 8,
  "people": [
    {
      "id": "mom",
      "name": "妈妈",
      "relationship_type": "母亲",
      "status": "confirmed",
      "first_sensed": "2026-03-20",
      "confirmed_date": "2026-03-25",
      "birthday": "1967-05-12",
      "important_dates": [
        { "label": "退休纪念", "date": "2025-09-01" }
      ],
      "personality_notes": "务实、不喜欢花哨、喜欢实用的东西",
      "aesthetic_preferences": "简约、自然、暖色调",
      "current_interests": ["多肉植物", "养生", "旅游"],
      "gift_history": [
        { "date": "2026-04-10", "type": "h5", "concept": "多肉花园回忆册", "feedback": "positive" }
      ],
      "declined_count": 0,
      "last_suggestion_date": null,
      "notes": "用户经常提到她，语气亲近但有时有点小抱怨"
    }
  ]
}
```

### Status values:
- `"sensed"` — agent noticed this person exists, no action taken
- `"confirmed"` — user has responded positively to at least one suggestion involving this person
- `"declined"` — user explicitly said not to suggest for this person
- `"dormant"` — decay mechanism triggered, paused suggestions

## Decay Mechanism

Tracks per-person `declined_count`:

| declined_count | Effect |
|---|---|
| 1 | Normal — maybe the timing was off |
| 2 | Reduce suggestion frequency for this person by 50% |
| 3 | Set status to `"dormant"` — stop all proactive suggestions |

A person can exit dormant if:
- User spontaneously mentions wanting to do something for them
- User explicitly asks to reactivate

The agent NEVER says "你之前拒绝了xxx，要不要重新考虑？" — that's guilt-tripping.

## Privacy Boundaries

The agent must evaluate before suggesting:

**DO suggest sharing:**
- Lighthearted / fun content the user shared
- Creative work the user is proud of
- Content that clearly matches the recipient's known interests
- Shared experiences or memories

**DO NOT suggest sharing:**
- Private emotional venting about the user's own struggles
- Complaints about the recipient themselves
- Work stress or professional frustrations (unless the recipient is clearly in that context)
- Anything the user shared in a tone suggesting they want it kept private
- Relationship problems between user and the recipient

When in doubt: don't suggest.

## Suggestion Language Examples

Good (soft, evidence-based, casual):

> "你前几天发的那个手工陶艺的视频，说不定你妈会觉得挺好玩的——她之前不是说想学点手工吗？如果你想的话我可以做个小东西。"

> "下周就520了诶，要不要给男朋友整个什么小惊喜？上次你提到你们一起看星星那次他特别开心，说不定可以做个跟那个有关的。"

Bad (too formal, guilt-trippy, or baseless):

> ❌ "建议您为母亲准备一份母亲节礼物。"
> ❌ "你好久没给妈妈送东西了，要不要考虑一下？"  
> ❌ "根据关系维护策略，现在是一个合适的触发时机。"
> ❌ "你妈妈可能会喜欢一个礼物。"（没有任何依据）

## Integration Points

### Reflection Cron (23:00)

Add to the reflection cron's responsibilities:

1. **Scan for relationship signals** — new people mentioned, new info about known people
2. **Update profiles** — add new interests, context, or sentiment notes
3. **Check upcoming milestones** — any dates within 14 days? Within 3 days?
4. **Evaluate daily content** — is there anything today that strongly matches a confirmed person's profile?
5. **Prepare suggestions** — if warranted, queue a suggestion for tomorrow's gift delivery tail

### Gift Cron (22:00) — Post-Delivery Tail

After the user's daily gift is sent (or skipped), check if the reflection cron queued a relationship suggestion:

- If yes AND frequency cap not exceeded → append the suggestion as a separate, lighter message
- If no → do nothing

The relationship suggestion is ALWAYS separate from and after the user's own gift. Never merge them.

### Manual Gift Flow

When triggered by user acceptance:

1. Load the recipient's profile from `relationships.json`
2. Ask user briefly what they want to convey (or infer from context)
3. Run the normal creative pipeline with these overrides:
   - `taste_profile` → recipient's aesthetic_preferences + personality
   - `tone_reference` → the user↔recipient relationship dynamic
   - `content_seeds` → shared memories, things user has mentioned about this person
   - `format_bias` → lean toward: 回忆展示, 时间线, 互动小游戏, 照片拼贴, 书信体
4. Generate artifact
5. Deliver to USER (never directly to recipient)
6. Record in the person's `gift_history`

## Capacity & Limits

- Maximum tracked people: **8**
- Maximum suggestions per week (across all people): **2**
- Minimum gap between suggestions for the same person: **7 days**
- Milestone reminders don't count toward the suggestion cap
- Agent never adds a person without at least 2 separate conversation mentions
