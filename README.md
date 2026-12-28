# Velrix AI Growth Engine

Automated content planning, premium video generation, publishing, and analytics for Velrix AI.

## What it does

- Builds daily content plans from live trend signals
- Generates short-form video and text drafts
- Tightens hooks, captions, visuals, and CTA rules
- Applies an agency-style editorial layer for more premium outputs
- Uses a director gate to compare variants and keep the strongest one
- Uses a novelty gate to avoid repeated angles and push fresh variants higher
- Uses a quality gate to score and upgrade content before publishing
- Runs a growth command center that sets mode, caps, and experiment plans from performance
- Applies a platform playbook layer so each platform gets its own tempo, theme, CTA, and editing language
- Applies a premium video quality layer for cleaner renders, more natural narration, and better export polish
- Queues content before publishing
- Publishes to enabled platforms when credentials are ready
- Collects metrics and improves future output
- Writes health dashboards with quality, novelty, repetition, and readiness signals

## Public-ready defaults

- YouTube privacy defaults to `public`
- TikTok privacy defaults to `PUBLIC_TO_EVERYONE`
- Instagram Reels uses `share_to_feed=true`
- LinkedIn posts publish with `visibility: PUBLIC`
- AI background generation is off by default for cleaner, more consistent visuals

## Growth controls

- `VELRIX_SURGE_MODE=auto` lets the system choose explore / steady / surge mode
- `VELRIX_MAX_VIDEO_CAP` and `VELRIX_MAX_LINKEDIN_CAP` cap daily output safely
- `VELRIX_VARIANT_POOL` controls how many candidates are compared per post
- `VELRIX_VIDEO_THEME` overrides the premium render theme when needed
- `VELRIX_VIDEO_EXPORT_PRESET=slow` and `VELRIX_VIDEO_EXPORT_CRF=18` control final encode quality
- `VELRIX_VIDEO_SHARPEN=1` and `VELRIX_VIDEO_DENOISE=1` keep exports crisp and clean
- The growth command center writes `data/growth_command_center.md` and `data/growth_command_center.json`
- The readiness gate writes `data/readiness_report.json` and `data/readiness_report.md`

## Quick start

1. Copy `.env.example` to `.env` and fill in the required secrets.
2. Verify readiness:

```bash
python -m core.public_readiness
```

3. Run the autopilot:

```bash
python autopilot.py
```

## Main files

- `autopilot.py` — orchestration layer and premium quality gate wrapper
- `main.py` — planning, publishing, scheduling, and state handling
- `core/quality_gate.py` — content scoring and upgrade layer
- `core/publishers.py` — platform adapters
- `core/content_factory.py` — content tightening
- `core/trend_patch.py` — content and cadence patching
- `core/tiktok_patch.py` — TikTok direct-post behavior
- `core/agency_patch.py` — higher-end editorial layer and render controls
- `core/director_gate.py` — variant selection and quality scoring
- `core/novelty_gate.py` — novelty scoring and anti-repeat selection
- `core/platform_playbook_patch.py` — platform-specific tempo, theme, audio, and CTA rules
- `core/video_quality_patch.py` — premium render preset, narration, and export polish
- `core/growth_command_center.py` — adaptive caps, priorities, and experiment planning
- `core/status_dashboard.py` — health, quality, and repetition dashboard
- `core/public_readiness.py` — preflight checks and readiness report
- `brand_memory.json` — content policy and cadence
- `docs/VELRIX_GROWTH_AUTOPILOT_BLUEPRINT.md` — architecture blueprint
- `docs/VELRIX_GROWTH_API_SPEC.md` — internal API ideas
- `docs/VELRIX_GROWTH_RUNBOOK.md` — run instructions and checks
- `docs/SAMPLE_VIDEO_OUTPUT.md` — sample agency-level storyboard

## Required secrets

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`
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

## Optional values

- `YOUTUBE_PRIVACY_STATUS=public`
- `TIKTOK_PRIVACY_LEVEL=PUBLIC_TO_EVERYONE`
- `VELRIX_ENABLE_AI_BACKGROUND=0`
- `VELRIX_SURGE_MODE=auto`
- `VELRIX_MAX_VIDEO_CAP=6`
- `VELRIX_MAX_LINKEDIN_CAP=2`
- `VELRIX_VARIANT_POOL=3`
- `VELRIX_VIDEO_THEME=executive_emerald`
- `VELRIX_VIDEO_EXPORT_PRESET=slow`
- `VELRIX_VIDEO_EXPORT_CRF=18`
- `VELRIX_VIDEO_EXPORT_AUDIO_KBPS=160`
- `VELRIX_VIDEO_SHARPEN=1`
- `VELRIX_VIDEO_DENOISE=1`
- `VELRIX_VIDEO_AUDIO_COMPRESS=1`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`

## Automation

- The main scheduled workflow runs every 15 minutes.
- It performs a readiness gate before the premium autopilot starts.
- It commits updated analytics and state back to the repository.

## Operating model

The engine is designed to be aggressive in volume, but strict in quality. The quality gate upgrades weak drafts, normalizes hashtags, enforces CTA structure, and scores outputs before they are published.

The best results still depend on proper secrets, platform access, and consistent brand memory. The system is built to keep running continuously and to improve from performance signals over time.
