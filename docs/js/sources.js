// Every feed and API the board is built from, with the result of the last check.
import { $, el, link, formatClock, formatNumber } from "./dom.js";

const KIND_ORDER = ["Product suite", "GitHub", "Community", "Feed"];
const KIND_TITLES = {
  "Product suite": "Product suites and release APIs", GitHub: "GitHub",
  Community: "Communities", Feed: "Release feeds",
};

export function renderSources(data, onOpen) {
  const onBoard = new Map();
  for (const item of data.items) onBoard.set(item.source, (onBoard.get(item.source) ?? 0) + 1);
  const rows = [];
  for (const kind of KIND_ORDER) {
    const group = data.sources.filter((source) => source.kind === kind);
    if (!group.length) continue;
    rows.push(el("tr", { class: "group" }, el("th", { colspan: "5", scope: "colgroup", text: `${KIND_TITLES[kind]} (${group.length})` })));
    for (const source of group) {
      const count = onBoard.get(source.name) ?? 0;
      rows.push(el("tr", {},
        el("td", {}, link(source.name, source.site)),
        el("td", { text: kind }),
        el("td", { class: "num", dataset: { label: "Found last check" }, text: formatNumber(source.found) }),
        el("td", { class: "num", dataset: { label: "On the board" } }, count
          ? el("button", { class: "cell-button", type: "button", text: formatNumber(count), title: `Show releases found on ${source.name}`, dataset: { focus: `open-source:${source.name}` }, onclick: () => onOpen(source.name) })
          : "0"),
        el("td", {}, el("span", { class: `state${source.ok ? "" : " state--failed"}`, text: source.ok ? "Reached" : "Not reached" }))));
    }
  }
  $("source-rows").replaceChildren(...rows);
  const failed = data.sources.filter((source) => !source.ok).length;
  $("sources-lede").textContent = `${data.sources.length} sources are read every hour. The last check finished ${formatClock(data.updated)}`
    + (failed ? `; ${failed} could not be reached and keep their earlier entries.` : " and reached all of them.");
  return data.sources.length;
}
