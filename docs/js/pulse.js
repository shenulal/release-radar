// The header strip: one bar per day, tallest on the busiest day. Selecting a bar filters the board.
import { $, el, formatDayKey, localDay, plural } from "./dom.js";

const DAYS = 60;
const DAY_MS = 86_400_000;

function lastDays() {
  const noon = new Date();
  noon.setHours(12, 0, 0, 0); // midday keeps the step clear of daylight-saving changes
  const days = [];
  for (let back = DAYS - 1; back >= 0; back -= 1) days.push(localDay(noon.getTime() - back * DAY_MS));
  return days;
}

export function renderPulse(items, selectedDay, onSelect) {
  const days = lastDays();
  const counts = new Map(days.map((day) => [day, 0]));
  for (const item of items) {
    if (counts.has(item.day)) counts.set(item.day, counts.get(item.day) + 1);
  }
  const peak = Math.max(1, ...counts.values());
  const today = days[days.length - 1];
  const bars = days.map((day) => {
    const count = counts.get(day);
    const bar = el("button", {
      class: `pulse__bar${day === today ? " pulse__bar--today" : ""}`,
      type: "button",
      title: `${formatDayKey(day)}: ${plural(count, "release")}`,
      "aria-label": `${formatDayKey(day)}: ${plural(count, "release")}`,
      dataset: { focus: `day:${day}` },
      "aria-pressed": String(day === selectedDay),
      onclick: () => onSelect(day === selectedDay ? "" : day),
    });
    bar.style.setProperty("--level", (count ? Math.max(0.04, count / peak) : 0).toFixed(3));
    return bar;
  });
  $("pulse").replaceChildren(...bars);
  $("pulse-start").textContent = formatDayKey(days[0]);
  $("pulse-mid").textContent = formatDayKey(days[Math.floor(DAYS / 2)]);
  $("pulse-hint").textContent = selectedDay
    ? `Showing ${formatDayKey(selectedDay)} only. Select it again to clear.`
    : "Select a day to see only its releases.";
}
