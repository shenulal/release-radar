// GitHub's trending repositories for today, this week and this month.
import { $, el, link, fillSelect, formatClock, formatCompact, formatNumber, plural } from "./dom.js";
import { getState } from "./state.js";
import { icon } from "./icons.js";

const PERIOD_LABELS = { daily: "today", weekly: "this week", monthly: "this month" };
const collator = new Intl.Collator("en", { sensitivity: "base", numeric: true });
const SORTERS = {
  gained: (a, b) => b.gained - a.gained || b.stars - a.stars,
  stars: (a, b) => b.stars - a.stars,
  forks: (a, b) => b.forks - a.forks,
  name: (a, b) => collator.compare(a.name, b.name),
};

export function filterTrending(repos, state) {
  const words = state.tq.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return repos.filter((repo) => {
    if (state.lang && repo.language !== state.lang) return false;
    const text = `${repo.name} ${repo.use} ${repo.language} ${repo.category}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
}

function entry(repo, position, peak, period) {
  const [owner, name] = repo.name.split("/");
  const title = link("", repo.url, "trend__name");
  title.append(el("span", { class: "trend__owner", text: `${owner} / ` }), name ?? "");
  const license = repo.license;
  const gain = el("div", { class: "trend__gain" },
    el("span", { class: "trend__gain-value", text: `+${formatNumber(repo.gained)}` }),
    el("span", { class: "trend__gain-label", text: `stars ${PERIOD_LABELS[period]}` }),
    el("div", { class: "trend__bar" }, el("span")));
  gain.querySelector(".trend__bar span").style.setProperty("--share", (repo.gained / peak).toFixed(3));
  return el("li", { class: "trend" },
    el("span", { class: "trend__rank", text: String(position), "aria-label": `Position ${position}` }),
    el("div", { class: "trend__body" },
      el("div", { class: "trend__title" }, icon(owner, [repo.url], "icon--small"), title),
      repo.use ? el("p", { class: "trend__use", text: repo.use }) : null,
      el("div", { class: "trend__meta" },
        repo.language ? el("span", { text: repo.language }) : null,
        el("span", { text: `${formatCompact(repo.stars)} stars` }),
        el("span", { text: `${formatCompact(repo.forks)} forks` }),
        el("span", { text: repo.category }),
        el("span", { class: `badge${license === "Unknown" ? " badge--unknown" : ""}`, dataset: { license }, text: repo.lic || license }))),
    gain);
}

export function renderTrending(data) {
  const state = getState();
  const trending = data.trending;
  const period = state.period; // checked against the three known periods when the link was read
  const all = trending?.[period] ?? [];
  const languages = [...new Set(all.map((repo) => repo.language).filter(Boolean))].sort();
  fillSelect($("lang"), languages);
  $("lang").value = languages.includes(state.lang) ? state.lang : "";
  if (document.activeElement !== $("tq")) $("tq").value = state.tq;
  $("tsort").value = state.tsort;
  for (const radio of document.querySelectorAll('input[name="period"]')) radio.checked = radio.value === period;

  const repos = filterTrending(all, state).sort(SORTERS[state.tsort]);
  const peak = Math.max(1, ...repos.map((repo) => repo.gained));
  const list = $("trend-list");
  list.hidden = !repos.length;
  list.replaceChildren(...repos.map((repo, index) => entry(repo, index + 1, peak, period)));
  $("trending-lede").textContent = trending
    ? `Repositories gaining the most stars, read from GitHub's trending pages across all languages and ${period === "daily" ? "the most popular individual languages" : "every topic"}. Last read ${formatClock(trending.updated)}.`
    : "The trending list has not been collected yet. It appears after the next hourly check.";
  $("trending-line").replaceChildren(
    el("strong", { text: plural(repos.length, "repository").replace("repositorys", "repositories") }),
    repos.length ? ` trending ${PERIOD_LABELS[period]}.` : " match. Clear the search or choose another language.");
  return repos.length;
}
