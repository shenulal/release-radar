// A small logo beside each tool. It is taken from the tool's own site (or its owner's GitHub picture);
// when that has none, the icon of the source the row was found on is used, and last a letter tile.
// Only host names and GitHub owner names are sent to the two image services, never the page address.
import { el } from "./dom.js";

const FAVICON_SERVICE = "https://t3.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&size=64&url=https://";
const AVATAR_SERVICE = "https://avatars.githubusercontent.com/";
const PLACEHOLDER_WIDTH = 16; // the favicon service answers with a 16px globe when a site has no icon
const HOST = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/;
const GITHUB_OWNER = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;
const settled = new Map(); // candidate list -> index that worked, or -1 for the letter tile

function hostOf(value) {
  try {
    const url = new URL(value);
    const host = url.hostname.toLowerCase();
    return url.protocol === "https:" && HOST.test(host) ? { host, path: url.pathname } : null;
  } catch {
    return null;
  }
}

// One image address for a link: the owner's picture for GitHub links, the site's favicon otherwise.
export function iconUrl(link) {
  const parsed = hostOf(link);
  if (!parsed) return null;
  if (parsed.host === "github.com") {
    const owner = parsed.path.split("/")[1] ?? "";
    if (GITHUB_OWNER.test(owner)) return { src: `${AVATAR_SERVICE}${owner}?s=64`, mayBePlaceholder: false };
  }
  return { src: `${FAVICON_SERVICE}${parsed.host}`, mayBePlaceholder: true };
}

// links: addresses to try in order, e.g. [the tool's page, the source's site].
export function iconCandidates(links) {
  const seen = new Set();
  return links.map(iconUrl).filter((candidate) => candidate && !seen.has(candidate.src) && seen.add(candidate.src));
}

const letterOf = (name) => (String(name).trim().match(/[\p{L}\p{N}]/u)?.[0] ?? "?").toUpperCase();

export function icon(name, links, className = "") {
  const candidates = iconCandidates(links);
  const key = candidates.map((candidate) => candidate.src).join(" ");
  const tile = el("span", { class: `icon ${className}`.trim(), "aria-hidden": "true", dataset: { letter: letterOf(name) } });
  const showLetter = () => { tile.classList.add("icon--letter"); tile.replaceChildren(); settled.set(key, -1); };
  const start = settled.get(key) ?? 0;
  if (!candidates.length || start < 0) {
    tile.classList.add("icon--letter");
    return tile;
  }
  const image = el("img", { alt: "", width: "64", height: "64", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" });
  let at = start;
  const next = () => {
    at += 1;
    if (at >= candidates.length) showLetter();
    else image.src = candidates[at].src;
  };
  image.addEventListener("error", next);
  image.addEventListener("load", () => {
    if (candidates[at].mayBePlaceholder && image.naturalWidth <= PLACEHOLDER_WIDTH) next();
    else settled.set(key, at);
  });
  image.src = candidates[at].src;
  tile.append(image);
  return tile;
}
