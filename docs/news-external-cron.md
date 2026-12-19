# Independent news workflow trigger (Render Cron)

GitHub Actions remains the primary scheduler. This Render Cron service is an independent fallback: every 10 minutes it calls the GitHub Actions `workflow_dispatch` API for `.github/workflows/update-news.yml` on `main`.

## Deploy

1. In Render, create a Blueprint from this repository and select the root `render.yaml`.
2. Apply the `bgvchisla-news-external-trigger` Cron service.
3. Set the required secret `GITHUB_TOKEN` in the Render service environment. Use a fine-grained GitHub token restricted to this repository with **Actions: Read and write** permission. Do not commit the token or paste it into source files.
4. Keep `GITHUB_REPOSITORY` as `bgvchisla/bgvchisla` (already set by the Blueprint).
5. Confirm a successful entry appears in Render's Cron run history and a `workflow_dispatch` run appears in GitHub Actions.

The dispatcher sends only a workflow trigger; it does not fetch feeds or write repository contents itself. The workflow retains its existing validation, news/RSS generation, and publication path.

## Duplicate protection

The workflow's 10-minute freshness guard applies to both GitHub `schedule` events and dispatches marked `trigger_source=render-cron`. Manual `workflow_dispatch` runs remain unguarded. GitHub's concurrency group serializes all news pipeline executions.

## Cost and operational notes

Render documents a minimum monthly charge of **$1 per Cron service**, with compute billed by active runtime seconds. The job only makes one short HTTPS request per run, so expected usage should be small, but actual billing depends on Render's current plan and runtime. The schedule is every 10 minutes (UTC).

This is an external dependency and therefore not zero-maintenance:
- The GitHub token must remain valid and retain Actions write permission. Rotate it if exposed and update the Render secret.
- Render can have its own delays or outages; this is independent of GitHub's scheduler but not a hard real-time guarantee.
- Monitor Render run history and GitHub workflow_dispatch runs. Render does not automatically retry failed Cron runs; a later scheduled run will try again.
- If the service is not deployed or its secret is not configured, this fallback is inactive. GitHub Actions scheduling remains enabled as the primary path.
