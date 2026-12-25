// Loads data.json and keeps looking for a newer copy while the page is open.
// On the hosted site, live/ is forwarded to the repository, where the hourly check commits new data,
// so fresh releases appear without a new deployment. Anywhere else the copy next to the page is used.
import { localDay } from "./dom.js";

const LIVE_BASE = "live/";
const DATA_FILE = "data.json";
const VERSION_FILE = "version.json";
export const POLL_MS = 2 * 60_000;
const SEEN_KEY = "release-radar:last-seen";
const NOT_FOUND = 404;
let liveExists = true;

export const itemKey = (item) => `${item.name}\n${item.url}`;
const text = (value) => (typeof value === "string" ? value : "");
const count = (value) => (Number.isFinite(value) ? value : 0);

// The data comes from third-party feeds: every row is checked and copied before the page uses it.
function release(item) {
  if (!item || !text(item.name) || !text(item.url) || !text(item.date)) return null;
  const time = Date.parse(item.date);
  if (Number.isNaN(time)) return null;
  const row = {
    name: item.name, use: text(item.use), url: item.url, date: item.date, type: text(item.type),
    source: text(item.source), category: text(item.category) || "Other", license: text(item.license) || "Unknown",
    suite: text(item.suite), lic: text(item.lic), time, day: localDay(time),
  };
  const search = `${row.name} ${row.use} ${row.source} ${row.suite} ${row.category} ${row.lic}`.toLowerCase();
  return Object.freeze({ ...row, search });
}

function repository(repo) {
  if (!repo || !text(repo.name)) return null;
  return Object.freeze({
    name: repo.name, url: text(repo.url), use: text(repo.use), language: text(repo.language),
    category: text(repo.category) || "Other", license: text(repo.license) || "Unknown", lic: text(repo.lic),
    stars: count(repo.stars), forks: count(repo.forks), gained: count(repo.gained),
  });
}

function trendingLists(trending, fallbackDate) {
  if (!trending || typeof trending !== "object") return null;
  const list = (period) => (Array.isArray(trending[period]) ? trending[period].map(repository).filter(Boolean) : []);
  const updated = Number.isNaN(Date.parse(text(trending.updated))) ? fallbackDate : trending.updated;
  return { updated, daily: list("daily"), weekly: list("weekly"), monthly: list("monthly") };
}

function validate(data) {
  if (!data || !Array.isArray(data.items) || Number.isNaN(Date.parse(text(data.updated)))) {
    throw new Error("data.json is not in the expected format");
  }
  const sources = (Array.isArray(data.sources) ? data.sources : [])
    .filter((source) => source && text(source.name))
    .map((source) => ({ name: source.name, kind: text(source.kind), site: text(source.site), ok: source.ok !== false, found: count(source.found) }));
  return {
    updated: data.updated,
    failed: Array.isArray(data.failed) ? data.failed.filter(text) : [],
    sources,
    trending: trendingLists(data.trending, data.updated),
    items: data.items.map(release).filter(Boolean),
  };
}

async function readJson(base, file, options) {
  const response = await fetch(base + file, options);
  if (!response.ok) throw Object.assign(new Error(`${file} answered ${response.status}`), { status: response.status });
  return response.json();
}

async function fetchJson(file, options) {
  if (liveExists) {
    try {
      return await readJson(LIVE_BASE, file, options);
    } catch (error) {
      // "Not found" means this copy of the site has no forward (a local preview): stop asking.
      // Any other failure (offline, a timeout) is temporary, so the next check tries the live copy again.
      if (error.status === NOT_FOUND) liveExists = false;
    }
  }
  return readJson("", file, options);
}

export async function loadData() {
  return validate(await fetchJson(DATA_FILE, { cache: "no-cache" }));
}

async function latestVersion() {
  return (await fetchJson(VERSION_FILE, { cache: "no-store" })).updated;
}

// Calls onFresh(data) whenever the published data is newer than what the page shows.
export function watch(getCurrent, onFresh, onError) {
  let busy = false;
  const check = async () => {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const updated = await latestVersion();
      if (typeof updated !== "string" || updated <= getCurrent().updated) return;
      const fresh = await loadData();
      if (fresh.updated > getCurrent().updated) onFresh(fresh); // the two files can be cached apart
    } catch (error) {
      onError(error);
    } finally {
      busy = false;
    }
  };
  setInterval(check, POLL_MS);
  document.addEventListener("visibilitychange", check);
  window.addEventListener("online", check);
}

// Rows released after the previous visit are flagged "New".
export function readLastSeen() {
  try {
    return localStorage.getItem(SEEN_KEY) || "";
  } catch {
    return "";
  }
}

export function saveLastSeen(stamp) {
  try {
    localStorage.setItem(SEEN_KEY, stamp);
  } catch {
    /* private browsing: the "New" flag simply resets every visit */
  }
}
