import test from "node:test";
import assert from "node:assert/strict";
import { dispatchNewsWorkflow } from "../src/index.mjs";

const env = {
  GITHUB_TOKEN: "test-token",
  GITHUB_OWNER: "bgvchisla",
  GITHUB_REPO: "bgvchisla",
  GITHUB_WORKFLOW_FILE: "update-news.yml",
  GITHUB_REF: "main",
};

const NOW = Date.parse("2026-12-02T12:00:00Z");
const PRODUCTION_URL = "https://bgvchisla.com/news.json";

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function productionData({
  checkedAt = "2026-12-02T11:30:00Z",
  ok = 21,
  total = 21,
  items = [{ published: "2026-12-02T11:29:00Z", title: "Test story" }],
} = {}) {
  return {
    updated_at: checkedAt,
    last_checked_at: checkedAt,
    feed_status: { ok, total, failures: [] },
    items,
  };
}

function mockFetch({ production = productionData(), runs = [], dispatchStatus = 204, failFirstRunsGet = false } = {}) {
  const calls = [];
  let runsGetCount = 0;
  const fetchMock = async (url, init = {}) => {
    calls.push({ url: String(url), init });
    if (String(url) === PRODUCTION_URL) {
      return jsonResponse(production);
    }
    if (init.method === "GET") {
      runsGetCount += 1;
      if (failFirstRunsGet && runsGetCount === 1) {
        return jsonResponse({ message: "temporary GitHub failure" }, 503);
      }
      return jsonResponse({ workflow_runs: runs });
    }
    return new Response(dispatchStatus === 204 ? null : "Dispatch rejected", {
      status: dispatchStatus,
    });
  };
  return { fetchMock, calls };
}

test("dispatches when production is stale and there is no active or recent successful run", async () => {
  const { fetchMock, calls } = mockFetch();
  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "dispatched");
  assert.equal(result.production.status, "stale");
  assert.equal(calls.length, 3);
  assert.equal(calls[0].url, PRODUCTION_URL);
  assert.equal(calls[1].init.method, "GET");
  assert.equal(calls[2].init.method, "POST");
  assert.deepEqual(JSON.parse(calls[2].init.body), { ref: "main" });
  assert.equal(calls[2].init.headers.Authorization, "Bearer test-token");
});

test("does not dispatch while a workflow run is queued or running", async () => {
  const { fetchMock, calls } = mockFetch({
    runs: [
      { id: 1234, status: "in_progress" },
      { id: 1235, status: "completed", conclusion: "success", created_at: "2026-12-02T11:50:00Z", updated_at: "2026-12-02T11:50:30Z" },
    ],
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "skipped");
  assert.equal(result.reason, "workflow_already_active");
  assert.deepEqual(result.active_run_ids, [1234]);
  assert.equal(calls.length, 2);
});

test("skips a recent successful run while production data is still stale", async () => {
  const { fetchMock, calls } = mockFetch({
    runs: [
      { id: 1234, status: "completed", conclusion: "success", created_at: "2026-12-02T11:50:00Z", updated_at: "2026-12-02T11:50:30Z" },
    ],
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "skipped");
  assert.equal(result.reason, "recent_success_within_cooldown");
  assert.equal(result.production.status, "stale");
  assert.equal(calls.length, 2);
});

test("does not dispatch when production news is fresh and healthy", async () => {
  const { fetchMock, calls } = mockFetch({
    production: productionData({ checkedAt: "2026-12-02T11:59:00Z" }),
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "skipped");
  assert.equal(result.reason, "production_feed_fresh");
  assert.equal(result.production.status, "healthy");
  assert.equal(result.production.feeds_ok, 21);
  assert.equal(result.production.item_count, 1);
  assert.equal(calls.length, 1);
});

test("treats feed health below 80 percent as stale", async () => {
  const { fetchMock, calls } = mockFetch({
    production: productionData({ checkedAt: "2026-12-02T11:59:00Z", ok: 10, total: 21 }),
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "dispatched");
  assert.equal(result.production.status, "stale");
  assert.equal(result.production.required_feeds_ok, 17);
  assert.equal(calls.length, 3);
});

test("treats a broken production chronology as stale", async () => {
  const { fetchMock, calls } = mockFetch({
    production: productionData({
      checkedAt: "2026-12-02T11:59:00Z",
      items: [
        { published: "2026-12-02T11:58:00Z" },
        { published: "2026-12-02T11:59:00Z" },
      ],
    }),
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "dispatched");
  assert.equal(result.production.chronology_ok, false);
  assert.equal(calls.length, 3);
});

test("retries after a failed previous run even if it is recent", async () => {
  const { fetchMock, calls } = mockFetch({
    runs: [
      { id: 1234, status: "completed", conclusion: "failure", created_at: "2026-12-02T11:59:00Z", updated_at: "2026-12-02T11:59:20Z" },
    ],
  });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "dispatched");
  assert.equal(calls.length, 3);
});

test("retries a transient GitHub run-history error before dispatch", async () => {
  const { fetchMock, calls } = mockFetch({ failFirstRunsGet: true });

  const result = await dispatchNewsWorkflow(env, fetchMock, NOW);

  assert.equal(result.action, "dispatched");
  assert.equal(calls.length, 4);
  assert.equal(calls[1].init.method, "GET");
  assert.equal(calls[2].init.method, "GET");
  assert.equal(calls[3].init.method, "POST");
});

test("fails closed when GitHub refuses the dispatch", async () => {
  const { fetchMock } = mockFetch({ dispatchStatus: 404 });

  await assert.rejects(
    () => dispatchNewsWorkflow(env, fetchMock, NOW),
    /HTTP 404/
  );
});

test("requires the GitHub token before making any request", async () => {
  let calls = 0;
  await assert.rejects(
    () => dispatchNewsWorkflow({ ...env, GITHUB_TOKEN: "" }, async () => {
      calls += 1;
    }, NOW),
    /GITHUB_TOKEN/
  );
  assert.equal(calls, 0);
});
