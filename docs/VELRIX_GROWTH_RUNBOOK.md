# Velrix Growth Autopilot Runbook

This runbook explains how to run the Velrix AI Growth Engine, what must be configured before launch, and how to verify that videos and posts are going out in a public-ready mode.

## 1) What should happen when you run it

The default entrypoint is:

```bash
python autopilot.py
```

That run should:

1. Load the brand memory.
2. Detect enabled publishers from environment variables.
3. Build the daily radar bundle and content mix.
4. Generate drafts for video and text content.
5. Apply quality gates, trend patching, TikTok public-post rules, and the agency editorial layer.
6. Queue content.
7. Publish due items.
8. Collect metrics.
9. Process comments and lead follow-up.
10. Save dashboard/state updates.

## 2) Files that control the behavior

- `autopilot.py` — main orchestration layer.
- `main.py` — scheduling, queueing, publishing, and state handling.
- `core/publishers.py` — platform publishers.
- `core/content_factory.py` — quality and format tightening.
- `core/trend_patch.py` — content and cadence patching.
- `core/tiktok_patch.py` — TikTok direct-public-post behavior.
- `core/agency_patch.py` — higher-end editorial layer and render controls.
- `core/public_readiness.py` — preflight checks for required publishers and public defaults.
- `brand_memory.json` — brand policy, content rules, cadence, and limits.
- `.github/workflows/autopilot.yml` — GitHub Actions entrypoint.
- `docs/SAMPLE_VIDEO_OUTPUT.md` — example of the output style the engine is targeting.

## 3) Required secrets / environment variables

### Video and social accounts

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`
- `YOUTUBE_PRIVACY_STATUS` (default should be `public`)
- `META_ACCESS_TOKEN`
- `IG_BUSINESS_ID`
- `FB_PAGE_ACCESS_TOKEN`
- `FB_PAGE_ID`
- `LINKEDIN_ACCESS_TOKEN`
- `LINKEDIN_PERSON_URN`
- `LINKEDIN_API_VERSION`
- `TIKTOK_CLIENT_KEY`
- `TIKTOK_CLIENT_SECRET`
- `TIKTOK_ACCESS_TOKEN`
- `TIKTOK_REFRESH_TOKEN`
- `TIKTOK_OPEN_ID`
- `TIKTOK_PRIVACY_LEVEL` (default should be `PUBLIC_TO_EVERYONE`)
- `VELRIX_ENABLE_AI_BACKGROUND` (default should be `0`)

### Optional AI / analysis values

- `GEMINI_API_KEY`
- `GEMINI_MODEL`

## 4) Public-ready defaults

These defaults are already wired for public output behavior:

- YouTube privacy defaults to `public` when the env var is empty.
- TikTok defaults to `PUBLIC_TO_EVERYONE` when the env var is empty.
- Instagram Reels uses `share_to_feed=true`.
- Facebook video publishing targets the page video endpoint.
- LinkedIn publishing uses `visibility: PUBLIC` and `lifecycleState: PUBLISHED`.
- AI background generation is off by default so visuals stay cleaner and more consistent.

If a platform still publishes privately or as a draft, the first thing to check is the account-level app permission or the platform-side review/audit status.

## 5) Local verification checklist

Before trusting a run, verify all of these:

- `python -m core.public_readiness` prints at least one active publisher.
- `python autopilot.py` starts without import errors.
- `autopilot.py` prints at least one active publisher.
- `brand_memory.json` still contains the 20–22 second video cap.
- `sitecustomize.py` loads all three patches.
- `core/tiktok_patch.py` is present and valid.
- `core/agency_patch.py` is present and valid.
- `core/publishers.py` still exposes YouTube / Instagram / Facebook / LinkedIn / TikTok publishers.

## 6) Expected content rules

The generated content should obey these rules:

- Short-form videos stay at or under 22 seconds.
- Hook text stays short.
- The first scene is always the strongest scene.
- Repetitive templates are rejected.
- CTA must point to a measurable action.
- Video, story, carousel, and text post formats should vary across the day.
- Prefer clean editorial motion over noisy AI-generated visuals.

## 7) Common failure modes

### No publishers enabled

Usually means one or more secrets are missing.

Check:

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`
- `META_ACCESS_TOKEN`
- `IG_BUSINESS_ID`
- `FB_PAGE_ID`
- `LINKEDIN_ACCESS_TOKEN`
- `LINKEDIN_PERSON_URN`
- `LINKEDIN_API_VERSION`
- `TIKTOK_ACCESS_TOKEN`

### Video generated but not public

Check:

- `YOUTUBE_PRIVACY_STATUS=public`
- `TIKTOK_PRIVACY_LEVEL=PUBLIC_TO_EVERYONE`
- `VELRIX_ENABLE_AI_BACKGROUND=0`
- Account/app review or permission state on the platform itself

### Run starts but no output is published

Check whether the content was queued but not due yet, or whether the worker was in dry-run mode. Then inspect `data/status_report.md` and `data/status_dashboard.md`.

### TikTok direct publish error

Check whether the app has the required direct-post access and whether the creator info endpoint returns usable privacy options.

## 8) Safe operating loop

1. Draft.
2. Validate.
3. Approve.
4. Schedule.
5. Publish.
6. Measure.
7. Learn.

That loop should remain the default behavior of the engine.
