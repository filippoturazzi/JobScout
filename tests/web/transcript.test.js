import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { buildTranscript, gotitWhat, answerLabel } = await import("../../src/jobscout/web/js/transcript.js");
const load = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const en = {
  level_junior: "Junior", dont_mind: "Don't mind", mode_remote: "Remote", mode_hybrid: "Hybrid",
  anywhere_in: "Anywhere in {country}", anywhere: "Anywhere", abroad_not: "Abroad, not {country}",
};
const t = (key, params) => (en[key] || key).replace(/\{(\w+)\}/g, (w, n) => (params && n in params ? params[n] : w));

test("paragraph, then got-it, then answered questions, then the active one", () => {
  const s = load("search-asking.json");
  const kinds = buildTranscript(s).map((e) => e.kind + (e.question ? `:${e.question.id}` : ""));
  assert.deepEqual(kinds, ["user", "gotit", "question:level", "user", "question:work_modes"]);
  const entries = buildTranscript(s);
  assert.equal(entries[2].active, false);
  assert.equal(entries[2].answered.choice, "junior");
  assert.equal(entries[4].active, true);
  assert.equal(entries[1].asking, true);
});

test("refinements follow the paragraph as user entries", () => {
  const s = { ...load("search-ready.json"), refinements: ["only hybrid"] };
  const entries = buildTranscript(s);
  assert.deepEqual(entries.slice(0, 2).map((e) => e.text), [s.paragraph, "only hybrid"]);
  assert.equal(entries[2].kind, "gotit");
});

test("a reading error replaces the got-it line", () => {
  const s = { ...load("search-ready.json"), reading: null, reading_error: "ValueError: boom", asked: [], answers: {} };
  const entries = buildTranscript(s);
  assert.deepEqual(entries.map((e) => e.kind), ["user", "error"]);
  assert.equal(entries[1].text, "ValueError: boom");
});

test("with no question pending the summary closes the transcript", () => {
  const entries = buildTranscript(load("search-ready.json"));
  const last = entries[entries.length - 1];
  assert.equal(last.kind, "summary");
  assert.equal(last.summary.role, "AI Engineer");
  assert.equal(entries.filter((e) => e.kind === "question").length, 3);
  assert.equal(entries.filter((e) => e.kind === "user").length, 4);
});

test("answer labels", () => {
  assert.equal(answerLabel("work_modes", { choice: "pick", values: ["remote", "hybrid"] }, t), "Remote, Hybrid");
  assert.equal(answerLabel("city", { choice: "anywhere", values: [] }, t, { country: "Brazil" }), "Anywhere in Brazil");
  assert.equal(answerLabel("city", { choice: "city", values: ["Recife"] }, t), "Recife");
  assert.equal(answerLabel("level", { choice: "any", values: [] }, t), "Don't mind");
  assert.equal(answerLabel("level", { choice: "junior", values: [] }, t), "Junior");
  assert.equal(answerLabel("location", { choice: "abroad", values: ["Brazil"] }, t), "Abroad, not Brazil");
  assert.equal(answerLabel("skills", { choice: "pick", values: ["Python", "RAG"] }, t), "Python, RAG");
});

test("got-it place reads city, country, anywhere and abroad", () => {
  const base = load("search-ready.json");
  const place = (summary, answers = {}) => gotitWhat({ ...base, summary: { ...base.summary, ...summary }, answers }).place;
  assert.deepEqual(place({ city: "Recife" }), { kind: "city", name: "Recife" });
  assert.deepEqual(place({}), { kind: "country", name: "Brazil" });
  assert.deepEqual(place({ country: null }, { location: { choice: "anywhere", values: [] } }), { kind: "anywhere", name: null });
  assert.deepEqual(place({ country: null, abroad_from: "Brazil" }), { kind: "abroad", name: "Brazil" });
  assert.equal(place({ country: null }), null);
  assert.deepEqual(gotitWhat(base).skills, ["Python", "LangChain", "RAG"]);
});

test("titleCase capitalises each word and upper-cases acronyms", async () => {
  const { titleCase } = await import("../../src/jobscout/web/js/transcript.js");
  assert.equal(titleCase("ai engineer"), "AI Engineer");
  assert.equal(titleCase("frontend developer"), "Frontend Developer");
  assert.equal(titleCase("ML  ops engineer"), "ML Ops Engineer");
  assert.equal(titleCase(""), "");
  const base = load("search-ready.json");
  assert.equal(gotitWhat({ ...base, summary: { ...base.summary, role: "data engineer" } }).role, "Data Engineer");
});

test("refinements leave the transcript once a run exists", () => {
  const s = { ...load("search-ready.json"), refinements: ["only remote"], latest_run: { id: 1 } };
  const entries = buildTranscript(s);
  assert.equal(entries.some((e) => e.text === "only remote"), false);
  assert.equal(entries[0].text, s.paragraph);
});

// --- A search started from a résumé -------------------------------------------------------

const role = { id: "role", options: [], position: 1, total: 4 };
const fromResume = (more) => ({ ...load("search-ready.json"), paragraph: "", resume: { filename: "cv.pdf", roles: ["Data Analyst"] }, asked: [], answers: {}, ...more });

test("a résumé opens the transcript, and the role question says it was read", () => {
  assert.deepEqual(buildTranscript(fromResume({ question: role })).map((e) => e.kind), ["resume", "question"]);
  assert.deepEqual(buildTranscript(fromResume({ question: role, paragraph: "remote" })).map((e) => e.kind), ["resume", "user", "question"]);
});

test("a role stated in the text beside the résumé gets the usual got-it line", () => {
  assert.deepEqual(buildTranscript(fromResume({ paragraph: "data analyst" })).map((e) => e.kind), ["resume", "user", "gotit", "summary"]);
});

test("a résumé that could not be read asks nothing before Try again", () => {
  const s = fromResume({ question: role, reading: null, reading_error: "RuntimeError: quota" });
  assert.deepEqual(buildTranscript(s).map((e) => e.kind), ["resume", "error"]);
});

test("a suggested role shows only its name; a typed one shows what was typed", () => {
  const label = (values) => answerLabel("role", { choice: "role", values }, t, { roles: ["Data Analyst"] });
  assert.equal(label(["Data Analyst", "bi analyst"]), "Data Analyst");
  assert.equal(label(["qa", "tester"]), "qa, tester");
});

test("a Portuguese role keeps its small words small", async () => {
  const { titleCase } = await import("../../src/jobscout/web/js/transcript.js");
  assert.equal(titleCase("analista de dados"), "Analista de Dados");
});
