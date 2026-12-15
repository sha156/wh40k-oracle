import references from "../data/ability-zh.json" with { type: "json" };
import { abilityKey } from "./ability-key.mjs";

type Translation = { name: string; description: string };
const translations: Record<string, Translation> = references;

export function chineseAbility(name: string, description: string): Translation | null {
  if (/\p{Script=Han}/u.test(name + description)) return null;
  return translations[abilityKey(name, description)] ?? null;
}
