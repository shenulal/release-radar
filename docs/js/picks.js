// Recommendations for a purpose search such as "design instagram ads": the catalogue tools that suit it
// best, ranked by how closely their purpose fits and then by their review scores.
import { $, el, formatDay, formatNumber, link } from "./dom.js";
import { RATING_SITES, ratingOf, recommend, reviewTotals } from "./catalog.js";
import { normalise } from "./search.js";
import { icon } from "./icons.js";
import { ratingMark } from "./ratings.js";

const MAX_PICKS = 5;
const PURPOSES_SHOWN = 3;
const SITE_NAMES = RATING_SITES.map((site) => site.label).join(", ").replace(/, ([^,]+)$/, " and $1");

function ratings(tool) {
  return el("dl", { class: "pick__ratings" }, ...RATING_SITES.map((site) => el("div", {},
    el("dt", { text: site.label }),
    el("dd", {}, ratingMark(ratingOf(tool, site.key), site.label)))));
}

function badge(license) {
  return el("span", { class: `badge${license === "Unknown" ? " badge--unknown" : ""}`, dataset: { license }, text: license });
}

// The tool's own purposes that the search words hit, so the reader sees why it was picked.
function fittingPurposes(tool, query) {
  const hits = tool.purposes.filter((purpose) => {
    const text = normalise(purpose);
    return query.terms.some((term) => term.any.test(text));
  });
  return (hits.length ? hits : tool.purposes).slice(0, PURPOSES_SHOWN);
}

function reason(pick) {
  const { sites, reviews } = reviewTotals(pick.tool);
  if (!sites) return "Closest fit for these words. No review score is on file for it.";
  const counted = reviews ? `, ${formatNumber(reviews)} reviews counted` : "";
  return `Closest fit for these words, with a score on ${sites} of ${RATING_SITES.length} review sites${counted}.`;
}

function topPick(pick, query) {
  const { tool } = pick;
  const purposes = fittingPurposes(tool, query);
  return el("article", { class: "pick pick--top" },
    icon(tool.name, [tool.site], "icon--large"),
    el("div", { class: "pick__body" },
      el("h3", { class: "pick__name" }, link(tool.name, tool.site), el("span", { class: "pick__flag", text: "Best fit" })),
      el("p", { class: "pick__meta" }, badge(tool.license), el("span", { text: tool.category })),
      el("p", { class: "pick__about", text: tool.about }),
      purposes.length ? el("p", { class: "pick__for", text: `Used for ${purposes.join(", ")}.` }) : null,
      el("p", { class: "pick__reason", text: reason(pick) })),
    ratings(tool));
}

function otherPick(pick, position) {
  const { tool } = pick;
  return el("li", { class: "pick" },
    el("span", { class: "pick__rank", text: String(position), "aria-hidden": "true" }), // the list numbers itself
    icon(tool.name, [tool.site]),
    el("div", { class: "pick__body" },
      el("h3", { class: "pick__name" }, link(tool.name, tool.site)),
      el("p", { class: "pick__meta" }, badge(tool.license), el("span", { text: tool.category })),
      el("p", { class: "pick__about", text: tool.about })),
    ratings(tool));
}

// state: the page state; query: the parsed search (null when the search box is empty).
export function renderPicks(catalog, query, state) {
  const panel = $("picks");
  const accept = (tool) => (!state.lic || tool.license === state.lic) && (!state.cat || tool.category === state.cat);
  const picks = recommend(catalog, query, { limit: MAX_PICKS, accept });
  panel.hidden = !picks.length;
  if (!picks.length) {
    panel.replaceChildren();
    return 0;
  }
  const [best, ...others] = picks;
  // Noon keeps the calendar day the same in every time zone.
  const checked = catalog.checked ? ` Scores were read on ${formatDay(`${catalog.checked}T12:00:00`)}.` : "";
  panel.replaceChildren(
    el("div", { class: "picks__head" },
      el("h2", { class: "picks__title", id: "picks-title", text: `Recommended for “${state.q.trim()}”` }),
      el("p", { class: "picks__basis", text: `Ranked by how closely each tool's purpose fits your words, then by its review scores on ${SITE_NAMES} where they are on file.${checked}` })),
    topPick(best, query),
    others.length ? el("ol", { class: "picks__others", start: "2" }, ...others.map((pick, index) => otherPick(pick, index + 2))) : null);
  return picks.length;
}
