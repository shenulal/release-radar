// The main board: filtering, sorting and rendering of releases.
import { $, el, link, fillSelect, formatDay, formatNumber, plural, timeAgo } from "./dom.js";
import { getState, RELEASE_FILTERS, update } from "./state.js";
import { itemKey } from "./store.js";
import { parseQuery, scoreAll } from "./search.js";
import { RATING_SITES, ratingOf, toolFor } from "./catalog.js";
import { icon } from "./icons.js";
import { ratingMark } from "./ratings.js";

const PAGE = 100;
const DAY_MS = 86_400_000;
const COLUMNS = 8;
export const LICENSES = ["Open source", "Paid", "Freemium", "Free", "Source-available", "Unknown"];
const TEXT_SORTS = { name: "name", category: "category", license: "license", suite: "suite", source: "source" };
const RATING_SORTS = RATING_SITES.map((site) => site.key);
const HIGHEST_FIRST = ["date", "match", ...RATING_SORTS]; // the first click on these headers sorts downwards
const SELECTS = { cat: "category", suite: "suite", type: "type", src: "source" };
const collator = new Intl.Collator("en", { sensitivity: "base", numeric: true });
let shown = PAGE;
let memo = { items: null, catalog: null, key: "", matches: [] };
let lookup = { items: null, text: null, query: null, scores: null };

// The search is worked out once for each text and reused by the board, the counts and the day chart.
export function searchFor(items, text) {
  if (lookup.items !== items || lookup.text !== text) {
    const query = parseQuery(text);
    lookup = { items, text, query, scores: query ? scoreAll(query, items) : null };
  }
  return lookup;
}

export function filterItems(items, state, skip = "") {
  const { scores } = searchFor(items, state.q);
  const since = state.days ? Date.now() - Number(state.days) * DAY_MS : 0;
  return items.filter((item) => {
    if (skip !== "cat" && state.cat && item.category !== state.cat) return false;
    if (skip !== "lic" && state.lic && item.license !== state.lic) return false;
    if (skip !== "suite" && state.suite && item.suite !== state.suite) return false;
    if (skip !== "type" && state.type && item.type !== state.type) return false;
    if (skip !== "src" && state.src && item.source !== state.src) return false;
    if (skip !== "day" && state.day && item.day !== state.day) return false;
    if (since && item.time < since) return false;
    return !scores || scores.has(item);
  });
}

const newestFirst = (a, b) => b.time - a.time || collator.compare(a.name, b.name);

// context: { scores, catalog }. Rows without a value for the chosen column always go last.
export function sortItems(items, sort, context = {}) {
  const [field, direction] = sort.split("-");
  const sign = direction === "asc" ? 1 : -1;
  if (field === "match" && context.scores) {
    const points = (item) => context.scores.get(item)?.score ?? 0;
    return [...items].sort((a, b) => points(b) - points(a) || newestFirst(a, b));
  }
  if (RATING_SORTS.includes(field) && context.catalog) {
    const value = (item) => ratingOf(toolFor(item, context.catalog), field)?.score ?? null;
    return [...items].sort((a, b) => {
      const [left, right] = [value(a), value(b)];
      if ((left === null) !== (right === null)) return left === null ? 1 : -1;
      return sign * ((left ?? 0) - (right ?? 0)) || newestFirst(a, b);
    });
  }
  const key = TEXT_SORTS[field];
  if (!key) return [...items].sort((a, b) => (field === "date" ? sign * (a.time - b.time) : 0) || newestFirst(a, b));
  return [...items].sort((a, b) => {
    const left = a[key];
    const right = b[key];
    if (!left !== !right) return left ? -1 : 1; // rows without a suite go last
    return sign * collator.compare(left, right) || b.time - a.time;
  });
}

// Filtering and sorting 4,000 rows is repeated only when the data or the filters change.
function matchesFor(data, state, catalog) {
  const key = [state.q, state.cat, state.lic, state.suite, state.type, state.src, state.days, state.day, state.sort].join("\u0001");
  if (memo.items !== data.items || memo.catalog !== catalog || memo.key !== key) {
    const context = { scores: searchFor(data.items, state.q).scores, catalog };
    memo = { items: data.items, catalog, key, matches: sortItems(filterItems(data.items, state), state.sort, context) };
  }
  return memo.matches;
}

function countBy(items, field) {
  const counts = new Map();
  for (const item of items) {
    const value = item[field] ?? "";
    if (value) counts.set(value, (counts.get(value) ?? 0) + 1);
  }
  return counts;
}

function filterButton(text, patch, label, focus) {
  return el("button", { class: "cell-button", type: "button", text, title: label, dataset: { focus }, onclick: () => update(patch) });
}

function row(item, isNew, tool, sourceSite) {
  const license = item.license;
  const key = itemKey(item);
  const found = RATING_SITES.map((site) => ratingOf(tool, site.key));
  const ratings = RATING_SITES.map((site, index) => el("td", { class: "col-rating", dataset: { label: site.label, site: site.key } },
    ratingMark(found[index], site.label)));
  const classes = [isNew ? "release--new" : "", found.some(Boolean) ? "" : "release--unrated"].filter(Boolean).join(" ");
  return el("tr", { class: classes },
    el("td", { class: "col-name" },
      el("div", { class: "release" },
        icon(item.name, [tool?.site, item.url, sourceSite]),
        el("div", { class: "release__text" },
          link(item.name, item.url, "release__name"),
          el("p", { class: "release__use", text: item.use, title: item.use })))),
    el("td", { class: "col-category" },
      filterButton(item.category, { cat: item.category }, `Show only ${item.category}`, `cat:${key}`),
      el("span", { class: "release__sub", text: item.type }),
      item.suite ? el("span", { class: "release__sub release__suite" }, "Suite: ",
        filterButton(item.suite, { suite: item.suite }, `Show only ${item.suite}`, `suite:${key}`)) : null),
    el("td", { class: "col-license" },
      el("span", { class: `badge${license === "Unknown" ? " badge--unknown" : ""}`, dataset: { license }, text: license }),
      item.lic ? el("span", { class: "release__sub", text: item.lic }) : null),
    ...ratings,
    el("td", { class: "col-date" },
      el("time", { datetime: item.date, text: formatDay(item.date) }),
      el("span", { class: "release__sub", text: timeAgo(item.date) })),
    el("td", { class: "col-source" }, filterButton(item.source, { src: item.source }, `Show only ${item.source}`, `src:${key}`)));
}

function emptyRow(searching) {
  return el("tr", {}, el("td", { colspan: String(COLUMNS), class: "empty" },
    el("strong", { text: searching ? "No release from the last 60 days matches this search." : "No releases match these filters." }),
    searching
      ? "The board lists new versions and new tools only. Try fewer or different words, or remove a filter."
      : "Widen the date range, remove a filter, or clear them all to see everything again."));
}

function renderChips(data, state) {
  const counts = countBy(filterItems(data.items, state, "lic"), "license");
  const total = [...counts.values()].reduce((sum, count) => sum + count, 0);
  const chip = (value, label, count) => el("label", { class: `chip${value ? "" : " chip--all"}`, dataset: value ? { license: value } : {} },
    el("input", { type: "radio", name: "lic", value, checked: state.lic === value, dataset: { focus: `lic:${value}` }, onchange: () => update({ lic: value }) }),
    el("span", {}, label, el("small", { text: formatNumber(count) })));
  const chips = [chip("", "All", total), ...LICENSES.map((value) => chip(value, value, counts.get(value) ?? 0))];
  const legend = el("legend", { class: "field__label", text: "Licence" });
  $("license-chips").replaceChildren(legend, ...chips);
}

function renderSelects(data, state) {
  for (const [id, field] of Object.entries(SELECTS)) {
    const counts = countBy(filterItems(data.items, state, id), field);
    const values = [...new Set([...counts.keys(), state[id]].filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const select = $(id);
    fillSelect(select, values, counts);
    select.value = state[id];
    select.classList.toggle("is-set", Boolean(state[id]));
  }
  $("days").classList.toggle("is-set", Boolean(state.days));
}

function renderHeaders(sort) {
  const [field, direction] = sort.split("-");
  for (const button of document.querySelectorAll(".sort-button")) {
    const active = button.dataset.sort === field;
    const header = button.closest("th");
    if (active) header.setAttribute("aria-sort", direction === "asc" ? "ascending" : "descending");
    else header.removeAttribute("aria-sort");
  }
}

// How well the rows on show match the search: every word, or only most of the words.
function fitNote(matches, search) {
  const words = search.query.terms.length;
  const full = matches.filter((item) => search.scores.get(item).matched.length === words).length;
  if (!matches.length || full === matches.length) return "";
  return full ? ` ${formatNumber(full)} contain every word, the rest most of them.` : " None contains every word; these contain most of them.";
}

function resultLine(matches, total, state, search) {
  const count = el("strong", { text: plural(matches.length, "release") });
  if (!search.query) return [count, matches.length === total ? " on the board." : ` of ${formatNumber(total)} match your filters.`];
  const others = RELEASE_FILTERS.some((key) => key !== "q" && state[key]) ? " and your filters" : "";
  const order = state.sort.startsWith("match") && matches.length > 1 ? " Closest matches first." : "";
  return [count, ` of ${formatNumber(total)} match “${state.q.trim()}”${others}.${fitNote(matches, search)}${order}`];
}

export function renderReleases(data, newKeys, catalog) {
  const state = getState();
  const matches = matchesFor(data, state, catalog);
  const visible = matches.slice(0, shown);
  const sites = new Map(data.sources.flatMap((source) => [[source.id, source.site], [source.name, source.site]]));
  const rows = visible.map((item) => row(item, newKeys.has(itemKey(item)), toolFor(item, catalog), sites.get(item.source)));
  $("rows").replaceChildren(...(rows.length ? rows : [emptyRow(Boolean(state.q.trim()))]));
  $("more").hidden = matches.length <= shown;
  $("more").textContent = `Show ${Math.min(PAGE, matches.length - shown)} more`;
  $("result-line").replaceChildren(...resultLine(matches, data.items.length, state, searchFor(data.items, state.q)));
  renderChips(data, state);
  renderSelects(data, state);
  renderHeaders(state.sort);
  for (const id of ["q", "dock-q"]) {
    if (document.activeElement !== $(id)) $(id).value = state.q; // never overwrite what is being typed
  }
  $("sort").value = state.sort;
  if ($("sort").selectedIndex < 0) $("sort").value = "date-desc";
  $("days").value = state.days;
  return matches.length;
}

export function resetPaging() {
  shown = PAGE;
}

export function initReleases(rerender) {
  $("more").addEventListener("click", () => { shown += PAGE; rerender(); });
  for (const button of document.querySelectorAll(".sort-button")) {
    button.addEventListener("click", () => {
      const [field, direction] = getState().sort.split("-");
      const firstDirection = HIGHEST_FIRST.includes(button.dataset.sort) ? "desc" : "asc";
      const next = field === button.dataset.sort ? (direction === "asc" ? "desc" : "asc") : firstDirection;
      update({ sort: `${button.dataset.sort}-${next}` });
    });
  }
}
