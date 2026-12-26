# Velrix Growth Autopilot Blueprint

This document turns the best public social-media automation patterns into a practical blueprint for the Velrix AI Growth Engine.

## Public patterns worth copying

### 1) Modular content engine
PyBlitz Social AI splits the system into generator, scheduler, replier, analytics, and multi-platform formatter modules. That separation is the right pattern for Velrix because each layer can improve independently without rewriting the whole stack.

### 2) Lightweight post automation
Flask-SocialMedia-Automation shows a practical pattern for scheduled AI posts, recurring content, Gmail scheduling, and news-driven posts. The main lesson is to keep trend ingestion separate from publishing.

### 3) Local-first planning with approvals
PostDeck is a strong operational model: local-first SQLite storage, multiple brands, planner views, bulk approval, queue slots, compare views, AI drafting, image briefs, metrics import, and best-time suggestions. It also keeps dry-run as the default and places hard rules in code instead of prompts.

### 4) Production-style social media platform design
HarunRRayhan/social-media-manager provides a full product style architecture: teams, social sets, calendar, publishing, delete workflows, comment automations, REST API, MCP server, queue worker, and scheduler. It is the clearest reference for a serious multi-channel social operating system.

### 5) API-first documentation
NeoFollower SMM Panel API is not a content engine, but it is a clean model for an internal API surface: one endpoint, action-based operations, OpenAPI, examples, environment setup, and explicit error handling guidance.

## What Velrix should copy

1. **One control plane, many modules.**
   Keep content generation, trend research, scheduling, publishing, comment handling, and analytics separate, but expose them through one internal orchestration layer.

2. **Dry-run before live.**
   Everything should be able to draft and queue content without publishing until the final approval gate passes.

3. **Queue-first publishing.**
   No direct publish path unless a job is explicitly marked urgent.

4. **Brand sets and series lists.**
   Add brand-set and series-list concepts so content can be grouped by audience and by narrative arc.

5. **Metrics loop.**
   Every post should produce a feedback record: hook, format, time slot, platform, CTA, and result.

6. **Hard rules in code.**
   Duration caps, hook-length caps, banned phrases, safe posting windows, and per-platform limits should live in code and config, not only in prompts.

## Mapping to the Velrix repo

### Existing core modules
- `core/trend_analyzer.py` — gathers live signals
- `core/brain.py` — creates content packages
- `core/video_engine.py` — renders short-form videos
- `core/publishers.py` — platform adapters
- `core/comment_responder.py` — manages replies and lead routing
- `core/analytics_optimizer.py` — learns best hours, formats, and hooks
- `core/status_dashboard.py` — keeps the operator view readable

### Recommended new abstractions
- `content_mix` — how many educational, proof, trend-jack, BTS, and CTA posts per week
- `series_plan` — 3-part or 5-part recurring content arcs
- `approval_policy` — draft → review → publish
- `research_rules` — which platforms and signals to scan
- `operating_principles` — dry-run first, no inauthentic engagement, avoid repetition, measure everything

## Recommended operating rules

- Use short-form video as the main growth engine.
- Keep each video under 22 seconds.
- Make the first 2 seconds the hook.
- Change format across the day: video, story, carousel, post.
- Never repeat the same hook structure too often.
- Prefer useful content that earns attention over artificial engagement.
- Keep posting cadence human and sustainable.

## Practical implementation order

1. Stabilize the content mix.
2. Strengthen the approval gate.
3. Spread posts across the day and vary the format.
4. Learn from metrics daily and rotate in the best-performing hook styles.
5. Document the internal Growth API surface.

## Internal Growth API idea

A future Growth API can expose these endpoints:

- `GET /health`
- `GET /trend-signals`
- `POST /draft/video`
- `POST /draft/post`
- `POST /approve`
- `POST /schedule`
- `POST /publish`
- `GET /metrics`
- `GET /plan/today`

This keeps the system easy to inspect, easier to automate, and easier to extend.

## Guardrails

The goal is legitimate audience growth. Keep the system aligned with platform rules, avoid spammy bursts, and prioritize content that is genuinely useful to the audience.
