"""Preview or import a selected subtree into a new WCP file."""
import argparse
from copy import deepcopy
from pathlib import Path

from identity import Index
from wcp import Project, checked


def integrate(target, source, node, parent=None, position=None):
    draft = deepcopy(target)
    dst = list(draft.walk())
    src = list(source.walk())
    if not 0 <= node < len(src) or (parent is not None and not 0 <= parent < len(dst)):
        raise ValueError("源或目标序号越界")
    branch = deepcopy(src[node][1])
    siblings = draft.roots if parent is None else dst[parent][1].children
    if position is None:
        position = len(siblings)
    if not 0 <= position <= len(siblings):
        raise ValueError("插入位置越界")
    if any(all(n.values[k] == branch.values[k] for k in ("Title", "Url"))
           for n in siblings):
        raise ValueError("同一目录已有同标题同 URL 的节点")
    used = {n.values["ContextNumber"] for _, n in dst}
    incoming = list(Project("", [branch], "").walk())
    reserved = used | {n.values["ContextNumber"] for _, n in incoming}
    next_id = max([999] + [int(v) for v in reserved if v.isdecimal()]) + 1
    changes = []
    for offset, (_, n) in enumerate(incoming):
        value = n.values["ContextNumber"]
        if not value:
            continue
        if value in used:
            changes.append((node + offset, value, str(next_id)))
            n.values["ContextNumber"] = str(next_id)
            next_id += 1
        used.add(n.values["ContextNumber"])
    siblings.insert(position, branch)
    raw = draft.serialize()
    checked(raw)
    return raw, changes, len(incoming)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--node", type=int, required=True)
    parser.add_argument("--parent", type=int)
    parser.add_argument("--position", type=int)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    try:
        dst, src = [checked(p.read_bytes()) for p in (args.target, args.source)]
        raw, changes, count = integrate(dst, src, args.node, args.parent, args.position)
        label = "根目录" if args.parent is None else Index(dst).label(args.parent)
        print(f"{Index(src).label(args.node)} → {label}，共 {count} 个节点")
        for i, before, after in changes:
            print(f"#{i} ContextNumber {before} → {after}")
        if args.output:
            with args.output.open("xb") as stream:
                stream.write(raw)
        else:
            print("仅预览，未写入")
    except (ValueError, OSError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
