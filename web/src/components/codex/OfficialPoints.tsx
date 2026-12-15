"use client";
import { useEffect, useState } from "react";
import { chineseTerm, hasChinese } from "@/lib/codex-zh";
import { LocalText } from "./Original";

interface PriceRow {
  faction_slug: string; ordinal: number; kind: string; unit_name: string;
  tier: string; models: string; cost: number; source_url: string;
}
interface Prices { total: number; sourceRows: number; fetchedAt: string; rows: PriceRow[] }
const API = process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ?? "http://localhost:8000";

const tiers: Record<string, string> = {
  ENHANCEMENTS: "强化",
  "WARGEAR OPTIONS": "可选装备",
  "YOUR UNIT COSTS": "单位点数",
  "YOUR 1ST UNIT COSTS": "第 1 个单位",
  "YOUR 2ND + UNIT COSTS": "第 2 个单位起",
  "YOUR 1ST TO 2ND UNITS COST": "第 1 至 2 个单位",
  "YOUR 3RD + UNIT COSTS": "第 3 个单位起",
  "YOUR 1ST TO 3RD UNITS COST": "第 1 至 3 个单位",
  "YOUR 4TH + UNIT COSTS": "第 4 个单位起",
};

export function OfficialPoints() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [original, setOriginal] = useState(false);
  const [snapshot, setSnapshot] = useState<{ query: string; offset: number; data: Prices } | null>(null);
  const data = snapshot?.query === query && snapshot.offset === offset ? snapshot.data : null;
  const [error, setError] = useState("");
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      fetch(`${API}/codex/points?query=${encodeURIComponent(query)}&offset=${offset}`, { signal: ctrl.signal })
        .then(async r => { if (!r.ok) throw new Error(`点数查询失败 (${r.status})`); return await r.json() as Prices; })
        .then(result => { if (!ctrl.signal.aborted) { setSnapshot({ query, offset, data: result }); setError(""); } })
        .catch(e => { if (!ctrl.signal.aborted && e.name !== "AbortError") setError(hasChinese(e.message) ? e.message : "点数查询失败，请稍后重试。"); });
    }, 200);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [query, offset]);
  return <section className="text-bone">
    <h2 className="mb-3 text-xl">官方点数</h2>
    <p className="mb-4 text-sm text-[#a9bcb6]">保留官方的单位、重复编制、装备与强化价格。存在点数记录不代表结构库已收录完整兵牌。</p>
    <input aria-label="搜索官方点数" placeholder="英文单位、强化、武器或阵营名" value={query}
      onChange={e => { setQuery(e.target.value); setOffset(0); setError(""); }} className="mb-3 w-full border border-panel-line bg-dark p-3" />
    {error && <p role="alert" className="text-[#d99]">{error}</p>}
    {!data && !error && <p role="status" className="my-3 text-sm text-[#a9bcb6]">正在查询官方点数…</p>}
    {data && <>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-sm">
        <p>完整快照 {data.sourceRows} 条 · 匹配 {data.total} 条 · 抓取 {data.fetchedAt ? new Date(data.fetchedAt).toLocaleDateString("zh-CN") : "日期未知"}</p>
        <button type="button" className="border border-gold/50 px-3 py-1.5 text-gold" onClick={() => setOriginal(!original)}>
          {original ? "返回中文" : "查看整表英文原文"}
        </button>
      </div>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm">
        <thead><tr>{["阵营 / 单位或分队", "档位", "编制 / 装备 / 强化", "点数", "来源"].map(h => <th key={h} className="border-b border-panel-line p-2">{h}</th>)}</tr></thead>
        <tbody>{data.rows.map(r => <tr key={`${r.faction_slug}/${r.ordinal}`}>
          <td className="border-b border-panel-line p-2">
            <div className="text-xs text-[#a9bcb6]">{original ? r.faction_slug : chineseTerm(r.faction_slug.replaceAll("-", " ")) ?? "阵营暂无译名"}</div>
            <LocalText text={r.unit_name} subject={`${r.kind === "enhancement" ? "分队" : "单位"} ${r.ordinal + 1} `} original={original} />
          </td>
          <td className="p-2">{original ? r.tier : tiers[r.tier] ?? <LocalText text={r.tier} subject="档位" />}</td>
          <td className="p-2"><LocalText text={original ? r.models : r.models.replace(/^(\d+) models?$/i, "$1 个模型")} subject="条目" original={original} /></td>
          <td className="p-2 font-bold">{r.cost}</td>
          <td className="p-2"><a href={r.source_url} target="_blank" rel="noopener noreferrer" className="underline">官方原文</a></td>
        </tr>)}</tbody>
      </table></div>
      <div className="my-4 flex gap-4">
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))} className="disabled:opacity-30">上一页</button>
        <span>{data.total ? offset + 1 : 0}–{Math.min(offset + 50, data.total)} / {data.total}</span>
        <button disabled={offset + 50 >= data.total} onClick={() => setOffset(offset + 50)} className="disabled:opacity-30">下一页</button>
      </div>
    </>}
  </section>;
}
