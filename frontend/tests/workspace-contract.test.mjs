import test from "node:test";
import assert from "node:assert/strict";
import {
  apiFeedback, deploymentDelay, deploymentPending, plainLogs, relativeDnsName, validateDns, validGitUrl, validRedirect,
} from "../lib/workspace-contract.mjs";

test("normalises DNS names for display while retaining outside-zone names", () => {
  assert.equal(relativeDnsName("example.test.", "example.test"), "@");
  assert.equal(relativeDnsName("WWW.Example.Test.", "example.test"), "WWW");
  assert.equal(relativeDnsName("outside.test.", "example.test"), "outside.test.");
});

test("validates IPv4, IPv6, CNAME, MX priority, TXT and TTL", () => {
  const record = { type: "A", name: "@", ttl: 14400, value: "192.0.2.4" };
  assert.equal(validateDns(record), "");
  assert.equal(validateDns({ ...record, value: "256.0.0.1" }), "value");
  assert.equal(validateDns({ ...record, type: "AAAA", value: "2001:db8::1" }), "");
  assert.equal(validateDns({ ...record, type: "AAAA", value: "2001::db8::1" }), "value");
  assert.equal(validateDns({ ...record, type: "CNAME", value: "destination.test." }), "name");
  assert.equal(validateDns({ ...record, type: "MX", value: "mail.example.test", priority: "" }), "priority");
  assert.equal(validateDns({ ...record, type: "MX", value: "mail.example.test", priority: 0 }), "");
  assert.equal(validateDns({ ...record, type: "TXT", value: "some text" }), "");
  assert.equal(validateDns({ ...record, ttl: 299 }), "ttl");
  assert.equal(validateDns({ ...record, ttl: 86401 }), "ttl");
});

test("normalises API errors into field and form messages", () => {
  assert.deepEqual(apiFeedback({ detail: "Unavailable" }), { fields: {}, message: "Unavailable" });
  assert.deepEqual(apiFeedback({ name: ["Required."], non_field_errors: ["Conflict."] }),
    { fields: { name: "Required." }, message: "Conflict." });
  assert.deepEqual(apiFeedback({ deploy_config: { document_root: ["Relative path required."] } }),
    { fields: { "deploy_config.document_root": "Relative path required." }, message: "" });
});

test("polling backs off to ten seconds and stops on terminal statuses", () => {
  assert.equal(deploymentDelay(0), 3000);
  assert.equal(deploymentDelay(3), 3000);
  assert.equal(deploymentDelay(5), 5000);
  assert.equal(deploymentDelay(100), 10000);
  assert.equal(deploymentPending("running"), true);
  assert.equal(deploymentPending("success"), false);
  assert.equal(deploymentPending("failed"), false);
});

test("log output is plain text and source URLs reject credentials", () => {
  assert.equal(plainLogs("\x1b[31merror\x1b[0m\n\x1b]8;;https://example.test\x07link\x1b]8;;\x07"), "error\nlink");
  assert.equal(validGitUrl("https://github.com/user/repo"), true);
  assert.equal(validGitUrl("https://token@github.com/user/repo"), false);
  assert.equal(validGitUrl("https://github.com/user repo"), false);
  assert.equal(validGitUrl("https://example.test/user/repo"), false);
  assert.equal(validRedirect("https://example.test/path"), true);
  assert.equal(validRedirect("https://example.test/%2F"), false);
});

test("poll scheduler waits for completion and cancels in-flight work", async context => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  const { startPolling } = await import("../lib/poll-scheduler.mjs");
  let signal;
  let finish;
  let calls = 0;

  const stop = startPolling(current => {
    signal = current;
    calls += 1;
    return new Promise(resolve => { finish = resolve; });
  }, () => 3000);

  context.mock.timers.tick(3000);
  context.mock.timers.tick(30000);
  assert.equal(calls, 1);
  stop();
  assert.equal(signal.aborted, true);
  finish();
  await Promise.resolve();
  context.mock.timers.tick(30000);
  assert.equal(calls, 1);
});
