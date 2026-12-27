# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 统一法术列表生成器

整合原「法术列表生成器.py」与「第三方法术列表生成器.py」，
支持三种运行模式（仅原有 / 仅第三方 / 同时生成），并输出按来源去重口径清晰的统计报告。
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
import os
import sys
from typing import Callable
import unicodedata

from bs4 import BeautifulSoup

from 文件遍历 import get_path_relative, walk_through_files
from 速查生成公共库 import render_big_template


# ============================================================
# 运行开关（脚本内直接改 True / False）
# ============================================================

# 静默模式：True = 只输出统计报告，不逐条打印解析过程（默认，直接运行脚本也静默）
#           False = 打印逐条解析过程
# 命令行 -q/--quiet 仍可强制静默；此开关为 True 时无论命令行如何都静默。
QUIET: bool = True

# 职业分表黑名单：黑名单里的职业不生成单独法表文件。
# 只跳过职业分表输出；该职业的法术仍进入大表，大表里的对应职业筛选也保留。
# 以后要停掉别的职业分表，往集合里加职业名即可。
CLASS_TABLE_BLACKLIST: set[str] = {"魔战士"}


# ============================================================
# 共享基础常量
# ============================================================

SHORT_CUT: dict[str, str] = {
    "圣武士": "帕",
    "吟游诗人": "诗",
    "牧师": "牧",
    "德鲁伊": "德",
    "魔契师": "锁",
    "游侠": "软",
    "术士": "术",
    "法师": "法",
    "奇械师": "械",
    "魔战士": "魔",
    "特殊": "特",
}

LEVEL_LIST: list[str] = [
    "戏法", "一环", "二环", "三环", "四环",
    "五环", "六环", "七环", "八环", "九环",
]

SCHOOL_LIST: list[str] = ["防护", "咒法", "预言", "惑控", "塑能", "幻术", "死灵", "变化"]


# ============================================================
# 原有法术列表（官方/扩展/UA/WOW）配置
# ============================================================

OFFICIAL_SPELL_FILES: list[str] = [
    "玩家手册/魔法/法术详述",
    "模组/夸力许/新法术.html",
    "模组/冰风谷/新法术.html",
    "珊娜萨的万事指南/法术/法术详述",
    "塔莎的万事坩埚/法术/法术详述",
    "拉尼卡公会长指南/思想编码.htm",
    "艾奎兹玄有限责任公司/玩家选项/新法术详述.htm",
    "荒洲探险家指南/角色选项/秘迹学法术/秘迹学法术详述.htm",
    "费资本的巨龙宝库/玩家选项/巨龙法术详述.htm",
    "斯翠海文：混沌研习/玩家选项/法术详述.html",
    "星界冒险者指南/新法术.htm",
    "印记城与外域/第一章/新法术.htm",
    "万象无常书/贤者/卡牌法术详述.htm",
    "玩家手册2024/法术详述",
    "艾伯伦：奇械锻炉/第一章/法术.htm",
    "被遗忘的国度/费伦英雄/第五章/新法术.htm",
    "启封奥秘/第二章",
    "魔兽世界/第一章/法术",
    "魔兽世界/第二章/精灵.htm",
]

OFFICIAL_SOURCE_TAG: dict[str, str] = {
    "玩家手册2024": "PHB24",
    "玩家手册": "PHB14",
    "珊娜萨的万事指南": "XGE",
    "塔莎的万事坩埚": "TCE",
    "启封奥秘": "AU",
    "费资本的巨龙宝库": "FTD",
    "万象无常书": "BMT",
    "拉尼卡公会长指南": "GGR",
    "艾奎兹玄有限责任公司": "AI",
    "荒洲探险家指南": "EGW",
    "斯翠海文：混沌研习": "SCC",
    "星界冒险者指南": "AAG",
    "印记城与外域": "SO",
    "被遗忘的国度": "FR",
    "艾伯伦：奇械锻炉": "EFA",
    "魔兽世界": "WOW",
    "夸力许": "夸力许",
    "冰风谷": "冰风谷",
}

OFFICIAL_SOURCE_PRIORITY: dict[str, int] = {
    "PHB24": 0,  # 最高优先级
    "PHB14": 1,  # 第二优先级
    "XGE": 2,
    "TCE": 3,
    "FTD": 4,
    "BMT": 5,
    "GGR": 6,
    "AI": 7,
    "EGW": 8,
    "SCC": 9,
    "AAG": 10,
    "SO": 11,
    "FR": 12,
    "EFA": 13,
    "AU": 14,
    "WOW": 15,
    "冰风谷": 16,
    "夸力许": 17,
}

OFFICIAL_SOURCE_DATE: dict[str, date] = {
    "PHB14": date(2014, 8, 19),
    "XGE": date(2017, 11, 21),
    "夸力许": date(2018, 11, 1),
    "GGR": date(2018, 11, 20),
    "AI": date(2019, 6, 18),
    "EGW": date(2020, 3, 17),
    "冰风谷": date(2020, 9, 15),
    "TCE": date(2020, 11, 17),
    "FTD": date(2021, 10, 26),
    "SCC": date(2021, 12, 7),
    "AAG": date(2022, 8, 16),
    "SO": date(2023, 10, 17),
    "BMT": date(2023, 12, 5),
    "PHB24": date(2024, 9, 17),
    "FR": date(2025, 11, 11),
    "EFA": date(2025, 12, 19),
    "AU": date(2026, 9, 3),
    "WOW": date(2026, 11, 12),
}

OFFICIAL_SPECIAL_CLASS: dict[str, str] = {
    "死亡骑士": "DK",
    "恶魔猎手": "DH",
    "时间": "时",
    "重力": "重",
}

OFFICIAL_CLASS_LIST: list[str] = [
    "吟游诗人", "牧师", "德鲁伊", "圣武士", "游侠", "术士", "法师", "魔契师", "奇械师",
]

OFFICIAL_SPELL_CONFLICT: dict[str, str] = {
    "Feeblemind": "Befuddlement",
    "Branding_Smite": "Shining_Smite",
}


# ============================================================
# 第三方法术列表（合作方）配置
# ============================================================

THIRD_SPELL_FILES: list[str] = [
    "第三方/塔尔多雷/玩家选项/新法术详述.htm",
    "第三方/鬼魅幽谷/艾弗瑞斯之巢/附录A/法术.htm",
    "第三方/鬼魅幽谷/玩家包/法术.htm",
    "第三方/德拉肯海姆/附录D/新法术.htm",
    "第三方/谦卑林/新法术详述.htm",
    "第三方/谦卑林故事集/新法术.htm",
    "第三方/黯潮之书/法术/法术详述.htm",
    "第三方/邪狱使/新法术.htm",
    "第三方/胧忆岛/法术.htm",
    "第三方/督军/法术.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包1/法术.htm",
    "第三方/瓦尔达的秘密尖塔/铳士/法术.htm",
    "第三方/歪曲之月/第七章/法术详述.htm",
    "第三方/火炬光下的克苏鲁/第四章/法术详述.htm",
    "第三方/探秘艾伯伦/第六章/法术.htm",
    "第三方/斯坦哈德的诡怖猎杀指南/法术.htm",
    "第三方/瓦尔达的秘密尖塔/玩家包2/法术.htm",
    "第三方/魔战士/附录B：新法术.htm",
    "第三方/憎恶魔窟/冒险工具书/法术.htm",
]

THIRD_SOURCE_TAG: dict[str, str] = {
    "塔尔多雷": "塔尔多雷",
    "艾弗瑞斯之巢": "艾巢",
    "玩家包": "鬼谷14",
    "德拉肯海姆": "德城",
    "谦卑林": "谦卑林战役",
    "谦卑林故事集": "谦卑林故事",
    "黯潮之书": "黯潮",
    "邪狱使": "邪狱使",
    "胧忆岛": "胧忆岛",
    "督军": "督军",
    "玩家包1": "尖塔Ⅰ",
    "玩家包2": "尖塔Ⅱ",
    "铳士": "铳士",
    "歪曲之月": "歪月",
    "火炬光下的克苏鲁": "克苏鲁",
    "憎恶魔窟": "憎恶魔窟",
    "探秘艾伯伦": "探秘艾伯伦",
    "斯坦哈德的诡怖猎杀指南": "斯坦哈德",
    "魔战士": "魔战士",
    
}

# 说明：原第三方法术列表生成器中此处写为 "尖塔1"/"尖塔2"，
# 为不静默改变现有输出排序，保留原映射（"尖塔Ⅰ "/"尖塔Ⅱ" 落回优先级 99）。
THIRD_SOURCE_PRIORITY: dict[str, int] = {
    "塔尔多雷": 1,
    "艾巢": 2,
    "鬼谷14": 3,
    "德城": 4,
    "谦卑林战役": 5,
    "谦卑林故事": 6,
    "黯潮": 7,
    "邪狱使": 8,
    "胧忆岛": 9,
    "督军": 10,
    "尖塔1": 11,
    "尖塔2": 12,
    "铳士": 13,
    "歪月": 14,
    "克苏鲁": 15,
    "憎恶魔窟": 16,
    "探秘艾伯伦": 17,
    "斯坦哈德": 18,
    "魔战士": 19,
}

THIRD_CLASS_LIST: list[str] = [
    "吟游诗人", "牧师", "德鲁伊", "圣武士", "游侠", "术士", "法师", "魔契师", "奇械师", "魔战士",
]

# 同名但并非同一法术：强制拆组，避免被误判为 legacy 重印。
# 格式与 OFFICIAL_SPELL_CONFLICT 一致：key -> 说明用组名。
# key 支持两种写法：
#   "spell_id@source_tag"  精确匹配某来源（推荐）
#   "spell_id"             该 ID 在所有来源都豁免#
THIRD_SPELL_LEGACY_EXEMPT: dict[str, str] = {
    "Bitter_Wind@黯潮":   "刺骨寒风_三环塑能",
    "Bitter_Wind@魔战士": "蚀骨阴风_戏法死灵",
}

# ============================================================
# Profile 定义（隔离两套表的配置与规则）
# ============================================================

@dataclass(frozen=True)
class SpellProfile:
    key: str
    display_name: str
    spell_files: list[str]
    source_tag: dict[str, str]
    source_priority: dict[str, int]
    source_date: dict[str, date]
    class_list: list[str]
    special_class: dict[str, str]
    fallback_class_display: str  # 原有表为 "无"，第三方表为 "特"
    spell_conflict: dict[str, str]
    legacy_mode: str             # "source_date" 或 "parse_order"
    source_resolver: str         # "official" 或 "third_party"
    html_template: str
    html_template_big: str
    class_output_suffix: str     # 原有表为 "法术速查.html"，第三方为 "合作法术速查.html"
    class_title_suffix: str      # 原有表为 "法术列表"，第三方为 "合作法术列表"
    big_output_path: str
    big_table_name: str          # 原有表为 "万法大全"，第三方为 "合作方万法大全"
    big_title: str               # 原有表为 "5E万法大全"，第三方为 "合作方万法大全"
    page_title: str
    header_title: str
    special_note: str = ""       # 大表模板里的灰色说明文字，仅官方表需要
    legacy_exempt: dict[str, str] = field(default_factory=dict)


OFFICIAL_PROFILE = SpellProfile(
    key="official",
    display_name="原有法术列表（官方/扩展）",
    spell_files=OFFICIAL_SPELL_FILES,
    source_tag=OFFICIAL_SOURCE_TAG,
    source_priority=OFFICIAL_SOURCE_PRIORITY,
    source_date=OFFICIAL_SOURCE_DATE,
    class_list=OFFICIAL_CLASS_LIST,
    special_class=OFFICIAL_SPECIAL_CLASS,
    fallback_class_display="无",
    spell_conflict=OFFICIAL_SPELL_CONFLICT,
    legacy_mode="source_date",
    source_resolver="official",
    html_template="../空白页模板/法术列表模板.htm",
    html_template_big="../空白页模板/法术大速查模板.htm",
    class_output_suffix="法术速查.html",
    class_title_suffix="法术列表",
    big_output_path="../速查/法术速查/5E万法大全.html",
    big_table_name="万法大全",
    big_title="5E万法大全",
    page_title="万法大全速查表",
    header_title="Elminster's All-Around Spell Book",
    special_note='<BR><FONT color=#808080 size=2>（职业筛选中的特殊包括荒州秘迹学法术、魔兽子职专属法术等难以归类于某一特定主职的法术）</FONT>',
)

THIRD_PROFILE = SpellProfile(
    key="third",
    display_name="第三方法术列表（合作方）",
    spell_files=THIRD_SPELL_FILES,
    source_tag=THIRD_SOURCE_TAG,
    source_priority=THIRD_SOURCE_PRIORITY,
    source_date={},
    class_list=THIRD_CLASS_LIST,
    special_class={},
    fallback_class_display="特",
    spell_conflict={},
    legacy_exempt=THIRD_SPELL_LEGACY_EXEMPT,
    legacy_mode="parse_order",
    source_resolver="third_party",
    html_template="../空白页模板/法术列表模板.htm",
    html_template_big="../空白页模板/法术大速查模板.htm",
    class_output_suffix="合作法术速查.html",
    class_title_suffix="合作法术列表",
    big_output_path="../速查/法术速查/合作方万法大全.html",
    big_table_name="合作方万法大全",
    big_title="合作方万法大全",
    page_title="合作万法速查表",
    header_title="Elminster's Otherworldly Spell Book",
)


# ============================================================
# 核心数据结构与解析器
# ============================================================

class Spell:
    def __init__(
        self,
        content: str,
        chm_path: str = "",
        source_tag: str = "PHB14",
        order: int = 0,
        profile: SpellProfile = OFFICIAL_PROFILE,
        quiet: bool = False,
    ) -> None:
        self.spell_name = ""
        self.spell_name_en = ""
        self.spell_id = ""
        self.spell_subline = ""
        self.spell_content = ""
        self.parse_order = order
        self.spell_classes: list[str] = []
        self.spell_class_display: list[str] = []
        self.spell_level = ""
        self.spell_action = ""
        self.spell_verbal = False
        self.spell_somatic = False
        self.spell_material = False
        self.spell_material_sp = False
        self.spell_ritual = False
        self.spell_concentration = False
        self.spell_school = ""
        self.spell_source_tag = source_tag
        self.spell_source_priority = profile.source_priority.get(source_tag, 99)
        self.spell_source_date = profile.source_date.get(source_tag, date.max)
        self.chm_path = chm_path
        self.legacy = False
        self._big_table_name = profile.big_table_name

        content = (
            content.strip()
            .replace("\r\n", "")
            .replace("\n", "")
            .replace("</H4>", "</H4>\n")
            .replace("<BR>", "\n")
            .replace("<BLOCKQUOTE", "\n\n<BLOCKQUOTE")
            .replace("<LI>", "\n<LI> · ")
            .replace("<P>", "\n<P>")
        )

        # 提取 id
        left = content.find('id="') + 4
        right = content.find('">', left)
        self.spell_id = content[left:right].strip()

        lines = BeautifulSoup(content, "html.parser").get_text().splitlines()
        self.spell_name, self.spell_name_en = lines[0].split("｜")
        self.spell_name = self.spell_name.strip()
        self.spell_name_en = self.spell_name_en.strip()

        self.spell_subline = lines[1].strip()
        self.spell_content = "\n".join(lines[2:]).strip()
        if not quiet:
            print(f"{self.spell_name} · {self.spell_subline}")

        line2 = lines[2] if len(lines) > 2 else ""
        line4 = lines[4] if len(lines) > 4 else ""
        line5 = lines[5] if len(lines) > 5 else ""

        if "仪式" in self.spell_subline or "或仪式" in line2:
            self.spell_ritual = True
        if "反应" in line2:
            self.spell_action = "反应"
        elif "附赠" in line2:
            self.spell_action = "附赠"
        elif "动作" in line2:
            self.spell_action = "动作"
        else:
            self.spell_action = "其他"

        if "专注" in line5:
            self.spell_concentration = True
        if "V" in line4:
            self.spell_verbal = True
        if "S" in line4:
            self.spell_somatic = True
        if "M" in line4:
            self.spell_material = True
            if "价值" in line4 or "耗材" in line4 or "消耗" in line4:
                self.spell_material_sp = True

        if "戏法" in self.spell_subline:
            self.spell_level = "戏法"
        elif "环" in self.spell_subline:
            for level in LEVEL_LIST[1:]:
                if level in self.spell_subline:
                    self.spell_level = level
                    break
        else:
            print(f"{self.spell_name} 解析出错！未能在[{self.spell_subline}]行找到环阶信息")

        for school in SCHOOL_LIST:
            if school in self.spell_subline:
                self.spell_school = school
                break

        # 特殊类别优先识别（仅当 profile.special_class 非空时生效）
        for special, short in profile.special_class.items():
            if special in self.spell_subline:
                self.spell_classes = ["特殊"]
                self.spell_class_display = [short]
                break

        # 未匹配特殊类别时，识别普通职业
        if not self.spell_class_display:
            for _class in profile.class_list:
                if _class in self.spell_subline:
                    self.spell_classes.append(_class)

            if "邪术师" in self.spell_subline:
                self.spell_classes.append("魔契师")

            if not self.spell_classes:
                self.spell_classes = ["特殊"]
                self.spell_class_display = [profile.fallback_class_display]
            else:
                self.spell_class_display = [SHORT_CUT[_class] for _class in self.spell_classes]

    def output_id_and_link(self, _class: str = "") -> str:
        if not _class:
            _class = self._big_table_name

        display_name = self.spell_name + self.spell_name_en
        if _class in ["法师"]:
            display_name = f"{self.spell_school} - {display_name}"

        if self.legacy:
            id_and_link = f'<a class="legacy" href="{self.chm_path}#{self.spell_id}">{display_name}</a>'
        else:
            id_and_link = f'<a href="{self.chm_path}#{self.spell_id}">{display_name}</a>'

        if _class == self._big_table_name:
            tags = [
                self.spell_school,
                self.spell_action,
                " ".join(self.spell_classes),
                self.spell_level,
                self.spell_source_tag,
                "言语" if self.spell_verbal else "非言",
                "姿势" if self.spell_somatic else "非姿",
                "材料" if self.spell_material else "非材",
            ]
            if self.spell_material_sp:
                tags.append("价耗")
            elif self.spell_material:
                tags.append("无价")
            tags.append("仪式" if self.spell_ritual else "非仪")
            tags.append("专注" if self.spell_concentration else "非专")

            labels = [
                id_and_link,
                self.spell_level,
                self.spell_school,
                " ".join(self.spell_class_display),
                self.spell_action,
                "V" if self.spell_verbal else "×",
                "S" if self.spell_somatic else "×",
                "M*" if self.spell_material_sp else ("M" if self.spell_material else "×"),
                "√" if self.spell_ritual else "×",
                "√" if self.spell_concentration else "×",
                self.spell_source_tag,
            ]
            id_and_link = (
                f'<TR tags="{" ".join(tags)}" spell="{self.spell_name}{self.spell_name_en}">\r\n'
                f'<TD>{"</TD>\r\n<TD>".join(labels)}</TD>\r\n</TR>'
            )
        elif self.spell_source_tag not in ["", "PHB14", "PHB24"]:
            id_and_link += f"<sup>{self.spell_source_tag}</sup>"

        return id_and_link

    def output_database(self) -> list[str]:
        return [
            self.spell_name,
            self.spell_name_en,
            self.spell_source_tag,
            "法术",
            self.spell_subline,
            self.spell_content,
        ]


@dataclass
class SourceStat:
    source_tag: str
    total: int = 0
    current: int = 0
    legacy: int = 0


@dataclass
class DuplicateIdWarning:
    source_tag: str
    spell_id: str
    first_name: str
    second_name: str
    chm_path: str


@dataclass
class ProfileReport:
    profile_key: str
    profile_name: str
    parsed_count: int = 0
    output_total: int = 0
    unique_spells: int = 0
    legacy_entries: int = 0
    multi_source_groups: int = 0
    source_stats: list[SourceStat] = field(default_factory=list)
    duplicate_warnings: list[DuplicateIdWarning] = field(default_factory=list)
    written_files: list[str] = field(default_factory=list)


def resolve_chm_path(file_path: str) -> str:
    """将磁盘绝对路径转为相对仓库根目录的 CHM 路径（不硬编码仓库目录名）。"""
    normalized = file_path.replace("\\", "/")
    if "DND5e_chm/" in normalized:
        return normalized.split("DND5e_chm/", 1)[1]
    return get_path_relative(file_path).replace("\\", "/")


def resolve_source(chm_path: str, profile: SpellProfile) -> tuple[str, str]:
    """按 profile 规则从 chm_path 提取 (book_name, source_tag)。"""
    parts = chm_path.split("/")
    if profile.source_resolver == "official":
        book = parts[0]
        if book == "模组" and len(parts) > 1:
            book = parts[1]
            source = profile.source_tag.get(book, book)
        else:
            source = profile.source_tag.get(book, book)
        return book, source

    book = parts[1] if len(parts) > 1 else parts[0]
    if book in ("鬼魅幽谷", "瓦尔达的秘密尖塔") and len(parts) >= 3:
        sub = parts[2]
        source = profile.source_tag.get(sub, sub)
    else:
        source = profile.source_tag.get(book, book)
    return book, source


def _sort_sources_for_report(source_tags: list[str], profile: SpellProfile) -> list[str]:
    configured_order = list(dict.fromkeys(profile.source_tag.values()))
    order_map = {tag: idx for idx, tag in enumerate(configured_order)}
    return sorted(source_tags, key=lambda t: (order_map.get(t, 9999), t))


def run_profile(
    profile: SpellProfile,
    base_dir: str | None = None,
    quiet: bool = False,
    dry_run: bool = False,
    walker: Callable = walk_through_files,
) -> ProfileReport:
    """
    在完全隔离的局部状态中执行单个法术列表生成流程。
    base_dir 默认为 Generator/ 目录；测试时可传入临时目录以隔离读写。
    """
    work_dir = base_dir if base_dir is not None else os.path.dirname(os.path.abspath(__file__))

    class_spell_list: dict[str, dict[str, list[Spell]]] = {
        c: {level: [] for level in LEVEL_LIST} for c in profile.class_list
    }
    raw_big_list: dict[str, Spell] = {}
    parse_counter = 0
    duplicate_warnings: list[DuplicateIdWarning] = []

    def process_file(file_path: str, file_name: str) -> None:
        nonlocal parse_counter
        with open(file_path, mode="r", encoding="gbk") as f:
            data = f.read()

        body_start = data.find("<body>")
        body_end = data.find("</body>")
        if body_start == -1 or body_end == -1:
            return
        body = data[body_start + 6:body_end]
        contents = [("<H4" + part).strip() for part in body.split("<H4")[1:] if part.strip() != ""]

        chm_path = resolve_chm_path(file_path)
        book, source = resolve_source(chm_path, profile)
        if not quiet:
            print(f"开始寻找 {book} 内的资源。")

        for content in contents:
            parse_counter += 1
            spell = Spell(content, chm_path, source, order=parse_counter, profile=profile, quiet=quiet)

            for _class in spell.spell_classes:
                class_spell_list.setdefault(_class, {})
                class_spell_list[_class].setdefault(spell.spell_level, [])
                class_spell_list[_class][spell.spell_level].append(spell)

            key = f"{spell.spell_id}__{spell.spell_source_tag}"
            if key in raw_big_list:
                prev = raw_big_list[key]
                duplicate_warnings.append(
                    DuplicateIdWarning(
                        source_tag=spell.spell_source_tag,
                        spell_id=spell.spell_id,
                        first_name=prev.spell_name,
                        second_name=spell.spell_name,
                        chm_path=chm_path,
                    )
                )
            raw_big_list[key] = spell

    for target in profile.spell_files:
        walker(process_file, target)

    # 1. 按“法术归组 ID”分组（去重统计独立法术）
    spell_groups: dict[str, list[Spell]] = defaultdict(list)
    exempt_spell_keys: set[str] = set()
    for spell in raw_big_list.values():
        composite = f"{spell.spell_id}@{spell.spell_source_tag}"
        exempt_group = profile.legacy_exempt.get(
            composite, profile.legacy_exempt.get(spell.spell_id)
        )
        if exempt_group is not None:
            exempt_spell_keys.add(composite)
            group_id = f"__no_legacy__{exempt_group}__{composite}"
        else:
            group_id = profile.spell_conflict.get(spell.spell_id, spell.spell_id)
        spell_groups[group_id].append(spell)

    # 2. 按各表既有规则排序并标记 legacy
    big_spell_list: dict[str, Spell] = {}
    big_spell_list_keys: list[str] = []
    multi_source_groups = 0

    for _, spells in spell_groups.items():
        if len(spells) > 1:
            multi_source_groups += 1

        if profile.legacy_mode == "source_date":
            spells.sort(key=lambda s: s.spell_source_date, reverse=True)
        else:
            spells.sort(key=lambda s: s.parse_order, reverse=True)

        for i, spell in enumerate(spells):
            composite = f"{spell.spell_id}@{spell.spell_source_tag}"
            if composite in exempt_spell_keys:
                spell.legacy = False
            else:
                spell.legacy = (i != 0)
            if spell.legacy:
                key = f"zzzzzzzzz{spell.spell_id}__{spell.spell_source_tag}"
            else:
                key = f"{spell.spell_id}__{spell.spell_source_tag}"
            big_spell_list[key] = spell
            big_spell_list_keys.append(key)

    big_spell_list_keys.sort()

    # 3. 统计各来源条目数（严格基于去重后的 big_spell_list，保证 total == current + legacy 且无重复计数）
    stat_map: dict[str, SourceStat] = {}
    for key in big_spell_list_keys:
        sp = big_spell_list[key]
        st = stat_map.setdefault(sp.spell_source_tag, SourceStat(source_tag=sp.spell_source_tag))
        st.total += 1
        if sp.legacy:
            st.legacy += 1
        else:
            st.current += 1

    ordered_tags = _sort_sources_for_report(list(stat_map.keys()), profile)
    source_stats = [stat_map[tag] for tag in ordered_tags]

    report = ProfileReport(
        profile_key=profile.key,
        profile_name=profile.display_name,
        parsed_count=parse_counter,
        output_total=len(big_spell_list_keys),
        unique_spells=len(spell_groups),
        legacy_entries=sum(1 for s in big_spell_list.values() if s.legacy),
        multi_source_groups=multi_source_groups,
        source_stats=source_stats,
        duplicate_warnings=duplicate_warnings,
    )

    if dry_run:
        return report

    # 4. 读取模板并写出目标文件（仅写入当前 profile 所属文件，绝不覆盖/删除另一张表）
    tpl_path = os.path.normpath(os.path.join(work_dir, profile.html_template))
    tpl_big_path = os.path.normpath(os.path.join(work_dir, profile.html_template_big))

    with open(tpl_path, mode="r", encoding="gbk") as f:
        template = f.read()
    with open(tpl_big_path, mode="r", encoding="gbk") as f:
        template_big = f.read()

    for c in profile.class_list:
        if c in CLASS_TABLE_BLACKLIST:
            continue
        contents: list[str] = []
        for level in LEVEL_LIST:
            level_spells = class_spell_list[c][level]
            if level_spells:
                sorted_spells = [sp for sp in level_spells if not sp.legacy]
                sorted_spells.sort(key=lambda x: (x.spell_source_priority, x.spell_name_en))
                links = "<br>\n".join(sp.output_id_and_link(c) for sp in sorted_spells)
                contents.append(f"<h2>{level}</h2>\n<p>{links}</p>")

        out_class_path = os.path.normpath(
            os.path.join(work_dir, "../速查/法术速查", f"{c}{profile.class_output_suffix}")
        )
        os.makedirs(os.path.dirname(out_class_path), exist_ok=True)
        with open(out_class_path, mode="w", encoding="gbk") as f:
            f.write(
                template.replace("法术列表模板", f"{c}{profile.class_title_suffix}")
                .replace("{{内容}}", "\n".join(contents))
            )
        report.written_files.append(out_class_path)

    out_big_path = os.path.normpath(os.path.join(work_dir, profile.big_output_path))
    os.makedirs(os.path.dirname(out_big_path), exist_ok=True)
    big_rows = "\n".join(
        big_spell_list[spell_key].output_id_and_link(_class=profile.big_table_name)
        for spell_key in big_spell_list_keys
    )
    final_html = render_big_template(
        template_big,
        page_title=profile.page_title,
        header_title=profile.header_title,
        source_tags=list(profile.source_tag.values()),
        content=big_rows,
        class_values=[*profile.class_list, "特殊"],
        special_note=profile.special_note,
    )
    with open(out_big_path, mode="w", encoding="gbk") as f:
        f.write(final_html)
    report.written_files.append(out_big_path)

    return report


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad_display(text: str, width: int) -> str:
    pad = max(0, width - _display_width(text))
    return text + (" " * pad)


def format_report(reports: list[ProfileReport], dry_run: bool = False) -> str:
    """格式化最终生成报告，清晰展示总数、独立法术数、跨来源 legacy 与分来源统计。"""
    lines: list[str] = []
    lines.append("")
    lines.append("=" * 64)
    lines.append("法术列表生成报告" + ("（Dry-Run 演练，未写入文件）" if dry_run else ""))
    lines.append("=" * 64)

    for rep in reports:
        lines.append(f"\n【{rep.profile_name}】")
        lines.append(
            f"  大表输出条目总数: {rep.output_total}（含旧版归档）"
            f" | 去重独立法术数: {rep.unique_spells}"
            f" | 旧版(legacy)条目: {rep.legacy_entries}"
            f" | 跨多来源法术组: {rep.multi_source_groups}"
        )
        lines.append("  按来源统计（总条目 = 现行 + 旧版；各来源总条目之和 = 大表输出条目总数）：")
        lines.append(f"  {_pad_display('来源', 16)} {'总条目':>6} {'现行':>6} {'旧版(legacy)':>12}")
        lines.append(f"  {'-' * 46}")
        total_sum = 0
        current_sum = 0
        legacy_sum = 0
        for st in rep.source_stats:
            total_sum += st.total
            current_sum += st.current
            legacy_sum += st.legacy
            lines.append(
                f"  {_pad_display(st.source_tag, 16)} {st.total:>6} {st.current:>6} {st.legacy:>12}"
            )
        lines.append(f"  {'-' * 46}")
        lines.append(f"  {_pad_display('合计', 16)} {total_sum:>6} {current_sum:>6} {legacy_sum:>12}")

        if rep.duplicate_warnings:
            lines.append(f"  [警告] 发现 {len(rep.duplicate_warnings)} 处同来源重复 id（大表按后出现者覆盖）：")
            for w in rep.duplicate_warnings:
                lines.append(
                    f"    - 来源[{w.source_tag}] id={w.spell_id}: "
                    f"「{w.first_name}」被「{w.second_name}」覆盖 ({w.chm_path})"
                )

        if not dry_run:
            lines.append(f"  已生成文件数: {len(rep.written_files)}")
            if rep.written_files:
                lines.append(f"  大表输出路径: {rep.written_files[-1]}")

    if len(reports) > 1:
        all_output = sum(r.output_total for r in reports)
        all_unique = sum(r.unique_spells for r in reports)
        all_legacy = sum(r.legacy_entries for r in reports)
        lines.append("\n【双表总览】")
        lines.append(
            f"  两张表输出条目合计: {all_output}"
            f" | 独立法术合计（各自表内去重）: {all_unique}"
            f" | 旧版条目合计: {all_legacy}"
        )

    lines.append("=" * 64)
    return "\n".join(lines)


def normalize_mode(raw: str | None) -> str:
    mapping = {
        "1": "official",
        "official": "official",
        "orig": "official",
        "2": "third",
        "third": "third",
        "third_party": "third",
        "3": "both",
        "both": "both",
        "all": "both",
    }
    if raw is None:
        return "official"
    key = raw.strip().lower()
    if key not in mapping:
        raise ValueError(f"不支持的模式参数: {raw!r}（可选值: official/1, third/2, both/3）")
    return mapping[key]


def prompt_mode_interactive() -> str:
    print("请选择法术列表生成模式：")
    print("  1. 仅生成原有法术列表（官方/扩展）")
    print("  2. 仅生成第三方法术列表（合作方）")
    print("  3. 同时生成两张表")
    choice = input("请输入选项 [1/2/3]（直接回车默认 1）: ").strip()
    if choice == "":
        return "official"
    return normalize_mode(choice)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="DND5e 不全书 - 统一法术列表生成器（支持仅原有 / 仅第三方 / 同时生成）",
    )
    parser.add_argument(
        "-m",
        "--mode",
        default=None,
        help="生成模式：official(1)=仅原有，third(2)=仅第三方，both(3)=同时生成两张表",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="静默模式：不逐条打印法术解析过程，仅输出报告",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="演练模式：仅解析与输出统计报告，不写入任何 HTML 文件",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.mode is not None:
        mode = normalize_mode(args.mode)
    elif sys.stdin is not None and sys.stdin.isatty():
        mode = prompt_mode_interactive()
    else:
        mode = "official"

    profiles: list[SpellProfile] = []
    if mode in ("official", "both"):
        profiles.append(OFFICIAL_PROFILE)
    if mode in ("third", "both"):
        profiles.append(THIRD_PROFILE)

    # 静默状态由脚本内 QUIET 开关主导；命令行 -q 只能追加静默，不能解除脚本内静默
    quiet = QUIET or args.quiet
    reports = [
        run_profile(profile, quiet=quiet, dry_run=args.dry_run)
        for profile in profiles
    ]
    print(format_report(reports, dry_run=args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
