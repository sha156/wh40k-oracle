"use client";

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { latestRequest } from "@/lib/latest-request";
import { apiError } from "@/lib/api-errors.mjs";

import { Datasheet } from "@/components/chat/Datasheet";
import { SiteHeader } from "@/components/chat/SiteHeader";
import { ChangelogBrowser } from "@/components/codex/ChangelogBrowser";
import { CoreRulesBrowser } from "@/components/codex/CoreRulesBrowser";
import { DetachmentBrowser } from "@/components/codex/DetachmentBrowser";
import { KeywordIndex } from "@/components/codex/KeywordIndex";
import { OfficialPoints } from "@/components/codex/OfficialPoints";
import type { EntityCard } from "@/lib/answer";
import { chineseTerm, hasChinese, unitLabel } from "@/lib/codex-zh";
import {
  fetchFactions,
  fetchUnitCard,
  fetchUnits,
  type CodexLang,
  type FactionRow,
  type UnitRow,
} from "@/lib/codex";

const BACKEND_HINT = "数据暂不可用，请稍后重试。";

function factionLabel(f: FactionRow, lang: CodexLang) {
  if (lang === "en") return f.name;
  return hasChinese(f.nameZh) ? f.nameZh : chineseTerm(f.name) ?? "阵营暂无译名";
}

/** 图鉴内部的二级页签：顶栏 NAV_ITEMS 再加第 5 项会挤爆 max-w-[1100px]，全部收在页内 */
type CodexTab = "units" | "keywords" | "detachments" | "rules" | "changelog" | "points";

const TABS: ReadonlyArray<{ id: CodexTab; label: string }> = [
  { id: "units", label: "单位" },
  { id: "keywords", label: "武器词条" },
  { id: "detachments", label: "分队" },
  { id: "rules", label: "核心规则" },
  { id: "changelog", label: "规则变更" },
  { id: "points", label: "官方点数" },
];

/** 非单位页签的面包屑文案。写成表而不是三元嵌套：页签已经 5 个，嵌到第四层就没人看得懂了 */
const TAB_CONTEXT: Partial<Record<CodexTab, string>> = {
  keywords: "图鉴 · 武器词条",
  detachments: "图鉴 · 分队",
  rules: "图鉴 · 核心规则",
  changelog: "图鉴 · 规则变更",
  points: "图鉴 · 官方点数",
};

function subscribeToHashChange(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/**
 * 图鉴页（Stage 4）：阵营 → 单位列表 → 兵牌（复用 Datasheet 组件）。
 * 数据只读自 L3 结构库（/codex/*），零 LLM。
 */
export default function CodexPage() {
  const [selectedTab, setTab] = useState<CodexTab>("units");
  const hash = useSyncExternalStore(subscribeToHashChange, () => window.location.hash, () => "");
  const ruleTarget = /^#rule-(\d{2}-[a-z0-9-]+)-(\d{2}\.\d{2})$/.exec(hash);
  const tab = ruleTarget ? "rules" : selectedTab;
  // 词条/分队页签首次打开才挂载（不看的人不该白拉一次索引），之后常驻：
  // 用 hidden 切换而非卸载，来回切页签不丢已选阵营/已展开的反查清单
  const [keywordsMounted, setKeywordsMounted] = useState(false);
  const [detachmentsMounted, setDetachmentsMounted] = useState(false);
  const [rulesMounted, setRulesMounted] = useState(false);
  const [changelogMounted, setChangelogMounted] = useState(false);
  const [factions, setFactions] = useState<FactionRow[]>([]);
  const [factionId, setFactionId] = useState<string | null>(null);
  const [units, setUnits] = useState<UnitRow[]>([]);
  const [query, setQuery] = useState("");
  const [selectedUnit, setSelectedUnit] = useState<string | null>(null);
  const [card, setCard] = useState<EntityCard | null>(null);
  const [lang, setLang] = useState<CodexLang>("zh");
  const [error, setError] = useState<string | null>(null);
  const [loadingUnits, setLoadingUnits] = useState(false);
  const [loadingCard, setLoadingCard] = useState(false);
  // 传承条目（Legends/福基世界/退环境）默认归档不列——比赛摆不上桌，占满图鉴只是噪声
  const [showLegacy, setShowLegacy] = useState(false);
  const cardRequests = useRef(latestRequest());
  useEffect(() => {
    const requests = cardRequests.current;
    return () => requests.cancel();
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchFactions(ctrl.signal, showLegacy)
      .then((fs) => {
        setFactions(fs);
        setFactionId((cur) => {
          if (cur) return cur;
          if (fs[0]) setLoadingUnits(true);
          return fs[0]?.id ?? null;
        });
      })
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setError(apiError(e));
      });
    return () => ctrl.abort();
  }, [showLegacy]);

  useEffect(() => {
    if (!factionId) return;
    const ctrl = new AbortController();
    fetchUnits(factionId, ctrl.signal, showLegacy)
      .then(setUnits)
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setError(apiError(e));
      })
      .finally(() => setLoadingUnits(false));
    return () => ctrl.abort();
  }, [factionId, showLegacy]);

  // 切换阵营：在事件里重置从属状态 + 开 loading（不在 effect 同步 setState，避免额外渲染）
  const selectFaction = (id: string) => {
    if (id === factionId) return;
    cardRequests.current.cancel();
    setLoadingCard(false);
    setUnits([]);
    setCard(null);
    setSelectedUnit(null);
    setQuery("");
    setLoadingUnits(true);
    setFactionId(id);
  };

  const loadCard = (uid: string, l: CodexLang) => {
    const request = cardRequests.current.start();
    setCard(null);
    setLoadingCard(true);
    fetchUnitCard(uid, l, request.signal, showLegacy)
      .then((next) => { if (request.isCurrent()) { setCard(next); setError(null); } })
      .catch((e) => {
        if (request.isCurrent()) setError(apiError(e));
      })
      .finally(() => { if (request.isCurrent()) setLoadingCard(false); });
  };

  const pickUnit = (uid: string) => {
    setSelectedUnit(uid);
    loadCard(uid, lang);
  };

  const selectTab = (t: CodexTab) => {
    if (t === tab) return;
    if (ruleTarget) {
      window.history.pushState(null, "", window.location.pathname + window.location.search);
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    }
    setTab(t);
    if (t === "keywords") setKeywordsMounted(true);
    if (t === "detachments") setDetachmentsMounted(true);
    if (t === "rules") setRulesMounted(true);
    if (t === "changelog") setChangelogMounted(true);
  };

  // 词条/分队详情取数失败时复用同一条后端提示；保持引用稳定，免得它日后进 effect 依赖里反复重拉
  const onBackendError = useCallback(() => setError(BACKEND_HINT), []);

  const toggleLang = () => {
    const next: CodexLang = lang === "zh" ? "en" : "zh";
    setLang(next);
    if (selectedUnit) loadCard(selectedUnit, next);
  };

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return units;
    return units.filter(
      (u) =>
        u.nameEn.toLowerCase().includes(q) ||
        unitLabel(u).toLowerCase().includes(q),
    );
  }, [units, query]);

  const activeFaction = factions.find((f) => f.id === factionId);
  const context =
    TAB_CONTEXT[tab] ??
    (activeFaction
      ? `图鉴 · ${factionLabel(activeFaction, lang)}`
      : "图鉴");

  return (
    <>
      <SiteHeader context={context} active="图鉴" />
      <main className="mx-auto max-w-[1100px] px-5 pt-[22px] pb-20 max-tablet:px-2.5 max-tablet:pt-4">
        {error ? (
          <p role="alert" className="mb-4 border border-redfont/40 bg-[#1a0d0d] px-4 py-3 font-mono text-[12.5px] break-all text-[#d99]">
            {error}
          </p>
        ) : null}

        {/* 二级页签：顶栏已有 4 项，第 5 项会挤爆 max-w-[1100px]，词条只能收在图鉴内部。
            两个页签都常驻 DOM（hidden 切换），来回切不丢已选阵营与已展开的反查清单 */}
        <div className="mb-4 flex flex-wrap gap-1 border-b border-panel-line">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => selectTab(t.id)}
              aria-pressed={tab === t.id}
              className={`clip-slant-8 px-5 py-1.5 font-cond text-[13.5px] tracking-[2px] uppercase ${
                tab === t.id
                  ? "bg-[linear-gradient(var(--color-tau-ban),#0e3b44)] text-bone"
                  : "bg-[#16211f] text-[#97a4a0] hover:bg-[#1d2b28] hover:text-bone"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className={tab === "units" ? "" : "hidden"}>
          {/* 阵营选择 + 语言切换：桌面全部换行显示（横滑条藏了滚动条，鼠标点不到后面的阵营）；
              手机保留横滑（触屏可扫） */}
          <div className="mb-4 flex items-start gap-2 max-tablet:flex-wrap">
            <div className="flex min-w-0 flex-1 flex-wrap gap-2 max-tablet:basis-full max-tablet:flex-nowrap max-tablet:overflow-x-auto max-tablet:scrollbar-none max-tablet:pb-1">
              {factions.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => selectFaction(f.id)}
                  aria-pressed={f.id === factionId}
                  className={`clip-slant-8 flex-none whitespace-nowrap px-3.5 py-1.5 font-cond text-[13px] tracking-[1px] uppercase ${
                    f.id === factionId
                      ? "bg-[linear-gradient(var(--color-tau-ban),#0e3b44)] text-bone"
                      : "border border-[#2b423d] bg-[#101b1e] text-[#a9bcb6] hover:border-tau hover:text-bone"
                  }`}
                >
                  {factionLabel(f, lang)}
                  <span className="ml-1.5 text-[11px] opacity-60">{f.count}</span>
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={toggleLang}
              title="切换兵牌语言（中文本地化 / 英文原文）"
              className="clip-slant-8 flex-none border border-gold/50 bg-[#171509] px-3.5 py-1.5 font-cond text-[13px] tracking-[1.5px] text-gold uppercase hover:brightness-125"
            >
              {lang === "zh" ? "查看英文原文" : "返回中文"}
            </button>
            <button
              type="button"
              onClick={() => setShowLegacy((v) => !v)}
              aria-pressed={showLegacy}
              title="显示历史归档及未匹配到当前官方点数表的单位"
              className={`clip-slant-8 flex-none border px-3.5 py-1.5 font-cond text-[13px] tracking-[1.5px] uppercase hover:brightness-125 ${
                showLegacy
                  ? "border-tau/60 bg-[#0d2a30] text-cyan-glow"
                  : "border-[#2b423d] bg-[#101b1e] text-[#a9bcb6]"
              }`}
            >
              {showLegacy ? "历史与未匹配 · 显示中" : "含历史与未匹配条目"}
            </button>
          </div>

          <div className="grid grid-cols-[300px_1fr] gap-4 max-wide:grid-cols-1">
            {/* 单位列表 */}
            <section className="clip-plate-10 border border-panel-line bg-panel">
              <div className="border-b border-panel-line p-2.5">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="筛选单位（中/英名）"
                  aria-label="筛选单位（中/英名）"
                  className="w-full border border-[#2b423d] bg-dark px-3 py-2 font-body text-[13px] text-bone outline-none placeholder:text-[#5c6f6a] focus:border-tau max-tablet:text-[16px]"
                />
              </div>
              <ul className="max-h-[62vh] overflow-y-auto max-wide:max-h-[38vh]">
                {loadingUnits ? (
                  <li className="px-3 py-4 font-mono text-[12px] text-sage">
                    载入单位……
                  </li>
                ) : (
                  filtered.map((u) => (
                    <li key={u.id}>
                      <button
                        type="button"
                        onClick={() => pickUnit(u.id)}
                        aria-pressed={u.id === selectedUnit}
                        className={`flex w-full items-baseline gap-2 border-b border-[#1a2624] px-3 py-2 text-left hover:bg-[#14262a] ${
                          u.id === selectedUnit ? "bg-[#16303550]" : ""
                        }`}
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13.5px] text-bone">
                            {lang === "en" ? u.nameEn : unitLabel(u)}
                          </span>
                        </span>
                        {u.legacy ? (
                          <span
                            className="flex-none border border-[#4a4326] px-1 font-cond text-[10px] tracking-[1px] text-[#8a7f60] uppercase"
                            title="历史归档或尚未匹配当前官方点数表，参赛资格须另行核实"
                          >
                            历史或未匹配
                          </span>
                        ) : null}
                        {u.pts ? (
                          <span className="flex-none font-cond text-[11.5px] text-gold">
                            {u.pts}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  ))
                )}
                {!loadingUnits && filtered.length === 0 ? (
                  <li className="px-3 py-4 font-mono text-[12px] text-sage">
                    无匹配单位
                  </li>
                ) : null}
              </ul>
            </section>

            {/* 兵牌详情 */}
            <section className="min-w-0">
              {loadingCard ? (
                <div className="border border-panel-line bg-panel px-4 py-10 text-center font-mono text-[13px] text-sage">
                  载入兵牌……
                </div>
              ) : card ? (
                <>
                  {card.lifecycle && (
                    <p className="mb-3 border border-gold/50 bg-panel px-4 py-3 text-sm text-gold">
                      历史兵牌 · {card.lifecycle.status === "retired" ? "已退役" : "已被取代"} · {card.lifecycle.source}
                      {" "}({card.lifecycle.revision}) · {card.lifecycle.reason}
                    </p>
                  )}
                  <Datasheet card={card} primaryEn={lang === "en"} showBadge={false} />
                </>
              ) : (
                <div className="border border-dashed border-panel-line bg-[#0d1517] px-4 py-16 text-center font-cond text-[14px] tracking-[1px] text-[#5c6f6a] uppercase">
                  选择单位查看兵牌
                </div>
              )}
            </section>
          </div>
        </div>

        {keywordsMounted ? (
          <div className={tab === "keywords" ? "" : "hidden"}>
            <KeywordIndex onError={onBackendError} />
          </div>
        ) : null}

        {/* 分队页签复用本页已取的阵营清单（/codex/factions 只拉一次）；
            分队与传承条目无关，showLegacy 只影响单位计数，这里照单全收 */}
        {detachmentsMounted ? (
          <div className={tab === "detachments" ? "" : "hidden"}>
            <DetachmentBrowser factions={factions} onError={onBackendError} />
          </div>
        ) : null}

        {/* 核心规则与规则变更都只吃 wiki 产物（/codex/rules、/codex/changelog），
            与阵营清单、传承开关都无关，故不传 factions */}
        {rulesMounted || ruleTarget ? (
          <div className={tab === "rules" ? "" : "hidden"}>
            {/* key 变 = 重挂：词条页跳过来时用 React 自己的"按 props 重置状态"手法，
                组件内部就不必在 effect 里 setState（那条 lint 规则正好拦它）。
                代价是重取一次目录，24 行的目录不值得为它加一层受控状态 */}
            <CoreRulesBrowser
              key={ruleTarget ? hash : "root"}
              onError={onBackendError}
              initialSlug={ruleTarget?.[1] ?? null}
              initialSection={ruleTarget?.[2] ?? null}
            />
          </div>
        ) : null}

        {tab === "points" ? <OfficialPoints /> : null}
        {changelogMounted ? (
          <div className={tab === "changelog" ? "" : "hidden"}>
            <ChangelogBrowser onError={onBackendError} />
          </div>
        ) : null}
      </main>
    </>
  );
}
