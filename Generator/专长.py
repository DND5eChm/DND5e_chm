# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 统一专长速查生成器

参照「背景.py」「物品.py」「法术.py」的统一格式编写，
支持三种运行模式（仅原有 / 仅第三方 / 同时生成），并输出按来源去重口径清晰的统计报告。

覆盖范围：
- 原有专长：2024 体系核心与扩展（PHB24 / AU / FR / LFL / ABH / EFA / RHW / WOW）、
  Beyond Drops（Drops）以及 2014 体系专长（PHB14 / XGE / TCE / FTD / SCC / DSDQ / BGG / SO / BMT）。
- 第三方专长：2024 合作方（歪月 / 克苏鲁 / 探秘艾伯伦 / 斯坦哈德 / 吸血鬼 / 尖塔Ⅰ / 尖塔Ⅱ / 铳士 / 流石 / 鬼谷24）
  以及 2014 合作方（塔尔多雷 / 谦卑林战役 / 谦卑林故事 / 胧忆岛 / 艾巢 / 督军）。

规则说明：
- 同时兼容三类专长 HTML 排版：
  1) 2024 形态 A：<h3>中文名 English Name</h3> 后接 <p><em>分类（先决：...）</em>...</p>；
  2) 2024 形态 B：<p>标题<br><i>分类（先决：...）</i>...</p>；
  3) 2014 形态：<h3> 标题或深红（#800000 / rgb(128,0,0)）<p> 标题，无 2024 分类行时归为「2014专长」，并兼容「先决：/先决条件：」及 2014 属性提升写法。
- 优先使用专长标题上已有的 id 属性；若尚未运行 ID 补充，则按英文名规范化生成一致的锚点 ID。
- 跨来源同名重印处理：
  - 原有表（官方 2014/2024）：与法术/魔法物品表一致，同时保留新旧版本，最新来源为现行版，旧版标记 class="legacy" 并在表尾归档；
  - 第三方表（合作方）：同 ID 跨来源重印合并为单条现行记录，并在来源列与筛选标签中同时标出全部来源（如「尖塔Ⅰ、铳士」）。
- 同来源内出现重复 feat_id 时按后出现者覆盖，并在报告中显式告警。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import os
import re
import sys
from typing import Callable

from bs4 import BeautifulSoup, Tag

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
# 命令行 -v/--verbose 可临时解除静默查看逐条解析过程。
QUIET: bool = True


# ============================================================
# 基础常量
# ============================================================

ABILITY_LIST: list[str] = [
    "力量",
    "敏捷",
    "体质",
    "智力",
    "感知",
    "魅力",
]

CATEGORY_SHORT_MAP: dict[str, str] = {
    "起源专长": "起源",
    "通用专长": "通用",
    "战斗风格专长": "战斗风格",
    "传奇恩惠专长": "传奇恩惠",
    "龙纹专长": "龙纹",
    "黑暗赠礼专长": "黑暗赠礼",
    "位面契约专长": "位面契约",
    "血族专长": "血族",
    "2014专长": "2014",
}

CATEGORY_LINE_RE = re.compile(
    r"^(起源专长|通用专长|战斗风格专长|传奇恩惠专长|龙纹专长|黑暗赠礼专长|位面契约专长|血族专长)"
    r"(?:\s*[（(]\s*先决[：:]?\s*(.*?)[）)])?"
)

PREREQ_LINE_RE = re.compile(r"^先决(?:条件)?\s*[：:]\s*(.+)")

SECTION_HEADING_RE = re.compile(
    r"^(?:起源专长|通用专长|战斗风格专长|传奇恩惠专长|龙纹专长|黑暗赠礼|位面契约专长|血族专长|"
    r"种族专长|龙类专长|新专长|专长(?:描述|说明|列表|概述|：|:|\s+Feats?|\s*$))"
)

MAROON_COLOR_RE = re.compile(
    r"color\s*=\s*['\"]?#800000|rgb\(\s*128\s*,\s*0\s*,\s*0\s*\)",
    flags=re.I,
)

PAGE_HEADING_SIZE_RE = re.compile(
    r"size\s*=\s*['\"]?5|font-size\s*:\s*(?:18|20|22|24)pt",
    flags=re.I,
)


# ============================================================
# 原有专长速查（官方 2024 + Beyond Drops + 官方 2014）配置
# ============================================================

OFFICIAL_FEAT_FILES: list[str] = [
    # 2024 核心与扩展
    "玩家手册2024/专长/起源专长.htm",
    "玩家手册2024/专长/通用专长.htm",
    "玩家手册2024/专长/战斗风格专长.htm",
    "玩家手册2024/专长/传奇恩惠专长.htm",
    "启封奥秘/第一章/专长/起源专长.htm",
    "启封奥秘/第一章/专长/通用专长.htm",
    "启封奥秘/第一章/专长/战斗风格专长.htm",
    "启封奥秘/第一章/专长/传奇恩惠专长.htm",
    "被遗忘的国度/费伦英雄/第一章/专长/起源专长.htm",
    "被遗忘的国度/费伦英雄/第一章/专长/通用专长.htm",
    "被遗忘的国度/费伦英雄/第一章/专长/传奇恩惠.htm",
    "被遗忘的国度/洛温初光/专长.htm",
    "被遗忘的国度/阿斯代伦/起源专长.htm",
    "被遗忘的国度/阿斯代伦/通用专长.htm",
    "被遗忘的国度/阿斯代伦/传奇恩惠专长.htm",
    "艾伯伦：奇械锻炉/第二章/龙纹专长.htm",
    "艾伯伦：奇械锻炉/第二章/通用专长.htm",
    "艾伯伦：奇械锻炉/第二章/传奇恩惠.htm",
    "鸦阁魔域：魔障深藏/第一章/专长/起源专长.htm",
    "鸦阁魔域：魔障深藏/第一章/专长/黑暗赠礼.htm",
    "魔兽世界/第一章/专长/武僧专长.htm",
    # Beyond Drops
    "其他/beyond drops/26.5/专长.htm",
    "其他/beyond drops/26.7/战斗风格专长.htm",
    "其他/beyond drops/26.7/通用专长.htm",
    "其他/beyond drops/26.8/专长.htm",
    "其他/beyond drops/26.10/专长.htm",
    "其他/beyond drops/26.11/专长.htm",
    # 2014 体系专长
    "玩家手册/自定义选项/专长.html",
    "珊娜萨的万事指南/角色选项/种族专长.html",
    "魔邓肯的众敌卷册/玩家可用种族/侏儒亚种（玩家可选）.html",
    "艾伯伦：从终末战争中崛起/第一章/种族/精灵.htm",
    "艾伯伦：从终末战争中崛起/第一章/龙纹/异种龙纹.htm",
    "塔莎的万事坩埚/玩家选项/专长.html",
    "费资本的巨龙宝库/玩家选项/龙类专长.html",
    "斯翠海文：混沌研习/玩家选项/专长.html",
    "龙枪：龙后之影/创立角色/新专长.htm",
    "巨人之荣耀/角色选项/专长.htm",
    "印记城与外域/第一章/专长.htm",
    "万象无常书/贤者/专长：卡牌占卜师.htm",
]

# 内嵌在种族/设定混排页面中的 2014 专长文件（仅提取带“专长：”标题或紧接“先决条件：”的专长段落，不误抓种族正文）
OFFICIAL_EMBEDDED_FEAT_FILES: frozenset[str] = frozenset({
    "魔邓肯的众敌卷册/玩家可用种族/侏儒亚种（玩家可选）.html",
    "艾伯伦：从终末战争中崛起/第一章/种族/精灵.htm",
    "艾伯伦：从终末战争中崛起/第一章/龙纹/异种龙纹.htm",
})

OFFICIAL_SOURCE_TAG: dict[str, str] = {
    "玩家手册2024": "PHB24",
    "玩家手册": "PHB14",
    "珊娜萨的万事指南": "XGE",
    "魔邓肯的众敌卷册": "MTF",
    "艾伯伦：从终末战争中崛起": "ERLW",
    "塔莎的万事坩埚": "TCE",
    "费资本的巨龙宝库": "FTD",
    "斯翠海文：混沌研习": "SCC",
    "龙枪：龙后之影": "DSDQ",
    "巨人之荣耀": "BGG",
    "印记城与外域": "SO",
    "万象无常书": "BMT",
    "启封奥秘": "AU",
    "费伦英雄": "FR",
    "洛温初光": "LFL",
    "阿斯代伦": "ABH",
    "艾伯伦：奇械锻炉": "EFA",
    "鸦阁魔域：魔障深藏": "RHW",
    "魔兽世界": "WOW",
    "beyond drops": "Drops",
}

OFFICIAL_SOURCE_DATE: dict[str, date] = {
    "PHB14": date(2014, 8, 19),
    "XGE": date(2017, 11, 21),
    "MTF": date(2018, 5, 29),
    "ERLW": date(2019, 11, 19),
    "TCE": date(2020, 11, 17),
    "FTD": date(2021, 10, 26),
    "SCC": date(2021, 12, 7),
    "DSDQ": date(2022, 12, 6),
    "BGG": date(2023, 8, 15),
    "SO": date(2023, 10, 17),
    "BMT": date(2023, 12, 5),
    "PHB24": date(2024, 9, 17),
    "FR": date(2025, 11, 11),
    "LFL": date(2025, 11, 11),
    "ABH": date(2025, 11, 11),
    "EFA": date(2025, 12, 19),
    "RHW": date(2026, 6, 1),
    "AU": date(2026, 9, 3),
    "Drops": date(2026, 11, 1),
    "WOW": date(2026, 11, 12),
}

# 2014 -> 2024 更名重印映射（用于自动将旧版归档为 legacy）
OFFICIAL_FEAT_CONFLICT: dict[str, str] = {
    "Mobile": "Speedy",
    "Fighting_Initiate": "Fighting_Initiate",  # 未重印，保留注释以示已核查
}

OFFICIAL_CATEGORY_VALUES: list[tuple[str, str]] = [
    ("起源", "起源"),
    ("通用", "通用"),
    ("战斗风格", "战斗风格"),
    ("传奇恩惠", "传奇恩惠"),
    ("龙纹", "龙纹"),
    ("黑暗赠礼", "黑暗赠礼"),
    ("位面契约", "位面契约"),
    ("2014", "2014"),
]


# ============================================================
# 第三方专长速查（合作方 2024 + 合作方 2014）配置
# ============================================================

THIRD_FEAT_FILES: list[str] = [
    # 2014 合作方（排前，若 2024 合作方有同名重印，则按 parse_order 降序将旧版标 legacy）
    "第三方/塔尔多雷/玩家选项/专长.htm",
    "第三方/谦卑林/新专长.htm",
    "第三方/谦卑林故事集/新专长.htm",
    "第三方/胧忆岛/专长.htm",
    "第三方/鬼魅幽谷/艾弗瑞斯之巢/附录A/专长.htm",
    "第三方/督军/专长.htm",
    # 2024 合作方
    "第三方/歪曲之月/第五章/起源专长.htm",
    "第三方/歪曲之月/第五章/通用专长.htm",
    "第三方/火炬光下的克苏鲁/第二章/起源专长.htm",
    "第三方/探秘艾伯伦/第六章/专长/起源专长.htm",
    "第三方/探秘艾伯伦/第六章/专长/通用专长.htm",
    "第三方/斯坦哈德的诡怖猎杀指南/专长与背景/专长/起源专长.htm",
    "第三方/斯坦哈德的诡怖猎杀指南/专长与背景/专长/通用专长.htm",
    "第三方/吸血鬼：避世潜藏/专长/起源专长.htm",
    "第三方/吸血鬼：避世潜藏/专长/血族专长.htm",
    "第三方/吸血鬼：避世潜藏/专长/传奇恩惠专长.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包1/专长.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包2/专长.htm",
    "第三方/瓦尔达的秘密尖塔/铳士/专长.htm",
    "第三方/艾伯伦边境/第四章/战斗风格专长.htm",
    "第三方/艾伯伦边境/第四章/通用专长.htm",
    "第三方/鬼魅幽谷/玩家指南/第四章/起源专长.htm",
    "第三方/鬼魅幽谷/玩家指南/第四章/通用专长.htm",
    "第三方/鬼魅幽谷/玩家指南/第四章/战斗风格专长.htm",
]

THIRD_SOURCE_TAG: dict[str, str] = {
    "塔尔多雷": "塔尔多雷",
    "谦卑林": "谦卑林战役",
    "谦卑林故事集": "谦卑林故事",
    "胧忆岛": "胧忆岛",
    "艾弗瑞斯之巢": "艾巢",
    "督军": "督军",
    "歪曲之月": "歪月",
    "火炬光下的克苏鲁": "克苏鲁",
    "探秘艾伯伦": "探秘艾伯伦",
    "斯坦哈德的诡怖猎杀指南": "斯坦哈德",
    "吸血鬼：避世潜藏": "吸血鬼",
    "玩家包1": "尖塔Ⅰ",
    "玩家包2": "尖塔Ⅱ",
    "铳士": "铳士",
    "艾伯伦边境": "流石",
    "玩家指南": "鬼谷24",
}

THIRD_CATEGORY_VALUES: list[tuple[str, str]] = [
    ("起源", "起源"),
    ("通用", "通用"),
    ("战斗风格", "战斗风格"),
    ("传奇恩惠", "传奇恩惠"),
    ("血族", "血族"),
    ("2014", "2014"),
]


# ============================================================
# Profile 定义
# ============================================================

@dataclass(frozen=True)
class FeatProfile:
    key: str
    display_name: str
    feat_files: list[str]
    embedded_feat_files: frozenset[str]
    source_tag: dict[str, str]
    source_date: dict[str, date]
    feat_conflict: dict[str, str]
    legacy_mode: str  # "source_date"、"parse_order" 或 "merge_sources"
    source_resolver: str  # "official" 或 "third_party"
    category_values: list[tuple[str, str]]
    template_path: str
    output_path: str
    page_title: str
    header_title: str


OFFICIAL_PROFILE = FeatProfile(
    key="official",
    display_name="原有专长速查（官方 2024 / Beyond Drops / 2014）",
    feat_files=OFFICIAL_FEAT_FILES,
    embedded_feat_files=OFFICIAL_EMBEDDED_FEAT_FILES,
    source_tag=OFFICIAL_SOURCE_TAG,
    source_date=OFFICIAL_SOURCE_DATE,
    feat_conflict=OFFICIAL_FEAT_CONFLICT,
    legacy_mode="source_date",
    source_resolver="official",
    category_values=OFFICIAL_CATEGORY_VALUES,
    template_path="../空白页模板/专长大速查模板.htm",
    output_path="../速查/5E专长大全.htm",
    page_title="5E专长速查表",
    header_title="Tasha's Talents & Techniques",
)

THIRD_PROFILE = FeatProfile(
    key="third",
    display_name="第三方专长速查（合作方 2024 / 2014）",
    feat_files=THIRD_FEAT_FILES,
    embedded_feat_files=frozenset(),
    source_tag=THIRD_SOURCE_TAG,
    source_date={},
    feat_conflict={},
    legacy_mode="merge_sources",
    source_resolver="third_party",
    category_values=THIRD_CATEGORY_VALUES,
    template_path="../空白页模板/专长大速查模板.htm",
    output_path="../速查/合作专长大全.htm",
    page_title="合作专长速查表",
    header_title="Tasha's Otherworldly Talents & Techniques",
)


# ============================================================
# 解析辅助工具
# ============================================================

def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def normalize_id(text: str) -> str:
    text = clean_text(text)
    text = text.replace("'", "").replace("’", "")
    text = re.sub(r"[\s\-]+", "_", text)
    text = re.sub(r"[^A-Za-z0-9_]", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def split_feat_title(raw_title: str) -> tuple[str, str]:
    # 去掉前缀「专长：」及 2014 书籍标题后自带的 Legacy 角标（如 塔莎「大厨 ChefLegacy」）
    title = re.sub(r"^专长\s*[：:]\s*", "", clean_text(raw_title))
    title = re.sub(r"\s*Legacy\s*$", "", title, flags=re.I).strip()
    match = re.search(r"([A-Za-z][A-Za-z0-9 &'’'\-/]*)$", title)
    if match:
        name_en = clean_text(match.group(1))
        name = clean_text(title[:match.start()])
    else:
        name = title
        name_en = ""
    return name, name_en


def resolve_source(chm_path: str, profile: FeatProfile) -> str:
    parts = chm_path.split("/")
    if not parts or not parts[0]:
        return "未知"

    if profile.source_resolver == "official":
        book = parts[0]
        if book in ("被遗忘的国度", "其他") and len(parts) > 1:
            book = parts[1]
        return profile.source_tag.get(book, book)

    book = parts[1] if len(parts) > 1 else parts[0]
    if book in ("瓦尔达的秘密尖塔", "鬼魅幽谷") and len(parts) > 2:
        sub = parts[2]
        if sub in profile.source_tag:
            return profile.source_tag[sub]
    return profile.source_tag.get(book, book)


def extract_ability_increase(body_text: str) -> tuple[str, list[str]]:
    """提取专长提供的属性值提升（兼容 2024 与 2014 写法），返回 (显示文本, 筛选标签列表)。"""
    # 特例 1：玩家手册「属性值提升」专长本体
    if re.search(r"你选择的一项属性提升2|你选择的两项属性各提升1", body_text):
        return "任意", ["任意属"]

    # 2024 标准写法：「属性值提升Ability Score Increase。...」
    match = re.search(
        r"属性值提升(?:\s*Ability\s*Score\s*Increase)?\s*[。：:]\s*([^。\n]+)",
        body_text,
        flags=re.I,
    )
    if match:
        seg = clean_text(match.group(1))
        if re.search(
            r"你选择的(?:一项|两项|任意)|任意一项属性|任选一项|自行选择|选择你不具有其豁免熟练的一项属性",
            seg,
        ):
            return "任意", ["任意属"]
        if "施法属性" in seg:
            return "施法属性", ["任意属"]
        matched = [ab for ab in ABILITY_LIST if ab in seg]
        if matched:
            return "、".join(matched), matched

    # 2014 常见写法：「你的力量、体质或魅力+1，上限为20。」「你的敏捷值增加1，上限为20。」等
    for sent in re.split(r"[。\n]", body_text):
        if re.search(
            r"(?:增加|提升|加|\+)\s*1.*(?:上限(?:为|是)?\s*20|至多.*20|不超过\s*20)|"
            r"(?:力量|敏捷|体质|智力|感知|魅力)[^。\n]{0,18}(?:增加|提升|加|\+)\s*1",
            sent,
        ):
            if re.search(r"自选一项|任选一项|任意一项|你选择的一项|选择.*一项属性|任意属性", sent):
                return "任意", ["任意属"]
            matched = [ab for ab in ABILITY_LIST if ab in sent]
            if matched:
                return "、".join(matched), matched

    return "无", ["无属"]


def extract_prereq_tags(prerequisite: str) -> list[str]:
    """将先决条件文本归类为不冲突的筛选标签（同一专长可命中多项）。"""
    if not prerequisite or prerequisite == "无":
        return ["无先决"]

    tags: list[str] = []
    if re.search(r"等级\s*19\+|19级\+", prerequisite):
        tags.append("等级19+")
    elif re.search(r"等级\s*4\+|4级\+|^4级$", prerequisite):
        tags.append("等级4+")

    if re.search(r"(?:力量|敏捷|体质|智力|感知|魅力).*\d+", prerequisite):
        tags.append("属性要求")

    if re.search(r"施法|契约魔法", prerequisite):
        tags.append("施法要求")

    if "战斗风格" in prerequisite:
        tags.append("战斗风格先决")

    cleaned = re.sub(
        r"(?:等级\s*(?:4|19)\+|(?:4|19)级\+|战斗风格特性|施法或契约魔法特性|施法特性|"
        r"(?:力量|敏捷|体质|智力|感知|魅力)(?:、|或|且|(?:力量|敏捷|体质|智力|感知|魅力))*\d+\+|[，,、\s])+",
        "",
        prerequisite,
    )
    if cleaned or not tags:
        tags.append("其他先决")

    return tags


def extract_repeatable(body_text: str) -> tuple[str, str]:
    """检测专长是否可重复选择，返回 (显示文本, 筛选标签)。"""
    if re.search(
        r"复选\s*Repeatable|可重复选择|可以多次选择|可多次选择|多次选择(?:本|该|此)专长|不止一次",
        body_text,
        flags=re.I,
    ):
        return "是", "可复选"
    return "否", "单选"


def _is_maroon_2014_title(p_el: Tag) -> bool:
    """判断 <p> 是否为 2014 风格的深红专长标题段落（排除页面大标题、表格内文本与特性句）。"""
    if p_el.find_parent("table") is not None:
        return False
    seg0 = re.split(r"<br\s*/?>", str(p_el), maxsplit=1, flags=re.I)[0]
    if not MAROON_COLOR_RE.search(seg0):
        return False
    if PAGE_HEADING_SIZE_RE.search(seg0):
        return False
    t0 = clean_text(BeautifulSoup(seg0, "html.parser").get_text(" ", strip=True))
    if not t0 or len(t0) > 80 or "。" in t0 or SECTION_HEADING_RE.match(t0):
        return False
    if not re.search(r"[A-Za-z]{2,}", t0):
        return False
    return True


def _extract_top_blocks(body: Tag) -> list[Tag]:
    """展开包住整页内容的单层 <div> / <font> 容器，返回同级块元素列表。"""
    container: Tag = body
    while True:
        children = [el for el in container.children if isinstance(el, Tag)]
        if len(children) == 1 and children[0].name in ("div", "font"):
            container = children[0]
            continue
        break

    # 兼容如 斯翠海文/专长.html 那样只有首段被多余 <font size=5> 包住的情况
    flattened: list[Tag] = []
    for el in container.children:
        if not isinstance(el, Tag):
            continue
        if el.name == "font" and el.find("p") is not None:
            for inner in el.children:
                if isinstance(inner, Tag):
                    flattened.append(inner)
        else:
            flattened.append(el)
    return flattened


# ============================================================
# 专长对象
# ============================================================

class Feat:
    def __init__(
        self,
        *,
        name: str,
        name_en: str,
        feat_id: str,
        has_explicit_id: bool,
        category: str,
        prerequisite: str,
        body_text: str,
        chm_path: str,
        source: str,
        order: int,
        profile: FeatProfile,
    ) -> None:
        self.name = name
        self.name_en = name_en
        self.feat_id = feat_id
        self.has_explicit_id = has_explicit_id
        self.category = category
        self.category_tag = CATEGORY_SHORT_MAP.get(category, category)
        self.prerequisite = prerequisite or "无"
        self.prereq_tags = extract_prereq_tags(self.prerequisite)
        self.ability, self.ability_tags = extract_ability_increase(body_text)
        self.repeatable, self.repeatable_tag = extract_repeatable(body_text)
        self.chm_path = chm_path
        self.source = source
        self.sources: list[str] = [source]
        self.parse_order = order
        self.source_date = profile.source_date.get(source, date.max)
        self.legacy = False

    def to_row(self) -> str:
        tags = [
            self.category_tag,
            *self.ability_tags,
            *self.prereq_tags,
            self.repeatable_tag,
            *self.sources,
        ]
        name_display = self.name + self.name_en
        href = f"{self.chm_path}#{self.feat_id}" if self.feat_id else self.chm_path
        if self.legacy:
            link = f'<a class="legacy" href="{html_escape(href)}">{html_escape(name_display)}</a>'
        else:
            link = f'<a href="{html_escape(href)}">{html_escape(name_display)}</a>'

        return (
            f'<TR tags="{html_escape(" ".join(tags))}" '
            f'feat="{html_escape(name_display)}">\n'
            f'<TD>{link}</TD>\n'
            f'<TD>{html_escape(self.category_tag)}</TD>\n'
            f'<TD>{html_escape(self.ability)}</TD>\n'
            f'<TD>{html_escape(self.prerequisite)}</TD>\n'
            f'<TD>{html_escape(self.repeatable)}</TD>\n'
            f'<TD>{html_escape(self.source)}</TD>\n'
            f'</TR>'
        )


def parse_embedded_feats_from_html(
    html_text: str,
    chm_path: str,
    source: str,
    profile: FeatProfile,
    start_order: int = 0,
) -> list[Feat]:
    """从种族/设定混排页面中定向提取内嵌的 2014 专长（如 Revenant Blade / Svirfneblin Magic / ERLW 异种龙纹）。"""
    soup = BeautifulSoup(html_text, "html.parser")
    body = soup.body or soup
    children = _extract_top_blocks(body)
    feats: list[Feat] = []
    order = start_order

    for idx, el in enumerate(children):
        if el.name not in ("h3", "p"):
            continue
        segs = re.split(r"<br\s*/?>", str(el), flags=re.I)
        t0 = clean_text(BeautifulSoup(segs[0], "html.parser").get_text(" ", strip=True))
        if not t0 or len(t0) > 80 or not re.search(r"[A-Za-z]{2,}", t0):
            continue

        is_prefixed_feat = bool(re.match(r"^专长\s*[：:]", t0))
        next_el = children[idx + 1] if idx + 1 < len(children) else None
        next_line = (
            clean_text(BeautifulSoup(re.split(r"<br\s*/?>", str(next_el), maxsplit=1, flags=re.I)[0], "html.parser").get_text(" ", strip=True))
            if next_el is not None and next_el.name == "p"
            else ""
        )
        is_prereq_followed = bool(el.name == "p" and el.find(["b", "strong"]) and PREREQ_LINE_RE.match(next_line))

        if not (is_prefixed_feat or is_prereq_followed):
            continue

        # 收集后续正文块，遇到下一个标题（h2/h3/h4）或表格后停止
        block: list[Tag] = [el]
        for follow in children[idx + 1:]:
            if follow.name in ("h2", "h3", "h4"):
                break
            block.append(follow)
            if follow.name == "ul":
                break

        cand_lines: list[str] = []
        if len(segs) >= 2:
            cand_lines.append(clean_text(BeautifulSoup(segs[1], "html.parser").get_text(" ", strip=True)))
        if next_line:
            cand_lines.append(next_line)

        prereq = ""
        for cl in cand_lines:
            pm = PREREQ_LINE_RE.match(cl)
            if pm:
                prereq = clean_text(pm.group(1))
                break

        explicit_id = (el.get("id") or "").strip()
        name, name_en = split_feat_title(t0)
        feat_id = explicit_id or normalize_id(name_en or name)

        rest_parts = [clean_text(BeautifulSoup(s, "html.parser").get_text(" ", strip=True)) for s in segs[1:]]
        rest_parts += [clean_text(b.get_text(" ", strip=True)) for b in block[1:]]
        body_text = "\n".join(part for part in rest_parts if part)

        order += 1
        feats.append(
            Feat(
                name=name,
                name_en=name_en,
                feat_id=feat_id,
                has_explicit_id=bool(explicit_id),
                category="2014专长",
                prerequisite=prereq,
                body_text=body_text,
                chm_path=chm_path,
                source=source,
                order=order,
                profile=profile,
            )
        )

    return feats


def parse_feats_from_html(
    html_text: str,
    chm_path: str,
    source: str,
    profile: FeatProfile,
    start_order: int = 0,
) -> list[Feat]:
    """从单个专长 HTML 页面提取全部专长条目（兼容 2024 H3 / 2024 P+BR / 2014 H3 / 2014 深红 P / 混排内嵌）。"""
    if chm_path in profile.embedded_feat_files:
        return parse_embedded_feats_from_html(
            html_text,
            chm_path=chm_path,
            source=source,
            profile=profile,
            start_order=start_order,
        )
    soup = BeautifulSoup(html_text, "html.parser")
    body = soup.body or soup
    feats: list[Feat] = []
    order = start_order

    # 形态 A：使用 <h3> 作为专长标题（2024 如启封奥秘/Beyond Drops/吸血鬼，2014 如龙枪/艾巢/督军）
    h3_candidates = [
        h for h in body.find_all("h3")
        if not SECTION_HEADING_RE.match(clean_text(h.get_text(" ", strip=True)))
    ]
    if h3_candidates:
        for h3 in h3_candidates:
            block: list[Tag] = []
            cur = h3.find_next_sibling()
            while cur is not None and getattr(cur, "name", None) != "h3":
                if isinstance(cur, Tag):
                    block.append(cur)
                cur = cur.next_sibling

            first_p = next((el for el in block if el.name == "p"), None)
            subline = ""
            if first_p is not None:
                em = first_p.find(["em", "i"])
                em_text = clean_text(em.get_text(" ", strip=True)) if em is not None else ""
                if em_text and (CATEGORY_LINE_RE.match(em_text) or PREREQ_LINE_RE.match(em_text)):
                    subline = em_text
                else:
                    first_seg = re.split(r"<br\s*/?>", str(first_p), maxsplit=1, flags=re.I)[0]
                    subline = clean_text(BeautifulSoup(first_seg, "html.parser").get_text(" ", strip=True))

            cat_match = CATEGORY_LINE_RE.match(subline)
            if cat_match:
                category = cat_match.group(1)
                prereq = clean_text(cat_match.group(2) or "")
            else:
                category = "2014专长"
                pm = PREREQ_LINE_RE.match(subline)
                prereq = clean_text(pm.group(1)) if pm else ""

            name, name_en = split_feat_title(h3.get_text(" ", strip=True))
            explicit_id = (h3.get("id") or "").strip()
            feat_id = explicit_id or normalize_id(name_en or name)
            body_text = "\n".join(clean_text(el.get_text(" ", strip=True)) for el in block)

            order += 1
            feats.append(
                Feat(
                    name=name,
                    name_en=name_en,
                    feat_id=feat_id,
                    has_explicit_id=bool(explicit_id),
                    category=category,
                    prerequisite=prereq,
                    body_text=body_text,
                    chm_path=chm_path,
                    source=source,
                    order=order,
                    profile=profile,
                )
            )
        return feats

    children = _extract_top_blocks(body)

    # 形态 B：2024 <p> 首行标题 + <br> + 分类行
    starts_2024: list[tuple[int, Tag, str, str, str]] = []
    for idx, el in enumerate(children):
        if el.name != "p":
            continue
        segs = re.split(r"<br\s*/?>", str(el), flags=re.I)
        if len(segs) < 2:
            continue
        seg0 = clean_text(BeautifulSoup(segs[0], "html.parser").get_text(" ", strip=True))
        seg1 = clean_text(BeautifulSoup(segs[1], "html.parser").get_text(" ", strip=True))
        cat_match = CATEGORY_LINE_RE.match(seg1)
        if cat_match and seg0:
            starts_2024.append(
                (idx, el, seg0, cat_match.group(1), clean_text(cat_match.group(2) or ""))
            )

    if starts_2024:
        for s_idx, (child_idx, p_el, seg0, category, prereq) in enumerate(starts_2024):
            end_idx = starts_2024[s_idx + 1][0] if s_idx + 1 < len(starts_2024) else len(children)
            block = children[child_idx:end_idx]

            explicit_id = (p_el.get("id") or "").strip()
            if not explicit_id:
                for inner in p_el.find_all(["b", "strong", "font", "a", "span"]):
                    if inner.get("id"):
                        explicit_id = str(inner.get("id")).strip()
                        break

            name, name_en = split_feat_title(seg0)
            feat_id = explicit_id or normalize_id(name_en or name)

            first_p_segs = re.split(r"<br\s*/?>", str(p_el), maxsplit=1, flags=re.I)
            first_p_rest = (
                clean_text(BeautifulSoup(first_p_segs[1], "html.parser").get_text(" ", strip=True))
                if len(first_p_segs) > 1
                else ""
            )
            rest_parts = [first_p_rest] + [
                clean_text(el.get_text(" ", strip=True)) for el in block[1:]
            ]
            body_text = "\n".join(part for part in rest_parts if part)

            order += 1
            feats.append(
                Feat(
                    name=name,
                    name_en=name_en,
                    feat_id=feat_id,
                    has_explicit_id=bool(explicit_id),
                    category=category,
                    prerequisite=prereq,
                    body_text=body_text,
                    chm_path=chm_path,
                    source=source,
                    order=order,
                    profile=profile,
                )
            )
        return feats

    # 形态 C：2014 深红 <p> 标题（PHB14 / XGE / TCE / FTD / SCC / BGG / SO / BMT / 塔尔多雷 / 谦卑林 / 胧忆岛）
    starts_2014: list[tuple[int, Tag, str]] = []
    for idx, el in enumerate(children):
        if el.name == "p" and _is_maroon_2014_title(el):
            seg0 = re.split(r"<br\s*/?>", str(el), maxsplit=1, flags=re.I)[0]
            t0 = clean_text(BeautifulSoup(seg0, "html.parser").get_text(" ", strip=True))
            starts_2014.append((idx, el, t0))

    for s_idx, (child_idx, p_el, t0) in enumerate(starts_2014):
        end_idx = starts_2014[s_idx + 1][0] if s_idx + 1 < len(starts_2014) else len(children)
        block = children[child_idx:end_idx]

        explicit_id = (p_el.get("id") or "").strip()
        if not explicit_id:
            for inner in p_el.find_all(["b", "strong", "font", "a", "span"]):
                if inner.get("id"):
                    explicit_id = str(inner.get("id")).strip()
                    break

        segs = re.split(r"<br\s*/?>", str(p_el), flags=re.I)
        cand_lines: list[str] = []
        if len(segs) >= 2:
            cand_lines.append(clean_text(BeautifulSoup(segs[1], "html.parser").get_text(" ", strip=True)))
        if len(block) >= 2 and block[1].name == "p":
            p2_seg0 = re.split(r"<br\s*/?>", str(block[1]), maxsplit=1, flags=re.I)[0]
            cand_lines.append(clean_text(BeautifulSoup(p2_seg0, "html.parser").get_text(" ", strip=True)))

        prereq = ""
        for cl in cand_lines:
            pm = PREREQ_LINE_RE.match(cl)
            if pm:
                prereq = clean_text(pm.group(1))
                break

        name, name_en = split_feat_title(t0)
        feat_id = explicit_id or normalize_id(name_en or name)

        rest_parts = [clean_text(BeautifulSoup(s, "html.parser").get_text(" ", strip=True)) for s in segs[1:]]
        rest_parts += [clean_text(el.get_text(" ", strip=True)) for el in block[1:]]
        body_text = "\n".join(part for part in rest_parts if part)

        order += 1
        feats.append(
            Feat(
                name=name,
                name_en=name_en,
                feat_id=feat_id,
                has_explicit_id=bool(explicit_id),
                category="2014专长",
                prerequisite=prereq,
                body_text=body_text,
                chm_path=chm_path,
                source=source,
                order=order,
                profile=profile,
            )
        )

    return feats


# ============================================================
# 核心执行流程（隔离状态 + 跨来源重印 legacy 归档）
# ============================================================

def run_profile(
    profile: FeatProfile,
    base_dir: str | None = None,
    quiet: bool = False,
    dry_run: bool = False,
    walker: Callable = walk_through_files,
) -> GeneratorReport:
    """在完全隔离的局部状态中执行单个专长速查生成流程。"""
    work_dir = base_dir if base_dir is not None else os.path.dirname(os.path.abspath(__file__))

    raw_big_dict: dict[str, Feat] = {}
    parse_counter = 0
    parse_errors = 0
    missing_id_count = 0
    duplicate_warnings: list[DuplicateWarning] = []

    def process_file(file_path: str, file_name: str) -> None:
        nonlocal parse_counter, parse_errors, missing_id_count
        if not quiet:
            print("读取:", file_path)

        try:
            with open(file_path, "r", encoding="gbk") as f:
                data = f.read()

            chm_path = resolve_chm_path(file_path)
            source = resolve_source(chm_path, profile)
            if not quiet:
                print("来源:", source)

            parsed_feats = parse_feats_from_html(
                data,
                chm_path=chm_path,
                source=source,
                profile=profile,
                start_order=parse_counter,
            )
            for feat in parsed_feats:
                parse_counter = feat.parse_order
                if not feat.has_explicit_id:
                    missing_id_count += 1

                key = f"{feat.feat_id}__{feat.source}"
                if key in raw_big_dict:
                    prev = raw_big_dict[key]
                    duplicate_warnings.append(
                        DuplicateWarning(
                            item_id=feat.feat_id,
                            first_name=prev.name,
                            first_source=prev.source,
                            second_name=feat.name,
                            second_source=feat.source,
                            chm_path=chm_path,
                            kept_as_legacy=False,
                        )
                    )
                raw_big_dict[key] = feat

                if not quiet:
                    print(
                        "  专长:",
                        feat.name,
                        feat.name_en,
                        "| 分类:",
                        feat.category,
                        "| 属性:",
                        feat.ability,
                        "| 先决:",
                        feat.prerequisite,
                        "| 复选:",
                        feat.repeatable,
                    )
        except Exception as e:
            parse_errors += 1
            if not quiet:
                print(f"处理文件失败: {file_path} ({type(e).__name__}: {e})")

    for target in profile.feat_files:
        if not quiet:
            print("\n扫描:", target)
        walker(process_file, target)

    # 1. 按归组 ID 分组（大小写不敏感，并兼容跨版更名映射）：跨来源重印同时保留新旧版，旧版标记 legacy
    feat_groups: dict[str, list[Feat]] = defaultdict(list)
    for feat in raw_big_dict.values():
        mapped_id = profile.feat_conflict.get(feat.feat_id, feat.feat_id)
        feat_groups[mapped_id.lower()].append(feat)

    all_feats: list[Feat] = []
    merged_notes: list[str] = []
    for group in feat_groups.values():
        if profile.legacy_mode == "merge_sources":
            # 合并为单条记录，保留全部来源（按扫描顺序去重），不标 legacy
            group.sort(key=lambda ft: ft.parse_order)
            primary = group[0]
            if len(group) > 1:
                combined_sources = list(dict.fromkeys(ft.source for ft in group))
                primary.sources = combined_sources
                primary.source = "、".join(combined_sources)
                merged_notes.append(f"{primary.name}({primary.feat_id}): {primary.source}")
            primary.legacy = False
            all_feats.append(primary)
            continue

        if profile.legacy_mode == "source_date":
            group.sort(key=lambda ft: (ft.source_date, ft.parse_order), reverse=True)
        else:
            group.sort(key=lambda ft: ft.parse_order, reverse=True)

        for idx, feat in enumerate(group):
            feat.legacy = (idx != 0)
            all_feats.append(feat)

    # 现行版本按英文名首字母排前，旧版(legacy)按英文名首字母归档至表尾
    all_feats.sort(key=lambda x: (1 if x.legacy else 0, x.name_en.lower(), x.name, x.source))

    # 2. 基于最终输出列表按来源统计（total == current + legacy，无重复计数）
    stat_map: dict[str, SourceStat] = {}
    legacy_entries = 0
    for feat in all_feats:
        st = stat_map.setdefault(feat.source, SourceStat(source_tag=feat.source))
        st.total += 1
        if feat.legacy:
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
    if merged_notes:
        extra_sections["多来源合并"] = merged_notes
    if missing_id_count:
        extra_sections["锚点提示"] = [
            f"有 {missing_id_count} 条专长源文件尚未写入 HTML id 属性（链接已按规范 ID 生成，补充页面锚点后即可精确定位）"
        ]

    report = GeneratorReport(
        category="feat",
        profile_key=profile.key,
        profile_name=profile.display_name,
        parsed_count=parse_counter,
        output_total=len(all_feats),
        unique_count=len(feat_groups),
        legacy_entries=legacy_entries,
        parse_errors=parse_errors,
        supports_legacy=(profile.legacy_mode != "merge_sources"),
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
        category_values=profile.category_values,
        content="\n".join(ft.to_row() for ft in all_feats),
    )

    out_path = os.path.normpath(os.path.join(work_dir, profile.output_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="gbk") as f:
        f.write(html)
    report.written_files.append(out_path)

    return report


def format_report(reports: list[GeneratorReport], dry_run: bool = False) -> str:
    return format_generator_report(
        title="专长速查生成报告",
        item_noun="专长",
        reports=reports,
        dry_run=dry_run,
    )


def get_profiles_for_mode(mode: str) -> list[FeatProfile]:
    profiles: list[FeatProfile] = []
    if mode in ("official", "both"):
        profiles.append(OFFICIAL_PROFILE)
    if mode in ("third", "both"):
        profiles.append(THIRD_PROFILE)
    return profiles


def main(argv: list[str] | None = None) -> int:
    parser = build_mode_arg_parser(
        description=(
            "DND5e 不全书 - 统一专长速查生成器（支持仅原有 / 仅第三方 / 同时生成）\n"
            "默认只输出最终统计报告；需要查看逐条解析过程时加 -v/--verbose。"
        ),
        item_label="专长",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="显示逐文件、逐条专长的解析过程（默认关闭，只输出最终统计报告）",
    )
    args = parser.parse_args(argv)

    if args.mode is not None:
        mode = normalize_mode(args.mode)
    elif sys.stdin is not None and sys.stdin.isatty():
        mode = prompt_mode_interactive(
            subject_name="专长速查",
            official_label="仅生成原有专长速查（5E专长大全.htm）",
            third_label="仅生成第三方专长速查（合作专长大全.htm）",
            both_label="同时生成两张表",
        )
    else:
        mode = "official"

    quiet = (QUIET or args.quiet) and not args.verbose
    reports = [
        run_profile(profile, quiet=quiet, dry_run=args.dry_run)
        for profile in get_profiles_for_mode(mode)
    ]
    print(format_report(reports, dry_run=args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
