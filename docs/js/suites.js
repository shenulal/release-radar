// Releases grouped by the foundation or vendor behind them.
import { $, el, link, formatShortDay, plural } from "./dom.js";
import { LICENSES } from "./releases.js";

const LATEST = 4;
const VERSION_TAIL = /\s+v?\d[\w.+-]*$/;

function groupBySuite(items) {
  const suites = new Map();
  for (const item of items) {
    if (!item.suite) continue;
    const group = suites.get(item.suite) ?? { name: item.suite, items: [], products: new Set(), licenses: new Map() };
    group.items.push(item);
    group.products.add(item.name.replace(VERSION_TAIL, ""));
    group.licenses.set(item.license, (group.licenses.get(item.license) ?? 0) + 1);
    suites.set(item.suite, group);
  }
  return [...suites.values()].sort((a, b) => b.items.length - a.items.length);
}

function card(group, onOpen) {
  const present = LICENSES.filter((license) => group.licenses.has(license));
  const mix = el("div", { class: "suite__mix", role: "img", "aria-label": present.map((license) => `${license}: ${group.licenses.get(license)}`).join(", ") },
    ...present.map((license) => {
      const part = el("span", { dataset: { license } });
      part.style.flexGrow = String(group.licenses.get(license));
      return part;
    }));
  const latest = [...group.items].sort((a, b) => b.date.localeCompare(a.date)).slice(0, LATEST);
  return el("article", { class: "suite" },
    el("div", { class: "suite__head" },
      el("h3", { class: "suite__name", text: group.name }),
      el("span", { class: "suite__count", text: `${plural(group.items.length, "release")} from ${plural(group.products.size, "product")}` })),
    mix,
    el("div", { class: "suite__legend" }, ...present.map((license) => el("span", { text: `${license} ${group.licenses.get(license)}` }))),
    el("ol", { class: "suite__latest" }, ...latest.map((item) => el("li", {},
      link(item.name, item.url),
      el("time", { datetime: item.date, text: formatShortDay(item.date) })))),
    el("button", { class: "suite__open", type: "button", text: `See all ${group.name} releases`, dataset: { focus: `open-suite:${group.name}` }, onclick: () => onOpen(group.name) }));
}

export function renderSuites(data, onOpen) {
  const groups = groupBySuite(data.items);
  $("suite-list").replaceChildren(...groups.map((group) => card(group, onOpen)));
  return groups.length;
}
