// DOM and formatting helpers. External text is only ever set through textContent.
export const $ = (id) => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

// Feed data is untrusted: only https links are ever turned into anchors.
export function safeUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

export function link(text, url, className) {
  const href = safeUrl(url);
  if (!href) return el("span", { class: className, text });
  return el("a", { class: className, href, target: "_blank", rel: "noopener noreferrer", text });
}

const number = new Intl.NumberFormat("en-GB");
const compact = new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 });
const dayFormat = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" });
const shortDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const clock = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

export const formatNumber = (value) => number.format(value);
export const formatCompact = (value) => compact.format(value);
export const formatDay = (iso) => dayFormat.format(new Date(iso));
export const formatShortDay = (iso) => shortDay.format(new Date(iso));
// Days are counted in the reader's own time zone, the same zone the dates are shown in.
const two = (value) => String(value).padStart(2, "0");
export function localDay(value) {
  const date = new Date(value);
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}
export const formatDayKey = (day) => shortDay.format(new Date(`${day}T12:00:00`));
export const formatClock = (iso) => clock.format(new Date(iso));
export const plural = (count, word) => `${formatNumber(count)} ${word}${count === 1 ? "" : "s"}`;

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export function timeAgo(iso, now = Date.now()) {
  const gap = Math.max(0, now - new Date(iso).getTime());
  if (gap < MINUTE) return "just now";
  if (gap < HOUR) return `${Math.floor(gap / MINUTE)} min ago`;
  if (gap < DAY) return `${Math.floor(gap / HOUR)} h ago`;
  const days = Math.floor(gap / DAY);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export function fillSelect(select, values, counts) {
  const current = select.value;
  select.length = 1; // keep the "All …" option
  for (const value of values) {
    select.add(new Option(counts ? `${value} (${formatNumber(counts.get(value) ?? 0)})` : value, value));
  }
  select.value = current;
}

export function debounce(callback, wait) {
  let timer;
  const debounced = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...args), wait);
  };
  debounced.cancel = () => clearTimeout(timer);
  return debounced;
}

// Re-rendering replaces controls; this puts the keyboard focus back on the control's replacement.
export function keepFocus(render) {
  const key = document.activeElement?.dataset?.focus;
  render();
  if (!key || document.activeElement?.dataset?.focus === key) return;
  const next = [...document.querySelectorAll("[data-focus]")].find((node) => node.dataset.focus === key);
  next?.focus({ preventScroll: true });
}
