import os
import re
from tkinter import Tk, filedialog


# ============================================================
# 配置
# ============================================================

# folder = 处理整个文件夹
# files  = 手动选择多个文件
INPUT_MODE = "folder"


# ============================================================
# 统计
# ============================================================

total_h4 = 0
added_id = 0
fixed_id = 0
kept_id = 0
failed = 0


# ============================================================
# 处理单个文件
# ============================================================

def process_file(file_path: str):

    global total_h4
    global added_id
    global fixed_id
    global kept_id
    global failed

    file_name = os.path.basename(file_path)

    with open(file_path, mode="r", encoding="gbk") as f:
        content = f.read()

    # 匹配：
    # <H4>愤怒｜Wrath</H4>
    # <H4 id="Wrath">愤怒｜Wrath</H4>
    # <H4 >愤怒
    # ｜Wrath</H4>
    pattern = re.compile(
        r"<H4([^>]*)>(.*?)</H4>",
        re.IGNORECASE | re.DOTALL
    )

    def replace_func(match):

        global total_h4
        global added_id
        global fixed_id
        global kept_id
        global failed

        total_h4 += 1

        tag_attr = match.group(1)
        inner = match.group(2)

        # 提取 H4 中的文字，去掉换行、回车和首尾空白
        full_name = inner.replace("\r", "").replace("\n", "").strip()

        # 修正错误的竖线符号
        if "丨" in full_name:
            full_name = full_name.replace("丨", "｜")

        # 没有 ｜，无法提取英文名
        if "｜" not in full_name:
            failed += 1
            print(
                f"[{file_name}] ✘ 格式有误，无法解析："
                f"{full_name}"
            )
            return match.group(0)

        # 提取英文名
        english_name = full_name.split("｜", 1)[1].strip()
        english_name = english_name.replace(" ", "_")

        if not english_name:
            failed += 1
            print(
                f"[{file_name}] ✘ 无法提取英文名："
                f"{full_name}"
            )
            return match.group(0)

        # 清除原 id 后保留其他属性
        other_attr = re.sub(
            r'\s*\bid\s*=\s*"[^"]*"',
            "",
            tag_attr,
            flags=re.IGNORECASE
        )
        other_attr = other_attr.rstrip()

        # 生成标准格式
        new_h4 = (
            f'<H4 id="{english_name}"{other_attr}>'
            f'{full_name}'
            f'</H4>'
        )

        # 检查已有 ID
        id_match = re.search(
            r'\bid\s*=\s*"([^"]+)"',
            tag_attr,
            re.IGNORECASE
        )

        # 没有 ID -> 自动添加
        if not id_match:

            added_id += 1

            print(
                f"[{file_name}] ✔ 新增ID："
                f"{english_name}"
            )

            return new_h4

        old_id = id_match.group(1)

        # ID 已经正确
        if old_id == english_name:

            kept_id += 1

            if match.group(0) == new_h4:
                return match.group(0)

            print(
                f"[{file_name}] 🔧 规范格式："
                f"{full_name}"
            )

            return new_h4

        # ID 不正确 -> 修复
        fixed_id += 1

        print(
            f"[{file_name}] 🔧 修复ID："
            f"{old_id} → {english_name}"
        )

        return new_h4

    new_content = pattern.sub(
        replace_func,
        content
    )

    # 只有真正发生修改才写文件
    if new_content != content:

        with open(file_path, mode="w", encoding="gbk") as f:
            f.write(new_content)


# ============================================================
# 文件夹模式
# ============================================================

def process_folder(folder_path: str):

    for root, dirs, files in os.walk(folder_path):

        for file in files:

            if (
                file.lower().endswith(".html")
                or file.lower().endswith(".htm")
            ):

                file_path = os.path.join(
                    root,
                    file
                )

                print()
                print(
                    "开始处理："
                    + file_path
                )

                process_file(file_path)


# ============================================================
# 多文件模式
# ============================================================

def process_files(file_list):

    for file_path in file_list:

        print()
        print(
            "开始处理："
            + file_path
        )

        process_file(file_path)


# ============================================================
# 主函数
# ============================================================

def main():

    root = Tk()
    root.withdraw()

    path = None

    # ========================================================
    # 选择输入模式
    # ========================================================

    if INPUT_MODE == "folder":

        path = filedialog.askdirectory(
            title="选择法术文件夹"
        )

    elif INPUT_MODE == "files":

        path = filedialog.askopenfilenames(
            title="选择法术HTML文件",
            filetypes=[
                (
                    "HTML files",
                    "*.html *.htm"
                )
            ]
        )

    else:

        print(
            f"错误：INPUT_MODE = {INPUT_MODE}"
            "，只能使用 folder 或 files。"
        )

        root.quit()
        return

    # ========================================================
    # 取消
    # ========================================================

    if not path:

        print("已取消。")
        root.quit()
        return

    # ========================================================
    # 开始处理
    # ========================================================

    print()
    print("====== 法术 ID 批量处理 ======")
    print(
        f"处理模式：{INPUT_MODE}"
    )

    if INPUT_MODE == "folder":

        print(
            f"文件夹：{path}"
        )

        process_folder(path)

    else:

        print(
            f"文件数量：{len(path)}"
        )

        process_files(path)

    # ========================================================
    # 统计
    # ========================================================

    print()
    print("====== 统计 ======")

    print(
        f"H4 总数：{total_h4}"
    )

    print(
        f"新增 ID：{added_id}"
    )

    print(
        f"修复 ID：{fixed_id}"
    )

    print(
        f"正确 ID：{kept_id}"
    )

    print(
        f"未识别：{failed}"
    )

    root.quit()


# ============================================================
# 运行
# ============================================================

if __name__ == "__main__":

    main()
