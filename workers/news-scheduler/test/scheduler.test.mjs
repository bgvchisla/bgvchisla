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

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("dispatches when there is no active run and no recent success", async () => {
  const calls = [];
  const fetchMock = async (url, init) => {
    calls.push({ url, init });
    if (init.method === "GET") return jsonResponse({ workflow_runs: [] });
    return new Response(null, { status: 204 });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock, Date.parse("2026-12-02T12:00:00Z"));

  assert.equal(result.action, "dispatched");
  assert.equal(calls.length, 2);
  assert.equal(calls[0].init.method, "GET");
  assert.equal(calls[1].init.method, "POST");
  assert.deepEqual(JSON.parse(calls[1].init.body), { ref: "main" });
  assert.equal(calls[1].init.headers.Authorization, "Bearer test-token");
});

test("does not dispatch while a workflow run is queued or running", async () => {
  const calls = [];
  const fetchMock = async (url, init) => {
    calls.push({ url, init });
    return jsonResponse({
      workflow_runs: [
        { id: 1234, status: "in_progress" },
        { id: 1235, status: "completed", conclusion: "success", created_at: "2026-12-02T11:50:00Z", updated_at: "2026-12-02T11:50:30Z" },
      ],
    });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock, Date.parse("2026-12-02T12:00:00Z"));

  assert.equal(result.action, "skipped");
  assert.deepEqual(result.active_run_ids, [1234]);
  assert.equal(calls.length, 1);
});

test("skips a recent successful run even when GitHub schedule is still enabled", async () => {
  const calls = [];
  const fetchMock = async (url, init) => {
    calls.push({ url, init });
    return jsonResponse({
      workflow_runs: [
        { id: 1234, status: "completed", conclusion: "success", created_at: "2026-12-02T11:50:00Z", updated_at: "2026-12-02T11:50:30Z" },
      ],
    });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock, Date.parse("2026-12-02T12:00:00Z"));

  assert.equal(result.action, "skipped");
  assert.equal(result.reason, "recent_success_within_cooldown");
  assert.equal(calls.length, 1);
});

test("retries immediately after a failed previous run", async () => {
  const calls = [];
  const fetchMock = async (url, init) => {
    calls.push({ url, init });
    if (init.method === "GET") {
      return jsonResponse({
        workflow_runs: [
          { id: 1234, status: "completed", conclusion: "failure", created_at: "2026-12-02T11:59:00Z", updated_at: "2026-12-02T11:59:20Z" },
        ],
      });
    }
    return new Response(null, { status: 204 });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock, Date.parse("2026-12-02T12:00:00Z"));

  assert.equal(result.action, "dispatched");
  assert.equal(calls.length, 2);
});

test("fails closed when GitHub refuses the dispatch", async () => {
  const fetchMock = async (url, init) => {
    if (init.method === "GET") return jsonResponse({ workflow_runs: [] });
    return new Response("Not Found", { status: 404 });
  };

  await assert.rejects(
    () => dispatchNewsWorkflow(env, fetchMock, Date.parse("2026-12-02T12:00:00Z")),
    /HTTP 404/
  );
});

test("requires the GitHub token before making a request", async () => {
  let calls = 0;
  await assert.rejects(
    () => dispatchNewsWorkflow({ ...env, GITHUB_TOKEN: "" }, async () => {
      calls += 1;
    }),
    /GITHUB_TOKEN/
  );
  assert.equal(calls, 0);
});
