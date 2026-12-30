"""Conservative, one-to-one matching for WCP trees without persistent IDs."""
from collections import defaultdict
from dataclasses import dataclass


class Index:
    def __init__(self, project):
        self.nodes = {}
        self.parent = {}
        self.children = {None: []}
        self.paths = {}
        self.position = {}
        stack = []
        for i, (depth, node) in enumerate(project.walk()):
            del stack[depth:]
            parent = stack[-1] if stack else None
            self.nodes[i] = node.values
            self.parent[i] = parent
            self.paths[i] = (*self.paths.get(parent, ()), node.values["Title"])
            self.position[i] = len(self.children[parent])
            self.children[parent].append(i)
            self.children[i] = []
            stack.append(i)

    def label(self, i):
        return f"#{i} " + " / ".join(self.paths[i])

    def key(self, i, fields):
        return tuple(self.nodes[i][f] for f in fields)


@dataclass
class Match:
    pairs: dict
    ambiguous: dict
    deleted: set
    added: set

    def require_clear(self, old, new):
        if self.ambiguous:
            raise ValueError("\n".join(
                f"身份不明 {old.label(i)} → " +
                " | ".join(new.label(j) for j in candidates)
                for i, candidates in self.ambiguous.items()))


def match(old, new):
    left, right = set(old.nodes), set(new.nodes)
    pairs = {None: None}

    def bind(i, j):
        pairs[i] = j
        left.remove(i)
        right.remove(j)

    def group(index, ids, fields, local, before):
        groups = defaultdict(list)
        for i in ids:
            key = index.key(i, fields)
            if not any(key) or (len(fields) == 2 and not all(key)):
                continue
            if local:
                parent = index.parent[i]
                if before and parent not in pairs:
                    continue
                key = (pairs[parent] if before else parent, *key)
            groups[key].append(i)
        return groups

    def unique(fields, local):
        a = group(old, left, fields, local, True)
        b = group(new, right, fields, local, False)
        for key, ids in a.items():
            if len(ids) == 1 and len(b.get(key, ())) == 1:
                bind(ids[0], b[key][0])

    full = ("Title", "Url", "ContextNumber")
    # Prefer complete signatures before allowing a changed attribute.
    for fields in (full, ("Title", "Url"), ("Url", "ContextNumber"),
                   ("Title", "ContextNumber"), ("Url",), ("Title",)):
        if len(fields) > 1:
            unique(fields, False)
        while left:
            size = len(left)
            unique(fields, True)
            if len(left) == size:
                break

    # Renamed folders can retain identified descendants. A context number
    # alone is insufficient, especially across copies in shortcut sections.
    for i in sorted(left):
        p = old.parent[i]
        if p not in pairs:
            continue
        siblings = new.children[pairs[p]]
        anchors = {new.parent[pairs[k]] for k in old.children[i] if k in pairs}
        context = old.nodes[i]["ContextNumber"]
        same = [j for j in siblings if j in right and context and
                new.nodes[j]["ContextNumber"] == context]
        if len(anchors) == 1:
            j = next(iter(anchors))
            if j in right and j in siblings and j in same:
                bind(i, j)
        elif not anchors and len(same) == 1:
            j = same[0]
            peers = old.children[p]
            if (len(peers) == len(siblings) and old.position[i] == new.position[j]
                    and sum(old.nodes[k]["ContextNumber"] == context for k in peers) == 1
                    and any(pairs.get(k) == n for k, n in zip(peers, siblings))):
                bind(i, j)

    # Disambiguate repeated leaves surrounded by two identified siblings.
    for i in sorted(left):
        p = old.parent[i]
        a = old.children[p]
        k = old.position[i]
        if p not in pairs or k == 0 or k + 1 == len(a):
            continue
        prev, nxt = pairs.get(a[k-1]), pairs.get(a[k+1])
        if prev is None or nxt is None or new.parent[prev] != pairs[p]:
            continue
        b = new.children[pairs[p]]
        pos = new.position[prev] + 1
        if pos + 1 < len(b) and b[pos+1] == nxt:
            j = b[pos]
            if j in right and old.key(i, full) == new.key(j, full):
                bind(i, j)

    # Identical repeated siblings are interchangeable only in unchanged runs
    # with matching boundaries. Never pair edited copies by position alone.
    for p, q in list(pairs.items()):
        a, b = old.children[p], new.children[q]
        if len(a) != len(b):
            continue
        if all(pairs.get(i) == j or (
                i in left and j in right and old.nodes[i] == new.nodes[j]
                and not old.children[i] and not new.children[j])
               for i, j in zip(a, b)):
            for i, j in zip(a, b):
                if i in left:
                    bind(i, j)

    # Unmatched replacements under the same parent cannot safely be
    # distinguished from a rename. Preserve candidate IDs for review.
    candidates = defaultdict(set)
    for j in right:
        for key in full:
            if new.nodes[j][key]:
                candidates[key, new.nodes[j][key]].add(j)
        candidates["parent", new.parent[j]].add(j)
    ambiguous = {}
    for i in left:
        options = set()
        for key in full:
            options.update(candidates[key, old.nodes[i][key]])
        if old.parent[i] in pairs:
            options.update(candidates["parent", pairs[old.parent[i]]])
        if options:
            ambiguous[i] = sorted(options)
    del pairs[None]
    return Match(pairs, ambiguous, left, right)
