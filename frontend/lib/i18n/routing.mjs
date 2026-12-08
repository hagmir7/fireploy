export const locales = ["en", "ar", "fr", "es"];
export const languageNames = { en: "English", ar: "العربية", fr: "Français", es: "Español" };

export function stripLocale(path) {
  const match = path.match(/^\/(en|ar|fr|es)(?=\/|\?|#|$)/);
  return match ? path.slice(match[0].length).replace(/^(?=[?#])/, "/") || "/" : path;
}

export function localizedPath(path, locale = "en") {
  if (!path.startsWith("/") || path.startsWith("//") || !locales.includes(locale)) {
    throw new Error("Expected a local path and a supported locale.");
  }
  const clean = stripLocale(path);
  if (locale === "en") return clean;
  const suffix = clean === "/" ? "" : /^\/[?#]/.test(clean) ? clean.slice(1) : clean;
  return `/${locale}${suffix}`;
}
