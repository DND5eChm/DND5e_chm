import re
from bs4 import BeautifulSoup
from 文件遍历 import walk_through_files


# ============================================================
# 输入
# ============================================================

background_file_list = [
    "玩家手册2024/角色起源/背景",
    "被遗忘的国度/费伦英雄/第一章/背景",
    "被遗忘的国度/洛温初光/背景",
    "被遗忘的国度/阿斯代伦/背景",
    "艾伯伦：奇械锻炉/第二章/背景",
    "鸦阁魔域：魔障深藏/第一章/背景",
    "启封奥秘/第一章/背景",
]


# ============================================================
# 模板 / 输出
# ============================================================

template_path = "../空白页模板/背景大速查模板.htm"
output_path = "../速查/5E背景大全.htm"


# ============================================================
# 来源
# ============================================================

source_tag = {
    "玩家手册2024": "PHB24",
    "费伦英雄": "FR",
    "洛温初光": "LFL",
    "阿斯代伦": "ABH",
    "艾伯伦：奇械锻炉": "EFA",
    "鸦阁魔域：魔障深藏": "RHW",
    "启封奥秘": "AU",
}


# ============================================================
# 基础数据
# ============================================================

ability_list = [
    "力量",
    "敏捷",
    "体质",
    "感知",
    "智力",
    "魅力",
]

skill_list = [
    "特技",
    "驯兽",
    "奥秘",
    "运动",
    "欺瞒",
    "历史",
    "洞悉",
    "威吓",
    "调查",
    "医药",
    "自然",
    "察觉",
    "表演",
    "游说",
    "宗教",
    "巧手",
    "隐匿",
    "求生",
]


# ============================================================
# 工具
# ============================================================

def clean_text(text):
    if not text:
        return ""

    text = text.replace("\u3000", " ")
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def html_escape(text):
    return (
        text
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def normalize_id(text):
    text = clean_text(text)

    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^A-Za-z0-9_'’-]", "_", text)
    text = re.sub(r"_+", "_", text)

    return text.strip("_")


def get_source(file_path):

    path = file_path.replace("\\", "/")

    if "DND5e_chm/" in path:
        path = path.split("DND5e_chm/", 1)[1]

    parts = path.split("/")

    if not parts:
        return "未知"

    book = parts[0]

    if book in ["被遗忘的国度"]:
        if len(parts) > 1:
            book = parts[1]

    return source_tag.get(book, book)


def get_chm_path(file_path):

    chm_path = file_path.replace("\\", "/")

    if "DND5e_chm/" in chm_path:
        chm_path = chm_path.split("DND5e_chm/", 1)[1]

    return chm_path


# ============================================================
# 名称
# ============================================================

def get_background_title(h3):

    title = clean_text(
        h3.get_text(" ", strip=True)
    )

    # 兼容：
    #
    # 流浪者Wayfarer
    # 水手 Sailor
    # 艺人 Entertainer
    #
    # 英文名从第一个英文字符开始

    match = re.search(
        r"([A-Za-z][A-Za-z0-9 &'’'_-]*)$",
        title
    )

    if match:
        name_en = clean_text(match.group(1))
        name = clean_text(title[:match.start()])
    else:
        name = title
        name_en = ""

    return name, name_en


def get_id(h3, name_en):

    background_id = h3.get("id")

    if background_id:
        return background_id

    return normalize_id(name_en)


# ============================================================
# 提取背景字段
# ============================================================

def get_background_fields(h3):

    fields = {}

    pattern = re.compile(
        r"<(?:b|strong)\s*>\s*"
        r"(属性值|专长|技能熟练|工具熟练|语言|装备)"
        r"\s*[：:]?\s*"
        r"</(?:b|strong)>"
        r"(.*?)"
        r"(?=<(?:b|strong)\s*>\s*"
        r"(?:属性值|专长|技能熟练|工具熟练|语言|装备)"
        r"\s*[：:]?\s*</(?:b|strong)>|$)",
        re.I | re.S
    )

    # 遍历 H3 后面的 P，直到遇到下一个 H3
    for tag in h3.find_all_next(["h3", "p"]):

        if tag.name == "h3":
            break

        html = str(tag)

        if not re.search(
            r"<(?:b|strong)\s*>\s*"
            r"(?:属性值|专长|技能熟练|工具熟练|语言|装备)",
            html,
            re.I
        ):
            continue

        for match in pattern.finditer(html):

            label = match.group(1)
            value = match.group(2)

            value = re.sub(
                r"<br\s*/?>",
                "\n",
                value,
                flags=re.I
            )

            value = BeautifulSoup(
                value,
                "html.parser"
            ).get_text(" ", strip=True)

            fields[label] = clean_text(value)

        if fields:
            break

    return fields


# ============================================================
# 属性
# ============================================================

def get_ability(text):

    if not text:
        return "任意"

    text = clean_text(text)

    # 任意属性
    choice_patterns = [
        r"任意",
        r"一项属性",
        r"另一项属性",
        r"三项不同的属性",
        r"三项属性",
        r"选择.*属性",
        r"自行选择.*属性",
    ]

    for pattern in choice_patterns:

        if re.search(pattern, text):
            return "任意"

    result = []

    for ability in ability_list:

        if ability in text:
            if ability not in result:
                result.append(ability)

    if result:
        return "、".join(result)

    return "任意"


# ============================================================
# 专长
# ============================================================

def get_feat(text):

    text = clean_text(text)

    if not text:
        return "无"

    # 如果最后一个括号内容以“见”开头，则删除这个最后的括号
    match = re.search(r"[（(]([^（）()]*)[）)]\s*$", text)

    if match:
        inside = match.group(1).strip()

        if inside.startswith("见"):
            text = text[:match.start()].rstrip()

    # --------------------------------------------------------
    # 固定专长 + 自选专长
    # --------------------------------------------------------

    match = re.fullmatch(
        r"(?:(.+?)或)?一项由你选择的(.+?)专长",
        text
    )

    if match:

        fixed_feat = match.group(1)
        choice_feat = match.group(2)

        if fixed_feat:
            return f"{fixed_feat}/{choice_feat}（任意）"

        return f"{choice_feat}（任意）"

    # --------------------------------------------------------
    # 选择指定类别的专长
    # --------------------------------------------------------

    match = re.fullmatch(
        r"选择任意(.+?)专长",
        text
    )

    if match:
        return f"{match.group(1)}专长（任意）"

    # --------------------------------------------------------
    # 其他选择型专长
    # --------------------------------------------------------

    if re.search(
        r"选择任意一种|任选一种|选择一项|任选一项",
        text
    ):
        return "任意"

    return text


# ============================================================
# 技能
# ============================================================

def get_skill(text):

    text = clean_text(text)

    # 删除末尾的括号说明
    text = re.sub(
        r"[（(].*?[）)]\s*$",
        "",
        text
    ).strip()

    if not text:
        return "无"

    # 固定技能 + 自选技能
    match = re.fullmatch(
        r"(.+?)，选择一项(?:（.*?）)?",
        text
    )

    if match:
        fixed_skill = match.group(1)
        return f"{fixed_skill}、任意"

    # 固定技能 + 从指定列表中选择一项
    match = re.fullmatch(
        r"(.+?)，以及如下列表中你选择的另一项：(.+)",
        text
    )

    if match:
        fixed_skill = match.group(1)
        choices = match.group(2)

        choices = re.split(r"[、，,]", choices)
        choices = "/".join(
            choice.strip()
            for choice in choices
            if choice.strip()
        )

        return f"{fixed_skill}、{choices}"
    
    # 纯自选技能
    if re.search(
        r"任意|任选|选择(?:两项|一项)(?:$|（)|两项|一项",
        text
    ):
        return "任意"

    # 固定技能
    matched = [
        skill
        for skill in skill_list
        if skill in text
    ]

    return "、".join(matched) if matched else "无"

# ============================================================
# 工具
# ============================================================

def get_tool(text):
    text = clean_text(text)

    if not text:
        return "无"

    # 删除末尾的括号说明
    text = re.sub(
        r"[（(](?:见|推荐使用).*?[）)]\s*$",
        "",
        text
    ).strip()

    # 多种工具任选其一
    match = re.fullmatch(
        r"选择(.+)",
        text.rstrip("。")
    )

    if match:
        choices = match.group(1).strip()

        # 只处理明确列出工具名称的情况
        if "工具" in choices and not re.fullmatch(
            r"一项|一种|任意一项|任意一种",
            choices
        ):
            tools = re.split(r"\s*(?:、|，|,|或)\s*", choices)

            # 确认拆分后至少有两个有效选项
            tools = [
                tool.strip()
                for tool in tools
                if tool.strip()
            ]

            if len(tools) >= 2:
                return "/".join(tools)

    # “选择一种XXX”统一改为“任意一种XXX”
    text = re.sub(r"选择一种", "任意一种", text)

    # “选择一项XXX”统一改为“任意一项XXX”
    text = re.sub(r"选择一项", "任意一项", text)

    # 自选工具熟练
    if re.search(r"自选的工具熟练", text):
        return "任意一种工具"

    return text.strip()


# ============================================================
# 背景对象
# ============================================================

class Background:

    def __init__(
        self,
        h3,
        chm_path,
        source,
        fields
    ):

        self.name = ""
        self.name_en = ""
        self.background_id = ""

        self.ability = "无"
        self.feat = "无"
        self.skill = "无"
        self.tool = "无"

        self.source = source
        self.chm_path = chm_path

        # ====================================================
        # 名称
        # ====================================================

        self.name, self.name_en = get_background_title(h3)

        self.background_id = get_id(
            h3,
            self.name_en
        )

        # ====================================================
        # 属性
        # ====================================================

        self.ability = get_ability(
            fields.get("属性值", "")
        )

        self.feat = get_feat(
            fields.get("专长", "")
        )

        self.skill = get_skill(
            fields.get("技能熟练", "")
        )

        self.tool = get_tool(
            fields.get("工具熟练", "")
        )

    # ========================================================
    # HTML
    # ========================================================

    def to_row(self):

        # 工具筛选标签
        if self.tool == "无":
            tool_tag = "无工"
        else:
            tool_tag = "有工"

        tags = [
            self.ability,
            self.skill,
            tool_tag,
            self.source,
        ]

        name_display = self.name + self.name_en

        tags_text = " ".join(tags)

        return (
            f'<TR tags="{html_escape(tags_text)}" '
            f'background="{html_escape(name_display)}">\n'

            f'<TD>'
            f'<a href="{html_escape(self.chm_path)}'
            f'#{html_escape(self.background_id)}">'
            f'{html_escape(name_display)}'
            f'</a>'
            f'</TD>\n'

            f'<TD>{html_escape(self.ability)}</TD>\n'

            f'<TD>{html_escape(self.feat)}</TD>\n'

            f'<TD>{html_escape(self.skill)}</TD>\n'

            f'<TD>{html_escape(self.tool)}</TD>\n'

            f'<TD>{html_escape(self.source)}</TD>\n'

            f'</TR>'
        )


# ============================================================
# 数据
# ============================================================

big_background_dict = {}


# ============================================================
# 处理文件
# ============================================================

def process_file(file_path, file_name):

    print("读取:", file_path)

    with open(
        file_path,
        "r",
        encoding="gbk"
    ) as f:

        data = f.read()

    soup = BeautifulSoup(
        data,
        "html.parser"
    )

    chm_path = get_chm_path(
        file_path
    )

    source = get_source(
        file_path
    )

    print("来源:", source)

    # ========================================================
    # 找 H3
    # ========================================================

    h3_list = soup.find_all("h3")

    for h3 in h3_list:

        try:

            fields = get_background_fields(h3)

            # 没有背景字段则跳过
            if not fields:
                continue

            print("背景：", h3.get_text(strip=True))
            print("提取字段：", fields)
            print("技能结果：", get_skill(fields.get("技能熟练", "")))

            background = Background(
                h3,
                chm_path,
                source,
                fields
            )

            big_background_dict[
                background.background_id
            ] = background

            print(
                "  背景:",
                background.name,
                background.name_en,
                "| 属性:",
                background.ability,
                "| 专长:",
                background.feat,
                "| 技能:",
                background.skill,
                "| 工具:",
                background.tool
            )

        except Exception as e:

            try:
                title = h3.get_text(
                    " ",
                    strip=True
                )
            except:
                title = "未知"

            print(
                f"解析失败: {title} "
                f"({type(e).__name__}: {e})"
            )


# ============================================================
# 主流程
# ============================================================

if __name__ == "__main__":

    print("开始扫描背景文件……")

    for f in background_file_list:

        print("\n扫描:", f)

        walk_through_files(
            process_file,
            f
        )

    print(
        "\n总计:",
        len(big_background_dict)
    )

    # ========================================================
    # 模板
    # ========================================================

    with open(
        template_path,
        "r",
        encoding="gbk"
    ) as f:

        tpl = f.read()

    # ========================================================
    # 生成
    # ========================================================

    rows = []

    for background in sorted(
        big_background_dict.values(),
        key=lambda x: x.name_en.lower()
    ):

        rows.append(
            background.to_row()
        )

    html = tpl.replace(
        "{{内容}}",
        "\n".join(rows)
    )

    # ========================================================
    # 输出
    # ========================================================

    with open(
        output_path,
        "w",
        encoding="gbk"
    ) as f:

        f.write(html)

    print(
        "\n输出完成:",
        output_path
    )