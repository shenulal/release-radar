// The search bar that follows the reader down the board. Once the filters have scrolled out of view it
// slides in under the tabs with the search box, the result count, a button that brings the full set of
// filters down as a drawer, and the clear button, so nothing needs a scroll back to the top.
import { $ } from "./dom.js";

const BAR_REACH = 112; // px from the top of the window that the tabs and this bar cover together
const RESULTS_GAP = 12;
let parts = null;
let isOnReleases = true;
let isScrolledPast = false;
let isDrawerOpen = false;

function closeDrawer(returnFocus = false) {
  if (!isDrawerOpen) return;
  isDrawerOpen = false;
  parts.form.classList.remove("toolbar--drawer");
  parts.slot.style.minHeight = "";
  parts.scrim.hidden = true;
  parts.toggle.setAttribute("aria-expanded", "false");
  if (returnFocus) parts.toggle.focus();
}

function openDrawer() {
  isDrawerOpen = true;
  // The form leaves the page flow while it is a drawer: its slot keeps the height so the board stays put.
  parts.slot.style.minHeight = `${parts.form.offsetHeight}px`;
  parts.form.style.setProperty("--drawer-top", `${Math.round(parts.dock.getBoundingClientRect().bottom)}px`);
  parts.form.classList.add("toolbar--drawer");
  parts.scrim.hidden = false;
  parts.toggle.setAttribute("aria-expanded", "true");
  $("sort-combo")?.focus({ preventScroll: true }); // the first control left once the search box is hidden
}

// The bar never leaves while someone is typing in it or working in the drawer: a search that shortens
// the page can bring the filters back into view, and hiding the bar then would drop the keyboard focus.
function isInUse() {
  const focused = document.activeElement;
  return parts.dock.contains(focused) || (isDrawerOpen && parts.form.contains(focused));
}

function refresh() {
  const isShown = isOnReleases && (isScrolledPast || isInUse());
  parts.dock.classList.toggle("dock--shown", isShown);
  parts.dock.inert = !isShown;
  if (!isShown) closeDrawer(); // back at the top the filters are in view again, in their own place
}

// Runs once the focus has landed somewhere new.
function onFocusMoved() {
  const focused = document.activeElement;
  const isOutside = focused !== document.body && !parts.dock.contains(focused) && !parts.form.contains(focused);
  if (isDrawerOpen && isOutside) closeDrawer(); // tabbing out of the drawer puts it away
  refresh();
}

export function initDock() {
  parts = { dock: $("dock"), slot: $("toolbar-slot"), form: $("filters"), toggle: $("dock-filters"), scrim: $("scrim") };
  parts.dock.inert = true;
  const observer = new IntersectionObserver(([entry]) => {
    isScrolledPast = !entry.isIntersecting && entry.boundingClientRect.bottom <= BAR_REACH;
    refresh();
  }, { rootMargin: `-${BAR_REACH}px 0px 0px 0px` });
  observer.observe(parts.slot);
  parts.toggle.addEventListener("click", () => (isDrawerOpen ? closeDrawer() : openDrawer()));
  parts.scrim.addEventListener("click", () => closeDrawer());
  $("dock-clear").addEventListener("click", () => parts.form.reset());
  for (const part of [parts.dock, parts.form]) part.addEventListener("focusout", () => setTimeout(onFocusMoved, 0));
  document.addEventListener("keydown", (event) => {
    // An open dropdown takes Escape for itself first.
    if (event.key !== "Escape" || !isDrawerOpen || event.defaultPrevented) return;
    event.preventDefault(); // Escape closes the drawer; it does not also empty the search box
    closeDrawer(true);
  });
}

// After a search typed into the bar, the first results (the recommendations, when there are any) are
// brought up under it: a shorter page would otherwise leave the reader looking at its last rows.
export function showResultsTop() {
  const first = $("picks").hidden ? $("result-line") : $("picks");
  const top = first.getBoundingClientRect().top + window.scrollY - parts.dock.getBoundingClientRect().bottom - RESULTS_GAP;
  window.scrollTo({ top: Math.max(0, top), behavior: "instant" });
}

// Called on every render with what the bar shows.
export function syncDock({ tab, summary, filters, clearLabel }) {
  isOnReleases = tab === "releases";
  $("dock-count").textContent = summary;
  parts.toggle.textContent = filters ? `Filters (${filters})` : "Filters";
  $("dock-clear").setAttribute("aria-label", clearLabel);
  $("dock-clear").disabled = !filters;
  refresh();
}
