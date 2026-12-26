// Loads data.json and keeps looking for a newer copy while the page is open.
// On the hosted site, live/ is forwarded to the repository, where the hourly check commits new data,
// so fresh releases appear without a new deployment. Anywhere else the copy next to the page is used.
import { localDay } from "./dom.js";
import { makeDoc } from "./search.js";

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
    suite: text(item.suite), lic: text(item.lic), tags: text(item.tags), time, day: localDay(time),
  };
  // What the search reads: the name counts most, then the topics, the description, and the labels.
  const meta = `${row.source} ${row.suite} ${row.category} ${row.type} ${row.license} ${row.lic}`;
  return Object.freeze({ ...row, doc: makeDoc({ name: row.name, tags: row.tags, use: row.use, meta }) });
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

const STATUSES = ["ok", "temporary", "permanent"];
export const MAX_CHECKS = 48; // the collector keeps two days of hourly checks
const isDate = (value) => !Number.isNaN(Date.parse(text(value)));

// One line of the hourly check list. Older data files have no history: those sources show as checked once.
function source(entry) {
  if (!entry || !text(entry.name)) return null;
  const ok = entry.ok !== false;
  const history = /^[01-]+$/.test(text(entry.history)) ? entry.history.slice(-MAX_CHECKS) : (ok ? "1" : "0");
  return {
    id: text(entry.id) || entry.name, name: entry.name, part: text(entry.part), kind: text(entry.kind),
    site: text(entry.site), ok, found: count(entry.found), history,
    status: STATUSES.includes(entry.status) ? entry.status : (ok ? "ok" : "temporary"),
    lastOk: isDate(entry.last_ok) ? entry.last_ok : "", downSince: isDate(entry.down_since) ? entry.down_since : "",
    error: text(entry.error),
  };
}

function validate(data) {
  if (!data || !Array.isArray(data.items) || !isDate(data.updated)) {
    throw new Error("data.json is not in the expected format");
  }
  // Ticks are matched to these times by position, so one unreadable time discards the list.
  const listed = Array.isArray(data.checks) && data.checks.every(isDate) ? data.checks.slice(-MAX_CHECKS) : [];
  return {
    updated: data.updated,
    failed: Array.isArray(data.failed) ? data.failed.filter(text) : [],
    checks: listed.length ? listed : [data.updated],
    sources: (Array.isArray(data.sources) ? data.sources : []).map(source).filter(Boolean),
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
