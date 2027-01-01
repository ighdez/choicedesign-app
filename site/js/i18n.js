// Interface texts. Each language is one file in i18n/, with the same keys.

const LANGUAGES = ["en", "es"];
let texts = {};

export let language = "en";

// Text for a key, with {name} replaced by values.name.
// A missing key shows the key itself, so the mistake is visible.
export function t(key, values = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (match, name) => values[name] ?? match);
}

// A number as it is written in the current language.
export const number = (value, options) => new Intl.NumberFormat(language, options).format(value);

// localStorage remembers values between visits. Some browsers block it, hence the try.
export function savedLanguage() {
  try {
    const saved = localStorage.getItem("language");
    return LANGUAGES.includes(saved) ? saved : "en";
  } catch {
    return "en";
  }
}

export async function setLanguage(code) {
  const response = await fetch(new URL(`../i18n/${code}.json`, import.meta.url));
  if (!response.ok) throw new Error(`i18n/${code}.json: ${response.status}`);
  texts = await response.json();
  language = code;
  try { localStorage.setItem("language", code); } catch { /* not remembered */ }

  document.documentElement.lang = code;
  // textContent inserts plain text: any HTML inside it is shown, never run.
  for (const element of document.querySelectorAll("[data-i18n]")) {
    element.textContent = t(element.dataset.i18n);
  }
  // Links whose address depends on the language
  for (const link of document.querySelectorAll("[data-i18n-href]")) {
    link.href = t(link.dataset.i18nHref);
  }
}
