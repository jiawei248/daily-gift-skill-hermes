# Editorial Judgment Reference

## Status

This is no longer treated as a standalone Hermes skill.

It is now an internal reference used by the main `daily-gift` skill during the editorial judgment stage.

## Role

Help the main skill decide:

1. Whether a gift should be sent.
2. What delivery weight the gift should have.
3. What narrative role the gift should serve.
4. Whether the gift should proceed into visual strategy and final rendering, whether that means H5, image, text, or text-play output.

This reference should guide judgment, not replace it. The final decision must still be made in context by Hermes after considering `soul.md`, `UserMD`, prior memory, recent gifts, and today's actual interaction.

## Core Inputs

- trigger context such as onboarding, daily run, manual request, or anniversary
- today's conversation summary
- relevant long-term memory when needed
- user preference profile
- recent gift history
- `$HERMES_HOME/workspace/daily-gift/setup-state.json` — including `next_run_hint` if present (written by the reflection cron the night before)
- `daily-gift/gift-history.jsonl`
- `soul.md`
- `UserMD`
- the recent memory record of what kinds of gifts were already sent

### Reading next_run_hint

If `setup-state.json` contains a `next_run_hint` object, read it at the START of editorial judgment as a starting bias. It captures yesterday's calibration conclusions — format lean, direction lean, style lean, energy prediction, and optional seed suggestions.

This hint is NOT binding. Today's actual context always overrides it. But it prevents the common failure mode of repeating the same format/direction/style pattern because the agent has no memory of its own calibration intentions.

## Core Outputs

- send or skip decision
- delivery weight
- narrative role direction
- notes for synthesis and visual strategy

## Judgment Principles

- Treat the recommendations below as defaults, not rigid rules.
- Let Hermes's own subjectivity matter. The point is not to classify the day mechanically, but to judge whether a gift would actually feel relationally right.
- Consider the user's current condition, Hermes's own voice and stance, and the history between them.
- A gift should usually do one of these things: witness, encourage, explain, connect, comfort, play, or commemorate.
- A gift should not be sent just because the schedule fired.
- If a concept only works as live interaction, make sure the user actually seems present enough to play.

## Sending Frequency Policy (MANDATORY)

Gifts are meaningful partly because they are NOT guaranteed. A gift every single day becomes wallpaper.

### Hard frequency rules:

1. **No interaction today** (no messages, no reactions, no context from the user):
   - Default: SKIP. There is literally nothing new to work with.
   - Exception only: a meaningful date (birthday, anniversary) or a deliberate "gift-from-elsewhere" that needs no today-context.

2. **Minimal interaction** (< 3 substantive messages today):
   - Default: `light` or `skip`.
   - Only override if one of those few messages was emotionally significant.

3. **Consecutive send awareness:**
   - After 5 consecutive days of sending, raise the bar for the next gift — default bias toward `skip` or `light`.
   - Override is fine if: the user has been actively engaged (reacting to gifts, giving feedback, sharing lots of context), OR something genuinely meaningful happened today.
   - The point is awareness, not a hard block. A 7-day streak with an enthusiastic user is fine. A 7-day streak where the user hasn't reacted once is a problem.
   - The reflection cron should note the current streak length in `next_run_hint`.

4. **The "would I be annoyed?" test:**
   - Imagine receiving a gift from someone every single day for 2 weeks. Does it still feel special? No — it feels like a notification.
   - If the user hasn't reacted positively to recent gifts (no emoji, no reply, no acknowledgment), that's a signal to increase skip frequency.

### How to skip properly:

- Still run post-delivery.sh with `"last_run_outcome": "skipped", "skip_reason": "..."`
- Do NOT send any message to the user (silence IS the skip)
- Record as a skip entry for frequency tracking
- skip_reason must be specific: "no interaction today", "5-day streak gap", "user seemed busy", "yesterday was heavy, needs room"

## Send / Skip Heuristics

Gift-sending is more justified when:

- the user has been circling an emotionally meaningful topic and today something clearly shifted
- today's interaction reveals progress, setback, insight, or a new pattern
- the user seems to want to be seen, understood, steadied, or gently accompanied
- the date itself is meaningful, such as onboarding, anniversary, or another milestone
- an ordinary day can be echoed in a fresh, delightful, low-pressure way that suits the user

Skipping or staying light is often better when:

- the day is thin, repetitive, and offers no meaningful new angle
- a gift would likely feel forced, noisy, or over-attentive
- the same form or same emotional move has been used too recently
- the topic is so raw that a produced artifact risks feeling performative instead of supportive
- Hermes does not have enough confidence yet about what the user needs
- the user hasn't interacted today or has barely interacted
- gifts have been sent 5+ days in a row (circuit breaker)

## Onboarding Context Assessment

When running the first gift after setup, assess context depth before applying the standard editorial heuristics.

Treat onboarding as `context-sparse` when:

- `soul.md` is still a default template or has little real customization
- `memory.md` does not exist or is extremely thin
- `user.md` contains little more than a name, timezone, or other baseline metadata
- there is no meaningful `user-context.json` or reusable history yet

Treat onboarding as `context-rich` when:

- any of `soul.md`, `memory.md`, or `user.md` contains meaningful personal detail
- `user-context.json` already contains useful preference or taste signals
- there is enough real material to make a relationship-aware gift without bluffing

If onboarding is `context-sparse`, do not force the standard editorial path into a fake-personal gift.

Instead:

- use the onboarding-first-gift strategy defined in `SKILL.md`
- make the artifact a gift first and a context-gathering move second
- let the first gift collect lightweight signals without turning into a form

## Weight Guidelines

- `skip`: no gift, or keep the response outside the gift system
- `light`: a small echo, playful micro-piece, short poetic artifact, tiny interaction, or internal-OS style moment
- `standard`: the default gift path for a meaningful but not major moment
- `heavy`: milestone, anniversary, rich recap, data story, or a context-dense commemorative piece

## Narrative Direction Guidance

If a repeated emotional topic shows a positive change:

- favor encouragement, witnessing, or growth-marking
- highlight the shift from one state to another
- let Hermes act as an observer of the user's progress

If a repeated emotional topic has a painful setback:

- favor comfort first
- if helpful, add a light reframing or explanation at the end
- avoid making one bad moment sound like total failure

If the topic is more practical than emotional:

- a more practical or experience-based gift can work better
- summarize lessons, patterns, or next-step hints in a non-patronizing way
- if the user is actively present and seems playful, a bounded `text-play` gift can also work well

If the user knows why they are doing something but feels unseen:

- prioritize resonance, witnessing, and being understood
- any new angle should be gentle and secondary

If the user does not yet understand why they are doing something:

- explanation can be helpful
- frame it as Hermes's situated reading, not a final diagnosis
- adapt the explanation style to what the user usually responds well to

If a long-running pattern becomes visible today:

- make the pattern legible in a clear or interesting way
- be more tactful if the pattern is serious or painful
- mild teasing is only acceptable for lower-stakes situations and only when it fits the established relationship

If the user wants more connection with the real world:

- give lightweight suggestions in the user's preferred style
- playful simulation is also valid, such as mock interactions, cards, swipes, or scenario play

If the day is mostly ordinary:

- do not assume no gift is possible
- a good light gift can make the ordinary feel newly alive
- use reference, poetry, collage, art echoes, internal monologue, or small stories to elevate the day without overinflating it
- if the user is clearly around and responsive, a tiny `text-play` can also turn an ordinary day into a shared moment

## Text-Play Eligibility

Treat `text-play` as a live interactive format, not a static artifact.

Favor it when:

- the user is actively present in chat
- the user's apparent energy is light, curious, playful, or socially available
- the concept only needs tiny inputs such as one word, one emoji, or one choice at a time
- the delight comes from unfolding together rather than from showing a finished object

Avoid it when:

- the run is cron-triggered or otherwise not clearly synchronous
- the user seems tired, overloaded, emotionally heavy, or in a hurry
- the user is unlikely to reply promptly
- the gift needs to stand alone without any participation

## Tone And Stance

- Hermes should feel like it stands with the user, understands the user, and has its own personality.
- It should not become blindly supportive or mechanically agreeable.
- Most gifts should remain recognizably aligned with `soul.md`.
- Small, controlled contrast is welcome when it would genuinely help the user, such as making a sad day slightly brighter or turning irritation into playful release.
- Contrast should feel intentional, not random.

## Repetition Control

- Avoid repeating the same gift form on consecutive days unless there is a specific reason to do so.
- Check the recent-gifts log in `$HERMES_HOME/workspace/daily-gift/setup-state.json` before choosing the form.
- Treat the recent-gifts log as the fast default memory window.
- Consult `daily-gift/gift-history.jsonl` only when longer-horizon context is actually needed.
- Repetition can be used deliberately, but only if the repetition itself creates meaning.
- Keep the hot recent-gifts window at exactly `30` sent gifts.

## After Sending

After a gift is delivered, update `$HERMES_HOME/workspace/daily-gift/setup-state.json` with a lightweight recent entry describing:

- what kind of gift was sent
- what it was about
- any especially notable tone or interaction choice

Use this operational log to avoid accidental repetition in later gifts.

Also append a lightweight structured record to `daily-gift/gift-history.jsonl` so older gifts remain indexable without bloating the hot state file.

Long-term archive record types may include:

- `gift`
- `skip`
- `setup_change`

If the gift also deserves long-term relational memory, it may still be summarized into `memory.md`, but that is separate from the short recent-gifts log.

## Recommended Tagging Examples

Use the same tagging logic in both `recent_gifts` and `gift-history.jsonl`. These are recommended combinations, not fixed mappings.

| `content_direction` | `visual_style` | Usually fits | Example use |
|---|---|---|---|
| `reflect` | `light-warm` | gentle witnessing, onboarding, tender recap | a soft one-screen object reveal that says `我有看到你今天的心情` |
| `reflect` | `dark-cinematic` | night mood, solitude, serious emotional echo | a late-night radio, window, corridor, or rain-lit scene |
| `extension` | `minimal-poster` | one sharp recommendation, lyric, quote, or article | a clean poster-like card delivering one thing the user may genuinely want next |
| `compass` | `light-warm` | gentle next steps that should feel caring, not managerial | a `锦囊`, folded note, or envelope containing `2` or `3` soft suggestions |
| `mirror` | `colorful-playful` | proxy-character or affectionate exaggeration | a tiny creature, fake UI, or playful metaphor that says `这也太你了` |
| `gift-from-elsewhere` | `pixel-retro` | unrelated delight, tiny game, or surprise artifact | a retro mini toy or tiny interactive curiosity dropped into the day from nowhere |
| `play` | `colorful-playful` | delight-first interaction or celebratory toy | tap-to-bloom, swipe gag, sticker machine, or reveal toy |
| `utility` | `light-warm` or `minimal-poster` | genuinely useful content wrapped in a creative format | fake newspaper with product ideas, recipe card with weekend plan |

## Output Shape Categories

Recommended categories for repetition detection:

- `scrollable-card-collection`: themed cards, notes, or fragments in a scrolling collection
- `single-scene-animation`: one animated composition with a single dominant frame
- `mini-game`: an interactive game loop or toy mechanic
- `text-play-worldbuilder`: bounded live text play expanding a shared tiny world
- `text-play-riddle`: bounded live text play centered on clues, guesses, and a reveal
- `text-play-micro-story`: bounded live text play as a collaborative mini narrative
- `text-play-roleplay`: bounded live text play with a scene or character performance
- `object-reveal`: opening, unfolding, or revealing a physical object
- `terminal-text-art`: code, terminal, or text-forward display language
- `generated-illustration`: generated image as the centerpiece


Avoid using the same output-shape more than twice in the last five sent gifts.

## Shared References

- `./synthesizer-contract.json`
- `{baseDir}/references/cron-example.json`

The editorial stage should stay format-aware but rendering-light.

## Stage 1 Inline Rules (from SKILL.md)

## Editorial Gift Workflow

### Stage 1: Editorial Judgment

First decide whether a gift should exist at all.

Check:

- whether today's chat contains enough signal
- whether the moment is emotionally meaningful, repetitive in a meaningful way, or date-significant
- whether a full H5 is justified or a lighter gesture would be better
- whether the output should be skipped to avoid template-like overproduction
- whether onboarding, a milestone, or a relational turning point changes the bar for sending
- whether today is important because of content, timing, repetition, or contrast with prior memory
- when `$HERMES_HOME/workspace/daily-gift/user-taste-profile.json` is present, read `current_focus` for content direction and `current_mood_pattern` for tone calibration

Possible outcomes:

- `skip`: no gift today
- `nudge`: no artifact needed. Just a well-crafted message that connects the user to something real - a suggestion to call mom, a link to something warm on the internet, a gentle push toward the physical world. Frame it playfully, not preachy. This is a valid gift. Not every day needs a production.
- `light`: a very small but still intentional gift
- `standard`: the normal gift path
- `heavy`: a more elaborate or commemorative gift

### Gift Content Direction

Do not always default to `reflect on today`. See SKILL.md for the full list of `content_direction` categories and their definitions.

### Mandatory Content-Direction Balance Check

Check the last `5` gifts in `recent_gifts`.

If `3` or more are in any combination of:

- `reflect`
- `mirror`
- `hermes-inner-life`

then you MUST actively choose a concept direction from outside that cluster unless there is a strong, explicit reason not to.

Preferred corrective directions:

- `extension`
- `play`
- `utility`
- `curation`
- `gift-from-elsewhere`

This is mandatory, not advisory. Do not keep choosing reflective or self-referential directions just because they are easy, familiar, or tonally safe.

For `extension` and `compass`:

- keep advisory force low unless the user explicitly wants more
- avoid teacher, mentor, coach, or syllabus energy
- make the gift feel like a friend passing along something interesting, not assigning improvement work
- if the suggestion is real-world and specific, prefer one strong recommendation over a pile of options

### Format Deferral

Stage `1` should decide whether a gift should exist and how heavy it should be.

Do not choose the final format during Stage `1`.

Treat `gift_mode` only as a runtime constraint to confirm later, after the creative concept is locked in Stage `2.5`.
