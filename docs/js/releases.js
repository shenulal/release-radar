// The main board: filtering, sorting and rendering of releases.
import { $, el, link, fillSelect, formatDay, formatNumber, plural, timeAgo } from "./dom.js";
import { getState, update } from "./state.js";
import { itemKey } from "./store.js";

const PAGE = 100;
const DAY_MS = 86_400_000;
export const LICENSES = ["Open source", "Paid", "Freemium", "Free", "Source-available", "Unknown"];
const SORT_FIELDS = { date: "date", name: "name", category: "category", license: "license", suite: "suite", source: "source" };
const SELECTS = { cat: "category", suite: "suite", type: "type", src: "source" };
const collator = new Intl.Collator("en", { sensitivity: "base", numeric: true });
let shown = PAGE;
let memo = { items: null, key: "", matches: [] };

export function filterItems(items, state, skip = "") {
  const words = state.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const since = state.days ? Date.now() - Number(state.days) * DAY_MS : 0;
  return items.filter((item) => {
    if (skip !== "cat" && state.cat && item.category !== state.cat) return false;
    if (skip !== "lic" && state.lic && item.license !== state.lic) return false;
    if (skip !== "suite" && state.suite && item.suite !== state.suite) return false;
    if (skip !== "type" && state.type && item.type !== state.type) return false;
    if (skip !== "src" && state.src && item.source !== state.src) return false;
    if (skip !== "day" && state.day && item.day !== state.day) return false;
    if (since && item.time < since) return false;
    return words.every((word) => item.search.includes(word));
  });
}

export function sortItems(items, sort) {
  const [field, direction] = sort.split("-");
  const key = SORT_FIELDS[field] ?? "date";
  const sign = direction === "asc" ? 1 : -1;
  if (key === "date") return [...items].sort((a, b) => sign * (a.time - b.time) || collator.compare(a.name, b.name));
  return [...items].sort((a, b) => {
    const left = a[key];
    const right = b[key];
    if (!left !== !right) return left ? -1 : 1; // rows without a suite go last
    return sign * collator.compare(left, right) || b.time - a.time;
  });
}

// Filtering and sorting 4,000 rows is repeated only when the data or the filters change.
function matchesFor(data, state) {
  const key = [state.q, state.cat, state.lic, state.suite, state.type, state.src, state.days, state.day, state.sort].join("\u0001");
  if (memo.items !== data.items || memo.key !== key) {
    memo = { items: data.items, key, matches: sortItems(filterItems(data.items, state), state.sort) };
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

function row(item, isNew) {
  const license = item.license;
  const key = itemKey(item);
  return el("tr", { class: isNew ? "release--new" : "" },
    el("td", { class: "col-name" },
      link(item.name, item.url, "release__name"),
      el("p", { class: "release__use", text: item.use })),
    el("td", { class: "col-category" },
      filterButton(item.category, { cat: item.category }, `Show only ${item.category}`, `cat:${key}`),
      el("span", { class: "release__sub", text: item.type })),
    el("td", { class: "col-license" },
      el("span", { class: `badge${license === "Unknown" ? " badge--unknown" : ""}`, dataset: { license }, text: license }),
      item.lic ? el("span", { class: "release__sub", text: item.lic }) : null),
    el("td", { class: "col-suite" },
      item.suite ? filterButton(item.suite, { suite: item.suite }, `Show only ${item.suite}`, `suite:${key}`) : null),
    el("td", { class: "col-date" },
      el("time", { datetime: item.date, text: formatDay(item.date) }),
      el("span", { class: "release__sub", text: timeAgo(item.date) })),
    el("td", { class: "col-source" }, filterButton(item.source, { src: item.source }, `Show only ${item.source}`, `src:${key}`)));
}

function emptyRow() {
  return el("tr", {}, el("td", { colspan: "6", class: "empty" },
    el("strong", { text: "No releases match these filters." }),
    "Widen the date range, remove a filter, or clear them all to see everything again."));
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

export function renderReleases(data, newKeys) {
  const state = getState();
  const matches = matchesFor(data, state);
  const visible = matches.slice(0, shown);
  $("rows").replaceChildren(...(visible.length ? visible.map((item) => row(item, newKeys.has(itemKey(item)))) : [emptyRow()]));
  $("more").hidden = matches.length <= shown;
  $("more").textContent = `Show ${Math.min(PAGE, matches.length - shown)} more`;
  const line = $("result-line");
  line.replaceChildren(el("strong", { text: plural(matches.length, "release") }),
    matches.length === data.items.length ? " on the board." : ` of ${formatNumber(data.items.length)} match your filters.`);
  renderChips(data, state);
  renderSelects(data, state);
  renderHeaders(state.sort);
  if (document.activeElement !== $("q")) $("q").value = state.q; // never overwrite what is being typed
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
      const firstDirection = button.dataset.sort === "date" ? "desc" : "asc";
      const next = field === button.dataset.sort ? (direction === "asc" ? "desc" : "asc") : firstDirection;
      update({ sort: `${button.dataset.sort}-${next}` });
    });
  }
}
