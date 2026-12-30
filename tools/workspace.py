"""File snapshots and review operations shared by the desktop panels."""
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
import subprocess
import sys

from identity import Index
from integrate import integrate
from wcp import ROOT, checked
from threeway import choose, reconcile


def run(*cmd, allowed=(0,)):
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode not in allowed:
        raise ValueError(proc.stderr.decode("utf8", "replace").strip() or "命令失败")
    return proc.stdout


@dataclass
class Document:
    path: Path
    raw: bytes
    revision: str = ""

    def __post_init__(self):
        self.project = checked(self.raw)
        self.index = Index(self.project)
        self.name = self.path.name + (" · HEAD" if self.revision and self.revision != "preview" else "")
        ids = Counter(v["ContextNumber"] for v in self.index.nodes.values())
        self.duplicates = sum(bool(k) and n > 1 for k, n in ids.items())

    @classmethod
    def open(cls, path, head=False):
        path = Path(path).resolve()
        if not head:
            return cls(path, path.read_bytes())
        if not path.is_relative_to(ROOT):
            raise ValueError("HEAD 对比仅适用于本仓库内的文件")
        revision = run("git", "rev-parse", "HEAD").decode().strip()
        spec = revision + ":" + path.relative_to(ROOT).as_posix()
        return cls(path, run("git", "cat-file", "blob", spec), revision)

    def verify(self):
        if not self.revision and self.path.read_bytes() != self.raw:
            raise ValueError(f"{self.name} 已在外部修改，请重新加载后再试。")

    def find(self, query):
        term = query.strip().casefold()
        if term.startswith("#") and term[1:].isdecimal():
            i = int(term[1:])
            return [i] if i in self.index.nodes else []
        return [i for i, v in self.index.nodes.items()
                if term in v["Title"].casefold() or term in v["Url"].casefold()]


def difference(left, right, expanded=False):
    """Ordered rows, including parent titles, with numbering removed."""
    def rows(doc):
        return [(doc.index.paths[i][:-1], tuple((k, x) for k, x in v.items()
                                               if expanded or k != "Expanded"))
                for i, v in doc.index.nodes.items()]

    lines = []
    for a, b in [(left.project.header.splitlines(), right.project.header.splitlines()),
                 (rows(left), rows(right))]:
        for tag, i, j, x, y in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            for side, start, end, items in [("-", i, j, a), ("+", x, y, b)]:
                for n in range(start, end):
                    row = items[n]
                    if isinstance(row, str):
                        lines.append((side, "工程设置", row))
                    else:
                        parent, values = row
                        data = dict(values)
                        title = " / ".join((*parent, data.pop("Title")))
                        details = "   ".join(f"{k}={v}" for k, v in data.items() if v)
                        lines.append((side, f"#{n}  {title}", details))
    return lines


def preview(source, target, node, parent, position=None):
    source.verify()
    target.verify()
    result, changes, count = integrate(target.project, source.project, node, parent, position)
    path = "根目录" if parent is None else target.index.label(parent)
    text = [f"来源    {source.name}", source.index.label(node),
            f"\n目标    {target.name}", path,
            f"\n导入 {count} 个节点，调整 {len(changes)} 个上下文编号。"]
    text.extend(f"#{i}    {old} → {new}" for i, old, new in changes)
    return result, "\n".join(text)


def save_new(path, raw, inputs):
    checked(raw)
    for doc in inputs:
        doc.verify()
    with Path(path).open("xb") as out:
        out.write(raw)


def driver_state():
    folder = Path(run("git", "rev-parse", "--absolute-git-dir").decode().strip())
    command = run("git", "config", "--get", "merge.wcp.driver", allowed=(0, 1))
    local = folder / "wcp-driver.pyz"
    if local.exists() and (folder / "wcp-driver.config").exists():
        if local.as_posix().encode() in command:
            return "已安装"
        return "配置异常"
    return "外部配置" if command else "未安装"


def configure_driver(install):
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    run(str(exe), "-X", "utf8", str(ROOT / "tools/git_wcp.py"),
        "install" if install else "uninstall")
    return driver_state()


def resolve_files(docs, decisions):
    for doc in docs:
        doc.verify()

    def resolve(base, ours, theirs, where):
        try:
            return choose(base, ours, theirs, where)
        except ValueError:
            if where not in decisions:
                raise FieldConflict(where, base, ours, theirs) from None
            return {"ours": ours, "theirs": theirs}[decisions[where]]

    result = reconcile(*(doc.project for doc in docs), resolve=resolve)
    raw = result.serialize()
    checked(raw)
    return raw


class FieldConflict(ValueError):
    pass
