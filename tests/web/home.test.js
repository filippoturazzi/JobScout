import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fakeDocument } from "./fake-dom.js";

globalThis.document = fakeDocument;
const { failureText } = await import("../../src/jobscout/web/js/views/home.js");
const { optionLabel, singleAnswer } = await import("../../src/jobscout/web/js/conversation.js");
const REASONS = ["unsupported", "old_doc", "too_large", "protected", "unreadable", "no_text"];

test("each reason a résumé is refused has its own sentence, in both languages", () => {
  for (const locale of ["en", "pt-BR"]) {
    const copy = JSON.parse(readFileSync(new URL(`../../src/jobscout/web/locales/${locale}.json`, import.meta.url), "utf8"));
    assert.equal(new Set(REASONS.map((r) => copy[`resume_${r}`]).filter(Boolean)).size, REASONS.length);
  }
  for (const reason of REASONS) assert.equal(failureText({ code: `resume_${reason}` }), `resume_${reason}`);
});

test("any other failure keeps the general sentence", () => {
  assert.equal(failureText({ code: "resume_other" }), "request_failed");
  assert.equal(failureText(new Error("network")), "request_failed");
});

test("a suggested role is shown by name and answered by name", () => {
  const option = { choice: "role", value: "Data Analyst" };
  assert.equal(optionLabel("role", option, null), "Data Analyst");
  assert.deepEqual(singleAnswer(option), { choice: "role", values: ["Data Analyst"] });
});
