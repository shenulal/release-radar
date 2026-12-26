// The board's filtering and ordering, and the rule that picks the order when a search starts or ends.
// These modules read the page address when they load, so a bare stand-in for the browser is set up first.
import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.location = { search: "", pathname: "/" };
globalThis.history = { pushState() {}, replaceState() {} };
globalThis.window = { addEventListener() {} };

const { makeDoc } = await import("../../docs/js/search.js");
const { readCatalog } = await import("../../docs/js/catalog.js");
const { filterItems, searchFor, sortItems } = await import("../../docs/js/releases.js");
const state = await import("../../docs/js/state.js");

const row = (name, use, extra = {}) => {
  const base = { name, use, category: "Design & Media", license: "Paid", suite: "", type: "New tool", source: "Feed", time: 0, day: "2026-01-01", ...extra };
  return { ...base, doc: makeDoc({ name, use, meta: `${base.source} ${base.category} ${base.type} ${base.license}` }) };
};
const ROWS = [
  row("Adkit 2.0", "Design Instagram ads from templates", { time: 1 }),
  row("Ledger", "Accounting for small business", { time: 3, license: "Open source", category: "Business & Finance" }),
  row("Poster", "Design posters", { time: 2 }),
];
const FILTERS = { q: "", cat: "", lic: "", suite: "", type: "", src: "", days: "", day: "" };
const names = (rows) => rows.map((item) => item.name);

test("filterItems keeps only rows the search matches, on top of the other filters", () => {
  assert.deepEqual(names(filterItems(ROWS, { ...FILTERS, q: "design" })), ["Adkit 2.0", "Poster"]);
  assert.deepEqual(names(filterItems(ROWS, { ...FILTERS, q: "design", lic: "Open source" })), []);
  assert.deepEqual(names(filterItems(ROWS, { ...FILTERS, lic: "Open source" })), ["Ledger"]);
  assert.equal(filterItems(ROWS, FILTERS).length, ROWS.length);
});

test("best match puts the closest row first and is newest first without a search", () => {
  const { scores } = searchFor(ROWS, "design instagram ads");
  assert.deepEqual(names(sortItems(filterItems(ROWS, { ...FILTERS, q: "design instagram ads" }), "match-desc", { scores })), ["Adkit 2.0"]);
  assert.deepEqual(names(sortItems(ROWS, "match-desc", { scores: null })), ["Ledger", "Poster", "Adkit 2.0"]);
});

test("sorting by a review score keeps rows without a score last in both directions", () => {
  const tool = (name, score) => ({ name, site: "https://x.example", category: "Design & Media", license: "Paid", about: "", for: [],
    ratings: score ? { g2: { score, url: "https://www.g2.com/products/x/reviews" } } : {} });
  const catalog = readCatalog({ tools: [tool("Adkit", 4.1), tool("Poster", 4.8)] });
  assert.deepEqual(names(sortItems(ROWS, "g2-desc", { catalog })), ["Poster", "Adkit 2.0", "Ledger"]);
  assert.deepEqual(names(sortItems(ROWS, "g2-asc", { catalog })), ["Adkit 2.0", "Poster", "Ledger"]);
});

test("sortItems orders by date and by name", () => {
  assert.deepEqual(names(sortItems(ROWS, "date-asc")), ["Adkit 2.0", "Poster", "Ledger"]);
  assert.deepEqual(names(sortItems(ROWS, "name-desc")), ["Poster", "Ledger", "Adkit 2.0"]);
});

test("starting a search switches to best match and ending it switches back, unless another order was chosen", () => {
  assert.deepEqual(state.sortFor("ads"), { sort: "match-desc" });
  state.update({ q: "ads", sort: "match-desc" });
  assert.deepEqual(state.sortFor("ads for"), {});
  assert.deepEqual(state.sortFor("  "), { sort: "date-desc" });
  state.update({ q: "ads", sort: "name-asc" });
  assert.deepEqual(state.sortFor(""), {});
  state.clearReleaseFilters();
  assert.equal(state.getState().q, "");
  assert.equal(state.activeFilters(), 0);
});
