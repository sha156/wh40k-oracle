// Reference translations of the English text displayed by EntityCard. A title
// can have multiple rules, and identical rules can have different titles.
type Translation = { name: string; description: string };
const translations = new Map<string, Translation>();

function key(name: string, description: string): string {
  return JSON.stringify([name.trim().replace(/\s+/g, " "), description.trim().replace(/\s+/g, " ")]);
}

function rule(names: Record<string, string>, english: string, description: string) {
  for (const [title, name] of Object.entries(names)) {
    translations.set(key(title, english), { name, description });
  }
}

export function chineseAbility(name: string, description: string): Translation | null {
  const match = translations.get(key(name, description));
  return match ? { ...match } : null;
}

rule(
  { "Unto the Anvil": "奔赴铁砧" },
  "While this model is leading a unit, each time a model in that unit makes a melee attack, you can re-roll the Wound roll.",
  "本模型领导单位时，该单位中的模型每次进行近战攻击，你都可以重掷造伤骰。",
);
rule(
  { "Lord of the Pyroclasts": "火山碎屑之主" },
  "While an enemy unit is within Engagement Range of this model, halve the Objective Control characteristic of models in that enemy unit.",
  "敌方单位处于本模型的接战范围内时，该敌方单位中所有模型的目标控制值（OC）减半。",
);

rule(
  { "One Shot": "单次射击" },
  "The bearer can only shoot with this weapon once per battle.",
  "每场战斗中，持有者只能使用此武器射击一次。",
);
rule(
  { "Daemonic Icon": "恶魔徽记" },
  "Models in the bearer’s unit have a Leadership characteristic of 6+.",
  "持有者所在单位中模型的领导力（Ld）为 6+。",
);
rule(
  { "Instrument of Chaos": "混沌乐器" },
  "Add 1 to Charge rolls made for the bearer’s unit.",
  "持有者所在单位的冲锋掷骰结果 +1。",
);
rule(
  { "Assault Ramp": "突击跳板" },
  "Each time a unit disembarks from this model after it has made a Normal move, that unit is still eligible to declare a charge this turn.",
  "本模型进行标准移动后，从本模型中下车的单位在本回合仍可宣告冲锋。",
);
rule(
  { "SUPREME COMMANDER": "最高指挥官" },
  "If this model is in your army, it must be your Warlord.",
  "如果你的军队中有本模型，则必须由本模型担任军阀。",
);
rule(
  { "SUPREME COMMANDER": "最高指挥官" },
  "If this model is in your army, it must be your WARLORD.",
  "如果你的军队中有本模型，则必须由本模型担任军阀。",
);
rule(
  {
    "Rites of Battle": "战斗之仪",
    "Lord of Chaos": "混沌领主",
    "Watch Master": "守望大师",
    "My Will Be Done": "遵我意志",
    "War Leader": "战争领袖",
    "Sacred Command": "神圣指挥",
  },
  "Once per battle round, one unit from your army with this ability can use it when its unit is targeted with a Stratagem. If it does, reduce the CP cost of that use of that Stratagem by 1CP.",
  "每个战斗轮一次，你军中一个拥有此技能的单位在成为战略技能的目标时，可以使用此技能。若如此，该次战略技能的消耗减少 1CP。",
);
rule(
  { "Aspect Shrine Token": "武道神殿标记" },
  "Once per battle for each Aspect Shrine token this unit has, you can change the result of one Hit roll or one Wound roll made for a model in this unit (excluding CHARACTER models) to an unmodified 6. Designer’s Note: Place an Aspect Shrine token next to the unit for each Aspect Shrine token it has, removing one each time this ability is used.",
  "本单位每拥有一个武道神殿标记，每场战斗就可以使用一次此技能。你可以将本单位中一个模型（角色模型除外）的一次命中骰或造伤骰结果改为未经修正的 6。设计师注：在本单位旁放置与其拥有数量相同的武道神殿标记，每次使用此技能时移除一个。",
);
rule(
  { Fortification: "防御工事" },
  "While an enemy unit is only within Engagement Range of one or more Fortifications from your army: - That unit can still be selected as the target of ranged attacks, but each time such an attack is made, unless it is made with a Pistol, subtract 1 from the Hit roll. - Models in that unit do not need to take Desperate Escape tests due to Falling Back while Battle-shocked, except for those that will move over enemy models when doing so.",
  "当一个敌方单位仅与我军一个或多个防御工事接战时，该单位仍可成为远程攻击的目标。除手枪攻击外，每次此类攻击的命中骰结果 −1。该单位中的模型无需因在战斗震慑状态下撤退而进行绝境逃脱测试，但撤退时将跨越敌方模型的模型除外。",
);
rule(
  { "Vox-caster": "步话机" },
  'Each time you target the bearer’s unit with a Stratagem, roll one D6, adding 1 to the result if there are one or more friendly Officer models within 6": on a 5+, you gain 1CP.',
  "每次你以持有者所在单位为战略技能的目标时，掷一枚 D6。若 6 英寸内有至少一个友方军官模型，掷骰结果 +1。结果为 5+ 时，你获得 1CP。",
);
rule(
  { "Litany of Hate": "憎恨祷言", "Righteous Smiting": "正义惩戒" },
  "While this model is leading a unit, each time a model in that unit makes a melee attack, add 1 to the Wound roll.",
  "本模型领导单位时，该单位中的模型每次进行近战攻击，造伤骰结果 +1。",
);
rule(
  { "Black Rage": "黑色狂怒" },
  'Each time this model makes a melee attack, you can re-roll the Hit roll. While this model’s unit is not within 6" of one or more friendly Blood Angels Character models, or 12" of one or more friendly Chaplain models, it cannot be selected to Fall Back and its Objective Control characteristic is 0.',
  "本模型每次进行近战攻击时，你都可以重掷命中骰。若本模型所在单位的 6 英寸内没有友方圣血天使角色模型，且 12 英寸内没有友方牧师模型，则该单位不能被选中撤退，且其目标控制值（OC）为 0。",
);
rule(
  {
    "Storm Shield": "风暴盾",
    "Astartes Shield": "阿斯塔特盾牌",
    "Shield Generator": "护盾发生器",
    Shimmershield: "微光盾",
    "Brute Shield": "蛮力盾",
    Mistshield: "迷雾盾",
    "Blizzard Shield": "暴雪盾",
    Forceshield: "力场盾",
    "Dispersion Shield": "偏转盾",
    "Endurant Shield": "坚忍盾",
    "Weavefield Crest": "织场冠饰",
  },
  "The bearer has a 4+ invulnerable save.",
  "持有者拥有 4+ 无敌豁免。",
);
rule(
  { "Storm Shield": "风暴盾", Slabshield: "重型板盾" },
  "The bearer has a Wounds characteristic of 4.",
  "持有者的生命值（W）为 4。",
);
rule(
  { "Relic Shield": "圣物盾", "Terminator Storm Shield": "终结者风暴盾", "Storm Shield": "风暴盾" },
  "The bearer has a Wounds characteristic of 6.",
  "持有者的生命值（W）为 6。",
);
rule(
  { "Flip Belt": "翻腾腰带", "Grapnel Launcher": "抓钩发射器" },
  "Each time the bearer’s unit makes a Normal, Advance, Fall Back or Charge move, ignore any vertical distance when determining the total distance the bearer can be moved during that move.",
  "持有者所在单位每次进行标准移动、突进、撤退或冲锋移动时，计算持有者此次可移动的总距离时忽略所有垂直距离。",
);
rule(
  { "Chaos Icon": "混沌圣旗" },
  "Each time the bearer’s unit takes a Leadership test for the Dark Pacts ability, you can re-roll that test.",
  "持有者所在单位每次为黑暗契约技能进行领导力测试时，你都可以重掷该测试。",
);
rule(
  { "Scuttling Walker": "疾行步行机" },
  "Each time this unit makes a Normal, Advance or Fall Back move, it can move through models (excluding TITANIC models) and terrain features. When doing so, it can move within Engagement Range of enemy models, but cannot end that move within Engagement Range of them, and any Desperate Escape test is automatically passed.",
  "本单位每次进行标准移动、突进或撤退时，可以穿过模型（泰坦模型除外）和地形。这样移动时，本单位可以进入敌方模型的接战范围，但不能在其接战范围内结束移动，并且自动通过所有绝境逃脱测试。",
);
rule(
  { "Broad Spectrum Data-tether": "宽频数据链" },
  "Each time you target this unit with a Stratagem, roll one D6: on a 5+, you gain 1CP.",
  "每次你以本单位为战略技能的目标时，掷一枚 D6。结果为 5+ 时，你获得 1CP。",
);
rule(
  { "Simulacrum Imperialis": "帝国圣像" },
  "At the end of your Command phase, for each objective marker you control that has one or more units from your army with this ability within range of it, roll one D6: on a 4+, you gain 1 Miracle dice showing a value equal to that result.",
  "在你的指挥阶段结束时，对你控制的每个目标标记，若其范围内有至少一个拥有此技能的我军单位，则掷一枚 D6。结果为 4+ 时，你获得一枚点数等于该结果的奇迹骰。",
);
rule(
  { "ATTACHED UNIT": "联合单位" },
  "If a Character from your army with the Leader ability can be attached to an Intercessor Squad, it can be attached to this unit instead.",
  "若我军一个拥有领袖技能的角色可以加入仲裁者小队，则该角色也可以改为加入本单位。",
);
rule(
  { "Death to the Alien": "异形当诛" },
  "Each time a model in this unit makes an attack, re-roll a Hit roll of 1. If the target of that attack does not have the IMPERIUM or CHAOS keywords, you can re-roll the Hit roll instead.",
  "本单位中的模型每次进行攻击时，重掷结果为 1 的命中骰。若攻击目标既无帝国关键词也无混沌关键词，你可以改为重掷命中骰。",
);
rule(
  { "Psychic Hood": "灵能兜帽", "Malign Wardings(Psychic)": "恶毒防护（灵能）", "Sanctic Hood": "圣洁兜帽" },
  "While this model is leading a unit, models in that unit have the Feel No Pain 4+ ability against Psychic Attacks.",
  "本模型领导单位时，该单位中的模型对灵能攻击拥有不知疼痛 4+ 技能。",
);
rule(
  { "Master Vox": "主通讯器" },
  'Each time the OFFICER in the bearer’s unit issues an Order, it can issue it to an eligible unit up to 24" away.',
  "持有者所在单位中的军官每次下达命令时，可以向最远 24 英寸内符合条件的单位下达该命令。",
);
rule(
  { "Sanguinary Banner": "圣血旗帜", "Regimental Standard": "团旗", "Ancient’s Banner": "旗手战旗", Vexilla: "军旗" },
  "Add 1 to the Objective Control characteristic of models in the bearer’s unit.",
  "持有者所在单位中模型的目标控制值（OC）+1。",
);
rule(
  { ORDERS: "命令" },
  "This unit’s OFFICER can issue 1 Order to a Regiment unit.",
  "本单位中的军官可以向一个团属单位下达 1 道命令。",
);
rule(
  {
    "Duty Eternal": "永恒职责",
    Necrodermis: "死灵皮肤",
    "Armoured Resilience": "坚韧装甲",
    "Stimulated by Pain": "痛苦激励",
    "Guardian Eternal": "永恒守卫",
  },
  "Each time an attack is allocated to this model, subtract 1 from the Damage characteristic of that attack.",
  "每次将攻击分配给本模型时，该次攻击的伤害值（D）−1。",
);
rule(
  {
    "FORCE OF UNTAMED DESTRUCTION": "狂野毁灭之力",
    "PATH OF DAMNATION": "诅咒之路",
    "ENSLAVED STAR GOD": "受奴役的星神",
    "HUNTER ORGANISM": "猎手生物",
  },
  "This model cannot be your WARLORD.",
  "本模型不能担任你的军阀。",
);
rule(
  { "Weapon Support System": "武器支援系统" },
  "Each time the bearer makes a ranged attack, you can ignore any or all modifiers to the Hit roll.",
  "持有者每次进行远程攻击时，你可以忽略命中骰的任意或全部修正。",
);
rule(
  {
    "Astartes Banner": "阿斯塔特旗帜",
    "Meet Your Quota!": "完成配额！",
    "Unclean Icon": "不洁徽记",
    "Seekers of Divine Arcana": "神秘奥义探求者",
    "Unflinching Determination": "坚定决心",
  },
  "While this model is leading a unit, add 1 to the Objective Control characteristic of models in that unit.",
  "本模型领导单位时，该单位中模型的目标控制值（OC）+1。",
);
rule(
  { "Teleport Homer": "传送信标" },
  'At the start of the battle, you can set up one Teleport Homer token for this unit anywhere on the battlefield that is not in your opponent’s deployment zone. If you do, once per battle, you can target this unit with the Rapid Ingress Stratagem for 0CP, but when resolving that Stratagem, you must set this unit up within 3" horizontally of that token and not within 9" horizontally of any enemy models. That token is then removed.',
  "战斗开始时，你可以在战场上对手部署区以外的任意位置为本单位放置一个传送信标标记。若如此，每场战斗一次，你可以花费 0CP 对本单位使用快速介入战略技能。结算时，你必须将本单位部署在距该标记水平距离 3 英寸以内，且距所有敌方模型水平距离超过 9 英寸的位置。随后移除该标记。",
);
rule(
  { "Support Weapon": "支援武器" },
  "Each time an attack targets this model’s unit, if that unit contains one or more other models, until that attack is resolved, this model has a Toughness characteristic of 3.",
  "每次攻击以本模型所在单位为目标时，若该单位中还有至少一个其他模型，则本模型的坚韧值（T）为 3，直到该次攻击结算完毕。",
);
rule(
  { "SUPPORT ARTILLERY": "支援火炮" },
  "At the start of the Declare Battle Formations step, this model can join one Guardian Defenders unit from your army (a unit cannot have more than one Support Weapon model joined to it). This model then counts as part of that GUARDIANS unit for the rest of the battle, and that unit’s Starting Strength is increased accordingly. This model, and any unit it is joined to, cannot embark within a Transport.",
  "在宣告战斗编队步骤开始时，本模型可以加入我军一个卫戍守护者单位（每个单位最多可有一个支援武器模型加入）。本场战斗余下时间内，本模型视为该守护者单位的一部分，该单位的初始兵力相应增加。本模型及其加入的单位均不能搭乘运输载具。",
);
rule(
  { "TRAVELLING PLAYERS": "巡演艺人" },
  "Unless otherwise stated, you cannot include more than one of this model in your army.",
  "除非另有说明，你的军队中最多只能包含一个此模型。",
);
rule(
  { "Collar of Khorne": "恐虐项圈" },
  "The bearer has the Feel No Pain 3+ ability against Psychic Attacks.",
  "持有者对灵能攻击拥有不知疼痛 3+ 技能。",
);
rule(
  { "Self Repair": "自行修理", "Grot Riggers": "屁精维修工" },
  "At the start of your Command phase, this model regains 1 lost wound.",
  "在你的指挥阶段开始时，本模型恢复 1 点已损失的生命值。",
);
rule(
  { "Self Repair": "自行修理" },
  "At the end of your Command phase, this model regains 1 lost wound.",
  "在你的指挥阶段结束时，本模型恢复 1 点已损失的生命值。",
);
rule(
  { "Devoted to Destruction": "献身毁灭", "Froth-spattered Frenzy": "狂沫四溅" },
  "If this model is equipped with two melee weapons in addition to its close combat weapon, add 2 to the Attacks characteristic of those two weapons.",
  "若本模型除近身格斗武器外还装备了两件近战武器，则这两件武器的攻击次数（A）各 +2。",
);
rule(
  { "More Dakka": "更多哒咔" },
  "While this model is leading a unit, each time a model in that unit makes a ranged attack, re-roll a Hit roll of 1.",
  "本模型领导单位时，该单位中的模型每次进行远程攻击，都要重掷结果为 1 的命中骰。",
);
rule(
  { "Resurrection Orb": "复活法球" },
  "Once per battle, while the bearer is leading a unit, at the end of any phase, it can resurrect that unit if it is on the battlefield. When you do, that unit’s Reanimation Protocols are activated, reanimating D6 wounds rather than D3 when doing so. You cannot resurrect more than one unit per turn.",
  "每场战斗一次，持有者领导单位时，若该单位在战场上，持有者可以在任意阶段结束时复活该单位。此时启动该单位的重生协议，将重生的生命值从 D3 改为 D6。每回合你最多只能复活一个单位。",
);
rule(
  { "Feeder Tendrils": "吸食触须", "Trophy Taker": "战利品收集者" },
  "Each time this model destroys an enemy CHARACTER model, you gain 1CP.",
  "本模型每消灭一个敌方角色模型，你就获得 1CP。",
);
rule(
  { "Chaff Launcher": "箔条发射器", "Smoke Launcher": "烟雾发射器", "Infernum Halo-launcher": "炼狱光环发射器" },
  "The bearer has the SMOKE keyword.",
  "持有者拥有烟雾关键词。",
);
rule(
  { "Command Uplink": "指挥上行链路", "Enhanced data-tether": "增强数据链" },
  "Each time you select the bearer’s unit as the target of a Stratagem, roll one D6: on a 5+, you gain 1CP.",
  "每次你选取持有者所在单位为战略技能的目标时，掷一枚 D6。结果为 5+ 时，你获得 1CP。",
);
rule(
  { Cherub: "智天使" },
  "Once per battle, after this unit has performed an Act of Faith, you gain 1 Miracle dice. Designer’s Note: Place a Cherub token next to the unit, removing it once this ability has been used.",
  "每场战斗一次，本单位完成一次信仰之举后，你获得一枚奇迹骰。设计师注：在本单位旁放置一个智天使标记，使用此技能后移除该标记。",
);
rule(
  { "Authority of the Inquisition": "审判庭权威" },
  "While this model is leading a unit, it can embark within any TRANSPORT that its Bodyguard unit can embark within.",
  "本模型领导单位时，可以搭乘其护卫单位能够搭乘的任何运输载具。",
);
rule(
  { "Cult Icon": "教派圣像" },
  "In your Command phase, you can return up to D3 destroyed models to the bearer’s unit. If the bearer’s unit is within range of an objective marker you control, you can return up to 3 destroyed models to that unit instead. This ability cannot be used to return destroyed Character models in Attached units and any [ONE SHOT] weapons equipped by returned models that were shot before they were destroyed are still considered to have been shot.",
  "在你的指挥阶段，你可以将至多 D3 个已被消灭的模型返还至持有者所在单位。若该单位处于你控制的目标标记范围内，则可以改为返还至多 3 个已被消灭的模型。此技能不能返还联合单位中已被消灭的角色模型。返还模型装备的【单次射击】武器若在模型被消灭前已射击过，仍视为已射击过。",
);
rule(
  { "SHADOW ASSIGNMENT": "暗影任务" },
  "This model cannot be selected to be your WARLORD. If your army faction is AGENTS OF THE IMPERIUM, then during the Declare Battle Formations step, you can replace this model with a different OFFICIO ASSASSINORUM model, provided the total points value of the new model does not exceed the points value of the model it replaced. Your army cannot include duplicates of the same model (i.e. after replacing a model with this rule, your army cannot have more than 1 VINDICARE ASSASSIN, it cannot have more than 1 CUlExUS ASSASSIN, it cannot have more than 1 EvERSOR ASSASSIN and it cannot have more than 1 CAllIDUS ASSASSIN).",
  "本模型不能被选为军阀。若你的军队阵营为帝国密探，则在宣告战斗编队步骤中，你可以用另一个不同的刺客庭模型替换本模型，新模型的总分值不得超过被替换模型的分值。军中不能包含重复模型，即替换后文迪卡刺客、丘里克斯刺客、艾弗森刺客和卡里杜斯刺客各自最多只能有一个。",
);
rule(
  {
    "Surgical Precision": "精准打击",
    "Tactical Precision": "战术精准",
    "Tactical Instinct": "战术本能",
    "Galvanic Field": "电流场",
    "Empyric Guidance (Psychic)": "亚空间指引（灵能）",
    "Fury of the Righteous": "正义之怒",
    Perfectionists: "完美主义者",
    "Kindred Hero": "氏族英雄",
  },
  "While this model is leading a unit, weapons equipped by models in that unit have the [LETHAL HITS] ability.",
  "本模型领导单位时，该单位中模型装备的武器拥有【致命一击】技能。",
);
rule(
  {
    "Reinforced Cover": "加固掩体",
    "Diseased Cover": "疫病掩体",
    Cover: "掩体",
    "Malign Cover": "邪恶掩体",
    "Ramshackle Cover": "简陋掩体",
    "Ancient Cover": "古老掩体",
    "Tidewall Cover": "潮墙掩体",
  },
  "Each time a ranged attack is allocated to a model, if that model is not fully visible to every model in the attacking unit because of this FORTIFICATION, that model has the Benefit of Cover against that attack.",
  "每次将远程攻击分配给一个模型时，若因本防御工事的遮挡，攻击单位中至少有一个模型无法完整看见该模型，则该模型对这次攻击获得掩体加成。",
);
rule(
  {
    "Berserk Charge": "狂暴冲锋",
    Murderlust: "杀戮欲望",
    "Bounding Leap": "纵身飞跃",
    "Endless Suffering": "无尽苦难",
    "To Slake its Rage": "平息怒火",
    "Swift and Deadly": "迅捷致命",
  },
  "This unit is eligible to declare a charge in a turn in which it Advanced.",
  "本单位在进行过突进的回合仍可宣告冲锋。",
);
rule(
  {
    "Lost to Fury": "陷入狂怒",
    "Storm of Blades": "刀刃风暴",
    "War Hymns": "战争赞歌",
    "Keep Counting!": "继续计数！",
    "Ritual Butchery": "屠戮仪式",
    "Holy Hatred": "神圣憎恨",
  },
  "While this model is leading a unit, melee weapons equipped by models in that unit have the [SUSTAINED HITS 1] ability.",
  "本模型领导单位时，该单位中模型装备的近战武器拥有【连击1】技能。",
);
rule(
  {
    "Rites of Tempering": "淬炼之仪",
    "Sanguinary Priest": "圣血祭司",
    "Dok’s Toolz": "大夫的工具",
    "Rites of Reanimation": "重生之仪",
    "Failure Is Not an Option": "不容失败",
    "Medicus Ministorum": "国教医师",
  },
  "While this model is leading a unit, models in that unit have the Feel No Pain 5+ ability.",
  "本模型领导单位时，该单位中的模型拥有不知疼痛 5+ 技能。",
);
rule(
  {
    "Shock Troops": "突击部队",
    "For the Dark Gods": "为了黑暗诸神",
    "Get Da Good Bitz": "抢到好东西",
    Fieldcraft: "野战技巧",
    "Objective Scouted": "目标侦察完毕",
    "Defenders of the Faith": "信仰捍卫者",
    "A Plan Generations in the Making": "世代筹划",
  },
  "At the end of your Command phase, if this unit is within range of an objective marker you control, that objective marker remains under your control, even if you have no models within range of it, until your opponent controls it at the start or end of any turn.",
  "在你的指挥阶段结束时，若本单位处于你控制的目标标记范围内，即使之后该标记范围内没有你的模型，你仍控制该标记，直到对手在任意回合开始或结束时控制它。",
);
rule(
  {
    Stormblades: "风暴之刃",
    "Infected Outbreak": "感染暴发",
    "Objective Ravaged": "劫掠目标",
    "Sanctifying Ritual (Psychic)": "圣化仪式（灵能）",
    "Cruel Enforcers": "残酷执行者",
    "Objective Defiled": "亵渎目标",
  },
  "At the end of your Command phase, if this unit is within range of an objective marker you control, that objective marker remains under your control until your opponent’s Level of Control over that objective marker is greater than yours at the end of a phase.",
  "在你的指挥阶段结束时，若本单位处于你控制的目标标记范围内，你将持续控制该标记，直到某个阶段结束时对手对该标记的控制水平高于你。",
);
rule(
  {
    "Masterful Tactician": "战术大师",
    "Ancient Tactician": "古老战术家",
    "Diviner of Futures": "未来占卜者",
    "The Lord Solar": "太阳领主",
    "Grand Strategist": "大谋略家",
    "Hive Commander": "虫巢指挥官",
  },
  "At the start of your Command phase, if this model is on the battlefield, you gain 1CP.",
  "在你的指挥阶段开始时，若本模型在战场上，你获得 1CP。",
);
rule(
  {
    Gargantuan: "庞然大物",
    "Stompin’ Forward": "大步向前",
    "Titanic Walker": "泰坦步行机",
    "Stalking Forward": "阔步前行",
    "Heavy Walker": "重型步行机",
    "Super-heavy Walker": "超重型步行机",
  },
  'Each time this model makes a Normal, Advance or Fall Back move, it can move over models (excluding TITANIC models) and terrain features that are 4" or less in height as if they were not there.',
  "本模型每次进行标准移动、突进或撤退时，可以视模型（泰坦模型除外）和高度不超过 4 英寸的地形为不存在，直接从其上方越过。",
);
