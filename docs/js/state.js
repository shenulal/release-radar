// View state lives in the URL so any filtered view can be bookmarked or shared.
export const TABS = Object.freeze(["releases", "trending", "suites", "sources"]);
const DEFAULTS = Object.freeze({
  tab: "releases", q: "", cat: "", lic: "", suite: "", type: "", src: "", days: "", day: "",
  sort: "date-desc", period: "daily", tq: "", lang: "", tsort: "gained",
});
const LIMIT = 120;

// Links can be edited by hand: values with a fixed vocabulary are checked before they are used.
const VALID = Object.freeze({
  tab: (value) => TABS.includes(value),
  day: (value) => /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value)),
  days: (value) => /^\d{1,3}$/.test(value),
  sort: (value) => /^(date|name|category|license|suite|source)-(asc|desc)$/.test(value),
  period: (value) => ["daily", "weekly", "monthly"].includes(value),
  tsort: (value) => ["gained", "stars", "forks", "name"].includes(value),
});

function fromUrl() {
  const params = new URLSearchParams(location.search);
  const read = {};
  for (const key of Object.keys(DEFAULTS)) {
    if (!params.has(key)) continue;
    const value = params.get(key).slice(0, LIMIT);
    if (!VALID[key] || VALID[key](value)) read[key] = value;
  }
  return Object.freeze({ ...DEFAULTS, ...read });
}

let state = fromUrl();
const listeners = new Set();

function syncUrl(addToHistory) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(state)) {
    if (value && value !== DEFAULTS[key]) params.set(key, value);
  }
  const query = params.toString();
  const url = query ? `?${query}` : location.pathname;
  if (addToHistory) history.pushState(null, "", url);
  else history.replaceState(null, "", url);
}

function notify(changed) {
  for (const listener of listeners) listener(state, changed);
}

export const getState = () => state;
export const subscribe = (listener) => listeners.add(listener);
export const RELEASE_FILTERS = Object.freeze(["q", "cat", "lic", "suite", "type", "src", "days", "day"]);
export const clearedFilters = () => Object.fromEntries(RELEASE_FILTERS.map((key) => [key, DEFAULTS[key]]));

export function update(patch) {
  const next = Object.freeze({ ...state, ...patch });
  const changed = Object.keys(patch).filter((key) => next[key] !== state[key]);
  if (!changed.length) return;
  state = next;
  syncUrl(changed.includes("tab")); // moving between views is a step the Back button can undo
  notify(changed);
}

export function clearReleaseFilters() {
  update(clearedFilters());
}

window.addEventListener("popstate", () => {
  state = fromUrl();
  notify(Object.keys(DEFAULTS));
});
