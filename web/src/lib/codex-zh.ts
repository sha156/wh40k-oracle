import type { KeywordRef, RichText } from "./answer";

// 《核心规则》02.02、02.04。只替换标签，保留属性值和骰式。
export const statLabels: Record<string, string> = {
  M: "移动", T: "韧性", SV: "豁免", W: "耐伤", LD: "领导力", OC: "目标控制",
  A: "攻击", BS: "射击技巧", WS: "械斗技巧", S: "力量", AP: "护甲穿透", D: "伤害",
};

// Exact display terms only. IDs, queries and source strings stay in their original form.
const terms: Record<string, string> = {
  "space marines": "星际战士", "astra militarum": "星界军", "imperial agents": "帝国密探",
  "genestealer cults": "基因窃取者教派", necrons: "死灵", aeldari: "艾尔达",
  "adeptus titanicus": "泰坦军团", "titan legions": "泰坦军团", "chaos titan legions": "混沌泰坦军团",
  orks: "兽人", "unaligned forces": "无阵营部队", "grey knights": "灰骑士",
  "t'au empire": "钛帝国", "tau empire": "钛帝国", "leagues of votann": "沃坦联盟",
  "adeptus mechanicus": "机械神教", "thousand sons": "千子", "death guard": "死亡守卫",
  "emperor's children": "皇帝之子", "emperors children": "皇帝之子", "world eaters": "吞世者",
  "chaos knights": "混沌骑士", "chaos daemons": "混沌恶魔", "imperial knights": "帝国骑士",
  tyranids: "泰伦虫族", "adeptus custodes": "禁军", "adepta sororitas": "战斗修女",
  "chaos space marines": "混沌星际战士", drukhari: "黑暗灵族", "unbound adversaries": "无拘敌军",
  "adeptus astartes": "阿斯塔特修会", "heretic astartes": "叛徒阿斯塔特",
  "agents of the imperium": "帝国密探", "legiones daemonica": "恶魔军团", asuryani: "阿苏焉尼",
  "space wolves": "太空野狼", "blood angels": "圣血天使", "dark angels": "暗黑天使",
  "black templars": "黑色圣堂", ultramarines: "极限战士", deathwatch: "死亡守望",
  "imperial fists": "帝国之拳", "iron hands": "钢铁之手", salamanders: "火蜥蜴",
  "raven guard": "暗鸦守卫", "white scars": "白色疤痕", "blood ravens": "血鸦",
  unaligned: "无阵营", harlequins: "丑角", ynnari: "死神军", "plague legions": "瘟疫军团",
  "scintillating legions": "璀璨军团", "legions of excess": "纵欲军团", "blood legions": "鲜血军团",
  characters: "角色", "dedicated transports": "专属运输载具", fortifications: "防御工事", other: "其他",
  infantry: "步兵", character: "角色", "epic hero": "史诗英雄", captain: "连长", imperium: "帝国",
  tacticus: "战术型", vehicle: "载具", chaos: "混沌", grenades: "手雷", smoke: "烟雾", fly: "飞行",
  transport: "运输载具", "shadow legion": "暗影军团", walker: "步行机甲", nurgle: "纳垢",
  titanic: "泰坦级", undivided: "混沌无分", aircraft: "飞行器", tzeentch: "奸奇", khorne: "恐虐",
  psyker: "灵能者", daemon: "恶魔", mounted: "骑乘", damned: "受诅者", monster: "巨兽",
  "great devourer": "大吞噬者", dreadnought: "无畏机甲", battleline: "战线", squadron: "中队",
  "dedicated transport": "专属运输载具", terminator: "终结者", towering: "巍峨", regiment: "团",
  artillery: "炮兵", slaanesh: "色孽", "jump pack": "跳跃背包", "jump packs": "跳跃背包",
  "chaos lord": "混沌领主", fortification: "防御工事", "vanguard invader": "先锋入侵者",
  ravenwing: "鸦翼", deathwing: "死翼", sorcerer: "巫师", skitarii: "护教军", officer: "军官",
  "ordo xenos": "异形审判庭", "speed freeks": "飙车狂", synapse: "突触", "kill team": "杀戮小队",
  summoned: "召唤", "disc of tzeentch": "奸奇飞盘", beast: "野兽", beasts: "野兽", retinue: "随从",
  battlesuit: "战斗服", broadside: "舷炮", platoon: "排", swarm: "虫群", markerlight: "标记光", kroot: "克鲁特",
  "tech-priest": "技术神甫", "land raider": "兰德掠袭者", "chapter master": "战团长",
  "command squad": "指挥小队", chaplain: "牧师", librarian: "智库员", lieutenant: "副官",
  "death company": "死亡连", inquisitor: "审判官", "daemon prince": "恶魔王子",
  "rukkatrukk squigbuggy": "跳跳送餐车", "twin boltgun": "双联爆弹枪", "hand flamer": "手持喷火器",
  "sword brother": "剑卫兄弟", neophytes: "新兵", initiates: "初阶战士",
  "wolf guard headtakers": "狼卫猎首者", "hunting wolves": "猎狼", "tidewall defence platform": "潮墙防御平台",
  slugga: "突突手枪", "runtherd's toolz": "矮精监军的工具", "big shoota": "大突突枪",
  "kannon - frag": "大炮（破片）", "kannon - shell": "大炮（炮弹）", killkannon: "杀戮大炮",
  lobba: "抛射炮", "zzap gun": "电击炮", "crushin' bulk": "碾压车身", "grabbin' klaw": "抓钩爪",
  "wreckin' ball": "破坏球", "guardian spear": "守护长矛", boltgun: "爆弹枪", "gun stock": "枪托",
  "verutum lance": "猎手长枪", "adrathic combi-destructor": "阿德拉斯复合毁灭枪",
  "solarite power gauntlet": "耀日动力拳套", "sentinel blade": "哨戒之刃", flamer: "喷火器",
  "adrathic devastator": "阿德拉斯毁灭炮", "arachnus volley cannon": "阿拉克努斯齐射炮",
  "lastrum bolt cannon": "拉斯特鲁姆爆弹炮", "twin corvae las-pulser": "双联科尔维激光脉冲炮",
  "solarite power lance": "耀日动力长枪", "executioner greatblade": "处刑者巨剑",
  "infernus firepike": "炼狱火矛", "lastrum storm bolter": "拉斯特鲁姆风暴爆弹枪",
  "solarite power talon": "耀日动力爪", "arachnus blaze carronade": "阿拉克努斯烈焰短炮",
  "twin lastrum bolt cannon": "双联拉斯特鲁姆爆弹炮", "twin neutronium cascade projectors": "双联中子级联投射器",
  "armoured hull": "装甲车体", "kinetic destroyer": "动能毁灭者手枪", "tarsus buckler": "塔尔苏斯圆盾",
  frame: "机体", mobile: "机动", phobos: "潜袭型", gravis: "重型", "cult mechanicus": "机械教派",
  "fire warrior": "火战士", crisis: "危机", ghostkeel: "幽灵鳍", riptide: "激流", stealth: "隐形",
  "shield-captain": "盾卫连长", "anathema psykana": "灵能克星", "dawneagle jetbike": "黎明之鹰喷气摩托",
  "beast snagga": "猎兽小子", "warboss": "战争头目", "mega armour": "重型装甲", grots: "矮精",
};

export function hasChinese(text?: string | null): boolean {
  return !!text && /\p{Script=Han}/u.test(text);
}

export function chineseTerm(text: string): string | undefined {
  if (hasChinese(text)) return text;
  const key = text.trim().toLowerCase().replaceAll("’", "'");
  return Object.hasOwn(terms, key) ? terms[key] : undefined;
}

export function unitLabel(unit: { nameEn: string; nameZh: string | null }) {
  return hasChinese(unit.nameZh) ? unit.nameZh! : chineseTerm(unit.nameEn) ?? unit.nameEn;
}

export function localComposition(line: RichText): RichText {
  return line.map(part => part.t === "text" ? {
    ...part,
    s: part.s.replace(/\b[a-z]+(?: [a-z]+)*\b/gi, word => chineseTerm(word) ?? word),
  } : part);
}

export function keywordLabels(text: string, nameEn: string, nameZh: string) {
  const labels: string[] = [];
  let missing = 0;
  for (const word of text.split(/[，,]/).map((w) => w.trim()).filter(Boolean)) {
    const sameUnit = word.toLowerCase() === nameEn.trim().toLowerCase();
    const label = sameUnit && hasChinese(nameZh) ? nameZh : chineseTerm(word);
    if (label) labels.push(label);
    else missing++;
  }
  if (missing) labels.push(`${missing} 项暂无译名`);
  return labels.join("，");
}

export function localKeyword(kw: KeywordRef): KeywordRef {
  if (hasChinese(kw.text) || !kw.base || !hasChinese(kw.nameZh)) return kw;
  if (!kw.text.toUpperCase().startsWith(kw.base.toUpperCase())) return kw;
  const parameter = kw.text.slice(kw.base.length).trim();
  if (parameter && !/^[\dD+\-]+$/i.test(parameter)) return kw;
  return { ...kw, text: kw.nameZh + parameter };
}

// Only summarize the known source-note templates. Keep the complete notice for audit.
export function sourceNotice(source: string): string {
  const notes: string[] = [];
  if (source.includes("Historical price tiers (")) notes.push("所列历史点数已失效。");
  if (source.includes("Official preview ")) notes.push("官方预览资料，尚未核实正式出版的规则。");
  if (source.includes("Darkflame Lance (黑炎光矛): historical profiles only.")) {
    notes.push("黑炎光矛仅有历史属性，现行属性待核实。");
  }
  if (source.includes("Source coverage:")) {
    if (source.includes("Body: fields_only;")) notes.push("仅核实了部分字段，完整兵牌待核实。");
    if (source.includes("Body: newer_full_unavailable;") || source.includes("Body: historical_snapshot;")) {
      notes.push("兵牌正文仅供历史参考，现行规则待核实。");
    }
    notes.push("已公布的点数不能证明兵牌、编制、装备和参赛资格均已核实。来源日期和抓取时间不等于生效日期。");
  }
  if (!notes.length) return "";
  const dates = Array.from(new Set(source.match(/\b\d{4}-\d{2}-\d{2}/g)));
  return notes.join("") + (dates.length ? `相关日期：${dates.join("、")}。` : "");
}

export function localLoadout(text: string, weaponNames: string[]): string {
  // The API replaces singular equipment names in English plural lists, leaving a trailing s.
  const known = new Set(weaponNames.filter(hasChinese));
  return text.replace(/([^：；。]+)s(?=[；。]|$)/g, (whole, item: string) => {
    const name = item.trim().replace(/^\d+\s+/, "");
    return known.has(name) ? item : whole;
  });
}
