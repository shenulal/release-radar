// The hourly check list: every feed and API the board is built from, whether it answered at each of the
// last 48 hourly checks, and for any that did not, since when and why.
import { $, el, link, formatClock, formatNumber, plural } from "./dom.js";
import { MAX_CHECKS } from "./store.js";

const KIND_ORDER = ["Product suite", "GitHub", "Community", "Feed"];
const KIND_TITLES = {
  "Product suite": "Product suites and release APIs", GitHub: "GitHub",
  Community: "Communities", Feed: "Release feeds",
};
const STATUS_LABELS = { ok: "Available", temporary: "Temporarily unavailable", permanent: "Unavailable, likely permanent" };
const STATUS_ORDER = { permanent: 0, temporary: 1, ok: 2 };
const CHECK_STATES = { 1: ["ok", "reached"], 0: ["fail", "not reached"], "-": ["none", "not checked"] };

const reachedIn = (history) => [...history].filter((mark) => mark === "1").length;
const checkedIn = (history) => [...history].filter((mark) => mark !== "-").length;
const failedInARow = (history) => history.length - history.replace(/0+$/, "").length;

// One tick per hourly check, oldest first, lined up with the times in data.checks.
function strip(source, checks) {
  const history = source.history.slice(-checks.length).padStart(checks.length, "-");
  const ticks = [...history].map((mark, index) => {
    const [state, words] = CHECK_STATES[mark];
    return el("span", { class: "check", dataset: { state }, title: `${formatClock(checks[index])}: ${words}` });
  });
  const summary = `Reached in ${reachedIn(history)} of ${plural(checkedIn(history), "hourly check")}`;
  return el("div", { class: "checks", role: "img", "aria-label": summary, title: summary }, ...ticks);
}

function outage(source) {
  const parts = [];
  if (source.downSince) parts.push(`since ${formatClock(source.downSince)}`);
  const streak = failedInARow(source.history);
  if (streak > 1) parts.push(`${streak} checks in a row`);
  return parts.join(", ");
}

function availability(source) {
  const cell = el("td", { class: "col-status" },
    el("span", { class: "state", dataset: { status: source.status }, text: STATUS_LABELS[source.status] }));
  if (source.status === "ok") return cell;
  cell.append(el("span", { class: "release__sub", text: [source.error, outage(source)].filter(Boolean).join(" · ") }));
  return cell;
}

function sourceRow(source, shownCount, checks, onOpen) {
  const count = shownCount.count;
  const board = shownCount.shared
    ? el("span", { class: "release__sub", text: "counted above", title: `Counted with the first ${source.name} row` })
    : count
      ? el("button", { class: "cell-button", type: "button", text: formatNumber(count), title: `Show releases found on ${source.name}`, dataset: { focus: `open-source:${source.id}` }, onclick: () => onOpen(source.name) })
      : "0";
  return el("tr", { class: source.status === "ok" ? "" : "source--down" },
    el("td", { class: "col-source-name" }, link(source.name, source.site),
      source.part ? el("span", { class: "release__sub", text: source.part }) : null),
    el("td", { class: "num", dataset: { label: "Found last check" }, text: formatNumber(source.found) }),
    el("td", { class: "num", dataset: { label: "On the board" } }, board),
    availability(source),
    el("td", { class: "col-checks" }, strip(source, checks)));
}

function issue(source) {
  const lastSeen = source.lastOk ? `Last reached ${formatClock(source.lastOk)}.` : "Not reached in the checks on record.";
  return el("li", { class: "issue", dataset: { status: source.status } },
    el("div", { class: "issue__head" },
      link(source.id, source.site, "issue__name"),
      el("span", { class: "state", dataset: { status: source.status }, text: STATUS_LABELS[source.status] })),
    el("p", { class: "issue__detail", text: [source.error, outage(source)].filter(Boolean).join(", ") + ". " + lastSeen }),
    el("p", { class: "issue__note", text: source.status === "permanent"
      ? "It has not answered for long enough that the address has probably moved or closed. Its earlier releases stay on the board until they age out; it is still tried every hour."
      : "Its earlier releases stay on the board and it is tried again at the next hourly check." }));
}

function ledeText(data, down) {
  const temporary = down.filter((source) => source.status === "temporary").length;
  const permanent = down.length - temporary;
  const parts = [`${formatNumber(data.sources.length - down.length)} available`];
  if (temporary) parts.push(`${temporary} temporarily unavailable`);
  if (permanent) parts.push(`${permanent} unavailable and likely permanent`);
  return `${plural(data.sources.length, "source")} checked every hour. Last check ${formatClock(data.updated)}: ${parts.join(", ")}. `
    + (data.checks.length < MAX_CHECKS
      ? `The record holds ${plural(data.checks.length, "hourly check")} so far and builds up to the last ${MAX_CHECKS}.`
      : `Each row shows the last ${MAX_CHECKS} hourly checks.`);
}

export function renderSources(data, onOpen) {
  const onBoard = new Map();
  for (const item of data.items) onBoard.set(item.source, (onBoard.get(item.source) ?? 0) + 1);
  const counted = new Set();
  const rows = [];
  for (const kind of KIND_ORDER) {
    const group = data.sources.filter((source) => source.kind === kind)
      .sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status]);
    if (!group.length) continue;
    rows.push(el("tr", { class: "group" }, el("th", { colspan: "5", scope: "colgroup", text: `${KIND_TITLES[kind]} (${group.length})` })));
    for (const source of group) {
      const shared = counted.has(source.name); // several feeds of one publisher share one count
      counted.add(source.name);
      rows.push(sourceRow(source, { count: onBoard.get(source.name) ?? 0, shared }, data.checks, onOpen));
    }
  }
  $("source-rows").replaceChildren(...rows);
  const down = data.sources.filter((source) => source.status !== "ok")
    .sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || a.id.localeCompare(b.id));
  $("source-issues").hidden = !down.length;
  $("issue-list").replaceChildren(...down.map(issue));
  $("sources-lede").textContent = ledeText(data, down);
  $("checks-heading").textContent = `Last ${plural(data.checks.length, "hourly check")}`;
  return data.sources.length;
}
