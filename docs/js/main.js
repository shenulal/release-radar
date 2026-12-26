// Page controller: loads the data, wires the controls and re-renders when state or data changes.
import { $, debounce, el, formatNumber, keepFocus, plural, timeAgo } from "./dom.js";
import { clearedFilters, clearReleaseFilters, getState, RELEASE_FILTERS, subscribe, TABS, update } from "./state.js";
import { itemKey, loadData, readLastSeen, saveLastSeen, watch } from "./store.js";
import { filterItems, initReleases, renderReleases, resetPaging } from "./releases.js";
import { renderPulse } from "./pulse.js";
import { renderTrending } from "./trending.js";
import { renderSuites } from "./suites.js";
import { renderSources } from "./sources.js";
import { enhanceSelects, syncCombos } from "./combo.js";

const THEME_KEY = "release-radar:theme";
const TOAST_MS = 7000;
let data = null;
let newKeys = new Set();
let toastTimer;
let summary = { items: null, suites: 0 };

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, TOAST_MS);
}

const LATE_AFTER = 90 * 60_000; // an hourly check older than this has been missed at least once

function renderStatus() {
  if (!data) return;
  const status = $("status");
  const strong = document.createElement("strong");
  strong.textContent = `Checked ${timeAgo(data.updated)}`;
  const down = data.sources.filter((source) => source.status !== "ok");
  const notice = down.length ? el("button", {
    class: "status-link", type: "button", text: `${plural(down.length, "source")} not available`,
    title: down.map((source) => source.id).join(", "), dataset: { focus: "status-link" },
    onclick: () => { update({ tab: "sources" }); $("view-sources").scrollIntoView({ block: "start" }); },
  }) : null;
  const late = Date.now() - new Date(data.updated).getTime() > LATE_AFTER;
  status.dataset.late = String(late);
  const note = late ? ". The hourly check is running late; results appear here as soon as it runs." : ". Every source is checked hourly.";
  status.replaceChildren(strong, note, ...(notice ? [" ", notice] : []));
}

function renderTabs(tab) {
  for (const name of TABS) {
    const selected = name === tab;
    const button = $(`tab-${name}`);
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
    $(`view-${name}`).hidden = !selected;
  }
}

function openReleases(patch) {
  update({ ...clearedFilters(), ...patch, tab: "releases" });
  $("view-releases").scrollIntoView({ block: "start" });
}

// Only the view on screen is rebuilt; the others are drawn when their tab is opened.
const VIEWS = {
  releases: () => renderReleases(data, newKeys),
  trending: () => renderTrending(data),
  suites: () => renderSuites(data, (suite) => openReleases({ suite })),
  sources: () => renderSources(data, (src) => openReleases({ src })),
};

function suiteTotal() {
  if (summary.items !== data.items) {
    summary = { items: data.items, suites: new Set(data.items.map((item) => item.suite).filter(Boolean)).size };
  }
  return summary.suites;
}

function draw() {
  const state = getState();
  renderTabs(state.tab);
  renderPulse(filterItems(data.items, state, "day"), state.day, (day) => update({ day, tab: "releases" }));
  VIEWS[state.tab]();
  const trendingCount = data.trending?.daily.length ?? 0;
  const suiteCount = suiteTotal();
  const sourceCount = data.sources.length;
  $("count-releases").textContent = formatNumber(data.items.length);
  $("count-trending").textContent = trendingCount ? formatNumber(trendingCount) : "";
  $("count-suites").textContent = formatNumber(suiteCount);
  $("count-sources").textContent = formatNumber(sourceCount);
  $("lede").textContent = `${formatNumber(data.items.length)} new versions and newly launched tools from the last 60 days, gathered from ${sourceCount} release feeds, product suites and GitHub. Each one is labelled with its category and whether it is open source or paid.`;
  renderStatus();
  syncCombos();
}

function render() {
  if (data) keepFocus(draw);
}

function applyFresh(fresh) {
  const known = new Set(data.items.map(itemKey));
  const added = fresh.items.filter((item) => !known.has(itemKey(item)));
  newKeys = new Set([...newKeys, ...added.map(itemKey)]);
  data = fresh;
  saveLastSeen(fresh.updated);
  render();
  showToast(added.length ? `${plural(added.length, "new release")} just arrived and ${added.length === 1 ? "is" : "are"} marked New.` : "Checked the sources again. Nothing new yet.");
}

function initTheme() {
  const button = $("theme");
  const systemDark = matchMedia("(prefers-color-scheme: dark)");
  let saved = "";
  try { saved = localStorage.getItem(THEME_KEY) || ""; } catch { /* storage unavailable */ }
  const apply = (theme) => {
    if (theme) document.documentElement.dataset.theme = theme;
    const dark = theme ? theme === "dark" : systemDark.matches;
    button.textContent = dark ? "Light" : "Dark";
    button.setAttribute("aria-label", `Switch to ${dark ? "light" : "dark"} colours`);
    button.setAttribute("aria-pressed", String(dark));
  };
  apply(saved);
  button.addEventListener("click", () => {
    const next = button.getAttribute("aria-pressed") === "true" ? "light" : "dark";
    try { localStorage.setItem(THEME_KEY, next); } catch { /* storage unavailable */ }
    apply(next);
  });
}

function initControls() {
  const onSearch = debounce((event) => update({ q: event.target.value }), 140);
  $("q").addEventListener("input", onSearch);
  for (const id of ["cat", "suite", "type", "src", "days", "sort"]) {
    $(id).addEventListener("change", (event) => update({ [id]: event.target.value }));
  }
  $("filters").addEventListener("submit", (event) => event.preventDefault());
  $("filters").addEventListener("reset", (event) => {
    event.preventDefault();
    onSearch.cancel(); // a keystroke still waiting must not bring the search back
    $("q").value = "";
    clearReleaseFilters();
  });
  $("trending-filters").addEventListener("submit", (event) => event.preventDefault());
  $("tq").addEventListener("input", debounce((event) => update({ tq: event.target.value }), 140));
  $("lang").addEventListener("change", (event) => update({ lang: event.target.value }));
  $("tsort").addEventListener("change", (event) => update({ tsort: event.target.value }));
  $("period").addEventListener("change", (event) => update({ period: event.target.value, lang: "" }));

  const tablist = document.querySelector('[role="tablist"]');
  tablist.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-tab]");
    if (tab) update({ tab: tab.dataset.tab });
  });
  tablist.addEventListener("keydown", (event) => {
    const current = TABS.indexOf(getState().tab);
    const target = { ArrowRight: current + 1, ArrowLeft: current - 1, Home: 0, End: TABS.length - 1 }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = TABS[(target + TABS.length) % TABS.length];
    update({ tab: next });
    $(`tab-${next}`).focus();
  });
  initReleases(render);
  enhanceSelects(document.querySelectorAll(".toolbar select"));
}

async function start() {
  $("year").textContent = String(new Date().getFullYear());
  initTheme();
  initControls();
  subscribe((state, changed) => {
    if (changed.some((key) => RELEASE_FILTERS.includes(key) || key === "sort")) resetPaging();
    render();
  });
  try {
    data = await loadData();
  } catch (error) {
    $("status").textContent = "The release data could not be loaded. Reload the page to try again.";
    $("result-line").textContent = `Could not load the releases (${error.message}).`;
    return;
  }
  const lastSeen = readLastSeen();
  newKeys = new Set(lastSeen ? data.items.filter((item) => item.date > lastSeen).map(itemKey) : []);
  saveLastSeen(data.updated);
  render();
  setInterval(() => keepFocus(renderStatus), 60_000);
  watch(() => data, applyFresh, () => { /* offline or mid-deploy: the next check tries again */ });
}

start();
