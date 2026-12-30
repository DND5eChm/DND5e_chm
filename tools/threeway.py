"""Three-way reconciliation of WCP fields and ordered child lists."""
from collections import Counter
from difflib import SequenceMatcher

from identity import Index, match
from wcp import Node, Project, checked


def choose(base, ours, theirs, where):
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    raise ValueError(f"{where} 冲突：原值 {base!r}，本地 {ours!r}，远端 {theirs!r}")


def sequence(base, ours, theirs, where):
    if ours == theirs or base in (ours, theirs):
        return choose(base, ours, theirs, where)
    edits = []
    for side in (ours, theirs):
        for tag, i, j, a, b in SequenceMatcher(None, base, side, autojunk=False).get_opcodes():
            if tag != "equal":
                edits.append((i, j, side[a:b]))
    out = []
    cursor = 0
    prev = None
    for edit in sorted(edits, key=lambda x: x[:2]):
        i, j, items = edit
        if edit == prev:
            continue
        if i < cursor or (prev and i == prev[0]):
            raise ValueError(f"{where} 子节点顺序或插入位置冲突 {prev} / {edit}")
        out.extend(base[cursor:i])
        out.extend(items)
        cursor = j
        prev = edit
    out.extend(base[cursor:])
    return out


def align(base, side, tag):
    result = match(base, side)
    result.require_clear(base, side)
    ids = {v: k for k, v in result.pairs.items()}
    ids.update({j: (tag, j) for j in result.added})
    ids[None] = None
    values = {ids[i]: v for i, v in side.nodes.items()}
    parents = {ids[i]: ids[p] for i, p in side.parent.items()}
    children = {ids[i]: [ids[j] for j in kids] for i, kids in side.children.items()}
    return values, parents, children


def reconcile(original, local, remote, resolve=choose):
    # Ignore a UI-only side when the other side changed actual content.
    b, a, c = [list(p.view()) for p in (original, local, remote)]
    if a == b:
        return remote
    if c == b or a == c:
        return local
    header = resolve(original.header, local.header, remote.header, "工程头")
    ending = resolve(original.ending, local.ending, remote.ending, "文件末尾")
    base = Index(original)
    av, ap, ac = align(base, Index(local), "本地")
    cv, cp, cc = align(base, Index(remote), "远端")
    values, parents = {}, {}
    for i, before in base.nodes.items():
        label = base.label(i)
        if i not in av or i not in cv:
            for v, p, kids in ((av, ap, ac), (cv, cp, cc)):
                if i not in v:
                    continue
                parent = base.parent[i]
                peers = [j for j in base.children[parent] if j in v and p[j] == parent]
                actual = [j for j in kids.get(parent, []) if base.parent.get(j, -1) == parent]
                if (p[i] != parent or kids[i] != base.children[i] or
                        peers != actual or any(before[k] != v[i][k] for k in before
                                                if k != "Expanded")):
                    raise ValueError(f"{label} 删除与编辑或移动冲突")
            continue
        parents[i] = choose(base.parent[i], ap[i], cp[i], label + " 父节点")
        values[i] = {k: resolve(v, av[i][k], cv[i][k], f"{label} {k}")
                     for k, v in before.items()}
    for v, p in ((av, ap), (cv, cp)):
        for i in v.keys() - base.nodes.keys():
            values[i], parents[i] = v[i], p[i]

    nodes = {i: Node(data.copy()) for i, data in values.items()}
    seen = set()
    roots = []
    for parent in [None, *values]:
        target = roots if parent is None else nodes[parent].children
        if parent in base.children:
            label = "根目录" if parent is None else base.label(parent)
            def kept(items):
                return [j for j in items if j in values]
            order = sequence(kept(base.children[parent]), kept(ac[parent]),
                             kept(cc[parent]), label)
        else:
            order = ac.get(parent, cc.get(parent))
        for j in order:
            if j not in parents or j in seen or parents[j] != parent:
                raise ValueError(f"节点 {j} 移动位置冲突")
            seen.add(j)
            target.append(nodes[j])
    result = Project(header, roots, ending)
    if sum(1 for _ in result.walk()) != len(nodes):
        raise ValueError("移动产生循环或孤立节点")
    old_ids = Counter(v["ContextNumber"] for v in base.nodes.values())
    new_ids = Counter(v["ContextNumber"] for v in values.values())
    for key, count in new_ids.items():
        if key and count > max(1, old_ids[key]):
            raise ValueError(f"新增重复 ContextNumber={key}")
    return result


def merge_bytes(*inputs):
    raw = reconcile(*(checked(data) for data in inputs)).serialize()
    checked(raw)
    return raw
