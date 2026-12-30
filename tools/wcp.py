"""Read-only WCP inspection and lossless serialization for this repository."""
import argparse
import codecs
from collections import Counter
from dataclasses import dataclass, field
import difflib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("Title", "Level", "Url", "Icon", "Status", "Keywords",
          "ContextNumber", "ApplyTemp", "Expanded", "Kind")
BOM = codecs.BOM_UTF16_LE
EOL = "\r\n"


@dataclass
class Node:
    values: dict[str, str]
    children: list["Node"] = field(default_factory=list)


@dataclass
class Project:
    header: str
    roots: list[Node]
    ending: str

    def walk(self):
        stack = [(0, n) for n in reversed(self.roots)]
        while stack:
            depth, node = stack.pop()
            yield depth, node
            stack.extend((depth + 1, n) for n in reversed(node.children))

    def serialize(self):
        lines = []
        count = 0
        for index, (depth, node) in enumerate(self.walk()):
            count += 1
            for key in FIELDS:
                value = str(depth) if key == "Level" else node.values[key]
                if "\r" in value or "\n" in value:
                    raise ValueError(f"节点 {index} 的 {key} 包含换行")
                lines.append(f"TitleList.{key}.{index}={value}")
        lines.insert(0, f"TitleList={count}")
        text = self.header + "[TOPICS]" + EOL + EOL.join(lines) + self.ending
        return BOM + text.encode("utf-16-le")

    def view(self, include_expanded=False):
        yield from self.header.split(EOL)
        yield "[TOPICS]"
        for depth, node in self.walk():
            data = {k: v for k, v in node.values.items()
                    if include_expanded or k != "Expanded"}
            yield "  " * depth + json.dumps(data, ensure_ascii=False)


def parse(raw: bytes) -> Project:
    if not raw.startswith(BOM):
        raise ValueError("需要 UTF-16 LE BOM")
    text = raw[len(BOM):].decode("utf-16-le")
    marker = EOL + "[TOPICS]" + EOL
    if not text.startswith("[GENERAL]" + EOL) or text.count(marker) != 1:
        raise ValueError("需要 [GENERAL]、唯一的 [TOPICS] 和 CRLF 换行")
    header, body = text.split(marker)
    content = body.rstrip("\r\n")
    ending = body[len(content):]
    if ending != EOL * ending.count(EOL):
        raise ValueError("文件尾换行异常")
    lines = content.split(EOL)
    match = re.fullmatch(r"TitleList=(0|[1-9][0-9]*)", lines[0])
    if not match:
        raise ValueError("缺少有效的 TitleList 计数")
    count = int(match[1])
    if len(lines) != 1 + count * len(FIELDS):
        raise ValueError(f"声明 {count} 个节点，实际有 {len(lines)-1} 行字段")
    roots = []
    parents = []
    for index in range(count):
        values = {}
        for offset, key in enumerate(FIELDS):
            line = lines[1 + index * len(FIELDS) + offset]
            prefix = f"TitleList.{key}.{index}="
            if not line.startswith(prefix) or "\r" in line or "\n" in line:
                raise ValueError(f"预期 {prefix}，请检查字段顺序及编号")
            values[key] = line[len(prefix):]
        level = values.pop("Level")
        if not re.fullmatch(r"0|[1-9][0-9]*", level) or int(level) > len(parents):
            raise ValueError(f"节点 {index} 层级异常 Level={level}")
        depth = int(level)
        del parents[depth:]
        node = Node(values)
        (parents[-1].children if parents else roots).append(node)
        parents.append(node)
    return Project(header + EOL, roots, ending)


def checked(raw):
    project = parse(raw)
    if project.serialize() != raw:
        raise ValueError("重新生成的工程与输入字节不一致")
    return project


def report(name, raw):
    project = checked(raw)
    levels = Counter()
    ids = Counter()
    for depth, node in project.walk():
        levels[depth] += 1
        ids[node.values["ContextNumber"]] += 1
    duplicates = sum(n > 1 for key, n in ids.items() if key)
    print(f"OK {name}  节点={sum(levels.values())}  根节点={levels[0]}  "
          f"最大层级={max(levels, default=0)}  重复非空 ContextNumber 种数={duplicates}")


def read(source):
    if source.startswith("git:"):
        return subprocess.check_output(
            ["git", "cat-file", "blob", "--", source[4:]], cwd=ROOT)
    return Path(source).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    merge = commands.add_parser("merge", help="三方合并到新文件，不覆盖已有文件")
    merge.add_argument("base")
    merge.add_argument("ours")
    merge.add_argument("theirs")
    merge.add_argument("-o", "--output", type=Path, required=True)
    check = commands.add_parser("check", help="逐字节验证，默认检查根目录全部 WCP")
    check.add_argument("files", nargs="*")
    diff = commands.add_parser("diff", help="比较两个工程文件或 Git 版本")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--expanded", action="store_true", help="包含展开状态")
    args = parser.parse_args()
    if args.command == "merge":
        from threeway import merge_bytes
        try:
            raw = merge_bytes(*(read(s) for s in (args.base, args.ours, args.theirs)))
            with args.output.open("xb") as out:
                out.write(raw)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
        return 0
    if args.command == "check":
        files = args.files or sorted(map(str, ROOT.glob("*.wcp")))
        if not files:
            parser.error("未找到 WCP")
        failed = False
        for path in files:
            try:
                report(path if path.startswith("git:") else Path(path).name, read(path))
            except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                print(f"FAIL {path}: {exc}", file=sys.stderr)
                failed = True
        return int(failed)

    try:
        a, b = [list(checked(read(s)).view(args.expanded))
                for s in (args.before, args.after)]
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    for line in difflib.unified_diff(a, b, args.before, args.after, lineterm=""):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
