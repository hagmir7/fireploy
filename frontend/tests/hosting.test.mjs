import assert from "node:assert/strict";
import test from "node:test";
import { hostingServices, validDraft } from "../lib/hosting.mjs";

test("project drafts support the four requested hosting categories", () => {
  assert.deepEqual(hostingServices.map((service) => service.id), ["static", "node", "backend", "database"]);
  for (const service of hostingServices) {
    for (const stack of service.stacks) assert(validDraft({ id: "draft-1", name: "my-first-project", service: service.id, stack }));
  }
});

test("saved browser data rejects invalid names and inconsistent service/stack pairs", () => {
  const draft = { id: "draft-1", name: "my-project", service: "database", stack: "MySQL" };
  for (const name of ["", "-leading", "trailing-", "two words", "Uppercase", "<script>", "a".repeat(49)]) {
    assert.equal(validDraft({ ...draft, name }), false);
  }
  assert(validDraft({ ...draft, name: "a" }));
  assert(validDraft({ ...draft, name: "a".repeat(48) }));
  assert.equal(validDraft({ ...draft, stack: "Laravel" }), false);
  assert.equal(validDraft({ ...draft, service: "unknown" }), false);
  assert.equal(validDraft({ ...draft, id: "" }), false);
  assert.equal(validDraft(null), false);
});
