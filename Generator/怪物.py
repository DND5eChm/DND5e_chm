# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 统一怪物速查生成器

整合原「怪物速查生成器.py」与「第三方怪物速查生成器.py」，
支持三种运行模式（仅原有 / 仅第三方 / 同时生成），并输出按来源统计报告。
"""

from __future__ import annotations

from dataclasses import dataclass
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
    decode_html_bytes,
    format_generator_report,
    normalize_mode,
    prompt_mode_interactive,
    read_template_multi_encoding,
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
# 共享基础常量
# ============================================================

SIZE_LIST: list[str] = ["微型", "小型", "中型", "大型", "巨型"]
TYPE_LIST: list[str] = [
    "异怪", "野兽", "天族", "构装", "龙类", "元素", "妖精",
    "邪魔", "巨人", "类人", "怪兽", "泥怪", "植物", "亡灵",
]
CR_LIST: list[str] = ["0", "1/8", "1/4", "1/2"] + [str(i) for i in range(1, 31)]

LEGACY_SOURCE_TAGS: frozenset[str] = frozenset({"MM14", "VGM", "MTF"})


# ============================================================
# 原有怪物速查（官方/扩展）配置
# ============================================================

OFFICIAL_MONSTER_FILES: list[str] = [
    "怪物图鉴2025",
    "艾伯伦：从终末战争中崛起/第六章",
    "DNDBeyond/错位怪物1",
    "被遗忘的国度/洛温初光/洛温怪物",
    "被遗忘的国度/耐瑟瑞尔/耐瑟怪物",
    "被遗忘的国度/费伦冒险/第九章",
    "艾伯伦：奇械锻炉/数据卡",
    "鸦阁魔域：魔障深藏/第二章/领主",
    "鸦阁魔域：魔障深藏/第五章",
    "DNDBeyond/错位怪物2",
]

OFFICIAL_SOURCE_TAG: dict[str, str] = {
    "怪物图鉴2025": "MM25",
    "艾伯伦：从终末战争中崛起": "ERLW",
    "费伦冒险": "FR",
    "洛温初光": "LFL",
    "耐瑟瑞尔": "NF",
    "艾伯伦：奇械锻炉": "EFA",
    "鸦阁魔域：魔障深藏": "RHW",
    "错位怪物1": "错位1",
    "错位怪物2": "错位2",
}

OFFICIAL_SOURCE_PRIORITY: dict[str, int] = {
    "MM25": 0,  # 最高优先级
    "ERLW": 1,
    "FR": 1,
    "LFL": 2,
    "NF": 3,
    "EFA": 4,
    "RHW": 5,
    "错位1": 6,
    "错位2": 7,
}


# ============================================================
# 第三方怪物速查（合作方）配置
# ============================================================

THIRD_MONSTER_FILES: list[str] = [
    "第三方/火炬光下的克苏鲁/第七章",
    "第三方/拳斗士/斗殴者",
    "第三方/歪曲之月/附录A",
    "第三方/邪狱使/家臣",
    "第三方/瓦尔达的秘密尖塔/玩家包2/魔宠",
    "第三方/吸血鬼：避世潜藏/附录A",
    "第三方/督军/非玩家角色",
    "第三方/德拉肯海姆/附录A",
    "第三方/德拉肯海姆/附录B",
]

THIRD_SOURCE_TAG: dict[str, str] = {
    "邪狱使": "邪狱使",
    "督军": "督军",
    "德拉肯海姆":"德城",
    "歪曲之月": "歪月",
    "火炬光下的克苏鲁": "克苏鲁",
    "拳斗士": "拳斗士",
    "瓦尔达的秘密尖塔": "尖塔Ⅱ",
    "吸血鬼：避世潜藏": "吸血鬼",
}

THIRD_SOURCE_PRIORITY: dict[str, int] = {
    "邪狱使": 0,
    "督军": 1,
    "德城14": 1,
    "尖塔Ⅱ": 2,
    "歪月": 3,
    "克苏鲁": 4,
    "拳斗士": 5,
    "吸血鬼": 6,
}


# ============================================================
# Profile 定义
# ============================================================

@dataclass(frozen=True)
class MonsterProfile:
    key: str
    display_name: str
    monster_files: list[str]
    source_tag: dict[str, str]
    source_priority: dict[str, int]
    sub_book_roots: tuple[str, ...]
    html_template_big: str
    output_path: str
    page_title: str
    header_title: str


OFFICIAL_PROFILE = MonsterProfile(
    key="official",
    display_name="原有怪物速查（官方/扩展）",
    monster_files=OFFICIAL_MONSTER_FILES,
    source_tag=OFFICIAL_SOURCE_TAG,
    source_priority=OFFICIAL_SOURCE_PRIORITY,
    sub_book_roots=("被遗忘的国度", "DNDBeyond"),
    html_template_big="../空白页模板/怪物大速查模板.htm",
    output_path="../速查/5E万兽大全.html",
    page_title="万兽大全速查表",
    header_title="Corellon's All Charming Concubines",
)

THIRD_PROFILE = MonsterProfile(
    key="third",
    display_name="第三方怪物速查（合作方）",
    monster_files=THIRD_MONSTER_FILES,
    source_tag=THIRD_SOURCE_TAG,
    source_priority=THIRD_SOURCE_PRIORITY,
    sub_book_roots=("被遗忘的国度", "第三方"),
    html_template_big="../空白页模板/怪物大速查模板.htm",
    output_path="../速查/合作万兽大全.html",
    page_title="合作万兽速查表",
    header_title="Corellon's Otherworldly Charming Concubines",
)


# ============================================================
# 核心数据结构与解析器
# ============================================================

class Monster:
    def __init__(
        self,
        content: str,
        chm_path: str = "",
        source_tag: str = "MM25",
        profile: MonsterProfile = OFFICIAL_PROFILE,
        quiet: bool = False,
    ) -> None:
        self.monster_name = ""
        self.monster_id = ""
        self.monster_subline = ""
        self.monster_size = ""
        self.monster_size_tag = ""
        self.monster_type = ""
        self.monster_type_tag = ""
        self.monster_tag = ""
        self.monster_cr = ""
        self.monster_legendary = "无"

        self.monster_source_tag = source_tag
        self.monster_source_priority = profile.source_priority.get(source_tag, 99)

        self.chm_path = chm_path
        self.legacy = False

        try:
            soup = BeautifulSoup(content, "html.parser")

            h5_tag = soup.find("h5")
            if h5_tag:
                self.monster_name = h5_tag.get_text().strip()
                self.monster_id = h5_tag.get("id", "").strip()
                if not self.monster_id:
                    self.monster_id = f"unknown_{hash(content) % 10000}"
            else:
                self.monster_name = "未知怪物"
                self.monster_id = f"unknown_{hash(content) % 10000}"

            subline_element = None
            if h5_tag:
                next_sibling = h5_tag.find_next_sibling()
                while next_sibling:
                    if next_sibling.name == "div" and "sub-line" in next_sibling.get("class", []):
                        subline_element = next_sibling
                        break
                    elif next_sibling.name == "div" and any(
                        size in next_sibling.get_text() for size in SIZE_LIST
                    ):
                        subline_element = next_sibling
                        break
                    next_sibling = next_sibling.find_next_sibling()

            if subline_element:
                self.monster_subline = subline_element.get_text().strip()
            else:
                all_text = soup.get_text()
                lines = [line.strip() for line in all_text.splitlines() if line.strip()]
                for line in lines[1:4]:
                    if any(size in line for size in SIZE_LIST):
                        self.monster_subline = line
                        break
                if not self.monster_subline and len(lines) > 1:
                    self.monster_subline = lines[1]

            # 解析体型
            if "超巨型" in self.monster_subline:
                self.monster_size_tag = "超型"
                self.monster_size = "超巨型"
            else:
                matched_sizes = [size for size in SIZE_LIST if size in self.monster_subline]
                matched_sizes.sort(key=self.monster_subline.find)
                if matched_sizes:
                    self.monster_size_tag = " ".join(matched_sizes)
                    self.monster_size = "/".join(matched_sizes)

            # 解析类型
            matched_types = [t for t in TYPE_LIST if t in self.monster_subline]
            matched_types.sort(key=self.monster_subline.find)
            if matched_types:
                self.monster_type_tag = " ".join(matched_types)
                self.monster_type = "/".join(matched_types)

            # 解析标签
            if "（" in self.monster_subline and "）" in self.monster_subline:
                left = self.monster_subline.find("（") + 1
                right = self.monster_subline.find("）", left)
                if right > left:
                    self.monster_tag = self.monster_subline[left:right].strip()

            self._parse_cr_improved(soup)
            self._parse_legendary_actions(soup)

        except Exception as e:
            if not quiet:
                print(f"初始化怪物时出错: {e}")
            self.monster_name = "未知怪物"
            self.monster_id = f"unknown_{hash(content) % 10000}"
            self.monster_subline = "未知类型"
            self.monster_size = "中型"
            self.monster_type = "怪兽"
            self.monster_tag = ""
            self.monster_cr = "0"
            self.monster_legendary = "无"

    def _parse_cr_improved(self, soup: BeautifulSoup) -> None:
        self.monster_cr = "0"

        cr_tags = soup.find_all(
            ["strong", "b"],
            string=lambda text: text and ("CR" in text or "挑战等级" in text),
        )
        for tag in cr_tags:
            parent = tag.parent
            if parent:
                self._extract_cr_from_text(parent.get_text())
                if self.monster_cr != "0":
                    return

        for td in soup.find_all("td"):
            td_text = td.get_text()
            if "CR" in td_text or "挑战等级" in td_text:
                self._extract_cr_from_text(td_text)
                if self.monster_cr != "0":
                    return

        all_text = soup.get_text()
        for line in (l.strip() for l in all_text.splitlines() if l.strip()):
            if "CR" in line or "挑战等级" in line:
                self._extract_cr_from_text(line)
                if self.monster_cr != "0":
                    return

    def _extract_cr_from_text(self, text: str) -> bool:
        cr_patterns = [
            r"CR\s*(?:</(?:strong|b)>)?\s*(\d+(?:/\d+)?)",
            r"挑战等级\s*(?:</(?:strong|b)>)?\s*(\d+(?:/\d+)?)",
            r"CR\s*(?:</(?:strong|b)>)?\s*：\s*(\d+(?:/\d+)?)",
            r"挑战等级\s*(?:</(?:strong|b)>)?\s*：\s*(\d+(?:/\d+)?)",
        ]
        for pattern in cr_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                cr_value = match.group(1)
                if cr_value in CR_LIST:
                    self.monster_cr = cr_value
                    return True
        return False

    def _parse_legendary_actions(self, soup: BeautifulSoup) -> None:
        self.monster_legendary = "无"
        for h6 in soup.find_all("h6"):
            h6_text = h6.get_text()
            if "传奇动作" in h6_text and "Legendary Actions" in h6_text:
                self.monster_legendary = "有"
                return

        all_text = soup.get_text()
        if "传奇动作Legendary Actions" in all_text or "传奇动作 Legendary Actions" in all_text:
            self.monster_legendary = "有"

    def output_id_and_link(self, _class: str = "万兽大全") -> str:
        display_name = self.monster_name
        if self.monster_source_tag in LEGACY_SOURCE_TAGS:
            id_and_link = (
                f'<a class=legacy href="{self.chm_path}#{self.monster_id}">{display_name}</a>'
            )
        else:
            id_and_link = f'<a href="{self.chm_path}#{self.monster_id}">{display_name}</a>'

        if _class == "万兽大全":
            tags = [
                self.monster_size_tag,
                self.monster_type_tag,
                self.monster_legendary,
                self.monster_cr,
                self.monster_source_tag,
            ]
            labels = [
                id_and_link,
                self.monster_size,
                self.monster_type,
                self.monster_legendary,
                self.monster_cr,
                self.monster_source_tag,
            ]
            id_and_link = (
                f'<TR tags="{" ".join(tags)}" monster="{self.monster_name}">\r\n'
                f'<TD>{"</TD>\r\n<TD>".join(labels)}</TD>\r\n</TR>'
            )
        return id_and_link

    def output_database(self) -> list[str]:
        return [self.monster_name, self.monster_source_tag, "怪物", self.monster_subline]


def resolve_source(chm_path: str, profile: MonsterProfile) -> str:
    parts = chm_path.split("/")
    book = parts[0]
    if book in profile.sub_book_roots and len(parts) > 1:
        book = parts[1]
        return profile.source_tag.get(book, book)
    return profile.source_tag.get(book, book)


def run_profile(
    profile: MonsterProfile,
    base_dir: str | None = None,
    quiet: bool = False,
    dry_run: bool = False,
    walker: Callable = walk_through_files,
) -> GeneratorReport:
    """在完全隔离的局部状态中执行单个怪物速查生成流程。"""
    work_dir = base_dir if base_dir is not None else os.path.dirname(os.path.abspath(__file__))

    big_monster_list: dict[str, Monster] = {}
    big_monster_list_keys: list[str] = []
    parsed_count = 0
    parse_errors = 0
    duplicate_warnings: list[DuplicateWarning] = []

    def process_file(file_path: str, file_name: str) -> None:
        nonlocal parsed_count, parse_errors
        try:
            with open(file_path, mode="rb") as f:
                raw_data = f.read()

            data = decode_html_bytes(raw_data, file_path)
            body_start = data.find("<body>")
            body_end = data.find("</body>")
            if body_start == -1 or body_end == -1:
                if not quiet:
                    print(f"警告: {file_path} 不是有效的HTML文件，跳过处理")
                return

            body = data[body_start + 6:body_end]
            soup = BeautifulSoup(body, "html.parser")
            h5_tags = soup.find_all("h5")

            contents: list[str] = []
            for h5_tag in h5_tags:
                content_elements: list[str] = []
                current = h5_tag
                while current:
                    content_elements.append(str(current))
                    current = current.next_sibling
                    if current and current.name == "h5":
                        break
                if content_elements:
                    content = "".join(content_elements)
                    if content.strip():
                        contents.append(content)

            chm_path = resolve_chm_path(file_path)
            source = resolve_source(chm_path, profile)

            for i, content in enumerate(contents):
                try:
                    monster = Monster(content, chm_path, source, profile=profile, quiet=quiet)
                    if not monster.monster_name or monster.monster_name == "未知怪物":
                        parse_errors += 1
                        if not quiet:
                            print(f"跳过无效条目 {i + 1}: 无法获取怪物名称")
                        continue

                    parsed_count += 1
                    if monster.monster_id in big_monster_list:
                        prev = big_monster_list[monster.monster_id]
                        prev.legacy = True
                        legacy_key = "zzzzzzzzz" + monster.monster_id
                        big_monster_list[legacy_key] = prev
                        big_monster_list_keys.append(legacy_key)
                        duplicate_warnings.append(
                            DuplicateWarning(
                                item_id=monster.monster_id,
                                first_name=prev.monster_name,
                                first_source=prev.monster_source_tag,
                                second_name=monster.monster_name,
                                second_source=monster.monster_source_tag,
                                chm_path=chm_path,
                                kept_as_legacy=True,
                            )
                        )

                    big_monster_list[monster.monster_id] = monster
                    if monster.monster_id not in big_monster_list_keys:
                        big_monster_list_keys.append(monster.monster_id)
                except Exception as e:
                    parse_errors += 1
                    if not quiet:
                        print(f"解析第 {i + 1} 个条目时出错: {e}")
        except Exception as e:
            parse_errors += 1
            if not quiet:
                print(f"处理文件 {file_path} 时发生错误: {e}")

    for target in profile.monster_files:
        if not quiet:
            print(f"开始处理文件: {target}")
        walker(process_file, target)

    big_monster_list_keys.sort()

    # 严格基于最终输出键集合统计各来源数量（保证 total == current + legacy 且无重复计数）
    stat_map: dict[str, SourceStat] = {}
    unique_ids: set[str] = set()
    legacy_entries = 0
    for key in big_monster_list_keys:
        m = big_monster_list[key]
        unique_ids.add(m.monster_id)
        st = stat_map.setdefault(
            m.monster_source_tag,
            SourceStat(source_tag=m.monster_source_tag),
        )
        st.total += 1
        if m.legacy or key.startswith("zzzzzzzzz"):
            st.legacy += 1
            legacy_entries += 1
        else:
            st.current += 1

    ordered_tags = sort_sources_for_report(
        list(stat_map.keys()),
        list(profile.source_tag.values()),
    )
    source_stats = [stat_map[tag] for tag in ordered_tags]

    report = GeneratorReport(
        category="monster",
        profile_key=profile.key,
        profile_name=profile.display_name,
        parsed_count=parsed_count,
        output_total=len(big_monster_list_keys),
        unique_count=len(unique_ids),
        legacy_entries=legacy_entries,
        parse_errors=parse_errors,
        supports_legacy=True,
        source_stats=source_stats,
        duplicate_warnings=duplicate_warnings,
    )

    if dry_run:
        return report

    tpl_path = os.path.normpath(os.path.join(work_dir, profile.html_template_big))
    if not os.path.exists(tpl_path):
        raise FileNotFoundError(f"找不到模板文件: {tpl_path}")

    template_big = read_template_multi_encoding(tpl_path)

    monster_rows: list[str] = []
    for key in big_monster_list_keys:
        monster_rows.append(big_monster_list[key].output_id_and_link(_class="万兽大全"))

    joined_rows = "\n".join(monster_rows)
    final_content = render_big_template(
        template_big,
        page_title=profile.page_title,
        header_title=profile.header_title,
        source_tags=list(profile.source_tag.values()),
        content=joined_rows,
    )

    out_path = os.path.normpath(os.path.join(work_dir, profile.output_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, mode="w", encoding="gbk", errors="ignore") as f:
        f.write(final_content)
    report.written_files.append(out_path)

    return report


def format_report(reports: list[GeneratorReport], dry_run: bool = False) -> str:
    return format_generator_report(
        title="怪物速查生成报告",
        item_noun="怪物",
        reports=reports,
        dry_run=dry_run,
    )


def get_profiles_for_mode(mode: str) -> list[MonsterProfile]:
    profiles: list[MonsterProfile] = []
    if mode in ("official", "both"):
        profiles.append(OFFICIAL_PROFILE)
    if mode in ("third", "both"):
        profiles.append(THIRD_PROFILE)
    return profiles


def main(argv: list[str] | None = None) -> int:
    parser = build_mode_arg_parser(
        description="DND5e 不全书 - 统一怪物速查生成器（支持仅原有 / 仅第三方 / 同时生成）",
        item_label="怪物",
    )
    args = parser.parse_args(argv)

    if args.mode is not None:
        mode = normalize_mode(args.mode)
    elif sys.stdin is not None and sys.stdin.isatty():
        mode = prompt_mode_interactive(
            subject_name="怪物速查",
            official_label="仅生成原有怪物速查（5E万兽大全.html）",
            third_label="仅生成第三方怪物速查（合作万兽大全.html）",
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
