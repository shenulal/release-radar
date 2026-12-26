// How a review score is shown, on the board and in the recommendations.
import { el, formatNumber, link, plural } from "./dom.js";

export const NOT_AVAILABLE = "Not available";
const TOP_SCORE = 5;
const score = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

// A score out of 5 that links to the review page, or "Not available" when none is on file.
export function ratingMark(rating, site) {
  if (!rating) return el("span", { class: "rating rating--none", text: NOT_AVAILABLE });
  const mark = link("", rating.url, "rating");
  const count = rating.reviews ? plural(rating.reviews, "review") : "review count not on file";
  mark.title = `${score.format(rating.score)} out of 5 on ${site}, ${count}. Opens the ${site} page.`;
  const fill = el("span");
  fill.style.setProperty("--share", (rating.score / TOP_SCORE).toFixed(3));
  mark.append(
    el("strong", { class: "rating__score", text: score.format(rating.score) }),
    el("span", { class: "rating__scale", "aria-hidden": "true" }, fill),
    el("span", { class: "visually-hidden", text: ` out of 5 on ${site}` }));
  if (rating.reviews) mark.append(el("span", { class: "rating__count", text: `${formatNumber(rating.reviews)} reviews` }));
  return mark;
}
