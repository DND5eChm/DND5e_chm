"""WCP desktop review and import tool. Tk runs exclusively on the main thread."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from workspace import Document, ROOT, difference, preview, save_new

INK = "#183049"
MUTED = "#536982"
TEAL = "#006e66"
BG = "#eef3f7"
WHITE = "#ffffff"
FONT = "Microsoft YaHei UI"


def button(parent, text, action, primary=False, **kw):
    b = ttk.Button(parent, text=text, command=action,
                   style="Primary.TButton" if primary else "TButton")
    b.pack(**kw)
    return b


def label(parent, text, size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                    fg=color, bg=parent.cget("bg"), anchor="w", **kw)


def pick(parent, title):
    return filedialog.askopenfilename(parent=parent, title=title, initialdir=ROOT,
                                      filetypes=[("WinCHM 工程", "*.wcp"), ("所有文件", "*")])


def dialog(owner, title, width=750, height=480):
    win = tk.Toplevel(owner, bg=WHITE)
    win.title(title)
    win.transient(owner)
    w, h = min(owner.winfo_screenwidth()-60, width), min(owner.winfo_screenheight()-90, height)
    x = max(0, owner.winfo_rootx() + (owner.winfo_width()-w)//2)
    y = max(0, owner.winfo_rooty() + (owner.winfo_height()-h)//2)
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.bind("<Escape>", lambda _: win.destroy())
    win.grab_set()
    return win


def viewer(win):
    text = ScrolledText(win, wrap="word", font=(FONT, 10), bg=BG, fg=INK, relief="flat",
                        padx=14, pady=10, spacing1=3, width=1, height=1)
    text.pack(fill="both", expand=True, padx=16, pady=12)
    return text


class Pane(tk.Frame):
    def __init__(self, app, title, source):
        super().__init__(app.body, bg=WHITE, padx=14, pady=12)
        self.app, self.source = app, source
        self.doc = None
        top = tk.Frame(self, bg=WHITE)
        top.pack(fill="x")
        label(top, title, 10, TEAL, True).pack(side="left")
        button(top, "打开…", self.open, side="right")
        button(top, "重载", self.reload, side="right", padx=6)
        self.name = label(self, "请选择工程", 13, bold=True)
        self.name.pack(fill="x", pady=(6, 0))
        self.stats = label(self, "", 9, MUTED)
        self.stats.pack(fill="x")
        search = tk.Frame(self, bg=WHITE)
        search.pack(fill="x", pady=10)
        label(search, "查找", 10, MUTED).pack(side="left", padx=(0, 8))
        self.query = tk.StringVar()
        self.entry = ttk.Entry(search, textvariable=self.query, width=12, font=(FONT, 10))
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.counter = label(search, "标题 / URL / #序号", 9, MUTED)
        self.counter.pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda _: self.search(1))
        self.entry.bind("<Shift-Return>", lambda _: self.search(-1))
        button(search, "下一个", lambda: self.search(1), side="right")
        self.last = None
        self.pending = None
        self.query.trace_add("write", self.changed)
        footer = tk.Frame(self, bg=WHITE, height=78)
        footer.pack(side="bottom", fill="x", pady=(10, 0))
        footer.pack_propagate(False)
        self.details = tk.Text(footer, height=3, font=(FONT, 9), bg=WHITE, fg=MUTED,
                               bd=0, wrap="word", state="disabled")
        self.details.pack(fill="both", expand=True)
        frame = tk.Frame(self, bg=WHITE)
        frame.pack(fill="both", expand=True)
        tree = self.tree = ttk.Treeview(frame, columns=("number",), selectmode="browse",
                                        show="tree headings", height=6)
        tree.heading("#0", text="目录")
        tree.heading("number", text="序号")
        tree.column("#0", width=240, minwidth=100)
        tree.column("number", width=72, stretch=False, anchor="center")
        bar = ttk.Scrollbar(frame, command=tree.yview)
        bar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill="both", expand=True)
        tree.tag_configure("folder", foreground=INK, font=(FONT, 10, "bold"))
        tree.bind("<<TreeviewSelect>>", self.selected)
        if source:
            tree.bind("<ButtonPress-1>", self.start)
            tree.bind("<B1-Motion>", self.drag)
            tree.bind("<ButtonRelease-1>", self.drop)
            self.origin = None
            self.dragging = False

    def open(self):
        file = pick(self.app, "打开工程")
        if file:
            self.app.work("正在校验工程", lambda: Document.open(file), self.load)

    def reload(self):
        doc = self.doc
        if doc:
            self.app.work("正在重新读取", lambda: Document.open(doc.path, bool(doc.revision)), self.load)

    def load(self, doc):
        self.doc = doc
        self.name.config(text=doc.name)
        self.stats.config(text=f"{len(doc.index.nodes):,} 个节点    ·    "
                          f"{len(doc.index.children[None])} 个根节点    ·    "
                          f"重复编号 {doc.duplicates} 种    ·    校验通过")
        tree = self.tree
        tree.delete(*tree.get_children())
        tree.insert("", "end", iid="root", text="根目录", open=True, tags=("folder",))
        for i, values in doc.index.nodes.items():
            p = doc.index.parent[i]
            tree.insert("root" if p is None else str(p), "end", iid=str(i),
                        text=values["Title"] or "（无标题）", values=(f"#{i}",),
                        tags=("folder",) if doc.index.children[i] else ())
        self.last = None
        self.query.set("")
        self.select("root")

    def select(self, item):
        self.tree.selection_set(item)
        self.tree.focus(item)
        self.tree.see(item)

    def selected(self, _=None):
        items = self.tree.selection()
        if not items:
            return
        item = items[0]
        if item == "root":
            msg = str(self.doc.path)
        else:
            i = int(item)
            idx = self.doc.index
            data = idx.nodes[i]
            msg = (idx.label(i) + "\n" + (data["Url"] or "无页面链接") +
                   f"\n上下文编号 {data['ContextNumber'] or '—'}    ·    "
                   f"直接子节点 {len(idx.children[i])}    ·    图标 {data['Icon']}")
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", msg)
        self.details.configure(state="disabled")

    def changed(self, *_):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(170, self.search)

    def search(self, step=0):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None
        q = self.query.get().strip()
        if not q or not self.doc:
            self.last = None
            self.counter.config(text="标题 / URL / #序号")
            return
        if q != self.last:
            self.last, self.hits, self.cursor = q, self.doc.find(q), 0
        elif self.hits:
            self.cursor = (self.cursor + step) % len(self.hits)
        if self.hits:
            self.select(str(self.hits[self.cursor]))
            self.counter.config(text=f"{self.cursor+1} / {len(self.hits)}")
        else:
            self.tree.selection_remove(*self.tree.selection())
            self.details.configure(state="normal")
            self.details.delete("1.0", "end")
            self.details.configure(state="disabled")
            self.counter.config(text="无匹配")

    def start(self, event):
        self.origin = self.tree.identify_row(event.y)
        self.dragging = False

    def destination(self, event):
        tree = self.app.right.tree
        x = event.x_root - tree.winfo_rootx()
        y = event.y_root - tree.winfo_rooty()
        if 0 <= x < tree.winfo_width() and 0 <= y < tree.winfo_height():
            return tree.identify_row(y)

    def drag(self, event):
        if self.origin and self.origin != "root":
            self.dragging = True
            self.tree.config(cursor="hand2")
            dest = self.destination(event)
            if dest:
                self.app.right.select(dest)
            return "break"

    def drop(self, event):
        self.tree.config(cursor="")
        dest = self.destination(event)
        if self.dragging and dest:
            self.select(self.origin)
            self.app.right.select(dest)
            self.app.after_idle(self.app.import_branch)
        self.dragging = False
        self.origin = None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("WCP 目录助手")
        self.geometry(f"{min(1190, self.winfo_screenwidth()-48)}x{min(805, self.winfo_screenheight()-94)}")
        self.minsize(875, 560)
        self.configure(bg=BG)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TButton", font=(FONT, 10), padding=(10, 6), width=0,
                        background="#f2f6fa", foreground=INK, bordercolor="#dae3eb")
        style.map("TButton", background=[("active", "#e1ebf3")])
        style.configure("Primary.TButton", background=TEAL, foreground=WHITE,
                        bordercolor=TEAL, lightcolor=TEAL, darkcolor=TEAL)
        style.map("Primary.TButton", background=[("active", "#00574f")])
        style.configure("Treeview", font=(FONT, 10), rowheight=29, foreground=INK,
                        background=WHITE, fieldbackground=WHITE, borderwidth=0)
        style.map("Treeview", background=[("selected", "#cceee7")],
                  foreground=[("selected", "#004e48")])
        style.configure("Treeview.Heading", font=(FONT, 9), padding=5, foreground=MUTED,
                        background="#f2f6fa", borderwidth=0)
        head = tk.Frame(self, bg=INK, padx=20, pady=14)
        head.pack(fill="x")
        label(head, "WCP  目录助手", 15, WHITE, True).pack(side="left")
        self.actions = tk.Frame(head, bg=INK)
        self.actions.pack(side="right")
        button(self.actions, "目标与 HEAD", self.head_diff, side="left", padx=4)
        button(self.actions, "比较左右", self.compare, side="left", padx=4)
        self.footer = tk.Frame(self, bg=BG, padx=18, pady=12)
        self.footer.pack(side="bottom", fill="x")
        button(self.footer, "预览导入  →", self.import_branch, True, side="right")
        self.status = label(self.footer, "", 10, MUTED)
        self.status.pack(side="left", fill="x", expand=True)
        self.body = tk.Frame(self, bg=BG, padx=14, pady=0)
        self.body.pack(fill="both", expand=True, pady=(14, 0))
        self.left = Pane(self, "来源工程", True)
        self.right = Pane(self, "目标工程", False)
        for n, pane in enumerate((self.left, self.right)):
            self.body.columnconfigure(n, weight=1, uniform="pane")
            pane.grid(row=0, column=n, sticky="nsew", padx=5)
        self.body.rowconfigure(0, weight=1)
        self.after(20, self.defaults)

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.destroy()

    def defaults(self):
        files = sorted(ROOT.glob("*.wcp"))
        if not files:
            self.status.config(text="请打开左右两份工程。")
            return
        paths = [ROOT / "正在施工.wcp", ROOT / "不全书.wcp"]
        self.work("正在读取并校验目录", lambda: [
            Document.open(p if p.exists() else files[0]) for p in paths],
            lambda docs: [pane.load(doc) for pane, doc in zip((self.left, self.right), docs)])

    def work(self, title, job, done):
        if self.busy:
            self.bell()
            return
        self.busy = True
        self.config(cursor="watch")
        self.status.config(text=title + "…")
        task = self.pool.submit(job)

        def finish():
            if not task.done():
                self.after(35, finish)
                return
            self.busy = False
            self.config(cursor="")
            self.status.config(text="将左侧节点拖至右侧父目录，或选好两侧节点后预览导入。")
            try:
                done(task.result())
            except Exception as exc:
                self.error(exc)
        self.after(35, finish)

    def error(self, exc):
        msg = str(exc)
        if len(msg) < 450:
            messagebox.showerror("操作未完成", msg, parent=self)
        else:
            win = dialog(self, "操作未完成 · 请核对以下冲突")
            box = viewer(win)
            box.insert("end", msg)
            box.configure(state="disabled")

    def head_diff(self):
        target = self.right.doc
        if target:
            self.work("正在比较目标工程与 HEAD",
                      lambda: (Document.open(target.path, True), Document.open(target.path)),
                      lambda pair: self.compare(*pair))

    def compare(self, left=None, right=None, expanded=False):
        left, right = left or self.left.doc, right or self.right.doc
        if not left or not right:
            return
        def review(lines):
            win = dialog(self, "工程差异", 940, 660)
            head = tk.Frame(win, bg=WHITE, padx=16, pady=10)
            head.pack(fill="x")
            label(head, f"{left.name}   →   {right.name}", 11, bold=True).pack(side="left")
            def toggle():
                win.destroy()
                self.compare(left, right, not expanded)
            button(head, "隐藏展开状态" if expanded else "包含展开状态", toggle, side="right")
            deleted = sum(sign == "-" for sign, _, _ in lines)
            label(win, f"原行 {deleted}   /   新行 {len(lines)-deleted}    ·    修改显示为一减一增",
                  10, MUTED).pack(anchor="w", padx=16)
            text = viewer(win)
            text.tag_config("-", foreground="#a22e3e", background="#ffe8e8")
            text.tag_config("+", foreground="#006250", background="#d6f5e8")
            text.tag_config("data", foreground=MUTED, font=(FONT, 9))
            if not lines:
                text.insert("end", "当前比较范围内没有差异。")
            def draw(start=0):
                text.configure(state="normal")
                for sign, name, data in lines[start:start+80]:
                    text.insert("end", f"{sign}   {name}\n", sign)
                    if data:
                        text.insert("end", "      " + data + "\n", "data")
                text.configure(state="disabled")
                if start+80 < len(lines):
                    win.after(8, draw, start+80)
            draw()
        def job():
            left.verify()
            right.verify()
            return difference(left, right, expanded)
        self.work("正在比较目录", job, review)

    def import_branch(self):
        a, b = self.left.tree.selection(), self.right.tree.selection()
        if not a or not b or a[0] == "root":
            messagebox.showinfo("预览导入", "请选择左侧子树及右侧父目录。", parent=self)
            return
        source, target = self.left.doc, self.right.doc
        node, parent = int(a[0]), None if b[0] == "root" else int(b[0])
        self.work("正在检查编号和目录层级", lambda: preview(source, target, node, parent),
                  lambda result: self.output("导入预览 · 追加到末尾", *result, [source, target]))

    def output(self, title, raw, summary, inputs):
        win = dialog(self, title)
        footer = tk.Frame(win, bg=WHITE, padx=16, pady=12)
        footer.pack(side="bottom", fill="x")
        label(footer, "仅生成新工程，源文件保持不变。", 9, MUTED).pack(side="left")
        box = viewer(win)
        box.insert("end", summary)
        box.configure(state="disabled")

        def save():
            file = filedialog.asksaveasfilename(parent=win, initialdir=inputs[-1].path.parent,
                                                title="另存为新工程", defaultextension=".wcp",
                                                filetypes=[("WinCHM 工程", "*.wcp")],
                                                confirmoverwrite=False)
            if not file:
                return
            if Path(file).suffix.lower() != ".wcp" or Path(file).exists():
                messagebox.showerror("请选择新文件", "请使用尚不存在的 .wcp 文件名。", parent=win)
                return
            win.destroy()
            self.work("正在写入新工程", lambda: save_new(file, raw, inputs),
                      lambda _: messagebox.showinfo("已保存", file, parent=self))
        button(footer, "另存为新工程…", save, True, side="right")
        button(footer, "取消", win.destroy, side="right", padx=8)


if __name__ == "__main__":
    App().mainloop()
