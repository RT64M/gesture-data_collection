import type { Language } from "@/i18n";

export function localizedQuestionLabel(question: Record<string, unknown>, language: Language): string {
  return localizedLabel(question, language);
}

export function localizedOptionLabel(option: Record<string, unknown>, language: Language): string {
  return localizedLabel(option, language);
}

function localizedLabel(item: Record<string, unknown>, language: Language): string {
  const zh = String(item.label_zh || "");
  const en = String(item.label_en || "");
  if (language === "en") {
    return en || fallbackEnglishLabel(item);
  }
  return zh || en || fallbackEnglishLabel(item);
}

function fallbackEnglishLabel(item: Record<string, unknown>): string {
  const key = String(item.key || item.value || item.question_id || "").trim();
  if (!key) return "Untranslated item";
  return key
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}
