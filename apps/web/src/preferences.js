/** Local accent and density. These never go to the server. */

const THEME_KEY = "k12_theme";
const DENSITY_KEY = "k12_density";
const THEMES = ["blue", "green", "amber"];
const DENSITIES = ["comfortable", "compact", "large"];

export function getTheme() {
  return read(THEME_KEY, "blue", THEMES);
}

export function getDensity() {
  return read(DENSITY_KEY, "comfortable", DENSITIES);
}

export function setTheme(theme) {
  if (!THEMES.includes(theme)) return getTheme();
  window.localStorage.setItem(THEME_KEY, theme);
  applyPreferences();
  return theme;
}

export function setDensity(density) {
  if (!DENSITIES.includes(density)) return getDensity();
  window.localStorage.setItem(DENSITY_KEY, density);
  applyPreferences();
  return density;
}

export function applyPreferences() {
  const root = document.documentElement;
  root.dataset.theme = getTheme();
  root.dataset.density = getDensity();
}

function read(key, fallback, allowed) {
  try {
    const value = window.localStorage.getItem(key);
    if (allowed.includes(value)) return value;
  } catch (reason) {
    return fallback;
  }
  return fallback;
}

applyPreferences();
