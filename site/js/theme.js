// Light or dark. By default it follows the computer; the button changes it and is remembered.

import { t } from "./i18n.js";

const root = document.documentElement;
const button = document.getElementById("theme");
const system = matchMedia("(prefers-color-scheme: dark)");

const isDark = () => (root.dataset.theme ?? (system.matches ? "dark" : "light")) === "dark";

export function drawTheme() {
  button.textContent = isDark() ? t("theme_light") : t("theme_dark");
}

try {
  const saved = localStorage.getItem("theme");
  if (["light", "dark"].includes(saved)) root.dataset.theme = saved;
} catch { /* some browsers block localStorage */ }

button.addEventListener("click", () => {
  root.dataset.theme = isDark() ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch { /* not remembered */ }
  drawTheme();
});
system.addEventListener("change", drawTheme);
