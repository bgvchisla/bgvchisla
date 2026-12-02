const API_ROOT = "https://api.github.com";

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
 * Dispatch the existing news workflow only when no run of that workflow
 * is queued or running on main. The POST is deliberately not retried:
 * a lost response could otherwise create duplicate workflow runs.
 */
export async function dispatchNewsWorkflow(env, fetchImpl = fetch) {
  const token = required(env.GITHUB_TOKEN, "GITHUB_TOKEN");
  const owner = required(env.GITHUB_OWNER, "GITHUB_OWNER");
  const repo = required(env.GITHUB_REPO, "GITHUB_REPO");
  const workflow = required(env.GITHUB_WORKFLOW_FILE, "GITHUB_WORKFLOW_FILE");
  const ref = required(env.GITHUB_REF || "main", "GITHUB_REF");

  const workflowPath = `${API_ROOT}/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${encodeURIComponent(workflow)}`;
  const runsUrl = `${workflowPath}/runs?branch=${encodeURIComponent(ref)}&per_page=20`;

  const runsResponse = await getWithRetry(runsUrl, token, fetchImpl);
  if (!runsResponse.ok) {
    throw new Error(`GitHub workflow-runs lookup failed: HTTP ${runsResponse.status}`);
  }

  const payload = await runsResponse.json();
  const activeRuns = (payload.workflow_runs || []).filter((run) =>
    ACTIVE_RUN_STATUSES.has(run.status)
  );

  if (activeRuns.length > 0) {
    return {
      action: "skipped",
      reason: "workflow_already_active",
      active_run_ids: activeRuns.map((run) => run.id),
    };
  }

  const dispatchUrl = `${workflowPath}/dispatches`;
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

  return { action: "dispatched", ref, workflow };
}

export default {
  async scheduled(controller) {
    const result = await dispatchNewsWorkflow(controller.env);
    console.log(JSON.stringify({
      event: "news_workflow_scheduler",
      cron: controller.cron,
      scheduled_time: new Date(controller.scheduledTime).toISOString(),
      ...result,
    }));
  },
};
