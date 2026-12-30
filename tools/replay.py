"""Read historical Git blobs. Never checks out or changes a branch."""
from difflib import SequenceMatcher
import subprocess

from threeway import merge_bytes
from wcp import ROOT, checked, read

CASES = {"5bbed4840": 8200, "76d95313b": 7294,
         "bb78f236d": 7086, "fd53d1bab": 5653}


def audit(rev, expected_count):
    a, b = rev + "^1", rev + "^2"
    base = subprocess.check_output(["git", "merge-base", a, b], cwd=ROOT).decode().strip()
    raw = [read(f"git:{r}:不全书.wcp") for r in (base, a, b)]
    rebuilt = checked(merge_bytes(*raw))
    # Independent oracle for these four specific histories. Replay disjoint
    # flat row edits against the original, including order, levels and header.
    original, left, right = [list(checked(data).view()) for data in raw]
    edits = []
    counts = []
    for side in (left, right):
        count = 0
        for tag, i, j, x, y in SequenceMatcher(None, original, side, autojunk=False).get_opcodes():
            if tag != "equal":
                edits.append((i, j, side[x:y]))
                count += 1
        counts.append(count)
    expected = []
    cursor = 0
    for i, j, lines in sorted(edits):
        if i < cursor:
            raise ValueError(f"{rev} 历史变更范围重叠 {i}")
        expected.extend(original[cursor:i])
        expected.extend(lines)
        cursor = j
    expected.extend(original[cursor:])
    if list(rebuilt.view()) != expected or sum(1 for _ in rebuilt.walk()) != expected_count:
        raise ValueError(f"{rev} 逐行核对失败")
    print(f"OK {rev} 双方内容变更块={counts} 输出节点={expected_count}")


if __name__ == "__main__":
    for sha, count in CASES.items():
        audit(sha, count)
