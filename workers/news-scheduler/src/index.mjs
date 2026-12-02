const API_ROOT = "https://api.github.com";
const MIN_REFRESH_AGE_MS = 14 * 60 * 1000;
const MAX_PRODUCTION_AGE_MS = 14 * 60 * 1000;
const MIN_FEED_HEALTH_RATIO = 0.8;

const ACTIVE_RUN_STATUSES = new Set([
  "queued",
  "in_progress",
  "waiting",
  "requested",
  "pending",
]);

const RETRYABLE_GET_STATUSES = new Set([429, 500, 502, 503, 504]);

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function headers(token) {
  return {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${token}`,
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "bgvchisla-news-scheduler",
  };
}

async function inspectProductionNews(fetchImpl, now = Date.now()) {
  try {
    const response = await fetchImpl("https://bgvchisla.com/news.json", {
      method: "GET",
      headers: {
        Accept: "application/json",
        "Cache-Control": "no-cache",
      },
      cf: { cacheTtl: 0 },
    });
    if (!response.ok) {
      return { status: "unavailable", reason: `production_json_http_${response.status}` };
    }

    const data = await response.json();
    const items = Array.isArray(data.items) ? data.items : [];
    const checkedAt = Date.parse(data.last_checked_at || data.updated_at || "");
    const ageMs = now - checkedAt;
    const feedStatus = data.feed_status || {};
    const ok = Number(feedStatus.ok);
    const total = Number(feedStatus.total);
    const requiredOk = Math.max(8, Math.ceil(total * MIN_FEED_HEALTH_RATIO));
    const feedHealthy = Number.isFinite(ok) && Number.isFinite(total)
      && total > 0 && ok >= requiredOk;
    const timestamps = items.map((item) => Date.parse(item?.published || ""));
    const chronologyHealthy = timestamps.length > 0
      && timestamps.every(Number.isFinite)
      && timestamps.every((stamp, index) => index === 0 || stamp <= timestamps[index - 1]);
    const fresh = Number.isFinite(checkedAt) && ageMs >= 0 && ageMs < MAX_PRODUCTION_AGE_MS;
    const healthy = fresh && feedHealthy && items.length > 0 && chronologyHealthy;

    return {
      status: healthy ? "healthy" : "stale",
      age_seconds: Number.isFinite(ageMs) ? Math.floor(ageMs / 1000) : null,
      feeds_ok: Number.isFinite(ok) ? ok : null,
      feeds_total: Number.isFinite(total) ? total : null,
      required_feeds_ok: Number.isFinite(requiredOk) ? requiredOk : null,
      item_count: items.length,
      chronology_ok: chronologyHealthy,
    };
  } catch (error) {
    return {
      status: "unavailable",
      reason: String(error?.message || error).slice(0, 200),
    };
  }
}

async function getWithRetry(url, token, fetchImpl) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    let response;
    try {
      response = await fetchImpl(url, {
        method: "GET",
        headers: headers(token),
      });
    } catch (error) {
      if (attempt === 2) throw error;
      await delay(500 * (attempt + 1));
      continue;
    }

    if (!RETRYABLE_GET_STATUSES.has(response.status) || attempt === 2) {
      return response;
    }

    const retryAfter = Number(response.headers.get("Retry-After"));
    const wait = Number.isFinite(retryAfter) && retryAfter > 0
      ? Math.min(retryAfter * 1000, 5000)
      : 500 * (attempt + 1);
    await delay(wait);
  }

  throw new Error("GitHub run-status lookup failed after retries.");
}

function required(value, name) {
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`Missing Worker configuration: ${name}`);
  }
  return value.trim();
}

/**
 * Dispatch only when the workflow is idle and the latest completed run was
 * not a recent success. GitHub schedule remains as a backup trigger; this
 * shared cooldown prevents the two clocks from causing duplicate fetches.
 */
export async function dispatchNewsWorkflow(env, fetchImpl = fetch, now = Date.now()) {
  const token = required(env.GITHUB_TOKEN, "GITHUB_TOKEN");
  const owner = required(env.GITHUB_OWNER, "GITHUB_OWNER");
  const repo = required(env.GITHUB_REPO, "GITHUB_REPO");
  const workflow = required(env.GITHUB_WORKFLOW_FILE, "GITHUB_WORKFLOW_FILE");
  const ref = required(env.GITHUB_REF || "main", "GITHUB_REF");
  const production = await inspectProductionNews(fetchImpl, now);
  if (production.status === "healthy") {
    return { action: "skipped", reason: "production_feed_fresh", production };
  }

  const workflowPath = `${API_ROOT}/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${encodeURIComponent(workflow)}`;
  const runsUrl = `${workflowPath}/runs?branch=${encodeURIComponent(ref)}&per_page=20`;

  const runsResponse = await getWithRetry(runsUrl, token, fetchImpl);
  if (!runsResponse.ok) {
    throw new Error(`GitHub workflow-runs lookup failed: HTTP ${runsResponse.status}`);
  }

  const payload = await runsResponse.json();
  const runs = Array.isArray(payload.workflow_runs) ? payload.workflow_runs : [];
  const activeRuns = runs.filter((run) => ACTIVE_RUN_STATUSES.has(run.status));

  if (activeRuns.length > 0) {
    return {
      action: "skipped",
      reason: "workflow_already_active",
      active_run_ids: activeRuns.map((run) => run.id),
      production,
    };
  }

  const latestCompleted = runs
    .filter((run) => run.status === "completed")
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];

  if (latestCompleted?.conclusion === "success") {
    const completedAt = Date.parse(latestCompleted.updated_at || latestCompleted.created_at);
    const age = now - completedAt;
    if (Number.isFinite(completedAt) && age >= 0 && age < MIN_REFRESH_AGE_MS) {
      return {
        action: "skipped",
        reason: "recent_success_within_cooldown",
        last_success_run_id: latestCompleted.id,
        age_seconds: Math.floor(age / 1000),
        production,
      };
    }
  }

  const dispatchUrl = `${workflowPath}/dispatches`;
  // Do not retry this POST: if the response is lost, the dispatch may still
  // have been accepted. The next Cron cycle will inspect run history again.
  const dispatchResponse = await fetchImpl(dispatchUrl, {
    method: "POST",
    headers: {
      ...headers(token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref }),
  });

  if (dispatchResponse.status !== 204) {
    const detail = (await dispatchResponse.text()).slice(0, 500);
    throw new Error(
      `GitHub workflow dispatch failed: HTTP ${dispatchResponse.status}${detail ? ` — ${detail}` : ""}`
    );
  }

  return { action: "dispatched", ref, workflow, production };
}

export default {
  async scheduled(controller, env) {
    const context = {
      event: "news_workflow_scheduler",
      cron: controller.cron,
      scheduled_time: new Date(controller.scheduledTime).toISOString(),
    };
    try {
      const result = await dispatchNewsWorkflow(env);
      console.log(JSON.stringify({ ...context, ...result }));
    } catch (error) {
      console.error(JSON.stringify({
        ...context,
        action: "error",
        error: String(error?.message || error).slice(0, 500),
      }));
      throw error;
    }
  },
};
