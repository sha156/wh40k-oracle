/**
 * 军表实验室契约（BUILD-PLAN Stage 4 / P6-PR3）：/roster/* 请求/响应类型。
 * 本文件是唯一真源，后端 web_api/contract.py 的 Roster/Out 模型逐字段镜像它。
 */

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ?? "http://localhost:8000";

export type RosterSize = "incursion" | "strike_force" | "onslaught";

export const SIZE_LABELS: Record<RosterSize, string> = {
  incursion: "突袭 1000",
  strike_force: "打击力量 2000",
  onslaught: "猛攻 3000",
};

export interface Detachment {
  id: string;
  name: string;
}

export interface Enhancement {
  id: string;
  name: string;
  nameZh?: string | null;
  owner?: string;
  cost: number | null;
}

export interface Formation {
  names: string[];
  dp: number;
  disposition: string | null;
}

/** 提交给后端的单位（loadout=[[武器名,数量],...]） */
export interface RosterUnitPayload {
  canonicalId: string;
  nameEn: string;
  models: number;
  isWarlord: boolean;
  enhancement: string | null;
  loadout: [string, number][];
  wargear?: [string, number][];
  unmodeled?: [string, number][];
  profileSet?: string;
}

export interface RosterPayload {
  factionId: string;
  detachmentId: string | null;
  formation?: Formation;
  size: RosterSize;
  units: RosterUnitPayload[];
}

export interface ParsedRoster {
  complete: boolean;
  roster: RosterPayload;
  source: BlackLibrarySource | null;
  issues: { line: number; text: string; reason: string }[];
}

interface Equipment {
  name: string;
  count: number;
  matched: boolean;
  ability?: string;
  parts?: Equipment[];
}

export interface BlackLibraryEntry {
  name: string;
  points: number;
  groups: { name: string; count: number }[];
  equipment: Equipment[];
  profileSource?: string;
  enhancement: { name: string; points: number } | null;
}

export interface BlackLibrarySource {
  name: string;
  points: number;
  faction: string;
  detachment: string;
  priceDate?: string;
  options?: Enhancement[];
  entries: BlackLibraryEntry[];
}

export function importNotes(source: BlackLibrarySource, roster: RosterPayload): string[] {
  const notes: string[] = [];
  if (source.detachment && !roster.detachmentId && !roster.formation) {
    notes.push("未找到与原表对应的分队，请核对分队名称。");
  }
  const unmatched = source.entries.filter((entry, index) =>
    entry.enhancement && !roster.units[index].enhancement).length;
  const gear = source.entries.reduce((sum, entry) =>
    sum + entry.equipment.flatMap(item => item.parts ?? [item]).filter(item => !item.matched).length, 0);
  if (unmatched || gear) {
    const items = [unmatched && `${unmatched} 项强化`, gear && `${gear} 项装备`].filter(Boolean);
    notes.push(`${items.join("、")}未匹配，请核对标注项。`);
  }
  return notes;
}

export function parseRoster(text: string, signal?: AbortSignal): Promise<ParsedRoster> {
  return postJson<ParsedRoster>("/roster/parse", { text }, signal);
}

export interface ValidationIssue {
  code: string;
  severity: "error" | "warn" | "info";
  message: string;
  anchor: string;
  surfacedOnly: boolean;
}

export interface ValidationReport {
  totalPoints: number;
  unitPoints?: (number | null)[];
  limit: number;
  legal: boolean;
  issues: ValidationIssue[];
}

/** No detected error is not full validation when an unmodeled rule remains. */
export function rosterValidationStatus(report: ValidationReport): "invalid" | "incomplete" | "valid" {
  if (!report.legal || report.issues.some((issue) => issue.severity === "error")) return "invalid";
  return report.issues.some((issue) => issue.surfacedOnly) ? "incomplete" : "valid";
}

export interface TargetScore {
  key: string;
  label: string;
  expectedDamage: number;
  damagePer100: number | null;
}

export interface UnitAssessment {
  canonicalId: string;
  nameEn: string;
  points: number | null;
  assessed: boolean;
  phase: string | null;
  scores: TargetScore[];
  note: string;
}

export interface CritiqueReport {
  totalPoints: number;
  assessments: UnitAssessment[];
  summary: string[];
  notModeled: string[];
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, { signal });
  if (!resp.ok) throw new Error(`后端返回 ${resp.status}`);
  return (await resp.json()) as T;
}

async function postJson<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!resp.ok) throw new Error(`后端返回 ${resp.status}`);
  return (await resp.json()) as T;
}

export function fetchDetachments(
  factionId: string,
  signal?: AbortSignal,
): Promise<Detachment[]> {
  return getJson<{ detachments: Detachment[] }>(
    `/roster/detachments?faction=${encodeURIComponent(factionId)}`,
    signal,
  ).then((d) => d.detachments);
}

export function fetchEnhancements(
  detachmentId: string,
  signal?: AbortSignal,
): Promise<Enhancement[]> {
  return getJson<{ enhancements: Enhancement[] }>(
    `/roster/enhancements?detachment=${encodeURIComponent(detachmentId)}`,
    signal,
  ).then((d) => d.enhancements);
}

export function fetchUnitWeapons(
  unitId: string,
  signal?: AbortSignal,
  profileSet?: string,
): Promise<string[]> {
  const query = profileSet ? `?profile_set=${encodeURIComponent(profileSet)}` : "";
  return getJson<{ weaponPool: string[] }>(
    `/roster/units/${encodeURIComponent(unitId)}/weapons${query}`,
    signal,
  ).then((d) => d.weaponPool);
}

export function postValidate(
  roster: RosterPayload,
  signal?: AbortSignal,
): Promise<ValidationReport> {
  return postJson<ValidationReport>("/roster/validate", roster, signal);
}

export function postCritique(
  roster: RosterPayload,
  signal?: AbortSignal,
): Promise<CritiqueReport> {
  return postJson<CritiqueReport>("/roster/critique", roster, signal);
}
