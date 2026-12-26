# Karchu Vechha

Tells a household, in its own language, when a real price story changes what it pays each month, and when it does not.
Built for the Sarvam Year-End Hackathon, Save More Money track.

- Design: https://claude.ai/artifact/9ZPcLvke65wEgG9pCaaDPM
- Diagrams and lessons from similar projects: `docs/architecture.html`
- Deadline: 12 AM IST on December 30, 2026. December 29 is the last full day. Our own target is 6 PM on December 29.

## Track Sarvam credits (most important rule)

We get **1,000 credits for the whole hackathon**. Building, testing, the demo and judges all share them.
Sarvam documents no balance API, so we keep our own count in `SARVAM_CREDITS.md`.

**Before any call to Sarvam**

1. Read the last balance in `SARVAM_CREDITS.md`.
2. Estimate the cost from the price table in that file.
3. Ask Ullas first if a run is likely to cost more than 5 credits, or if the balance is under 150.

**After any run that called Sarvam**

4. Add a row: date, what ran, calls, estimated credits, balance left. Failed runs count too.
5. Tell Ullas what it cost and what is left.
6. When Ullas shares "Credits Left" from the dashboard (Settings, Billing), add a correction row. The dashboard is always right.

**In the code**

- Every Sarvam call goes through one module, the Sarvam gate. Nothing else may call `api.sarvam.ai`.
- The gate estimates the cost, refuses the call if a cap would be passed, and then records the actual cost in rupees. Count rupees, not requests: a translation can cost 100 times a Prism check.
- Caps: per person per day, whole app per day, and a total cap that leaves 150 credits for judging. Keep the counts in a database, not in memory, because free servers restart.
- Automated tests use a fake Sarvam. Real calls happen only in scripts named `live_*`, started by hand.
- Save every real response used in testing and replay it. Do not pay twice for the same input.
- HTTP 402 means credits have run out: stop, never retry. On 429 or 5xx, retry once at most. Turn off the SDK's own retries.
- Translate fixed sentences once, save them, and let code fill in the numbers. Save spoken audio by text, language and voice.

## Product rules

- Models read words. Plain code does every sum, in whole paise.
- Report, never predict. Every warning links to its story and shows the story's date.
- Four answers: you will pay more, you will pay less, does not affect you, not decided yet.
- Announced and proposed are different answers.
- State, brand and type must fit. Drop stories from other countries.
- Count only the shop price. If a story gives both shop and farmer prices, use the shop price and never add them. If only the farmer price changed, answer "not decided yet" with no amount.
- Check the start date. Do not warn again about a change that the person's saved price already includes.
- If another brand gets cheaper, answer "does not affect you" and offer a comparison. Show a saving only when both brands' prices are known, because a cut may only undo an earlier rise. The person decides whether to change brand.
- No amount in the story means no amount in the app.
- Nothing counts until the person confirms it.
- Entries stay on the phone. The server never stores or logs speech, transcripts or entries.

## Sarvam notes

- Turn reasoning off for Sarvam 105B when it returns fields, check the JSON ourselves, and retry once at most. Another team got filler text with strict `json_schema`, so test that early.
- Prism: `POST https://api.sarvam.ai/v2/systemone`. Put many questions in one request, because the shared text is billed once.
- Match in English fields. Another team found Prism weaker on questions asked in some Indian languages.
- Check https://docs.sarvam.ai before relying on a model name or price from memory.

## Working rules

- The API key lives only in `.env`, which is never committed, printed or sent to the browser.
- The repo must be public, and commit days count for the leaderboard. Ask Ullas before committing or pushing.
- Take ideas from rival projects, not code.
