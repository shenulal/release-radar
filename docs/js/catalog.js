// The tool catalogue (tools.json): well-known tools with what they are for and their review scores.
// It answers purpose searches with recommendations and supplies the review columns on the board.
import { makeDoc, score } from "./search.js";

export const RATING_SITES = Object.freeze([
  { key: "g2", label: "G2", host: "g2.com" },
  { key: "capterra", label: "Capterra", host: "capterra.com" },
  { key: "trustpilot", label: "Trustpilot", host: "trustpilot.com" },
]);
const LICENSES = ["Open source", "Paid", "Freemium", "Free", "Source-available"];
const TOP_SCORE = 5;
const UNKNOWN_COUNT = 100; // weight given to a score whose review count is not on file
const RATING_LIFT = 0.25; // review scores can raise a tool's rank by at most a quarter
const NEUTRAL_SCORE = 3;
const FULL_TRUST_AT = 4; // log10 of the review count at which a score counts in full
const VERSION_NEXT = /^v?\d+(?:[.\-_]\w+)*(?:\s|$)/; // "2.4", "6000.7.1f1", "24.04 LTS"; not "3D Builds"
const MIN_FIT = 5; // below this a tool only mentions the words in passing
const KEEP_WITHIN = 0.5; // tools ranked under half of the best one are not worth recommending

const text = (value) => (typeof value === "string" ? value.trim() : "");
const list = (value) => (Array.isArray(value) ? value.map(text).filter(Boolean) : []);

function siteUrl(value, host) {
  try {
    const url = new URL(value);
    const onHost = !host || url.hostname === host || url.hostname.endsWith(`.${host}`);
    return url.protocol === "https:" && onHost ? url.href : "";
  } catch {
    return "";
  }
}

function rating(entry, host) {
  if (!entry || typeof entry.score !== "number" || !(entry.score > 0 && entry.score <= TOP_SCORE)) return null;
  const url = siteUrl(entry.url, host);
  if (!url) return null;
  const reviews = Number.isInteger(entry.reviews) && entry.reviews > 0 ? entry.reviews : null;
  return Object.freeze({ score: entry.score, reviews, url });
}

// The file is edited by hand: every entry is checked and copied before the page uses it.
function tool(entry) {
  const name = text(entry?.name);
  const site = siteUrl(entry?.site);
  if (!name || !site) return null;
  const purposes = list(entry.for);
  const category = text(entry.category) || "Other";
  const license = LICENSES.includes(entry.license) ? entry.license : "Unknown";
  const ratings = Object.fromEntries(RATING_SITES.map(({ key, host }) => [key, rating(entry.ratings?.[key], host)]));
  return Object.freeze({
    name, site, category, license, about: text(entry.about), purposes, ratings: Object.freeze(ratings),
    sources: list(entry.match), key: name.toLowerCase(),
    doc: makeDoc({ name, purposes: purposes.join(" . "), use: text(entry.about), meta: `${category} ${license}` }),
  });
}

export function readCatalog(data) {
  const tools = (Array.isArray(data?.tools) ? data.tools : []).map(tool).filter(Boolean);
  const checked = Number.isNaN(Date.parse(text(data?.checked))) ? "" : data.checked;
  const bySource = new Map(tools.flatMap((entry) => entry.sources.map((source) => [source, entry])));
  // Longest names first, so "Adobe Photoshop 27" is matched to Adobe Photoshop and not to a shorter name.
  const byLength = [...tools].sort((a, b) => b.key.length - a.key.length);
  return Object.freeze({ tools, checked, bySource, byLength, matches: new WeakMap() });
}

export const EMPTY_CATALOG = readCatalog({ tools: [] });

export async function loadCatalog() {
  const response = await fetch("tools.json", { cache: "no-cache" });
  if (!response.ok) throw new Error(`tools.json answered ${response.status}`);
  return readCatalog(await response.json());
}

function findTool(row, catalog) {
  const fromSource = catalog.bySource.get(row.source);
  if (fromSource) return fromSource;
  const name = row.name.toLowerCase();
  for (const entry of catalog.byLength) {
    if (!name.startsWith(entry.key)) continue;
    const rest = name.slice(entry.key.length);
    // "Canva 2.4" is Canva; "Canva exporter" is somebody else's project.
    if (!rest || (rest.startsWith(" ") && VERSION_NEXT.test(rest.trimStart()))) return entry;
  }
  return null;
}

// The catalogue tool a release row belongs to, or null. Each row is looked up once.
export function toolFor(row, catalog) {
  if (!catalog.matches.has(row)) catalog.matches.set(row, findTool(row, catalog));
  return catalog.matches.get(row);
}

export const ratingOf = (entry, site) => entry?.ratings[site] ?? null;

// One figure from 0 to 1 for how well reviewed a tool is: the average score, weighted by review counts
// and trusted less when few people have reviewed it. Tools with no scores on file get 0.
export function reviewStrength(entry) {
  const found = RATING_SITES.map(({ key }) => entry.ratings[key]).filter(Boolean);
  if (!found.length) return 0;
  const weight = (item) => item.reviews ?? UNKNOWN_COUNT;
  const reviews = found.reduce((sum, item) => sum + weight(item), 0);
  const average = found.reduce((sum, item) => sum + item.score * weight(item), 0) / reviews;
  const quality = Math.min(1, Math.max(0, (average - NEUTRAL_SCORE) / (TOP_SCORE - NEUTRAL_SCORE)));
  return quality * Math.min(1, Math.log10(reviews + 1) / FULL_TRUST_AT);
}

// Tools that suit a purpose, best first: closeness of fit decides, review scores break near-ties.
// accept: an optional test a tool must pass, used for the licence and category filters.
export function recommend(catalog, query, { limit = 5, accept = null } = {}) {
  if (!query) return [];
  const picks = [];
  for (const entry of catalog.tools) {
    if (accept && !accept(entry)) continue;
    const fit = score(query, entry.doc);
    if (!fit || fit.score < MIN_FIT) continue;
    const strength = reviewStrength(entry);
    picks.push({ tool: entry, matched: fit.matched, fit: fit.score, strength, rank: fit.score * (1 + RATING_LIFT * strength) });
  }
  const ranked = picks.sort((a, b) => b.rank - a.rank || a.tool.name.localeCompare(b.tool.name));
  return ranked.filter((pick) => pick.rank >= ranked[0].rank * KEEP_WITHIN).slice(0, limit);
}

// The review figures behind a tool: how many of the three sites have a score, and the reviews counted.
export function reviewTotals(entry) {
  const found = RATING_SITES.map(({ key }) => entry.ratings[key]).filter(Boolean);
  return { sites: found.length, reviews: found.reduce((sum, item) => sum + (item.reviews ?? 0), 0) };
}
