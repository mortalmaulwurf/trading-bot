"use strict";

// Vor dem ersten Zeichnen setzen, damit beim Laden kein Farbwechsel aufblitzt.
(() => {
  const system = matchMedia("(prefers-color-scheme: light)");
  let choice;
  try {
    choice = localStorage.getItem("theme");
  } catch {
    // Ohne lokalen Speicher gilt die Wahl nur für diesen Besuch.
  }
  function apply() {
    const light = choice ? choice === "light" : system.matches;
    document.documentElement.dataset.theme = light ? "light" : "dark";
    document.querySelector('meta[name="theme-color"]').content = light ? "#ffffff" : "#10151d";
    const button = document.getElementById("theme");
    if (button) {
      button.setAttribute("aria-checked", String(!light));
      button.title = light ? "Dunkelmodus einschalten" : "Hellmodus einschalten";
    }
  }
  apply();
  system.addEventListener("change", apply);
  document.addEventListener("DOMContentLoaded", () => {
    apply();
    document.getElementById("theme").addEventListener("click", () => {
      choice = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      apply();
      try {
        localStorage.setItem("theme", choice);
      } catch {
        // Privater Modus ohne Speicher.
      }
    });
  });
})();
