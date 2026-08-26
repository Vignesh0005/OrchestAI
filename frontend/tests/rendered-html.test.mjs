import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);
  return worker.fetch(new Request("http://localhost/", { headers: { accept: "text/html" } }), {
    ASSETS: { fetch: async () => new Response("Not found", { status: 404 }) },
  }, { waitUntil() {}, passThroughOnException() {} });
}

test("server-renders the OrchestAI session restoration shell", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type") ?? "", /^text\/html\b/i);
  const html = await response.text();
  assert.match(html, /<title>OrchestAI — Multi-Agent Orchestration<\/title>/i);
  assert.match(html, /Restoring your OrchestAI session/);
  assert.match(html, /Restoring your workspace/);
  assert.match(html, /orchestai-logo\.svg/);
  assert.doesNotMatch(html, /Your site is taking shape|react-loading-skeleton/);
});

test("frontend loads agent and activity catalogues from FastAPI", async () => {
  const [page, api] = await Promise.all([
    readFile(new URL("../app/page.tsx", import.meta.url), "utf8"),
    readFile(new URL("../app/lib/api.ts", import.meta.url), "utf8"),
  ]);
  assert.match(page, /Promise\.all\(\[getAgents\(\), getActivities\(\)\]\)/);
  assert.doesNotMatch(page, /const activities\s*=\s*\[/);
  assert.match(api, /\/api\/agents/);
  assert.match(api, /\/api\/activities/);
  assert.doesNotMatch(api, /export const agents\s*=/);
});
