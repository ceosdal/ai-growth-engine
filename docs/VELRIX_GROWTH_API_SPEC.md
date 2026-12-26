# Velrix Growth API Spec

This is the internal control surface for the Velrix AI Growth Engine.

## Goals

- Keep content generation, approval, scheduling, publishing, and analytics separated.
- Make the system easy to inspect and extend.
- Keep dry-run as the default.
- Avoid hard-coding platform logic inside the generator.

## Core objects

### Brand
Represents the content identity for Velrix or one of its sub-brands.

Suggested fields:
- `brand_name`
- `value_proposition`
- `tone_of_voice`
- `content_pillars`
- `posting_schedule`
- `cta_policy`
- `visual_rules`

### Draft
A piece of content that is not yet approved.

Suggested fields:
- `topic`
- `platform`
- `format`
- `title`
- `caption`
- `scenes`
- `hashtags`
- `status`
- `quality_gate`

### Approved post
A draft that passed validation and is ready for scheduling or publishing.

Suggested fields:
- `draft_id`
- `scheduled_at`
- `publish_channel`
- `asset_path`
- `external_id`
- `metrics`

## Recommended endpoints

### `GET /health`
Returns system status, latest run time, and connector readiness.

### `GET /plan/today`
Returns the day’s content plan:
- content mix
- scheduled times
- platforms
- draft status

### `GET /trend-signals`
Returns live signals used for idea generation:
- RSS topics
- benchmark summaries
- recent winners
- banned repeats

### `POST /draft/video`
Creates a short-form video draft.

### `POST /draft/post`
Creates a LinkedIn, carousel, or story draft.

### `POST /approve`
Marks a draft as approved after validation.

### `POST /schedule`
Queues an approved item for a future slot.

### `POST /publish`
Publishes an item now only when explicitly allowed.

### `GET /metrics`
Returns performance metrics and recommendations.

## Validation rules

- Keep video duration under 22 seconds.
- Keep hook text short.
- Keep the first scene strongest.
- Avoid repetitive template structure.
- Reject weak CTAs.
- Reject banned phrases.
- Respect platform limits and rate limits.

## Operational rule set

1. Draft.
2. Validate.
3. Approve.
4. Schedule.
5. Publish.
6. Measure.
7. Learn.

That loop should be the default behavior of the system.
