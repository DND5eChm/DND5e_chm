"""Optional UTF-8 catalog snapshots, one JSON file per top-level subtree."""
import argparse
import json
from pathlib import Path
import tempfile
from uuid import UUID, uuid4

from identity import Index, match
from wcp import FIELDS, Node, Project, checked


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重复 JSON 键 {key}")
        result[key] = value
    return result


def valid_id(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError(f"无效 UUID {value}")
    return value


def load(folder):
    def read(name):
        path = folder / name
        if path.is_symlink():
            raise ValueError(f"不支持符号链接 {path}")
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)

    manifest = read("root.json")
    if set(manifest) != {"version", "header", "ending", "roots"} or manifest["version"] != 1:
        raise ValueError("目录清单格式错误")
    roots = manifest["roots"]
    if not isinstance(roots, list):
        raise ValueError("roots 必须为列表")
    files = {valid_id(key) + ".json" for key in roots}
    if files | {"root.json"} != {path.name for path in folder.glob("*.json")}:
        raise ValueError("目录模块缺失或存在未登记的模块")
    ids = {}
    seen = set()

    def unpack(obj):
        if set(obj) != {"id", "values", "children"}:
            raise ValueError("节点结构错误")
        key = valid_id(obj["id"])
        if key in seen:
            raise ValueError(f"重复 UUID {key}")
        seen.add(key)
        ids[len(ids)] = key
        values = obj["values"]
        if (set(values) != set(FIELDS) - {"Level"} or
                not all(isinstance(v, str) for v in values.values()) or
                not isinstance(obj["children"], list)):
            raise ValueError(f"节点字段错误 {key}")
        return Node(values, [unpack(child) for child in obj["children"]])

    nodes = []
    for key in roots:
        obj = read(key + ".json")
        if obj["id"] != key:
            raise ValueError(f"文件名与根 UUID 不符 {key}")
        nodes.append(unpack(obj))
    result = Project(manifest["header"], nodes, manifest["ending"])
    return checked(result.serialize()), ids


def save(project, folder, inherited=None):
    if folder.exists():
        raise FileExistsError(folder)
    idx = Index(project)
    ids = dict(inherited or {})
    for i in idx.nodes:
        if i not in ids:
            ids[i] = str(uuid4())

    def pack(i):
        return {"id": ids[i], "values": idx.nodes[i],
                "children": [pack(k) for k in idx.children[i]]}

    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        draft = Path(temp) / "draft"
        draft.mkdir()

        def write(name, obj):
            payload = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
            (draft / name).write_text(payload, encoding="utf-8", newline="\n")

        roots = idx.children[None]
        write("root.json", {"version": 1, "header": project.header,
                            "ending": project.ending, "roots": [ids[i] for i in roots]})
        for i in roots:
            write(ids[i] + ".json", pack(i))
        rebuilt, copied = load(draft)
        if copied != ids or rebuilt.serialize() != project.serialize():
            raise ValueError("模块往返不一致")
        draft.rename(folder)
    return ids


def sync(folder, baseline, edited, output):
    before, ids = load(folder)
    if before.serialize() != baseline:
        raise ValueError("目录与编辑前基线不一致，请先核对并发改动")
    project = checked(edited)
    a, b = Index(before), Index(project)
    result = match(a, b)
    result.require_clear(a, b)
    inherited = {j: ids[i] for i, j in result.pairs.items()}
    print(f"保留 {len(inherited)}，新增 {len(result.added)}，删除 {len(result.deleted)}")
    return save(project, output, inherited)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, fields in (("split", ["source"]), ("build", ["catalog"]),
                         ("sync", ["catalog", "baseline", "edited"])):
        cmd = subs.add_parser(name)
        for field in fields:
            cmd.add_argument(field, type=Path)
        cmd.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "split":
            save(checked(args.source.read_bytes()), args.output)
        elif args.command == "build":
            raw = load(args.catalog)[0].serialize()
            with args.output.open("xb") as f:
                f.write(raw)
        else:
            sync(args.catalog, args.baseline.read_bytes(), args.edited.read_bytes(), args.output)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
