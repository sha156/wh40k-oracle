import type { Ability, EntityCard, WeaponRow } from "@/lib/answer";
import { chineseTerm, hasChinese, keywordLabels, localKeyword, localLoadout, sourceNotice, statLabels, unitLabel } from "@/lib/codex-zh";
import { LocalText, Original } from "../codex/Original";
import { KeywordChip, KeywordList } from "../ui/KeywordChip";
import { KwBar } from "../ui/KwBar";
import { Rich } from "../ui/Rich";
import { SlotBadge } from "../ui/SlotBadge";
import { StatBox } from "../ui/StatBox";

interface WeaponTableProps {
  caption: string;
  skillHead: "BS" | "WS";
  rows: WeaponRow[];
  original: boolean;
}

function WeaponTable({ caption, skillHead, rows, original }: WeaponTableProps) {
  if (rows.length === 0) return null;
  return (
    <>
      <div className="flex items-center gap-2 bg-dark px-2.5 py-1 font-cond text-[12.5px] font-bold tracking-[2px] text-[#fefefe] uppercase">
        {caption}
      </div>
      <div className="mb-3 overflow-x-auto">
        <table aria-label={caption} className="tbl-wp tablet:[&_th]:whitespace-nowrap [&_.num]:whitespace-nowrap">
          <thead>
            <tr>
              <th>武器</th>
              <th>射程</th>
              {["A", skillHead, "S", "AP", "D"].map((label) => (
                <th key={label} scope="col">{original ? label : statLabels[label]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((w, index) => (
              <tr key={`${w.name}-${index}`} className={w.hot ? "hot" : undefined}>
                <td>
                  {w.name}
                  {/* 词条逐条可悬停查官方解释；查不到真源的那条退成纯文本（KeywordChip 内判） */}
                  {w.kw && w.kw.length > 0 ? (
                    <KeywordList items={original ? w.kw : w.kw.map(localKeyword)} className="kw" />
                  ) : null}
                </td>
                <td className="num">{w.range}</td>
                <td className="num">{w.a}</td>
                <td className="num">{!original && w.skill === "N/A" ? "不适用" : w.skill}</td>
                <td className="num">{w.s}</td>
                <td className="num">{w.ap}</td>
                <td className="num">{w.d}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <h4 className="mb-2 border-b-2 border-tau-ban pb-[3px] font-cond text-[12.5px] tracking-[2px] text-tau-ban uppercase">
      {children}
    </h4>
  );
}

/**
 * 技能正文：优先画后端切好的 `rich` 段，里面的 `kw` 段接上和武器行同一个悬停浮层。
 *
 * 退回 `ability.text` 不是死代码：后端老版本（以及任何没走 `ability_spans` 的
 * 装配路径）不带 `rich`，那时正文照旧是一整串字——少了悬停，但一个字都不会少。
 */
function AbilityBody({ ability }: { ability: Ability }) {
  const spans = ability.rich ?? [];
  if (spans.length === 0) return <>{ability.text}</>;
  return (
    <>
      {spans.map((s, i) =>
        s.t === "kw" ? (
          <KeywordChip key={i} kw={s.kw} />
        ) : (
          <span key={i}>{s.s}</span>
        ),
      )}
    </>
  );
}

function AbilityRow({ ability }: { ability: Ability }) {
  return (
    <div className="border-b border-dotted border-[#c2c6b8] py-[7px] text-[12.8px] leading-[1.55] whitespace-pre-line text-[#23261f] last:border-b-0">
      {ability.tag ? (
        <span className="mr-[6px] inline-block bg-gw-red/12 px-[5px] py-px font-cond text-[10.5px] font-bold tracking-[1.2px] text-gw-red uppercase">
          {ability.tag}
        </span>
      ) : null}
      <b>{ability.name}</b>{ability.text ? <>：<AbilityBody ability={ability} /></> : null}
    </div>
  );
}

function CardAbilities({ card, original }: { card: EntityCard; original: boolean }) {
  const source = original ? undefined : card.blacklibrary;
  const chinese = card.abilities.filter((ability) => hasChinese(ability.text ?? ability.name));
  const rows = original ? card.abilities : chinese;
  const originals = original ? [] : card.abilities.filter((ability) => !chinese.includes(ability));
  const community = source?.abilities.filter((entry) => !rows.some(
    (row) => row.name === entry.name && row.text === entry.text,
  )) ?? [];
  if (!card.abilities.length && !community.length) return null;
  const label = community.length ? "查看结构库技能原文" : rows.length ? "其余技能仅有原文" : "暂无中文技能，查看原文";
  return (
    <div className="mt-3">
      <SectionTitle>技能</SectionTitle>
      {rows.map((ability, index) => <AbilityRow key={index} ability={ability} />)}
      {community.length > 0 && (
        <>
          <p className="text-[12px] leading-relaxed text-[#545b4e]">
            黑图书馆 · 社区译文{source?.capturedAt && ` · 采集于 ${source.capturedAt.slice(0, 10)}`}
            {originals.length > 0 && "。条目和版本可能与结构库原文不同。"}
          </p>
          {community.map((ability, index) => <AbilityRow key={index} ability={ability} />)}
        </>
      )}
      {originals.length > 0 && (
        <Original label={`${label}（${originals.length} 条）`}>
          {originals.map((ability, index) => <AbilityRow key={index} ability={ability} />)}
        </Original>
      )}
    </div>
  );
}

interface DatasheetProps {
  card: EntityCard;
  showBadge?: boolean;
  /** 原文模式由后端按 lang 装配。 */
  primaryEn?: boolean;
}

const fieldNames: Record<string, string> = {
  points: "点数", name_zh: "中文名", profile: "属性", weapons: "武器", abilities: "技能",
  keywords: "关键词", loadout: "装备", role: "战场角色", transport: "运输", support: "支援",
  leaders: "可加入的领袖", leader: "领袖", leader_correction: "领袖勘误", description: "说明",
  composition: "单位构成", options: "选项", wargear: "可选装备", restrictions: "限制",
};

function FieldSources({ sources, original }: { sources: NonNullable<EntityCard["fieldSources"]>; original: boolean }) {
  const groups = new Map<string, typeof sources>();
  for (const source of sources) {
    const key = JSON.stringify([source.url, source.label]);
    const group = groups.get(key) ?? [];
    group.push(source);
    groups.set(key, group);
  }
  const fieldLabel = (field: string) => original ? field : fieldNames[field] ?? field;
  return (
    <div className="border-b border-ink/25 px-4 py-2 text-[13px] leading-relaxed">
      {Array.from(groups, ([key, fields]) => {
        const { label, url } = fields[0];
        const title = original ? label : label.split(" / ")[0];
        return (
          <div key={key}>
            {/^https?:\/\//i.test(url) ? (
              <a href={url} className="font-bold text-gw-red underline" target="_blank" rel="noreferrer">{title}</a>
            ) : <b>{title}</b>}
            {" · "}{fields.map(({ field }) => fieldLabel(field)).join("、")}
            {fields.map(({ field, detail }) => detail && (
              <Original key={field} label={`查看${fieldLabel(field)}原文`}>{detail}</Original>
            ))}
          </div>
        );
      })}
    </div>
  );
}

/** E6 官方版式兵牌（Wahapedia datasheet 复刻：属性/武器/能力/装备/关键词全档） */
export function Datasheet({ card, primaryEn = false, showBadge = true }: DatasheetProps) {
  const factionName = card.faction.replace(/^阵营\s*[:：]\s*/, "");
  const faction = chineseTerm(factionName) ?? "暂无中文译名";
  const standardSource = card.src === `L3 结构库 · ${factionName}`;
  const notice = primaryEn ? "" : sourceNotice(card.src);
  const factionLabels = primaryEn ? undefined : card.blacklibrary?.factionLabels ?? card.blacklibraryFactionLabels;
  const keywords = (text: string, labels?: string[]) => primaryEn ? text
    : labels?.length ? labels.join("，") : keywordLabels(text, card.nameEn, unitLabel(card));
  return (
    // @container：内部双栏/单栏按「容器」宽度切换（图鉴详情栏 ~740px 单栏免横滑，
    // 聊天页 ~1060px 双栏），不看视口
    <div className="@container relative mb-[18px] border border-black bg-bone text-ink shadow-[0_8px_30px_rgba(0,0,0,.55)]">
      {showBadge ? <SlotBadge id="E6" /> : null}
      {/* 头部横幅：阵营渐变 + 噪纹 */}
      <div className="relative overflow-hidden bg-[linear-gradient(100deg,var(--color-tau-ban)_0%,#10424d_55%,var(--color-dark)_100%)] px-[18px] pt-3 pb-2.5 text-[#fefefe] after:pointer-events-none after:absolute after:inset-0 after:bg-[repeating-linear-gradient(115deg,rgba(255,255,255,.03)_0_2px,transparent_2px_6px)] after:content-[''] max-tablet:px-3 max-tablet:pt-2.5 max-tablet:pb-2">
        <div className="flex flex-wrap items-baseline gap-3">
          <span className="font-body text-[24px] font-extrabold tracking-[2px] [text-shadow:0_1px_3px_rgba(0,0,0,.5)] max-tablet:text-[19px]">
            {primaryEn ? card.nameEn : unitLabel(card)}
          </span>
          {card.role ? (
            <span className="border border-bone/25 px-2 py-px font-cond text-[11px] tracking-[1.5px] text-[#bcd6d4] uppercase">
              {primaryEn ? card.role : chineseTerm(card.role) ?? "角色暂无译名"}
            </span>
          ) : null}
          <span className="ml-auto border border-bone/25 bg-[rgba(11,23,27,.65)] px-3 py-[3px] font-cond text-[15px] font-bold tracking-[1px] max-tablet:mt-1 max-tablet:ml-0 max-tablet:flex-[1_1_100%] max-tablet:text-center">
            <small className="mr-1.5 font-normal opacity-75">点数</small>
            {card.pts}
          </span>
        </div>
        <div className="relative z-[1] mt-2.5 flex flex-wrap items-center gap-3.5 max-tablet:justify-center max-tablet:gap-2">
          {card.stats.map((s) => (
            <StatBox key={s.lab} lab={primaryEn ? s.lab : statLabels[s.lab.toUpperCase()] ?? s.lab} val={s.val} />
          ))}
          {card.invuln ? (
            <span className="flex items-center gap-1.5 border border-bone/30 bg-[rgba(11,23,27,.55)] px-2.5 py-1.5 font-cond text-[13px] tracking-[1px]">
              <span className="opacity-75">无敌豁免</span>
              <b className="text-[16px]">{card.invuln}</b>
            </span>
          ) : null}
        </div>
      </div>

      {!!card.fieldSources?.length && <FieldSources sources={card.fieldSources} original={primaryEn} />}
      {/* 主体：左 = 武器 + 能力；右 = 装备/构成/关键词侧栏 */}
      <div className="grid grid-cols-[1fr_300px] @max-4xl:grid-cols-1">
        <div className="min-w-0 border-r-2 border-tau-ban px-3.5 pt-3 pb-3.5 @max-4xl:border-r-0 @max-4xl:border-b-2 max-tablet:px-2.5 max-tablet:pt-2.5 max-tablet:pb-3">
          <WeaponTable caption="远程武器" original={primaryEn} skillHead="BS" rows={card.ranged} />
          <WeaponTable caption="近战武器" original={primaryEn} skillHead="WS" rows={card.melee} />

          <CardAbilities card={card} original={primaryEn} />

          {card.damaged ? (
            <div className="mt-3 border-l-4 border-gw-red bg-[#f3e6e6] px-3 py-2 text-[12.5px] leading-[1.55] text-[#23261f]">
              <b className="font-cond tracking-[1px] text-gw-red uppercase">
                受损 · 剩余耐伤 {card.damaged.w}
              </b>
              <LocalText text={card.damaged.text} subject="受损规则" original={primaryEn} />
            </div>
          ) : null}
        </div>

        <aside className="min-w-0 bg-[#eef0e8] px-3.5 pt-3 pb-3.5 max-tablet:px-2.5 max-tablet:pt-2.5 max-tablet:pb-3">
          {card.loadout ? (
            <div className="mb-3">
              <SectionTitle>默认装备</SectionTitle>
              <div className="text-[12.5px] leading-[1.55] text-[#3a3e34]">
                <LocalText
                  text={primaryEn ? card.loadout : localLoadout(card.loadout, [...card.ranged, ...card.melee].map((w) => w.name))}
                  subject="装备说明"
                  original={primaryEn}
                />
              </div>
            </div>
          ) : null}

          <SectionTitle>单位构成</SectionTitle>
          {card.composition.map((line, i) => (
            <p key={i} className="py-[3px] text-[12.5px] text-[#3a3e34]">
              <Rich text={line} numClass="font-cond font-bold" />
            </p>
          ))}

          {card.leads ? (
            <div className="mt-3">
              <SectionTitle>可依附</SectionTitle>
              <div className="text-[12px] leading-[1.5] text-[#3a3e34]">
                <LocalText text={card.leads} subject="依附规则" original={primaryEn} />
              </div>
            </div>
          ) : null}

          {card.legend ? (
            <div className="mt-3 border-t border-dotted border-[#b7bbad] pt-2 text-[11.5px] leading-[1.5] text-[#6a6f5f] italic">
              <LocalText text={card.legend} subject="背景" original={primaryEn} />
            </div>
          ) : null}
        </aside>
      </div>

      <KwBar faction={primaryEn ? card.faction : `阵营：${faction}`}>{keywords(card.keywords, card.blacklibrary?.keywords)}</KwBar>
      {card.factionKeywords || (!primaryEn && !!card.blacklibrary?.factionKeywords.length) ? (
        <div className="flex flex-wrap items-baseline gap-2 bg-[#0e1619] px-3.5 py-1.5 font-cond text-[11.5px] tracking-[1px] text-[#8fa39d]">
          <span className="text-[10.5px] tracking-[2px] text-[#5e716b] uppercase">
            阵营关键词
          </span>
          {keywords(card.factionKeywords ?? "", card.blacklibrary?.factionKeywords)}
        </div>
      ) : null}
      {factionLabels?.length ? (
        <div className="flex flex-wrap items-baseline gap-2 bg-[#0e1619] px-3.5 py-1.5 font-cond text-[11.5px] tracking-[1px] text-[#8fa39d]">
          <span className="text-[10.5px] tracking-[2px] text-[#5e716b]">
            黑图书馆阵营标签
          </span>
          {factionLabels.join("，")}
        </div>
      ) : null}
      <div className="bg-[#10191c] px-3.5 py-1 text-[12px] text-[#a9bcb6] [overflow-wrap:anywhere]">
        {!card.fieldSources?.length && (standardSource ? <span>来源：结构库 · {primaryEn ? factionName : faction}</span> : (
          <div className="text-gold">来源与核验范围：{notice || card.src}</div>
        ))}
        <Original label="查看原名、关键词与来源原文">
          <p>{[card.nameEn, card.role, card.faction].filter(Boolean).join(" · ")}</p>
          <p>{card.keywords}</p>
          <p>{card.factionKeywords}</p>
          <p>{factionLabels?.join("、")}</p>
          {card.blacklibrary && <p>黑图书馆 · 兵牌编号 {card.blacklibrary.sourceId}</p>}
          {standardSource || notice || card.fieldSources?.length ? <p>{card.src}</p> : null}
          {card.wiki ? <p>{card.wiki}</p> : null}
        </Original>
      </div>
    </div>
  );
}
