"use strict";

// Hell- oder Dunkelansicht. Die Wahl bleibt im Browser gespeichert, der Start ist dunkel.
const themeButton = document.getElementById("theme");

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f4f6fa" : "#0c1016";
  if (themeButton) themeButton.textContent = theme === "light" ? "Dunkel" : "Hell";
  try {
    localStorage.setItem("theme", theme);
  } catch {
    // Ohne Speicher gilt die Wahl nur für diesen Besuch.
  }
}

themeButton?.addEventListener("click", () =>
  applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"),
);
applyTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
