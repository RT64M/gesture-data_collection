import { getLocalSession } from "./localPackage";
import { setLanguage, type Language } from "@/i18n";

export async function applySessionLanguage(sessionId: string): Promise<Language | null> {
  if (!sessionId) return null;
  const session = await getLocalSession(sessionId);
  const value = session?.language === "en" ? "en" : session?.language === "zh" ? "zh" : null;
  if (value) setLanguage(value);
  return value;
}
