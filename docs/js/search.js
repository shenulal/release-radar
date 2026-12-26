// Purpose search. A query such as "design instagram ads" is split into words, each word is widened to
// its other forms and to related words, and every row is scored by where those words appear.
// Nothing here touches the page, so the same code runs in the unit tests.
import { ALIASES, CONCEPTS, NOT_PLURAL, STOP_WORDS } from "./vocabulary.js";

export const FIELD_WEIGHTS = Object.freeze({ name: 10, purposes: 9, tags: 6, use: 5, meta: 2.5 });
const RELATED = 0.55; // a related word counts for about half of the word that was typed
const STEMMED = 0.95;
const PHRASE_BONUS = 1.25;
const MIN_SUFFIX_LENGTH = 4; // shorter words ("ad", "ai", "db") only match whole or as a plural
const MAX_WORDS = 12;
const LONGEST_PHRASE = 3;
const ENDINGS = "(?:s|es|d|ed|r|er|rs|ers|ing|ings|ion|ions|ment|ments|ement|ements|al|able|ly|or|ors|e|y|ies)?";

// " canva  c++  node.js " keeps letters and digits of any script; full stops survive only inside a word.
export function normalise(text) {
  const plain = String(text ?? "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  const words = plain.replace(/[^\p{L}\p{N}+#.]+/gu, " ").split(" ").map((word) => word.replace(/^\.+|\.+$/g, ""));
  return ` ${words.filter(Boolean).join(" ")} `;
}

const tidy = (text) => normalise(text).trim();

const MIN_BASE = 2;
const undoubled = (base) => (/([bdgklmnprt])\1$/.test(base) ? base.slice(0, -1) : base);

// The plainer forms a word may come from: "movies" -> movie, "running" -> run, "scheduling" -> schedule.
// English spelling cannot be undone with certainty, so every likely base is returned, likeliest first.
export function stems(word) {
  if (NOT_PLURAL.has(word) || word.length < 3 || word.includes(" ")) return [];
  let bases = [];
  if (word.length > 5 && word.endsWith("ing")) bases = [word.slice(0, -3), undoubled(word.slice(0, -3)), `${word.slice(0, -3)}e`];
  else if (word.length > 5 && word.endsWith("ed")) bases = [word.slice(0, -2), undoubled(word.slice(0, -2)), word.slice(0, -1)];
  else if (word.length > 4 && word.endsWith("ies")) bases = [word.slice(0, -3), word.slice(0, -1)];
  else if (/(ss|sh|ch|x)es$/.test(word)) bases = [word.slice(0, -2)];
  else if (word.endsWith("s") && !/(ss|us|is)$/.test(word)) bases = [word.slice(0, -1)];
  else if (word.length > 4 && /[^aeiou]y$/.test(word)) bases = [word.slice(0, -1)]; // "library" also finds "libraries"
  return [...new Set(bases)].filter((base) => base.length >= MIN_BASE && base !== word);
}

export const stem = (word) => stems(word)[0] ?? word;

const escapeForPattern = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// What was typed may grow an ending ("design" finds "designer"); a related word matches only itself or its plural.
const pattern = (text, loose) => `${escapeForPattern(text)}${loose && text.length >= MIN_SUFFIX_LENGTH ? ENDINGS : "s?"}`;
const matcher = (alternatives) => new RegExp(` (?:${alternatives.join("|")})(?= )`);

// Every word of every group points at its group, by the word itself and by its stem.
function wordIndex(groups) {
  const index = new Map();
  for (const group of groups.map((members) => members.map(tidy))) {
    for (const member of group) {
      for (const key of new Set([member, ...stems(member)])) index.set(key, [...(index.get(key) ?? []), group]);
    }
  }
  return index;
}

const related = wordIndex(CONCEPTS);
const aliases = wordIndex(ALIASES);
const phrases = new Set([...related.keys(), ...aliases.keys()].filter((key) => key.includes(" ")));

function formsOf(word) {
  const keys = [word, ...stems(word)];
  const forms = new Map([[word, { weight: 1, loose: true }]]);
  const add = (text, weight, loose) => { if (!forms.has(text)) forms.set(text, { weight, loose }); };
  for (const base of keys.slice(1)) add(base, STEMMED, true);
  for (const key of keys) {
    for (const group of aliases.get(key) ?? []) for (const member of group) add(member, 1, true);
  }
  for (const key of keys) {
    for (const group of related.get(key) ?? []) for (const member of group) add(member, RELATED, false);
  }
  return [...forms].map(([text, { weight, loose }]) => ({ text, weight, loose, test: matcher([pattern(text, loose)]) }));
}

// "open source crm" is two things to look for, "open source" and "crm", not three.
function joinPhrases(words) {
  const joined = [];
  for (let at = 0; at < words.length;) {
    let size = Math.min(LONGEST_PHRASE, words.length - at);
    while (size > 1 && !phrases.has(words.slice(at, at + size).join(" "))) size -= 1;
    joined.push(words.slice(at, at + size).join(" "));
    at += size;
  }
  return joined;
}

// Returns null when there is nothing to search for.
export function parseQuery(text) {
  const all = joinPhrases(tidy(text).split(" ").filter(Boolean).slice(0, MAX_WORDS));
  if (!all.length) return null;
  const useful = all.filter((word) => !STOP_WORDS.has(word));
  const words = [...new Set(useful.length ? useful : all)];
  const terms = words.map((word) => {
    const forms = formsOf(word);
    return { word, forms, any: matcher(forms.map((form) => pattern(form.text, form.loose))) };
  });
  const needed = terms.length <= 2 ? terms.length : Math.ceil(terms.length * 0.6);
  return Object.freeze({ terms, needed, phrase: words.length > 1 ? ` ${words.join(" ")} ` : "" });
}

// parts: { name, purposes, tags, use, meta }; missing parts are skipped.
export function makeDoc(parts) {
  const fields = Object.entries(FIELD_WEIGHTS)
    .filter(([key]) => parts[key])
    .map(([key, weight]) => ({ key, weight, text: normalise(parts[key]) }));
  return Object.freeze({ fields, all: fields.map((field) => field.text).join("|") });
}

function bestWeight(term, doc) {
  let best = 0;
  for (const field of doc.fields) {
    if (field.weight <= best) continue; // fields are in descending weight: nothing better is left
    for (const form of term.forms) {
      const value = field.weight * form.weight;
      if (value > best && form.test.test(field.text)) best = value;
    }
  }
  return best;
}

// Returns { score, matched } or null when too few of the words were found.
export function score(query, doc) {
  const matched = [];
  let total = 0;
  for (const term of query.terms) {
    if (!term.any.test(doc.all)) continue;
    total += bestWeight(term, doc);
    matched.push(term.word);
  }
  if (matched.length < query.needed) return null;
  const coverage = matched.length / query.terms.length;
  const exact = query.phrase && doc.fields.some((field) => field.weight >= FIELD_WEIGHTS.use && field.text.includes(query.phrase));
  return { score: total * coverage * coverage * (exact ? PHRASE_BONUS : 1), matched };
}

// Scores a whole list once per query; rows that do not match are left out of the map.
export function scoreAll(query, rows) {
  const scores = new Map();
  for (const row of rows) {
    const result = score(query, row.doc);
    if (result) scores.set(row, result);
  }
  return scores;
}
