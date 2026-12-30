"""Run with a real desktop. All generated files stay in a temporary folder."""
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from tkinter import ttk

from desktop import App
from workspace import Document, ROOT


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def exercise(app, folder):
    failures = []
    app.report_callback_exception = lambda kind, error, trace: failures.append(error)
    app.error = failures.append

    def wait():
        end = time.monotonic() + 15
        start = time.monotonic()
        while time.monotonic() < end:
            app.update()
            if failures:
                raise failures[0]
            if not app.busy and time.monotonic() - start > .25:
                return
            time.sleep(.01)
        raise TimeoutError("GUI did not become idle")

    def click(text):
        win = app.grab_current()
        for item in descendants(win or app):
            if isinstance(item, ttk.Button) and item.cget("text") == text:
                item.invoke()
                wait()
                return
        raise LookupError(text)

    wait()
    click("Git 驱动")
    click("关闭")
    click("目标与 HEAD")
    assert app.grab_current().title() == "工程差异"
    app.grab_current().destroy()
    app.left.query.set("影钢亡灵")
    app.right.query.set("#6782")
    wait()
    a, b = app.left.tree, app.right.tree
    assert a.selection() == ("66",) and b.selection() == ("6782",)
    x, y, _, _ = a.bbox("66")
    xx, yy, _, _ = b.bbox("6782")
    dx = b.winfo_rootx()+xx+35-a.winfo_rootx()
    dy = b.winfo_rooty()+yy+10-a.winfo_rooty()
    a.event_generate("<ButtonPress-1>", x=x+30, y=y+10)
    a.event_generate("<B1-Motion>", x=dx, y=dy)
    a.event_generate("<ButtonRelease-1>", x=dx, y=dy)
    wait()
    preview = app.grab_current()
    assert "导入预览" in preview.title()
    click("对比目标")
    click("包含展开状态")
    app.grab_current().destroy()
    wait()
    assert app.grab_current() == preview
    output = folder / "导入.wcp"
    with patch("desktop.filedialog.asksaveasfilename", return_value=str(output)):
        click("另存为新工程…")
    assert len(Document.open(output).index.nodes) == 8681
    source = ROOT / "艾伯伦.wcp"
    paths = [source]
    for icon in ("71", "72"):
        doc = Document.open(source)
        doc.project.roots[0].values["Icon"] = icon
        file = folder / (icon + ".wcp")
        file.write_bytes(doc.project.serialize())
        paths.append(file)
    click("三方合并…")
    fields = [w for w in descendants(app.grab_current()) if isinstance(w, ttk.Entry)]
    for field, path in zip(fields, paths):
        field.insert(0, str(path))
    click("检查冲突")
    click("使用对方值")
    click("对比我的版本")
    app.grab_current().destroy()
    wait()
    merged = folder / "合并.wcp"
    with patch("desktop.filedialog.asksaveasfilename", return_value=str(merged)):
        click("另存为新工程…")
    assert merged.read_bytes() == paths[2].read_bytes()
    print("OK: driver panel, HEAD, search, drop, diff, conflict selection, two exports")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch("desktop.messagebox.showinfo"), \
            patch("desktop.messagebox.showerror", side_effect=AssertionError):
        root = App()
        try:
            exercise(root, Path(tmp))
        finally:
            root.close()
