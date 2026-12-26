// Run with: node --test "tests/js/*.test.mjs"
import assert from "node:assert/strict";
import { test } from "node:test";
import { makeDoc, normalise, parseQuery, score, scoreAll, stems } from "../../docs/js/search.js";

const doc = (parts) => makeDoc(parts);
const scoreOf = (text, parts) => score(parseQuery(text), doc(parts));

test("normalise keeps words of any script and full stops only inside a word", () => {
  assert.equal(normalise("Node.js, C++ & Café. 代码"), " node.js c++ cafe 代码 ");
});

test("stems offers the plainer forms of a word, likeliest first", () => {
  assert.deepEqual(stems("editing"), ["edit", "edite"]);
  assert.deepEqual(stems("running"), ["runn", "run", "runne"]);
  assert.deepEqual(stems("scheduling"), ["schedul", "schedule"]);
  assert.deepEqual(stems("hosted"), ["host", "hoste"]);
  assert.deepEqual(stems("movies"), ["mov", "movie"]);
  assert.deepEqual(stems("boxes"), ["box"]);
  assert.deepEqual(stems("library"), ["librar"]);
});

test("stems leaves alone names that only look plural, short words and phrases", () => {
  for (const word of ["kubernetes", "canvas", "aws", "speed", "ads".slice(0, 2), "open source"]) assert.deepEqual(stems(word), []);
});

test("a word finds its base form even when the spelling changed", () => {
  assert.ok(scoreOf("movies", { use: "A movie maker for the desktop" }));
  assert.ok(scoreOf("running", { use: "Run containers anywhere" }));
  assert.ok(scoreOf("planning", { use: "Plan your sprint" }));
  assert.ok(scoreOf("library", { use: "Component libraries for React" }));
});

test("related words are found from an inflected word too", () => {
  assert.ok(scoreOf("scheduling", { use: "Calendar booking for teams" }));
  assert.ok(scoreOf("translating", { use: "Localization for mobile apps" }));
});

test("parseQuery drops filler words and returns null for an empty search", () => {
  assert.deepEqual(parseQuery("best tools for designing Instagram ads").terms.map((term) => term.word), ["designing", "instagram", "ads"]);
  assert.equal(parseQuery("   "), null);
});

test("parseQuery keeps filler words when the search has nothing else", () => {
  assert.deepEqual(parseQuery("tools").terms.map((term) => term.word), ["tools"]);
});

test("parseQuery treats a known phrase as one thing to look for", () => {
  const query = parseQuery("open source crm");
  assert.deepEqual(query.terms.map((term) => term.word), ["open source", "crm"]);
  assert.equal(query.needed, 2);
});

test("a typed word finds its other endings", () => {
  assert.ok(scoreOf("design", { use: "A tool for designers" }));
  assert.ok(scoreOf("designing", { use: "Design studio" }));
  assert.ok(scoreOf("ads", { use: "Create an ad in minutes" }));
});

test("a short word does not match inside a longer one", () => {
  assert.equal(scoreOf("ads", { use: "Downloads and uploads for threads" }), null);
  assert.equal(scoreOf("post", { name: "PostgreSQL 18.1", use: "Relational database" }), null);
});

test("a related word matches at a lower score than the typed word", () => {
  const typed = scoreOf("ads", { use: "Make ads for your shop" });
  const relatedWord = scoreOf("ads", { use: "A marketing workspace" });
  assert.ok(typed.score > relatedWord.score);
  assert.ok(relatedWord.score > 0);
});

test("a related word does not grow endings", () => {
  // "lead" is related to "crm"; "leading" must not count as "lead".
  assert.equal(scoreOf("crm", { use: "The leading headless CMS" }), null);
});

test("another spelling of the same thing counts in full", () => {
  assert.equal(scoreOf("postgres", { name: "PostgreSQL 18.1" }).score, scoreOf("postgresql", { name: "PostgreSQL 18.1" }).score);
  assert.ok(scoreOf("k8s", { name: "Kubernetes 1.36" }));
});

test("a match in the name outranks the same match in the description", () => {
  assert.ok(scoreOf("kafka", { name: "Apache Kafka 4.2" }).score > scoreOf("kafka", { name: "Stream", use: "Works with Kafka" }).score);
});

test("two-word searches need both words; longer searches may miss one", () => {
  assert.equal(scoreOf("password manager", { use: "A password vault" }), null);
  const partial = scoreOf("design instagram ads", { use: "Design ads quickly" });
  assert.deepEqual(partial.matched, ["design", "ads"]);
  assert.equal(scoreOf("design instagram ads", { use: "Design studio" }), null);
});

test("a row matching every word outranks one that misses a word", () => {
  const full = scoreOf("design instagram ads", { use: "Design Instagram ads from templates" });
  const partial = scoreOf("design instagram ads", { use: "Design ads from templates" });
  assert.ok(full.score > partial.score);
});

test("the exact phrase earns a bonus", () => {
  const exact = scoreOf("video editor", { use: "An open video editor for Linux" });
  const apart = scoreOf("video editor", { use: "An editor for text, with video previews" });
  assert.ok(exact.score > apart.score);
});

test("text that looks like a pattern is searched as plain text", () => {
  assert.ok(scoreOf("c++", { name: "C++ toolkit" }));
  assert.equal(scoreOf("a.*b (x", { name: "plain words" }), null);
});

test("scoreAll leaves out rows that do not match", () => {
  const rows = [{ doc: doc({ name: "Apache Kafka" }) }, { doc: doc({ name: "Redis" }) }];
  const scores = scoreAll(parseQuery("kafka"), rows);
  assert.equal(scores.size, 1);
  assert.ok(scores.has(rows[0]));
});
