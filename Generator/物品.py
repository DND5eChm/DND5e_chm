# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 统一魔法物品速查生成器

整合原「魔法物品速查生成器 .py」与「第三方魔法物品速查生成器.py」，
支持三种运行模式（仅原有 / 仅第三方 / 同时生成），并输出按来源统计报告。

规则说明：
- 跨来源同名重印（相同 item_id、不同来源）与法术表一致：同时保留新旧版本，最新来源为现行版，旧版标记 class="legacy" 并在表尾归档。
- 补充关系白名单（legacy_exempt）：同名但属于补充/并列关系的条目（如魔兽世界的异能塑像与城主指南24的异能塑像），
  白名单内的来源各自独立成组、均作为现行版保留，不标记 legacy、不归档表尾。
- 同来源内出现重复 item_id 时按后出现者覆盖，并在报告中显式告警。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
import os
import re
import sys
from typing import Callable

from bs4 import BeautifulSoup

from 文件遍历 import walk_through_files
from 速查生成公共库 import (
    DuplicateWarning,
    GeneratorReport,
    SourceStat,
    build_mode_arg_parser,
    format_generator_report,
    normalize_mode,
    prompt_mode_interactive,
    render_big_template,
    resolve_chm_path,
    sort_sources_for_report,
)


# ============================================================
# 运行开关（脚本内直接改 True / False）
# ============================================================

# 静默模式：True = 只输出统计报告，不逐条打印解析过程（默认，直接运行脚本也静默）
#           False = 打印逐条解析过程
# 命令行 -q/--quiet 仍可强制静默；此开关为 True 时无论命令行如何都静默。
QUIET: bool = True


# ============================================================
# 基础常量
# ============================================================

CATEGORY_LIST: list[str] = [
    "护甲", "武器", "戒指", "权杖", "卷轴", "法杖", "魔杖", "药水", "奇物",
]

RARITY_OPTIONS_OFFICIAL: list[tuple[str, str]] = [
    ("普通", "普通"), ("非普", "非普通"), ("珍稀", "珍稀"),
    ("极珍", "极珍稀"), ("传说", "传说"), ("神器", "神器"),
    ("多种", "多种稀有度"),
]
RARITY_OPTIONS_THIRD: list[tuple[str, str]] = RARITY_OPTIONS_OFFICIAL + [("其它", "其他")]

CATEGORY_OPTIONS_OFFICIAL: list[str] = [
    "护甲", "药水", "戒指", "权杖", "卷轴", "法杖", "魔杖", "武器", "奇物",
]
CATEGORY_OPTIONS_THIRD: list[str] = CATEGORY_OPTIONS_OFFICIAL + ["其他"]


# ============================================================
# 原有魔法物品速查（官方/扩展）配置
# ============================================================

OFFICIAL_ITEM_FILES: list[str] = [
    "城主指南2024/7.宝藏/魔法物品详述",
    "荒洲探险家指南/荒洲宝藏",
    "被遗忘的国度/耐瑟瑞尔/魔法物品",
    "被遗忘的国度/费伦冒险/第八章：魔法物品.htm",
    "被遗忘的国度/费伦英雄/第六章/红袍巫师.htm",
    "艾伯伦：奇械锻炉/附录A：魔法物品.htm",
    "艾伯伦：从终末战争中崛起/第五章",
    "启封奥秘/第五章",
    "DNDBeyond/错位怪物2/魔法物品.htm",
    "魔兽世界/第三章/魔法物品",
]

OFFICIAL_SOURCE_TAG: dict[str, str] = {
    "城主指南2024": "DMG24",
    "启封奥秘": "AU",
    "艾伯伦：从终末战争中崛起": "ERLW",
    "荒洲探险家指南": "EGW",
    "费伦英雄": "FR",
    "费伦冒险": "FR",
    "耐瑟瑞尔": "NF",
    "艾伯伦：奇械锻炉": "EFA",
    "魔兽世界": "WOW",
    "错位怪物2": "错位2",
}

OFFICIAL_SOURCE_DATE: dict[str, date] = {
    "ERLW": date(2019, 11, 19),
    "EGW": date(2020, 3, 17),
    "DMG24": date(2024, 11, 12),
    "FR": date(2025, 11, 11),
    "NF": date(2025, 11, 11),
    "EFA": date(2025, 12, 19),
    "AU": date(2026, 9, 3),
    "WOW": date(2026, 11, 3),
    "错位2": date(2026, 12, 1),
}

OFFICIAL_RARITY_TAG_MAP: dict[str, str] = {
    "非普通": "非普",
    "极珍稀": "极珍",
    "多种稀有度": "多种",
}

OFFICIAL_SUBTYPE_MAP: dict[str, list[str]] = {
    "任意中甲或重甲，兽皮甲除外": ["链甲衫", "鳞甲", "半身板甲", "重甲"],
    "任意简易或军用": ["简易武器", "军用武器"],
    "任意简易武器或军用武器": ["简易武器", "军用武器"],
    "任意弹药或近战武器": ["弹药", "近战武器"],
    "具有弹药词条的任意简易或军用": ["具有弹药词条的任意简易或军用"],
    "具有投掷词条的任意简易或军用": ["具有投掷词条的任意简易或军用"],
    "任意单手近战武器": ["单手近战武器"],
    "任意剑": ["长柄刀", "巨剑", "长剑", "刺剑", "弯刀", "短剑"],
    "任意护甲": ["轻甲", "中甲", "重甲"],
    "任意武器": ["简易武器", "军用武器"],
}

OFFICIAL_ATTUNEMENT_MAP: dict[str, list[str]] = {
    "缺失手或臂的生物": ["缺失手", "缺失臂"],
    "缺失手、臂或腿的生物": ["缺失手", "缺失臂", "缺失腿"],
    "缺失一眼的生物": ["缺失一眼"],
}

OFFICIAL_SUBTYPE_WHITELIST: frozenset[str] = frozenset(
    """
短棒 匕首 巨棒 手斧 标枪 轻锤 硬头锤 长棍 镰刀 矛
飞镖 轻弩 短弓 投石索
战斧 链枷 长柄刀 巨斧 巨剑 戟 骑枪 长剑 巨锤 钉头锤 长矛 刺剑 弯刀 短剑 三叉戟 战镐 战锤 鞭
吹箭筒 手弩 重弩 长弓 火铳 手铳
军用武器 中甲 半身板甲 弹药 板甲 盾牌 简易武器 轻甲 近战武器 重甲 链甲 链甲衫 镶钉皮甲 鳞甲 皮甲
具有弹药词条的任意简易或军用 具有投掷词条的任意简易或军用 单手近战武器
""".split()
)

OFFICIAL_ATTUNEMENT_WHITELIST: frozenset[str] = frozenset(
    """
吟游诗人 牧师 德鲁伊 圣武士 游侠
术士 法师 魔契师 奇械师
野蛮人 武僧 战士 游荡者 施法者 矮人 战俑 类人生物
持有守御龙纹的生物 持有抄录龙纹的生物 持有探寻龙纹的生物
武器选择的生物 与矮人腰带维持同调的生物 其创造者
缺失一眼 缺失手 缺失腿 缺失臂
""".split()
)


# ============================================================
# 第三方魔法物品速查（合作方）配置
# ============================================================

THIRD_ITEM_FILES: list[str] = [
    "第三方/德拉肯海姆/附录D",
    "第三方/谦卑林/魔法物品.htm",
    "第三方/狮鹫的鞍中珍宝Ⅱ/魔法物品",
    "第三方/德城怪物/附录E",
    "第三方/歪曲之月/附录B",
    "第三方/憎恶魔窟/冒险工具书/魔法物品",
    "第三方/惊奇单次冒险/魔法物品.htm",
    "第三方/拳斗士/魔法物品.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包1/魔法物品.htm",
    "第三方/斯坦哈德的诡怖猎杀指南/魔法物品.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包2/魔法物品.htm",
    "第三方/人人死/附录A：魔法道具.htm",
    "第三方/吸血鬼：避世潜藏/新装备.htm",
    "第三方/魔战士/附录C：魔法物品.htm",
    
]

THIRD_SOURCE_TAG: dict[str, str] = {
    "德拉肯海姆": "德城",
    "谦卑林": "谦卑林战役",
    "狮鹫的鞍中珍宝Ⅱ": "狮鹫Ⅱ",
    "德城怪物": "德城怪物",
    "玩家包1": "尖塔Ⅰ",
    "玩家包2": "尖塔Ⅱ",
    "歪曲之月": "歪月",
    "憎恶魔窟": "魔窟",
    "惊奇单次冒险": "惊奇一发",
    "拳斗士": "拳斗士",
    "人人死": "人人死",
    "斯坦哈德的诡怖猎杀指南": "斯坦哈德",
    "吸血鬼：避世潜藏": "吸血鬼",
    "魔战士": "魔战士",
}

THIRD_RARITY_TAG_MAP: dict[str, str] = {
    "非普通": "非普",
    "极珍稀": "极珍",
    "多种稀有度": "多种",
    "独特": "其它",
}

THIRD_EXTRA_CATEGORY_MAP: tuple[str, ...] = (
    "诡变兵器", "诡怖刻痕", "弹药", "大型物件", "乐器",
)

THIRD_SUBTYPE_MAP: dict[str, list[str]] = {
    "任意中甲或重甲，兽皮甲除外": ["链甲衫", "鳞甲", "半身板甲", "重甲"],
    "任意简易或军用": ["简易武器", "军用武器"],
    "任意简易武器或军用武器": ["简易武器", "军用武器"],
    "任意弹药或近战武器": ["弹药", "近战武器"],
    "任意剑": ["长柄刀", "巨剑", "长剑", "刺剑", "弯刀", "短剑"],
    "任意弓": ["长弓", "短弓"],
    "任意弩": ["手弩", "轻弩", "重弩"],
    "任意弓或弩": ["长弓", "短弓", "手弩", "轻弩", "重弩"],
    "任意斧": ["战斧", "巨斧", "戟", "手斧"],
    "箭或弩矢": ["箭矢", "弩矢"],
    "战斧、喇叭铳与镰刀": ["战斧、喇叭铳与镰刀"],
    "巨锤与巨镰": ["巨锤与巨镰"],
    "加农炮与巨锤": ["加农炮与巨锤"],
    "特殊": ["特殊"],
    "锯肉刀与鞭": ["锯肉刀与鞭"],
    "巨剑与长剑": ["巨剑与长剑"],
}

THIRD_ATTUNEMENT_MAP: dict[str, list[str]] = {
    "缺失手或臂的生物": ["缺失手", "缺失臂"],
    "缺失手、臂或腿的生物": ["缺失手", "缺失臂", "缺失腿"],
    "缺失眼的生物": ["缺失眼"],
}

THIRD_SUBTYPE_WHITELIST: frozenset[str] = frozenset(
    """
短棒 匕首 巨棒 手斧 标枪 轻锤 硬头锤 长棍 镰刀 矛
飞镖 轻弩 短弓 投石索
战斧 链枷 长柄刀 巨斧 巨剑 戟 骑枪 长剑 巨锤 钉头锤 长矛 刺剑 弯刀 短剑 三叉戟 战镐 战锤 鞭
吹箭筒 手弩 重弩 长弓 火铳 手铳
手爪 指虎 拳刺 枪械子弹
简易武器 军用武器 弹药 盾牌 近战武器
轻甲 中甲 重甲 皮甲 链甲 胸甲 链甲衫 镶钉皮甲 鳞甲 兽皮甲 半身板甲 板条甲 板甲
金属军用武器
匕首与短剑 链甲衫与半身板甲
坐骑用重甲
护甲 武器 竖琴 里拉琴
箭矢 弩矢
没有特殊和双手词条的近战武器 造成钝击伤害的近战武器
中甲（兽皮甲除外）
多种
""".split()
)

THIRD_ATTUNEMENT_WHITELIST: frozenset[str] = frozenset(
    """
吟游诗人 牧师 德鲁伊 圣武士 游侠
术士 法师 魔契师 奇械师 拳斗士
野蛮人 武僧 战士 游荡者 施法者
武器选择的生物 与矮人腰带维持同调的生物 斧认定有价值的生物
半精灵 妖精 小型类人 精灵 矮人
中立阵营的生物 善良阵营的施法者 善良阵营的生物
感知13+的生物 敏捷17+的生物 智力17+的生物 力量15+的生物
缺失眼 缺失手 缺失腿 缺失臂 
善良阵营的龙裔 中立阵营的龙裔 邪恶阵营的龙裔 非守序阵营的龙裔
""".split()
)


# ============================================================
# 补充关系白名单（豁免 legacy 归档）
# ============================================================

# 同名但并非重印、而是补充/并列关系的魔法物品：白名单内的来源均保留为现行版，
# 不标记 class="legacy"，也不归档到表尾。与法术.py 的 legacy_exempt 写法一致：
#   "item_id@source_tag"  精确匹配某来源（推荐）
#   "item_id"             该 ID 在所有来源均豁免
# value 为说明用组名，仅用于分组标识。
OFFICIAL_ITEM_LEGACY_EXEMPT: dict[str, str] = {
    "Figurine_of_Wondrous_Power@DMG24": "异能塑像_城主指南2024",
    "Figurine_of_Wondrous_Power@WOW": "异能塑像_魔兽世界",
}

THIRD_ITEM_LEGACY_EXEMPT: dict[str, str] = {}


# ============================================================
# Profile 定义
# ============================================================

@dataclass(frozen=True)
class MagicItemProfile:
    key: str
    display_name: str
    item_files: list[str]
    source_tag: dict[str, str]
    source_date: dict[str, date]
    legacy_mode: str  # "source_date" 或 "parse_order"
    source_resolver: str  # "official" 或 "third_party"
    template_path: str
    output_path: str
    rarity_pattern: str
    default_rarity: str
    rarity_tag_map: dict[str, str]
    subtype_map: dict[str, list[str]]
    attunement_map: dict[str, list[str]]
    subtype_whitelist: frozenset[str]
    attunement_whitelist: frozenset[str]
    strip_plus_bonus: bool
    extra_category_map: tuple[str, ...]
    page_title: str
    header_title: str
    rarity_options: list[tuple[str, str]]
    category_values: list[str]
    legacy_exempt: dict[str, str] = field(default_factory=dict)


OFFICIAL_PROFILE = MagicItemProfile(
    key="official",
    display_name="原有魔法物品速查（官方/扩展）",
    item_files=OFFICIAL_ITEM_FILES,
    source_tag=OFFICIAL_SOURCE_TAG,
    source_date=OFFICIAL_SOURCE_DATE,
    legacy_mode="source_date",
    source_resolver="official",
    template_path="../空白页模板/道具大速查模板.htm",
    output_path="../速查/5E万器大全.htm",
    rarity_pattern=r"(多种稀有度|非普通|极珍稀|珍稀|传说|神器|普通)",
    default_rarity="普通",
    rarity_tag_map=OFFICIAL_RARITY_TAG_MAP,
    subtype_map=OFFICIAL_SUBTYPE_MAP,
    attunement_map=OFFICIAL_ATTUNEMENT_MAP,
    subtype_whitelist=OFFICIAL_SUBTYPE_WHITELIST,
    attunement_whitelist=OFFICIAL_ATTUNEMENT_WHITELIST,
    strip_plus_bonus=False,
    extra_category_map=(),
    page_title="万器大典速查表",
    header_title="Bahamut's All Treasure Trove",
    rarity_options=RARITY_OPTIONS_OFFICIAL,
    category_values=CATEGORY_OPTIONS_OFFICIAL,
    legacy_exempt=OFFICIAL_ITEM_LEGACY_EXEMPT,
)

THIRD_PROFILE = MagicItemProfile(
    key="third",
    display_name="第三方魔法物品速查（合作方）",
    item_files=THIRD_ITEM_FILES,
    source_tag=THIRD_SOURCE_TAG,
    source_date={},
    legacy_mode="parse_order",
    source_resolver="third_party",
    template_path="../空白页模板/道具大速查模板.htm",
    output_path="../速查/合作万器大全.htm",
    rarity_pattern=r"(多种稀有度|非普通|极珍稀|珍稀|传说|神器|普通|独特)",
    default_rarity="其它",
    rarity_tag_map=THIRD_RARITY_TAG_MAP,
    subtype_map=THIRD_SUBTYPE_MAP,
    attunement_map=THIRD_ATTUNEMENT_MAP,
    subtype_whitelist=THIRD_SUBTYPE_WHITELIST,
    attunement_whitelist=THIRD_ATTUNEMENT_WHITELIST,
    strip_plus_bonus=True,
    extra_category_map=THIRD_EXTRA_CATEGORY_MAP,
    page_title="合作万器速查表",
    header_title="Bahamut's Otherworldly Treasure Trove",
    rarity_options=RARITY_OPTIONS_THIRD,
    category_values=CATEGORY_OPTIONS_THIRD,
    legacy_exempt=THIRD_ITEM_LEGACY_EXEMPT,
)


# ============================================================
# 辅助函数与核心解析器
# ============================================================

def clean_text(t: str) -> str:
    return t.replace("\u3000", " ").replace("\xa0", " ").strip()


def split_multi(text: str) -> list[str]:
    return [t.strip() for t in re.split(r"[，,、/或]", text) if t.strip()]


def normalize_subtypes(text: str, subtype_map: dict[str, list[str]]) -> list[str]:
    if not text:
        return []
    text = clean_text(text)
    if text in subtype_map:
        return list(subtype_map[text])

    result: list[str] = []
    for p in split_multi(text):
        p = p.replace("任意", "").strip()
        if p:
            result.append(p)
    return result


def normalize_attunement(text: str, attunement_map: dict[str, list[str]]) -> list[str]:
    if not text:
        return []
    text = clean_text(text)
    text = text.replace("需", "").strip("（） ")
    text = re.sub(r"同调$", "", text)

    if text in attunement_map:
        return list(attunement_map[text])

    for k, v in attunement_map.items():
        if k in text:
            return list(v)

    return [p.strip() for p in re.split(r"[，,、/或]|或是", text) if p.strip()]


def resolve_source(chm_path: str, profile: MagicItemProfile) -> str:
    parts = chm_path.split("/")
    if profile.source_resolver == "official":
        book = parts[0]
        if book in ("被遗忘的国度", "DNDBeyond") and len(parts) > 1:
            book = parts[1]
        return profile.source_tag.get(book, book)

    book = parts[1] if len(parts) > 1 else parts[0]
    if book == "瓦尔达的秘密尖塔" and len(parts) > 2:
        book = parts[2]
    return profile.source_tag.get(book, book)


class MagicItem:
    def __init__(
        self,
        content: str,
        chm_path: str = "",
        source: str = "未知",
        order: int = 0,
        profile: MagicItemProfile = OFFICIAL_PROFILE,
        unmapped_subtypes: set[str] | None = None,
        unmapped_attunement: set[str] | None = None,
    ) -> None:
        self.name = ""
        self.name_en = ""
        self.item_id = ""
        self.parse_order = order
        self.source_date = profile.source_date.get(source, date.max)
        self.legacy = False

        self.category = "其他"
        self.display_category = "其他"
        self.rarity = profile.default_rarity
        self.rarity_tag = profile.default_rarity

        self.attunement = "否"
        self.attune_conditions: list[str] = []
        self.subtypes: list[str] = []

        self.source = source
        self.chm_path = chm_path

        soup = BeautifulSoup(content, "html.parser")
        h6 = soup.find("h6")
        self.item_id = h6["id"].strip()

        title = h6.get_text(strip=True)
        parts = title.split(" ", 1)
        self.name = parts[0]
        self.name_en = parts[1] if len(parts) > 1 else ""

        p = soup.find("p")
        style_tag = p.find(["em", "i"])
        subline = style_tag.get_text(" ", strip=True) if style_tag else p.get_text(" ", strip=True)
        subline = clean_text(re.sub(r"\s+", " ", subline))

        if profile.strip_plus_bonus:
            subline = re.sub(r"\(\+\d+\)", "", subline)
            subline = re.sub(r"（\+\d+）", "", subline)

        # 稀有度
        rarities = list(dict.fromkeys(re.findall(profile.rarity_pattern, subline)))
        if len(rarities) >= 2:
            self.rarity = "多种稀有度"
        elif len(rarities) == 1:
            self.rarity = rarities[0]
        else:
            self.rarity = profile.default_rarity
        self.rarity_tag = profile.rarity_tag_map.get(self.rarity, self.rarity)

        # 类别与子类别
        for c in CATEGORY_LIST:
            if c in subline:
                self.category = c
                self.display_category = c
                match = re.search(rf"{c}（([^）]+)）", subline)
                if match:
                    for s in normalize_subtypes(match.group(1), profile.subtype_map):
                        if s not in self.subtypes:
                            self.subtypes.append(s)
                        if unmapped_subtypes is not None and s not in profile.subtype_whitelist:
                            unmapped_subtypes.add(s)
                break

        # 第三方扩展显示分类及兜底子类别（保留与原第三方脚本完全一致的行为）
        for ext in profile.extra_category_map:
            if ext in subline:
                self.display_category = ext
                break
            m2 = re.search(r"（([^（）]+)）", subline)
            if m2:
                raw2 = m2.group(1)
                if "同调" not in raw2:
                    for s in normalize_subtypes(raw2, profile.subtype_map):
                        if s not in self.subtypes:
                            self.subtypes.append(s)
                        if unmapped_subtypes is not None and s not in profile.subtype_whitelist:
                            unmapped_subtypes.add(s)

        # 同调
        m = re.search(r"（需(.*?)同调）", subline)
        if m:
            raw = clean_text(m.group(1))
            self.attunement = "是"
            if raw.strip():
                self.attunement = "特殊"
                for cond in normalize_attunement(raw, profile.attunement_map):
                    cond = clean_text(cond)
                    if not cond:
                        continue
                    if cond not in self.attune_conditions:
                        self.attune_conditions.append(cond)
                    if unmapped_attunement is not None and cond not in profile.attunement_whitelist:
                        unmapped_attunement.add(cond)

    def to_row(self) -> str:
        tags = [self.rarity_tag, self.category, self.attunement, self.source]
        name_display = self.name + self.name_en
        if self.legacy:
            link = f'<a class="legacy" href="{self.chm_path}#{self.item_id}">{name_display}</a>'
        else:
            link = f'<a href="{self.chm_path}#{self.item_id}">{name_display}</a>'
        return (
            f'<TR tags="{" ".join(tags)}" item="{name_display}">\n'
            f'<TD>{link}</TD>\n'
            f'<TD>{self.rarity}</TD>\n'
            f'<TD>{self.display_category}</TD>\n'
            f'<TD>{" / ".join(self.subtypes)}</TD>\n'
            f'<TD>{self.attunement}</TD>\n'
            f'<TD>{" / ".join(self.attune_conditions)}</TD>\n'
            f'<TD>{self.source}</TD>\n'
            f'</TR>'
        )


# ============================================================
# 核心执行流程（隔离状态 + 跨来源重印 legacy 归档）
# ============================================================

def run_profile(
    profile: MagicItemProfile,
    base_dir: str | None = None,
    quiet: bool = False,
    dry_run: bool = False,
    walker: Callable = walk_through_files,
) -> GeneratorReport:
    """在完全隔离的局部状态中执行单个魔法物品速查生成流程。"""
    work_dir = base_dir if base_dir is not None else os.path.dirname(os.path.abspath(__file__))

    raw_big_dict: dict[str, MagicItem] = {}
    unmapped_subtypes: set[str] = set()
    unmapped_attunement: set[str] = set()
    parse_counter = 0
    parse_errors = 0
    duplicate_warnings: list[DuplicateWarning] = []

    def process_file(file_path: str, file_name: str) -> None:
        nonlocal parse_counter, parse_errors
        with open(file_path, "r", encoding="gbk") as f:
            data = f.read()

        body_start = data.find("<body>")
        body_end = data.find("</body>")
        if body_start == -1 or body_end == -1:
            return
        body = data[body_start + 6:body_end]
        contents = re.findall(r"(<H6.*?(?=<H6|$))", body, flags=re.S | re.I)

        chm_path = resolve_chm_path(file_path)
        source = resolve_source(chm_path, profile)
        if not quiet:
            print("来源:", source)

        for c in contents:
            try:
                parse_counter += 1
                item = MagicItem(
                    c,
                    chm_path,
                    source,
                    order=parse_counter,
                    profile=profile,
                    unmapped_subtypes=unmapped_subtypes,
                    unmapped_attunement=unmapped_attunement,
                )
                key = f"{item.item_id}__{item.source}"
                if key in raw_big_dict:
                    prev = raw_big_dict[key]
                    duplicate_warnings.append(
                        DuplicateWarning(
                            item_id=item.item_id,
                            first_name=prev.name,
                            first_source=prev.source,
                            second_name=item.name,
                            second_source=item.source,
                            chm_path=chm_path,
                            kept_as_legacy=False,
                        )
                    )
                raw_big_dict[key] = item
            except Exception as e:
                parse_errors += 1
                if not quiet:
                    try:
                        soup = BeautifulSoup(c, "html.parser")
                        h6 = soup.find("h6")
                        title = h6.get_text(strip=True) if h6 else c[:50]
                        print(f"解析失败: {title} ({type(e).__name__}: {e})")
                    except Exception:
                        print("解析失败:", c[:50])

    for target in profile.item_files:
        walker(process_file, target)

    # 1. 按 item_id 分组：同 ID 跨来源同时保留新旧版，旧版标记 legacy
    item_groups: dict[str, list[MagicItem]] = defaultdict(list)
    for item in raw_big_dict.values():
        item_groups[item.item_id].append(item)

    # 补充关系白名单：命中的 (item_id, source) 拆为独立组，均不标记 legacy
    exempt_keys: set[str] = set()
    for item in raw_big_dict.values():
        composite = f"{item.item_id}@{item.source}"
        if composite in profile.legacy_exempt or item.item_id in profile.legacy_exempt:
            exempt_keys.add(composite)

    all_items: list[MagicItem] = []
    for group in item_groups.values():
        normal_group: list[MagicItem] = []
        exempt_groups: dict[str, list[MagicItem]] = defaultdict(list)
        for item in group:
            composite = f"{item.item_id}@{item.source}"
            if composite in exempt_keys:
                exempt_groups[composite].append(item)
            else:
                normal_group.append(item)

        subgroups: list[list[MagicItem]] = [normal_group]
        subgroups.extend(exempt_groups[k] for k in sorted(exempt_groups))
        for sub in subgroups:
            if not sub:
                continue
            if profile.legacy_mode == "source_date":
                sub.sort(key=lambda it: (it.source_date, it.parse_order), reverse=True)
            else:
                sub.sort(key=lambda it: it.parse_order, reverse=True)

            for idx, item in enumerate(sub):
                item.legacy = (idx != 0) and (f"{item.item_id}@{item.source}" not in exempt_keys)
                all_items.append(item)

    # 现行版本按英文名首字母排前，旧版(legacy)按英文名首字母归档至表尾
    all_items.sort(key=lambda x: (1 if x.legacy else 0, x.name_en.lower(), x.source))

    # 2. 严格基于最终输出列表统计来源（total == current + legacy，无重复计数）
    stat_map: dict[str, SourceStat] = {}
    legacy_entries = 0
    for item in all_items:
        st = stat_map.setdefault(item.source, SourceStat(source_tag=item.source))
        st.total += 1
        if item.legacy:
            st.legacy += 1
            legacy_entries += 1
        else:
            st.current += 1

    ordered_tags = sort_sources_for_report(
        list(stat_map.keys()),
        list(profile.source_tag.values()),
    )
    source_stats = [stat_map[tag] for tag in ordered_tags]

    extra_sections: dict[str, list[str]] = {}
    if unmapped_subtypes:
        extra_sections["未映射子类别"] = sorted(unmapped_subtypes)
    if unmapped_attunement:
        extra_sections["未映射同调条件"] = sorted(unmapped_attunement)

    report = GeneratorReport(
        category="magic_item",
        profile_key=profile.key,
        profile_name=profile.display_name,
        parsed_count=parse_counter,
        output_total=len(all_items),
        unique_count=len(item_groups),
        legacy_entries=legacy_entries,
        parse_errors=parse_errors,
        supports_legacy=True,
        source_stats=source_stats,
        duplicate_warnings=duplicate_warnings,
        extra_sections=extra_sections,
    )

    if dry_run:
        return report

    tpl_path = os.path.normpath(os.path.join(work_dir, profile.template_path))
    with open(tpl_path, "r", encoding="gbk") as f:
        tpl = f.read()

    html = render_big_template(
        tpl,
        page_title=profile.page_title,
        header_title=profile.header_title,
        source_tags=list(profile.source_tag.values()),
        content="\n".join(i.to_row() for i in all_items),
        rarity_options=profile.rarity_options,
        category_values=profile.category_values,
    )

    out_path = os.path.normpath(os.path.join(work_dir, profile.output_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="gbk") as f:
        f.write(html)
    report.written_files.append(out_path)

    return report


def format_report(reports: list[GeneratorReport], dry_run: bool = False) -> str:
    return format_generator_report(
        title="魔法物品速查生成报告",
        item_noun="魔法物品",
        reports=reports,
        dry_run=dry_run,
    )


def get_profiles_for_mode(mode: str) -> list[MagicItemProfile]:
    profiles: list[MagicItemProfile] = []
    if mode in ("official", "both"):
        profiles.append(OFFICIAL_PROFILE)
    if mode in ("third", "both"):
        profiles.append(THIRD_PROFILE)
    return profiles


def main(argv: list[str] | None = None) -> int:
    parser = build_mode_arg_parser(
        description="DND5e 不全书 - 统一魔法物品速查生成器（支持仅原有 / 仅第三方 / 同时生成）",
        item_label="魔法物品",
    )
    args = parser.parse_args(argv)

    if args.mode is not None:
        mode = normalize_mode(args.mode)
    elif sys.stdin is not None and sys.stdin.isatty():
        mode = prompt_mode_interactive(
            subject_name="魔法物品速查",
            official_label="仅生成原有魔法物品速查（5E万器大全.htm）",
            third_label="仅生成第三方魔法物品速查（合作万器大全.htm）",
            both_label="同时生成两张表",
        )
    else:
        mode = "official"

    # 静默状态由脚本内 QUIET 开关主导；命令行 -q 只能追加静默，不能解除脚本内静默
    quiet = QUIET or args.quiet
    reports = [
        run_profile(profile, quiet=quiet, dry_run=args.dry_run)
        for profile in get_profiles_for_mode(mode)
    ]
    print(format_report(reports, dry_run=args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
