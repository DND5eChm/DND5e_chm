# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 统一背景速查生成器

整合原「背景速查生成器.py」与「第三方背景速查生成器.py」，
支持三种运行模式（仅原有 / 仅第三方 / 同时生成），并输出按来源统计报告。3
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

ABILITY_LIST: list[str] = [
    "力量",
    "敏捷",
    "体质",
    "感知",
    "智力",
    "魅力",
]

SKILL_LIST: list[str] = [
    "特技",
    "驯兽",
    "奥秘",
    "运动",
    "欺瞒",
    "历史",
    "洞悉",
    "威吓",
    "调查",
    "医药",
    "自然",
    "察觉",
    "表演",
    "游说",
    "宗教",
    "巧手",
    "隐匿",
    "求生",
]


# ============================================================
# 原有背景速查（官方/扩展）配置
# ============================================================

OFFICIAL_BACKGROUND_FILES: list[str] = [
    "玩家手册2024/角色起源/背景",
    "被遗忘的国度/费伦英雄/第一章/背景",
    "被遗忘的国度/洛温初光/背景",
    "被遗忘的国度/阿斯代伦/背景",
    "艾伯伦：奇械锻炉/第二章/背景",
    "鸦阁魔域：魔障深藏/第一章/背景",
    "启封奥秘/第一章/背景",
]

OFFICIAL_SOURCE_TAG: dict[str, str] = {
    "玩家手册2024": "PHB24",
    "启封奥秘": "AU",
    "费伦英雄": "FR",
    "洛温初光": "LFL",
    "阿斯代伦": "ABH",
    "艾伯伦：奇械锻炉": "EFA",
    "鸦阁魔域：魔障深藏": "RHW",
    
}


# ============================================================
# 第三方背景速查（合作方）配置
# ============================================================

THIRD_BACKGROUND_FILES: list[str] = [
    "第三方/歪曲之月/第四章",
    "第三方/火炬光下的克苏鲁/第二章/背景.htm",
    "第三方/探秘艾伯伦/第六章/背景",
    "第三方/斯坦哈德的诡怖猎杀指南/专长与背景/背景",
    "第三方/吸血鬼：避世潜藏/背景",
]

THIRD_SOURCE_TAG: dict[str, str] = {
    "歪曲之月": "歪月",
    "火炬光下的克苏鲁": "克苏鲁",
    "探秘艾伯伦": "探秘艾伯伦",
    "斯坦哈德的诡怖猎杀指南": "斯坦哈德",
    "吸血鬼：避世潜藏": "吸血鬼",
}


# ============================================================
# Profile 定义
# ============================================================

@dataclass(frozen=True)
class BackgroundProfile:
    key: str
    display_name: str
    background_files: list[str]
    source_tag: dict[str, str]
    sub_book_roots: tuple[str, ...]
    template_path: str
    output_path: str
    page_title: str
    header_title: str


OFFICIAL_PROFILE = BackgroundProfile(
    key="official",
    display_name="原有背景速查（官方/扩展）",
    background_files=OFFICIAL_BACKGROUND_FILES,
    source_tag=OFFICIAL_SOURCE_TAG,
    sub_book_roots=("被遗忘的国度",),
    template_path="../空白页模板/背景大速查模板.htm",
    output_path="../速查/5E背景大全.htm",
    page_title="超级背景速查表",
    header_title="Manshoon's Myriad Masks",
)

THIRD_PROFILE = BackgroundProfile(
    key="third",
    display_name="第三方背景速查（合作方）",
    background_files=THIRD_BACKGROUND_FILES,
    source_tag=THIRD_SOURCE_TAG,
    sub_book_roots=("第三方",),
    template_path="../空白页模板/背景大速查模板.htm",
    output_path="../速查/合作背景大全.htm",
    page_title="合作背景速查表",
    header_title="Manshoon's Otherworldly Myriad Masks",
)


# ============================================================
# 解析辅助工具（与原有规则保持 100% 一致）
# ============================================================

def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\u3000", " ")
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def normalize_id(text: str) -> str:
    text = clean_text(text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^A-Za-z0-9_'’-]", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def resolve_source(chm_path: str, profile: BackgroundProfile) -> str:
    parts = chm_path.split("/")
    if not parts or not parts[0]:
        return "未知"
    book = parts[0]
    if book in profile.sub_book_roots and len(parts) > 1:
        book = parts[1]
    return profile.source_tag.get(book, book)


def get_background_title(h3) -> tuple[str, str]:
    title = clean_text(h3.get_text(" ", strip=True))
    match = re.search(r"([A-Za-z][A-Za-z0-9 &'’'_-]*)$", title)
    if match:
        name_en = clean_text(match.group(1))
        name = clean_text(title[:match.start()])
    else:
        name = title
        name_en = ""
    return name, name_en


def get_id(h3, name_en: str) -> str:
    background_id = h3.get("id")
    if background_id:
        return background_id
    return normalize_id(name_en)


def get_background_fields(h3) -> dict[str, str]:
    fields: dict[str, str] = {}
    pattern = re.compile(
        r"<(?:b|strong)\s*>\s*"
        r"(属性值|专长|技能熟练|工具熟练|语言|装备)"
        r"\s*[：:]?\s*"
        r"</(?:b|strong)>"
        r"(.*?)"
        r"(?=<(?:b|strong)\s*>\s*"
        r"(?:属性值|专长|技能熟练|工具熟练|语言|装备)"
        r"\s*[：:]?\s*</(?:b|strong)>|$)",
        re.I | re.S,
    )

    for tag in h3.find_all_next(["h3", "p"]):
        if tag.name == "h3":
            break
        html = str(tag)
        if not re.search(
            r"<(?:b|strong)\s*>\s*(?:属性值|专长|技能熟练|工具熟练|语言|装备)",
            html,
            re.I,
        ):
            continue

        for match in pattern.finditer(html):
            label = match.group(1)
            value = match.group(2)
            value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
            value = BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
            fields[label] = clean_text(value)

        if fields:
            break

    return fields


def get_ability(text: str) -> str:
    if not text:
        return "任意"
    text = clean_text(text)

    choice_patterns = [
        r"任意",
        r"一项属性",
        r"另一项属性",
        r"三项不同的属性",
        r"三项属性",
        r"选择.*属性",
        r"自行选择.*属性",
    ]
    for pattern in choice_patterns:
        if re.search(pattern, text):
            return "任意"

    result: list[str] = []
    for ability in ABILITY_LIST:
        if ability in text and ability not in result:
            result.append(ability)

    return "、".join(result) if result else "任意"


def get_feat(text: str) -> str:
    text = clean_text(text)
    if not text:
        return "无"

    match = re.search(r"[（(]([^（）()]*)[）)]\s*$", text)
    if match:
        inside = match.group(1).strip()
        if inside.startswith("见"):
            text = text[:match.start()].rstrip()

    match = re.fullmatch(r"(?:(.+?)或)?一项由你选择的(.+?)专长", text)
    if match:
        fixed_feat = match.group(1)
        choice_feat = match.group(2)
        if fixed_feat:
            return f"{fixed_feat}/{choice_feat}（任意）"
        return f"{choice_feat}（任意）"

    match = re.fullmatch(r"选择任意(.+?)专长", text)
    if match:
        return f"{match.group(1)}专长（任意）"

    if re.search(r"选择任意一种|任选一种|选择一项|任选一项", text):
        return "任意"

    return text


def get_skill(text: str) -> str:
    text = clean_text(text)
    text = re.sub(r"[（(].*?[）)]\s*$", "", text).strip()
    if not text:
        return "无"

    match = re.fullmatch(r"(.+?)，选择一项(?:（.*?）)?", text)
    if match:
        return f"{match.group(1)}、任意"

    match = re.fullmatch(r"(.+?)，以及如下列表中你选择的另一项：(.+)", text)
    if match:
        fixed_skill = match.group(1)
        choices = re.split(r"[、，,]", match.group(2))
        choices_str = "/".join(c.strip() for c in choices if c.strip())
        return f"{fixed_skill}、{choices_str}"

    if re.search(r"任意|任选|选择(?:两项|一项)(?:$|（)|两项|一项", text):
        return "任意"

    matched = [skill for skill in SKILL_LIST if skill in text]
    return "、".join(matched) if matched else "无"


def get_tool(text: str) -> str:
    text = clean_text(text)
    if not text:
        return "无"

    text = re.sub(r"[（(](?:见|推荐使用).*?[）)]\s*$", "", text).strip()

    match = re.fullmatch(r"选择(.+)", text.rstrip("。"))
    if match:
        choices = match.group(1).strip()
        if "工具" in choices and not re.fullmatch(r"一项|一种|任意一项|任意一种", choices):
            tools = [t.strip() for t in re.split(r"\s*(?:、|，|,|或)\s*", choices) if t.strip()]
            if len(tools) >= 2:
                return "/".join(tools)

    text = re.sub(r"选择一种", "任意一种", text)
    text = re.sub(r"选择一项", "任意一项", text)

    if re.search(r"自选的工具熟练", text):
        return "任意一种工具"

    return text.strip()


# ============================================================
# 背景对象
# ============================================================

class Background:
    def __init__(self, h3, chm_path: str, source: str, fields: dict[str, str]) -> None:
        self.name, self.name_en = get_background_title(h3)
        self.background_id = get_id(h3, self.name_en)
        self.ability = get_ability(fields.get("属性值", ""))
        self.feat = get_feat(fields.get("专长", ""))
        self.skill = get_skill(fields.get("技能熟练", ""))
        self.tool = get_tool(fields.get("工具熟练", ""))
        self.source = source
        self.chm_path = chm_path

    def to_row(self) -> str:
        tool_tag = "无工" if self.tool == "无" else "有工"
        tags = [self.ability, self.skill, tool_tag, self.source]
        name_display = self.name + self.name_en
        tags_text = " ".join(tags)

        return (
            f'<TR tags="{html_escape(tags_text)}" '
            f'background="{html_escape(name_display)}">\n'
            f'<TD>'
            f'<a href="{html_escape(self.chm_path)}'
            f'#{html_escape(self.background_id)}">'
            f'{html_escape(name_display)}'
            f'</a>'
            f'</TD>\n'
            f'<TD>{html_escape(self.ability)}</TD>\n'
            f'<TD>{html_escape(self.feat)}</TD>\n'
            f'<TD>{html_escape(self.skill)}</TD>\n'
            f'<TD>{html_escape(self.tool)}</TD>\n'
            f'<TD>{html_escape(self.source)}</TD>\n'
            f'</TR>'
        )


# ============================================================
# 核心执行流程（隔离状态）
# ============================================================

def run_profile(
    profile: BackgroundProfile,
    base_dir: str | None = None,
    quiet: bool = False,
    dry_run: bool = False,
    walker: Callable = walk_through_files,
) -> GeneratorReport:
    """在完全隔离的局部状态中执行单个背景速查生成流程。"""
    work_dir = base_dir if base_dir is not None else os.path.dirname(os.path.abspath(__file__))

    big_background_dict: dict[str, Background] = {}
    parsed_count = 0
    parse_errors = 0
    duplicate_warnings: list[DuplicateWarning] = []

    def process_file(file_path: str, file_name: str) -> None:
        nonlocal parsed_count, parse_errors
        if not quiet:
            print("读取:", file_path)

        with open(file_path, "r", encoding="gbk") as f:
            data = f.read()

        soup = BeautifulSoup(data, "html.parser")
        chm_path = resolve_chm_path(file_path)
        source = resolve_source(chm_path, profile)
        if not quiet:
            print("来源:", source)

        for h3 in soup.find_all("h3"):
            try:
                fields = get_background_fields(h3)
                if not fields:
                    continue

                background = Background(h3, chm_path, source, fields)
                parsed_count += 1

                if background.background_id in big_background_dict:
                    prev = big_background_dict[background.background_id]
                    duplicate_warnings.append(
                        DuplicateWarning(
                            item_id=background.background_id,
                            first_name=prev.name,
                            first_source=prev.source,
                            second_name=background.name,
                            second_source=background.source,
                            chm_path=chm_path,
                            kept_as_legacy=False,
                        )
                    )

                big_background_dict[background.background_id] = background

                if not quiet:
                    print(
                        "  背景:",
                        background.name,
                        background.name_en,
                        "| 属性:",
                        background.ability,
                        "| 专长:",
                        background.feat,
                        "| 技能:",
                        background.skill,
                        "| 工具:",
                        background.tool,
                    )
            except Exception as e:
                parse_errors += 1
                if not quiet:
                    try:
                        title = h3.get_text(" ", strip=True)
                    except Exception:
                        title = "未知"
                    print(f"解析失败: {title} ({type(e).__name__}: {e})")

    for target in profile.background_files:
        if not quiet:
            print("\n扫描:", target)
        walker(process_file, target)

    # 基于最终去重字典统计来源（保证各来源之和 == 输出总数，无重复计数）
    stat_map: dict[str, SourceStat] = {}
    for bg in big_background_dict.values():
        st = stat_map.setdefault(bg.source, SourceStat(source_tag=bg.source))
        st.total += 1
        st.current += 1

    ordered_tags = sort_sources_for_report(
        list(stat_map.keys()),
        list(profile.source_tag.values()),
    )
    source_stats = [stat_map[tag] for tag in ordered_tags]

    report = GeneratorReport(
        category="background",
        profile_key=profile.key,
        profile_name=profile.display_name,
        parsed_count=parsed_count,
        output_total=len(big_background_dict),
        unique_count=len(big_background_dict),
        legacy_entries=0,
        parse_errors=parse_errors,
        supports_legacy=False,
        source_stats=source_stats,
        duplicate_warnings=duplicate_warnings,
    )

    if dry_run:
        return report

    tpl_path = os.path.normpath(os.path.join(work_dir, profile.template_path))
    with open(tpl_path, "r", encoding="gbk") as f:
        tpl = f.read()

    rows = [
        bg.to_row()
        for bg in sorted(big_background_dict.values(), key=lambda x: x.name_en.lower())
    ]
    html = render_big_template(
        tpl,
        page_title=profile.page_title,
        header_title=profile.header_title,
        source_tags=list(profile.source_tag.values()),
        content="\n".join(rows),
    )

    out_path = os.path.normpath(os.path.join(work_dir, profile.output_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="gbk") as f:
        f.write(html)
    report.written_files.append(out_path)

    return report


def format_report(reports: list[GeneratorReport], dry_run: bool = False) -> str:
    return format_generator_report(
        title="背景速查生成报告",
        item_noun="背景",
        reports=reports,
        dry_run=dry_run,
    )


def get_profiles_for_mode(mode: str) -> list[BackgroundProfile]:
    profiles: list[BackgroundProfile] = []
    if mode in ("official", "both"):
        profiles.append(OFFICIAL_PROFILE)
    if mode in ("third", "both"):
        profiles.append(THIRD_PROFILE)
    return profiles


def main(argv: list[str] | None = None) -> int:
    parser = build_mode_arg_parser(
        description=(
            "DND5e 不全书 - 统一背景速查生成器（支持仅原有 / 仅第三方 / 同时生成）\n"
            "默认只输出最终统计报告；需要查看逐条解析过程时加 -v/--verbose。"
        ),
        item_label="背景",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="显示逐文件、逐条背景的解析过程（默认关闭，只输出最终统计报告）",
    )
    args = parser.parse_args(argv)

    # 静默状态由脚本内 QUIET 开关主导；命令行 -q 只能追加静默，不能解除脚本内静默
    if args.mode is not None:
        mode = normalize_mode(args.mode)
    elif sys.stdin is not None and sys.stdin.isatty():
        mode = prompt_mode_interactive(
            subject_name="背景速查",
            official_label="仅生成原有背景速查（5E背景大全.htm）",
            third_label="仅生成第三方背景速查（合作背景大全.htm）",
            both_label="同时生成两张表",
        )
    else:
        mode = "official"

    # 脚本内 QUIET 开关主导静默；-v 可临时解除静默查看逐条解析过程
    quiet = (QUIET or args.quiet) and not args.verbose
    reports = [
        run_profile(profile, quiet=quiet, dry_run=args.dry_run)
        for profile in get_profiles_for_mode(mode)
    ]
    print(format_report(reports, dry_run=args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
