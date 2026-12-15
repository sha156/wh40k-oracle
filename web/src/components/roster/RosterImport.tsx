"use client";

import { useEffect, useRef, useState } from "react";
import { latestRequest } from "@/lib/latest-request";
import { apiError } from "@/lib/api-errors.mjs";
import {
  importNotes, parseRoster, type BlackLibraryEntry, type BlackLibrarySource,
  type Formation, type ParsedRoster, type RosterPayload,
} from "@/lib/roster";

export function OriginalOptions({ entry, points }: { entry: BlackLibraryEntry; points?: number | null }) {
  return (
    <div className="text-[12px] leading-5 break-words text-[#a9bcb6]">
      <span className="text-gold">原表 {entry.points} 分</span>
      {entry.enhancement && (
        <span> · 含强化「{entry.enhancement.name}」{entry.enhancement.points} 分</span>
      )}
      {points !== undefined && <span className="text-cyan-glow"> · 本站 {points == null ? "未完整计分" : `${points} 分`}</span>}
      {entry.profileSource && <p className="text-sage">装备来源：{entry.profileSource}</p>}
      {(entry.groups.length > 0 || entry.equipment.length > 0) && (
        <details className="mt-0.5">
          <summary className="cursor-pointer text-sage">原表组成与装备</summary>
          {entry.groups.length > 0 && <p>{entry.groups.map(group =>
            `${group.count} × ${group.name}`).join("、")}</p>}
          {entry.equipment.flatMap(item => item.parts ?? [item]).map((item, index) => (
            <p key={index}>{item.count} × {item.name}
              {item.ability && <span className="text-sage"> · {item.ability}（非攻击装备）</span>}
              {!item.matched && <span className="text-gold"> · 缺少档案，未模拟伤害</span>}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}

export function OriginalSummary({ source, notes, formation }: {
  source: BlackLibrarySource; notes: string[]; formation?: Formation;
}) {
  return (
    <div className="mb-3 border-l-2 border-tau bg-[#0d1517] px-3 py-2 text-[13px] leading-6 break-words">
      <p className="text-bone">{source.name} · {source.faction} · <b className="text-gold">原表 {source.points} 分</b></p>
      {source.detachment && <p className="text-[#a9bcb6]">原表分队 · {source.detachment}</p>}
      {formation && <p className="text-sage">已匹配 {formation.names.length} 个分队 · {formation.dp} DP · 本站点数表 {source.priceDate}</p>}
      {notes.map(note => <p className="text-gold" key={note}>{note}</p>)}
    </div>
  );
}

export function RosterImport({ onImport }: {
  onImport: (roster: RosterPayload, source: BlackLibrarySource) => void;
}) {
  const [text, setText] = useState("");
  const [parsed, setParsed] = useState<ParsedRoster | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const requests = useRef(latestRequest());
  const panel = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const pending = requests.current;
    return () => pending.cancel();
  }, []);

  function changeText(value: string) {
    requests.current.cancel();
    setBusy(false);
    setError("");
    setParsed(null);
    setText(value);
  }

  async function preview() {
    const request = requests.current.start();
    setBusy(true);
    setParsed(null);
    setError("");
    try {
      const result = await parseRoster(text, request.signal);
      if (request.isCurrent()) setParsed(result);
    } catch (error) {
      if (request.isCurrent()) setError(apiError(error));
    } finally {
      if (request.isCurrent()) setBusy(false);
    }
  }

  const source = parsed?.complete && !parsed.issues.length ? parsed.source : null;
  const tooLong = text.length > 20000;
  return (
    <details open ref={panel} className="mb-4 border border-panel-line bg-panel p-4 text-sm">
      <summary className="cursor-pointer font-medium text-bone">粘贴黑图书馆格式军表</summary>
      <p className="mt-2 mb-3 text-[13px] leading-5 text-[#a9bcb6]">
        目前仅支持黑图书馆格式。请复制完整军表，保留编码、阵营、分队和单位组成。导入后将按本站规则库重新计分。
      </p>
      <textarea aria-label="粘贴黑图书馆格式军表" value={text} rows={5}
        onChange={event => changeText(event.target.value)}
        className="block w-full resize-y border border-panel-line bg-dark p-3 leading-6 text-bone outline-none placeholder:text-[#829690] focus:border-tau max-tablet:text-[16px]"
        placeholder="在此粘贴黑图书馆格式军表，包含表名和总分…" />
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="button" onClick={preview} disabled={busy || tooLong || !text.trim()}
          className="border border-tau bg-[#0e3b44] px-4 py-2 text-bone not-disabled:hover:brightness-125 disabled:opacity-50">
          {busy ? "解析中…" : "预览导入"}
        </button>
        {text && <button type="button" onClick={() => changeText("")} className="py-2 text-sage">清空文本</button>}
        {tooLong && <span role="alert" className="text-[#d99]">军表不能超过 20000 个字符，请每次只粘贴一份。</span>}
      </div>
      {error && <p role="alert" className="mt-3 text-[#d99]">{error}</p>}
      <div aria-live="polite">
        {parsed && parsed.issues.length > 0 && (
          <div className="mt-3 max-h-60 overflow-auto text-[13px] leading-6 break-words text-[#f5afaa]">
            {parsed.issues.map((issue, index) => (
              <p key={index}>{issue.line > 0 && `第 ${issue.line} 行 · `}{issue.reason} {issue.text}</p>
            ))}
          </div>
        )}
        {parsed && source && (
          <div className="mt-4">
            <OriginalSummary source={source} formation={parsed.roster.formation} notes={importNotes(source, parsed.roster)} />
            {parsed.roster.units.map((unit, index) => unit.unmodeled?.length ? (
              <p key={index} className="mb-2 text-[13px] text-gold">{source.entries[index].name} · 缺少档案，未模拟伤害：
                {unit.unmodeled.map(([name]) => name).join("、")}</p>
            ) : null)}
            <p className="mb-2 text-bone">已识别 {parsed.roster.units.length} 个单位 · {parsed.roster.units.reduce(
              (sum, unit) => sum + unit.models, 0)} 个模型</p>
            <ol className="max-h-72 divide-y divide-panel-line overflow-auto border border-panel-line bg-dark px-3">
              {source.entries.map((entry, index) => {
                const unit = parsed.roster.units[index];
                return <li key={index} className="flex flex-wrap justify-between gap-x-4 py-2 break-words">
                  <span className="text-bone">{unit.models} × {entry.name}
                    {unit.isWarlord && <span className="text-gold"> · 主将</span>}
                  </span>
                  <OriginalOptions entry={entry} />
                </li>;
              })}
            </ol>
            <button type="button" className="mt-3 border border-tau bg-[#0e3b44] px-4 py-2 text-bone hover:brightness-125"
              onClick={() => {
                onImport(parsed.roster, source);
                changeText("");
                if (panel.current) panel.current.open = false;
              }}>
              使用这份军表（替换当前编制）
            </button>
          </div>
        )}
      </div>
    </details>
  );
}
