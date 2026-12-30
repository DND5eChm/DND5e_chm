"""Opt-in Git merge driver. Install a trusted snapshot outside the checkout."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8").strip()


def configure(install):
    directory = Path(git("rev-parse", "--absolute-git-dir"))
    cfg = directory / "wcp-driver.config"
    archive = directory / "wcp-driver.pyz"
    key = f"includeIf.gitdir:{directory.as_posix()}.path"
    if not install:
        if not cfg.is_file() or not archive.is_file():
            raise ValueError("没有本工具安装的驱动")
        git("config", "--local", "--fixed-value", "--unset-all", key, cfg.as_posix())
        cfg.unlink()
        archive.unlink()
        return
    if cfg.exists() or archive.exists():
        raise ValueError("安装路径已存在，请先卸载")
    if subprocess.run(["git", "config", "--get", "merge.wcp.driver"],
                      stdout=subprocess.DEVNULL).returncode != 1:
        raise ValueError("已有 merge.wcp.driver，拒绝覆盖")
    cmd = shlex.join([Path(sys.executable).as_posix(), "-I", "-X", "utf8",
                      archive.as_posix(), "driver"]) + ' "%O" "%A" "%B"'
    if "%" in str(archive) + sys.executable:
        raise ValueError("驱动路径不能包含 Git 占位符 %")
    with ZipFile(archive, "x") as z:
        z.write(__file__, "__main__.py")
        for name in ("wcp.py", "identity.py", "threeway.py"):
            z.write(Path(__file__).with_name(name), name)
    try:
        git("config", "--file", str(cfg), "merge.wcp.driver", cmd)
        git("config", "--file", str(cfg), "merge.wcp.recursive", "binary")
        git("config", "--local", "--add", key, cfg.as_posix())
    except Exception:
        archive.unlink()
        cfg.unlink(missing_ok=True)
        raise
    if git("config", "--get", "merge.wcp.driver") != cmd:
        configure(False)
        raise ValueError("当前工作树未加载驱动配置")


def driver(base, ours, theirs):
    from threeway import merge_bytes
    data = merge_bytes(base.read_bytes(), ours.read_bytes(), theirs.read_bytes())
    with tempfile.NamedTemporaryFile(dir=ours.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            os.replace(temp, ours)
        finally:
            tmp.close()
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["install", "uninstall", "driver"])
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "driver":
            if len(args.paths) != 3:
                parser.error("expected %O %A %B")
            driver(*args.paths)
        else:
            configure(args.command == "install")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"WCP: {exc}", file=sys.stderr)
        sys.exit(1)
