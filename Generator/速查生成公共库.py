# -*- coding: utf-8 -*-
"""
DND5e 不全书 - 速查生成器公共工具库

为法术、怪物、背景、魔法物品四套速查生成器及四合一全量生成器提供：
- 统一的运行模式解析与交互提示（official / third / both）
- 不硬编码仓库目录名的 CHM 相对路径解析
- 中英文等宽对齐的终端报告排版工具
- 通用统计数据结构与报告格式化工具
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import re
import unicodedata

from 文件遍历 import get_path_relative


MODE_MAPPING: dict[str, str] = {
    "1": "official",
    "official": "official",
    "orig": "official",
    "官方": "official",
    "原有": "official",
    "2": "third",
    "third": "third",
    "third_party": "third",
    "第三方": "third",
    "合作": "third",
    "合作方": "third",
    "3": "both",
    "both": "both",
    "all": "both",
    "全部": "both",
    "双表": "both",
}


def normalize_mode(raw: str | None, default: str = "official") -> str:
    if raw is None:
        return default
    key = raw.strip().lower()
    if key not in MODE_MAPPING:
        raise ValueError(
            f"不支持的模式参数: {raw!r}（可选值: official/1, third/2, both/3）"
        )
    return MODE_MAPPING[key]


def prompt_mode_interactive(
    subject_name: str,
    official_label: str = "仅生成原有速查表（官方/扩展）",
    third_label: str = "仅生成第三方速查表（合作方）",
    both_label: str = "同时生成两张表",
    default: str = "official",
) -> str:
    default_num = {"official": "1", "third": "2", "both": "3"}.get(default, "1")
    print(f"请选择{subject_name}生成模式：")
    print(f"  1. {official_label}")
    print(f"  2. {third_label}")
    print(f"  3. {both_label}")
    choice = input(f"请输入选项 [1/2/3]（直接回车默认 {default_num}）: ").strip()
    if choice == "":
        return default
    return normalize_mode(choice, default=default)


def build_mode_arg_parser(description: str, item_label: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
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
        help=f"静默模式：不逐条打印{item_label}解析过程，仅输出最终统计报告",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="演练模式：仅解析与输出统计报告，不写入任何 HTML 文件",
    )
    return parser


def resolve_chm_path(file_path: str) -> str:
    """将磁盘绝对路径转为相对仓库根目录的 CHM 路径（不硬编码仓库目录名）。"""
    normalized = file_path.replace("\\", "/")
    if "DND5e_chm/" in normalized:
        return normalized.split("DND5e_chm/", 1)[1]
    return get_path_relative(file_path).replace("\\", "/")


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def pad_display(text: str, width: int) -> str:
    pad = max(0, width - display_width(text))
    return text + (" " * pad)


def sort_sources_for_report(
    source_tags: list[str],
    configured_values: list[str],
) -> list[str]:
    configured_order = list(dict.fromkeys(configured_values))
    order_map = {tag: idx for idx, tag in enumerate(configured_order)}
    return sorted(source_tags, key=lambda t: (order_map.get(t, 9999), t))


def decode_html_bytes(raw_data: bytes, file_path: str) -> str:
    """按 BOM -> HTML charset -> coding -> chardet -> gbk/utf-8 顺序解码字节内容。"""
    import chardet

    encoding_candidates: list[str] = []

    if raw_data.startswith(b"\xef\xbb\xbf"):
        encoding_candidates.append("utf-8-sig")

    charset_match = re.search(
        rb'charset\s*=\s*["\']?\s*([\w.-]+)',
        raw_data[:4096],
        re.IGNORECASE,
    )
    if charset_match:
        encoding = charset_match.group(1).decode("ascii")
        if encoding.lower().replace("_", "-") in ("gb2312", "gb-2312"):
            encoding = "gbk"
        encoding_candidates.append(encoding)

    coding_match = re.search(
        rb"coding\s*[:=]\s*([\w.-]+)",
        raw_data[:4096],
        re.IGNORECASE,
    )
    if coding_match:
        encoding = coding_match.group(1).decode("ascii")
        if encoding.lower().replace("_", "-") in ("gb2312", "gb-2312"):
            encoding = "gbk"
        encoding_candidates.append(encoding)

    result = chardet.detect(raw_data)
    if result.get("encoding"):
        encoding_candidates.append(result["encoding"])

    encoding_candidates.extend(["gbk", "utf-8"])

    for encoding in dict.fromkeys(encoding_candidates):
        try:
            return raw_data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue

    raise UnicodeError(f"无法识别文件编码: {file_path}")


def read_template_multi_encoding(template_path: str) -> str:
    for encoding in ("gbk", "gb2312", "utf-8"):
        try:
            with open(template_path, mode="r", encoding=encoding, errors="ignore") as f:
                return f.read()
        except Exception:
            continue
    raise OSError(f"无法读取模板文件: {template_path}")


@dataclass
class SourceStat:
    source_tag: str
    total: int = 0
    current: int = 0
    legacy: int = 0


@dataclass
class DuplicateWarning:
    item_id: str
    first_name: str
    first_source: str
    second_name: str
    second_source: str
    chm_path: str
    kept_as_legacy: bool = False


@dataclass
class GeneratorReport:
    category: str
    profile_key: str
    profile_name: str
    parsed_count: int = 0
    output_total: int = 0
    unique_count: int = 0
    legacy_entries: int = 0
    parse_errors: int = 0
    supports_legacy: bool = False
    source_stats: list[SourceStat] = field(default_factory=list)
    duplicate_warnings: list[DuplicateWarning] = field(default_factory=list)
    written_files: list[str] = field(default_factory=list)
    extra_sections: dict[str, list[str]] = field(default_factory=dict)


def format_generator_report(
    title: str,
    item_noun: str,
    reports: list[GeneratorReport],
    dry_run: bool = False,
) -> str:
    """格式化单个生成器（单表或双表）的最终统计报告。"""
    lines: list[str] = []
    lines.append("")
    lines.append("=" * 64)
    lines.append(title + ("（Dry-Run 演练，未写入文件）" if dry_run else ""))
    lines.append("=" * 64)

    for rep in reports:
        lines.append(f"\n【{rep.profile_name}】")
        if rep.supports_legacy:
            lines.append(
                f"  输出{item_noun}条目总数: {rep.output_total}（含旧版归档）"
                f" | 去重独立{item_noun}数: {rep.unique_count}"
                f" | 旧版(legacy)条目: {rep.legacy_entries}"
                + (f" | 解析跳过/失败: {rep.parse_errors}" if rep.parse_errors else "")
            )
            lines.append(
                f"  按来源统计（总条目 = 现行 + 旧版；各来源总条目之和 = 输出{item_noun}条目总数）："
            )
            lines.append(
                f"  {pad_display('来源', 16)} {'总条目':>6} {'现行':>6} {'旧版(legacy)':>12}"
            )
            lines.append(f"  {'-' * 46}")
            total_sum = 0
            current_sum = 0
            legacy_sum = 0
            for st in rep.source_stats:
                total_sum += st.total
                current_sum += st.current
                legacy_sum += st.legacy
                lines.append(
                    f"  {pad_display(st.source_tag, 16)} {st.total:>6} {st.current:>6} {st.legacy:>12}"
                )
            lines.append(f"  {'-' * 46}")
            lines.append(
                f"  {pad_display('合计', 16)} {total_sum:>6} {current_sum:>6} {legacy_sum:>12}"
            )
        else:
            lines.append(
                f"  输出{item_noun}总数: {rep.output_total}（按 ID 去重）"
                f" | 原始解析条数: {rep.parsed_count}"
                + (f" | 解析失败: {rep.parse_errors}" if rep.parse_errors else "")
            )
            lines.append(
                f"  按来源统计（基于最终去重结果，各来源之和 = 输出{item_noun}总数，无重复计数）："
            )
            lines.append(f"  {pad_display('来源', 16)} {'数量':>6}")
            lines.append(f"  {'-' * 25}")
            total_sum = 0
            for st in rep.source_stats:
                total_sum += st.total
                lines.append(f"  {pad_display(st.source_tag, 16)} {st.total:>6}")
            lines.append(f"  {'-' * 25}")
            lines.append(f"  {pad_display('合计', 16)} {total_sum:>6}")

        if rep.duplicate_warnings:
            lines.append(f"  [提示] 发现 {len(rep.duplicate_warnings)} 处重复 ID：")
            for w in rep.duplicate_warnings:
                action = "旧条目转为 legacy 归档" if w.kept_as_legacy else "后出现者覆盖"
                lines.append(
                    f"    - id={w.item_id}: "
                    f"[{w.first_source}]「{w.first_name}」-> [{w.second_source}]「{w.second_name}」"
                    f"（{action}，{w.chm_path}）"
                )

        for section_name, values in rep.extra_sections.items():
            if values:
                lines.append(f"  [{section_name}] 共 {len(values)} 项: {', '.join(values)}")

        if not dry_run:
            lines.append(f"  已生成文件数: {len(rep.written_files)}")
            if rep.written_files:
                lines.append(f"  输出路径: {rep.written_files[-1]}")

    if len(reports) > 1:
        all_output = sum(r.output_total for r in reports)
        all_unique = sum(r.unique_count for r in reports)
        all_legacy = sum(r.legacy_entries for r in reports)
        lines.append("\n【双表总览】")
        if any(r.supports_legacy for r in reports):
            lines.append(
                f"  两张表输出条目合计: {all_output}"
                f" | 独立{item_noun}合计（各自表内去重）: {all_unique}"
                f" | 旧版条目合计: {all_legacy}"
            )
        else:
            lines.append(
                f"  两张表输出{item_noun}合计: {all_output}（各自表内去重）"
            )

    lines.append("=" * 64)
    return "\n".join(lines)
