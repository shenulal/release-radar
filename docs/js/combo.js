// Turns a native <select> into a list you can type in to search.
// The select stays in the page as the single source of truth: choosing an option sets its value and
// fires its "change" event, so the rest of the page needs no knowledge of this control.
import { el, plural } from "./dom.js";

const EDGE_GAP = 8; // px kept between an open list and the edge of the screen
const combos = [];
let announcer; // one polite live region shared by every list

const labelOf = (select) => select.selectedOptions[0]?.text ?? "";
const wordsOf = (query) => query.trim().toLowerCase().split(/\s+/).filter(Boolean);

function matches(option, words) {
  const text = option.text.toLowerCase();
  return words.every((word) => text.includes(word));
}

function build(select) {
  const listId = `${select.id}-combo-list`;
  const input = el("input", {
    class: "combo__input", id: `${select.id}-combo`, type: "text", role: "combobox", autocomplete: "off",
    spellcheck: "false", "aria-autocomplete": "list", "aria-expanded": "false", "aria-controls": listId,
  });
  const list = el("ul", { class: "combo__list", id: listId, role: "listbox", hidden: true });
  const wrap = el("div", { class: "combo" });
  const label = document.querySelector(`label[for="${select.id}"]`);
  select.before(wrap);
  wrap.append(input, list, select);
  select.hidden = true;
  if (label) {
    label.htmlFor = input.id;
    list.setAttribute("aria-labelledby", label.id);
  }
  return { select, input, list, wrap, options: [], active: -1, open: false, query: "" };
}

function setActive(combo, index) {
  const items = combo.list.querySelectorAll('[role="option"]:not([aria-disabled])');
  if (!items.length) {
    combo.active = -1;
    combo.input.removeAttribute("aria-activedescendant");
    return;
  }
  combo.active = (index + items.length) % items.length;
  items.forEach((item, position) => item.classList.toggle("is-active", position === combo.active));
  const current = items[combo.active];
  combo.input.setAttribute("aria-activedescendant", current.id);
  current.scrollIntoView({ block: "nearest" });
}

function renderOptions(combo) {
  const words = wordsOf(combo.query);
  combo.options = [...combo.select.options].filter((option) => matches(option, words));
  const items = combo.options.map((option, index) => el("li", {
    class: "combo__option", id: `${combo.select.id}-combo-option-${index}`, role: "option",
    "aria-selected": String(option.value === combo.select.value), dataset: { index: String(index) }, text: option.text,
  }));
  const empty = el("li", { class: "combo__empty", role: "option", "aria-disabled": "true", text: "Nothing matches. Try fewer letters." });
  combo.list.replaceChildren(...(items.length ? items : [empty]));
  const chosen = combo.options.findIndex((option) => option.value === combo.select.value);
  setActive(combo, words.length || chosen < 0 ? 0 : chosen);
  if (words.length) announcer.textContent = items.length ? `${plural(items.length, "matching option")}.` : "Nothing matches.";
}

// A list wider than its field opens leftwards when it would otherwise run off the screen.
function place(combo) {
  combo.wrap.classList.remove("combo--end");
  const overflows = combo.list.getBoundingClientRect().right > document.documentElement.clientWidth - EDGE_GAP;
  combo.wrap.classList.toggle("combo--end", overflows);
}

function open(combo, query = "") {
  combo.open = true;
  combo.query = query;
  combo.list.hidden = false;
  combo.input.setAttribute("aria-expanded", "true");
  renderOptions(combo);
  place(combo);
}

function close(combo) {
  combo.open = false;
  combo.query = "";
  combo.list.hidden = true;
  combo.input.setAttribute("aria-expanded", "false");
  combo.input.removeAttribute("aria-activedescendant");
  combo.input.value = labelOf(combo.select);
}

function choose(combo, option) {
  if (!option) return;
  const changed = combo.select.value !== option.value;
  combo.select.value = option.value;
  close(combo);
  if (changed) combo.select.dispatchEvent(new Event("change", { bubbles: true }));
  // Typing again replaces the chosen label instead of adding to it.
  if (document.activeElement === combo.input) combo.input.select();
}

function onKey(combo, event) {
  if (event.isComposing) return; // Enter that confirms an input-method composition is not a choice
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    if (!combo.open) open(combo);
    else setActive(combo, combo.active + (event.key === "ArrowDown" ? 1 : -1));
  } else if (event.key === "Enter") {
    event.preventDefault();
    if (combo.open) choose(combo, combo.options[combo.active]);
    else open(combo);
  } else if (event.key === "Escape" && combo.open) {
    event.preventDefault();
    close(combo);
    combo.input.select();
  } else if (event.key === "Tab" && combo.open && combo.query.trim() && combo.options.length === 1) {
    choose(combo, combo.options[0]); // a search narrowed to one option is taken on the way out
  }
}

function wire(combo) {
  const { input, list } = combo;
  input.addEventListener("focus", () => input.select());
  input.addEventListener("click", () => {
    if (combo.open) return;
    open(combo);
    input.select();
  });
  input.addEventListener("input", () => open(combo, input.value));
  input.addEventListener("keydown", (event) => onKey(combo, event));
  input.addEventListener("blur", () => close(combo));
  list.addEventListener("mousedown", (event) => event.preventDefault()); // keep the typing focus while choosing
  list.addEventListener("click", (event) => {
    const item = event.target.closest("[data-index]");
    if (item) choose(combo, combo.options[Number(item.dataset.index)]);
  });
}

export function enhanceSelects(selects) {
  if (!announcer) {
    announcer = el("p", { class: "visually-hidden", role: "status", "aria-live": "polite" });
    document.body.append(announcer);
  }
  for (const select of selects) {
    const combo = build(select);
    wire(combo);
    combos.push(combo);
  }
  syncCombos();
}

// Call after the page changes a select's options or value from code.
export function syncCombos() {
  for (const combo of combos) {
    if (combo.open) renderOptions(combo); // the options may have been rebuilt under an open list
    else combo.input.value = labelOf(combo.select);
    combo.wrap.classList.toggle("combo--set", combo.select.classList.contains("is-set"));
  }
}
