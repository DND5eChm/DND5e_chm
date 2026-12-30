# WCP 目录工具

## Windows 目录助手

双击仓库根目录的 [WCP-GUI.cmd](../WCP-GUI.cmd)，或运行 `py -3.12 -X utf8 tools/desktop.py`。需要带 Tkinter 的 Python，界面本身不需要第三方包。Git 用于读取 HEAD 和管理驱动。界面启动不安装驱动、不写入工程。

1. 左侧默认打开正在施工.wcp，右侧打开不全书.wcp。打开和重载时执行字节往返校验。用标题、URL 或 #序号查找，回车和 Shift+回车切换匹配。底部显示当前路径及字段。
2. 将左侧子树拖到右侧父节点，或分别选中后点击「预览导入」。选中右侧根目录可追加顶层子树。检查导入数量和编号调整，再点「对比目标」。界面默认追加到同级末尾，指定位置请用下方命令。页面资源需另外准备。
3. 「目标与 HEAD」比较右侧文件最新磁盘内容与本仓库提交。「比较左右」按目录行显示减项与增项，改名或移动可能产生多行变化。默认忽略展开状态，可在差异窗口切换。
4. 「三方合并」选择共同版本、我的版本、对方版本。逐个选择冲突字段的值，预览时可与任一方比较。身份不明、删除与修改冲突、顺序冲突等会停止并显示原因。此操作不改 Git 分支。
5. 「另存为新工程」只接受不存在的 .wcp 文件。源文件被外部修改时请重新加载。先用 WinCHM 确认新工程，再决定是否替换原件。
6. 「Git 驱动」查看本工作树的安装情况或显式安装、卸载。驱动与 GUI 独立，打开窗口不影响 Git 的行为。

桌面回归测试可运行 `py -3.12 -X utf8 tools/gui_smoke.py`。此测试使用 acefeaedd 的工程内容、真实 Tk 窗口和临时输出目录，文件保存对话框由测试替代。工程数据变化后要同步检查示例节点编号。

在仓库根目录运行。使用 Python 3.12 标准库，读取历史版本时需要 Git。check、diff 和历史回放只读。

```powershell
python -X utf8 tools/wcp.py check
python -X utf8 tools/wcp.py check '正在施工.wcp'
python -X utf8 tools/wcp.py diff 'git:HEAD:不全书.wcp' '不全书.wcp'
python -X utf8 tools/wcp.py diff 'git:5d7634511^:不全书.wcp' 'git:5d7634511:不全书.wcp'
python -X utf8 -m unittest discover -s tools -p 'test_*.py' -v
```

## 检查与差异

- check 默认检查仓库根目录的所有 WCP。逐个解析，重建目录树，重新生成计数、层级及编号，比较完整字节。失败时退出码为 1。非空 ContextNumber 重复按不同取值计数，仅提示。
- diff 接受文件路径或 git:版本:仓库相对路径。保留工程头，以缩进表示目录层级，一行一个节点。默认仅在显示时隐藏 Expanded，可加 --expanded。成功比较返回 0，无输出代表该视图相同。该视图按顺序比较，不能据此确定重复节点的身份或推断移动。
- 支持本仓库使用的 UTF-16 LE BOM、CRLF 和固定顺序的十字段节点。工程头原样保留，不解释其中的本机配置。未知节点字段、缺失字段、错误编号、层级跳跃会报错。检查不覆盖页面存在性、编辑器打开或实际编译。
- PR 检查定义在 .github/workflows/wcp-check.yml，使用只读权限，不发布站点。

## 任务与验收

| 阶段 | 状态 | 交付及验收 |
| --- | --- | --- |
| 0 隔离开发 | 已完成 | 独立工作树和分支，保留 main 与本地资料 |
| 1 解析与导出 | 已完成 | 六个工程及历史样本逐字节往返，损坏输入拒绝处理 |
| 2 差异与验证 | 通过 | 历史案例 5d7634511 只显示两个删除节点。分支推送时执行同一套 CI |
| 3 节点匹配 | 已实现 | 对比父路径、上下文编号、URL、标题和相邻节点。覆盖空值、重复、移动及重命名。歧义列出候选 |
| 4 三方合并 | 已实现 | 按共同祖先合并独立字段和子树。删除与编辑、冲突移动、同位置插入需报告。失败保留输入，成功重新校验 |
| 5 历史回放与 Git 集成 | 本地通过 | 回放 5bbed4840、76d95313b、bb78f236d、fd53d1bab，逐项核对双方修改。临时仓库验证驱动安装、冲突及卸载 |
| 6 施工整合与构建 | 本地通过 | 预览子树导入，处理编号冲突。WinCHM 命令行和 Web 构建均收录新增子树 |
| 7 分模块目录 | 试验通过 | UUID、双向同步和回退已验证，保留现有 WCP 为权威源 |

## 三方合并

`python -X utf8 tools/wcp.py merge base.wcp ours.wcp theirs.wcp -o result.wcp`

三个输入也支持 git:版本:路径。仅写入新文件。双方同时修改工程头且取值不同时、节点身份不明或顺序调整重叠时停止。仅有展开状态变化的一侧让位于内容修改。此命令不操作 Git 分支。

## 历史回放

完整克隆中运行 `python -X utf8 tools/replay.py`。读取四个历史提交的共同祖先和双亲，独立拼接不重叠的目录行变更，对照合并输出，包含头部、字段、顺序、层级，排除 Expanded。不会切换或合并分支。

## Git 驱动

从已审核的代码安装 `python -X utf8 tools/git_wcp.py install`。仅当工作树的 Git 目录匹配本地 includeIf 条件并且 .gitattributes 选择了 wcp 时启用。安装将当前解析器和合并程序打包进该工作树的 Git 目录。更新代码后先执行 `python -X utf8 tools/git_wcp.py uninstall` 再重新安装。移除工作树前也应先卸载。

未安装时 Git 对现有 UTF-16 工程保留二进制冲突。驱动只替换 Git 交给它的临时结果文件，遇到歧义返回失败，不选择任何一方。GitHub 网页合并不会运行本地驱动。自动处理后的目录仍应通过 diff 审阅，尤其注意同名节点和改名。

## 施工子树

在 acefeaedd 的目录上预览 `python -X utf8 tools/integrate.py 不全书.wcp 正在施工.wcp --node 66 --parent 6782`。这会列出源、目标路径、影钢亡灵子树的节点数及编号调整。序号是当前文件中的位置，版本变化后须重新核对。省略 --parent 表示根目录。--position 指定同级插入位置，从 0 起算，默认追加。

加 `-o 新工程.wcp` 才会写入。已有文件不覆盖。保留目标编号，源中冲突的非空编号顺延至双方最大编号之后，空编号保持为空。若有外部上下文帮助引用，需要依据打印的对照表单独调整。输入工程应共用内容根目录，工具不会复制 HTML 或重写链接。

## 构建实测

在 acefeaedd 内容副本上执行上面的施工示例，新增影钢亡灵、影钢食尸鬼、影钢妖鬼，编号 1060 至 1062 分别改为 10096 至 10098。输出验证.wcp 共 8681 个节点。未修改正式工程，未发布。

- WinCHM Pro 5.57 以 `winchm.exe 验证.wcp /h` 加载并编译，CHM 为 39470792 字节。7-Zip 完整性测试通过，提取 .hhc 确认三个标题。未人工浏览 GUI。
- 以 5echm_web_build 的 1f25f87、5echm_web_templates 的 ce47eae 和 5echmweb_search 的 f8da4a0 为输入，沿用 build-web.yml 中编译参数并替换本地路径。对原工程和验证工程分别运行 wcp2web build，不执行发布步骤。验证工程的 Web 目录页包含三个新增标题。页面节点从 8192 增至 8195。两次构建各 0 错误、965 条警告、0 个缺失文件、8460 条搜索记录。断链报告按条目及出现次数比较相同，各 1181 条。原有链接问题仍在。

## 可选的分模块目录

先在仓库外创建快照。下面的输出路径均需尚不存在，父目录需存在。

```powershell
python -X utf8 tools/catalog.py split 不全书.wcp -o ../catalog-v1
python -X utf8 tools/catalog.py build ../catalog-v1 -o ../编辑前.wcp
# 保留编辑前.wcp 作为基线。将其副本放在内容根目录用 WinCHM 编辑，另存为编辑后.wcp。
python -X utf8 tools/catalog.py sync ../catalog-v1 ../编辑前.wcp 编辑后.wcp -o ../catalog-v2
python -X utf8 tools/catalog.py build ../catalog-v2 -o ../重建.wcp
python -X utf8 tools/catalog.py build ../catalog-v1 -o ../回退.wcp
```

首次 split 创建 UUID，以后使用 sync 延续身份。root.json 保存工程头和根顺序，其他文件各保存一棵根子树。可以直接改 JSON 再 build。同步会拒绝过期基线、重复 UUID、未登记模块和无法识别的节点。UUID 仅存在于 JSON 中，工程头可能含本机路径，分享前请检查。

在主工程实测分为 82 个子树文件及一份清单。同步上述施工示例保留 8678 个 ID，新增 3 个，仅 1 个文件变化。重建与验证工程、回退与原工程分别逐字节相同。六个工程都纳入自动化往返测试。当前建议先保留 WCP 作为构建输入，等协作者统一采用同一份 UUID 基线后再评估切换，避免并行初始化造成整库身份变化。

## 本地基线

在 acefeaedd 上，六个工程、五个主工程备份和下列命令选出的 100 个历史版本均通过字节往返。历史验证需完整 Git 历史。

```powershell
git log -100 --no-merges --format=%H -- 不全书.wcp | ForEach-Object {
    python -X utf8 tools/wcp.py check "git:${_}:不全书.wcp"
    if ($LASTEXITCODE -ne 0) { throw $_ }
}
```

diff 对两侧输入都会先做完整字节往返验证。重复的非空 ContextNumber 在正在施工.wcp 及部分备份中均有出现，不可作为全局唯一键。
