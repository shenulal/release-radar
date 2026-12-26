import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { RATING_SITES, ratingOf, readCatalog, recommend, reviewStrength, toolFor } from "../../docs/js/catalog.js";
import { parseQuery } from "../../docs/js/search.js";

const entry = (name, extra = {}) => ({ name, site: `https://${name.toLowerCase().replace(/\W/g, "")}.example`, category: "Design & Media", license: "Paid", about: "", for: [], ...extra });
const g2 = (score, reviews) => ({ score, reviews, url: "https://www.g2.com/products/x/reviews" });
const published = readCatalog(JSON.parse(readFileSync(new URL("../../docs/tools.json", import.meta.url), "utf8")));

test("readCatalog drops entries without a name or an https site", () => {
  const catalog = readCatalog({ tools: [entry("Good"), { name: "No site" }, entry("Bad", { site: "http://plain.example" }), null] });
  assert.deepEqual(catalog.tools.map((tool) => tool.name), ["Good"]);
});

test("readCatalog keeps a review score only when it is a real score on the right site", () => {
  const catalog = readCatalog({ tools: [entry("A", { ratings: {
    g2: g2(4.6, 120),
    capterra: { score: 7, url: "https://www.capterra.com/p/1/A/" },
    trustpilot: { score: 4.1, url: "https://evil.example/review/a" },
  } })] });
  const [tool] = catalog.tools;
  assert.deepEqual(ratingOf(tool, "g2"), { score: 4.6, reviews: 120, url: "https://www.g2.com/products/x/reviews" });
  assert.equal(ratingOf(tool, "capterra"), null);
  assert.equal(ratingOf(tool, "trustpilot"), null);
});

test("readCatalog treats a missing review count as unknown, not zero", () => {
  const catalog = readCatalog({ tools: [entry("A", { ratings: { g2: { score: 4.2, url: "https://www.g2.com/products/a/reviews" } } })] });
  assert.equal(ratingOf(catalog.tools[0], "g2").reviews, null);
});

test("toolFor matches a release to its tool by name and version", () => {
  const catalog = readCatalog({ tools: [entry("Canva"), entry("Adobe Photoshop"), entry("Adobe")] });
  const row = (name, source = "Feed") => ({ name, source });
  assert.equal(toolFor(row("Canva 2.4"), catalog).name, "Canva");
  assert.equal(toolFor(row("canva v3"), catalog).name, "Canva");
  assert.equal(toolFor(row("Adobe Photoshop 27.1"), catalog).name, "Adobe Photoshop");
  assert.equal(toolFor(row("Canva exporter 1.0"), catalog), null);
  assert.equal(toolFor(row("Canvas 9"), catalog), null);
  assert.equal(toolFor(row("Canva 3D Builds"), catalog), null);
  assert.equal(toolFor(row("Canva 6000.7.1f1"), catalog).name, "Canva");
  assert.equal(toolFor(row("Canva 24.04 LTS"), catalog).name, "Canva");
});

test("toolFor matches every row of a tool's own release feed", () => {
  const catalog = readCatalog({ tools: [entry("Figma", { match: ["Figma Release Notes"] })] });
  assert.equal(toolFor({ name: "Slots are here", source: "Figma Release Notes" }, catalog).name, "Figma");
});

test("reviewStrength is zero without scores and grows with score and review count", () => {
  const [none, few, many, poor] = readCatalog({ tools: [
    entry("None"), entry("Few", { ratings: { g2: g2(4.8, 12) } }),
    entry("Many", { ratings: { g2: g2(4.8, 9000) } }), entry("Poor", { ratings: { g2: g2(2.5, 9000) } }),
  ] }).tools;
  assert.equal(reviewStrength(none), 0);
  assert.ok(reviewStrength(many) > reviewStrength(few));
  assert.equal(reviewStrength(poor), 0);
  assert.ok(reviewStrength(many) <= 1);
});

test("recommend puts the closest fit first and lets reviews settle a tie", () => {
  const catalog = readCatalog({ tools: [
    entry("Plain", { for: ["design instagram ads"] }),
    entry("Loved", { for: ["design instagram ads"], ratings: { g2: g2(4.8, 5000) } }),
    entry("Other", { for: ["accounting"] }),
  ] });
  assert.deepEqual(recommend(catalog, parseQuery("design instagram ads")).map((pick) => pick.tool.name), ["Loved", "Plain"]);
});

test("recommend returns nothing for an empty search or a search no tool suits", () => {
  assert.deepEqual(recommend(published, null), []);
  assert.deepEqual(recommend(published, parseQuery("zzqx unheard thing")), []);
});

test("the published catalogue recommends design tools for designing Instagram adverts", () => {
  const names = recommend(published, parseQuery("design instagram ads")).map((pick) => pick.tool.name);
  assert.equal(names[0], "Canva");
  assert.ok(names.includes("Adobe Express"));
});

test("the published catalogue is complete and every review link points at its own site", () => {
  const raw = JSON.parse(readFileSync(new URL("../../docs/tools.json", import.meta.url), "utf8"));
  assert.equal(published.tools.length, raw.tools.length);
  assert.ok(published.checked);
  for (const tool of raw.tools) {
    assert.ok(tool.about && tool.for.length, `${tool.name} needs a description and purposes`);
    for (const { key } of RATING_SITES) {
      if (tool.ratings?.[key]) assert.ok(ratingOf(published.tools.find((item) => item.name === tool.name), key), `${tool.name} ${key}`);
    }
  }
});
