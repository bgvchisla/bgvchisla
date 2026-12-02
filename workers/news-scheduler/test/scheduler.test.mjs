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

test("dispatches the news workflow when no run is active", async () => {
  const calls = [];
  const fetchMock = async (url, init) => {
    calls.push({ url, init });
    if (init.method === "GET") return jsonResponse({ workflow_runs: [] });
    return new Response(null, { status: 204 });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock);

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
        { id: 1235, status: "completed" },
      ],
    });
  };

  const result = await dispatchNewsWorkflow(env, fetchMock);

  assert.equal(result.action, "skipped");
  assert.deepEqual(result.active_run_ids, [1234]);
  assert.equal(calls.length, 1);
});

test("fails closed when GitHub refuses the dispatch", async () => {
  let calls = 0;
  const fetchMock = async (url, init) => {
    calls += 1;
    if (init.method === "GET") return jsonResponse({ workflow_runs: [] });
    return new Response("Not Found", { status: 404 });
  };

  await assert.rejects(
    () => dispatchNewsWorkflow(env, fetchMock),
    /HTTP 404/
  );
  assert.equal(calls, 2);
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
