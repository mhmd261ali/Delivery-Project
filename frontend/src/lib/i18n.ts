import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "../locales/en.json";
import ar from "../locales/ar.json";

const stored = localStorage.getItem("locale") || "en";

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ar: { translation: ar } },
  lng: stored,
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export function applyLocale(locale: string) {
  const next = locale === "ar" ? "ar" : "en";
  void i18n.changeLanguage(next);
  localStorage.setItem("locale", next);
  document.documentElement.lang = next;
  document.documentElement.dir = next === "ar" ? "rtl" : "ltr";
}

applyLocale(stored);

export default i18n;
