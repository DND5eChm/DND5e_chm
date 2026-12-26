# -*- coding: utf-8 -*-
"""
专长速查生成器单元测试套件：
- 兼容 H3 排版与 P+BR 排版解析（含复选段落、多种属性值提升、多类先决条件）
- 三模式（official / third / both）与单表输出隔离保护
- 跨来源重印 legacy 归档（官方按出版日期、第三方按配置顺序）与同源重复 ID 告警
- 统一模板渲染（无残留 {{...}} 占位符）与 dry-run 演练
"""

from __future__ import annotations

from dataclasses import replace
import os
import sys
import tempfile
import unittest

GENERATOR_DIR = os.path.dirname(os.path.abspath(__file__))
if GENERATOR_DIR not in sys.path:
    sys.path.insert(0, GENERATOR_DIR)

import 专长 as feat_gen


def _make_fake_walker(repo_root: str):
    def walker(callback, relative_target: str) -> None:
        target_path = os.path.join(repo_root, relative_target.replace("/", os.sep))
        if os.path.isfile(target_path):
            callback(target_path, os.path.basename(target_path))
        elif os.path.isdir(target_path):
            for root, dirs, files in os.walk(target_path):
                dirs.sort()
                for fn in sorted(files):
                    if fn.lower().endswith((".htm", ".html")):
                        callback(os.path.join(root, fn), fn)

    return walker


def _write_gbk(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="gbk") as f:
        f.write(content)


def _read_gbk(path: str) -> str:
    with open(path, "r", encoding="gbk") as f:
        return f.read()


class TestFeatGenerator(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.repo_root = os.path.join(self.tmpdir.name, "DND5e_chm")
        self.gen_dir = os.path.join(self.repo_root, "Generator")
        self.tpl_dir = os.path.join(self.repo_root, "空白页模板")
        self.out_dir = os.path.join(self.repo_root, "速查")
        os.makedirs(self.gen_dir, exist_ok=True)
        os.makedirs(self.tpl_dir, exist_ok=True)
        os.makedirs(self.out_dir, exist_ok=True)

        # 复制真实仓库中的统一专长模板，顺带校验模板占位符完整性
        real_tpl = os.path.normpath(os.path.join(GENERATOR_DIR, "../空白页模板/专长大速查模板.htm"))
        _write_gbk(os.path.join(self.tpl_dir, "专长大速查模板.htm"), _read_gbk(real_tpl))

        # 官方样本 1：形态 B（<p> + <br>），涵盖起源+复选、ASI 特例、强健身心特例、通用+属性要求
        _write_gbk(
            os.path.join(self.repo_root, "玩家手册2024", "专长", "sample_b.htm"),
            """<html><body>
            <h2>专长测试</h2>
            <p><b><font color=#800000>魔法学徒 Magic Initiate</font><br></b><i>起源专长<br></i>你获得以下增益。</p>
            <ul><li><div><b>两道戏法。</b>习得两道戏法。</div></li></ul>
            <p><b>复选Repeatable。</b>你可多次选择本专长。</p>

            <p><strong><font color=#800000>属性值提升 Ability Score Improvement<br></font></strong><em>通用专长（先决：等级4+）<br></em>你选择的一项属性提升2，或者你选择的两项属性各提升1。<br><b>复选Repeatable。</b>你可多次选择本专长。</p>

            <p id="Actor"><b><font color=#800000>演员 Actor</font><br></b><i>通用专长（先决：等级4+，魅力13+）<br></i>你获得以下增益。</p>
            <ul><li><div><b>属性值提升Ability Score Increase。</b>你的魅力提升1，至多提升至20。</div></li></ul>

            <p><b><font color=#800000>强健身心 Resilient</font><br></b><i>通用专长（先决：等级4+）<br></i>你获得以下增益。</p>
            <ul><li><div><b>属性值提升Ability Score Increase。</b>选择你不具有其豁免熟练的一项属性，该属性提升1，至多提升至20。</div></li></ul>
            </body></html>""",
        )

        # 官方样本 2：形态 A（<h3>）+ 跨来源重印（Actor 在 AU 重印，PHB24 应标 legacy）
        _write_gbk(
            os.path.join(self.repo_root, "启封奥秘", "第一章", "专长", "sample_a.htm"),
            """<html><body>
            <h2>通用专长 General Feats</h2>
            <h3 id="Abjuration_Adept">防护专家 Abjuration Adept</h3>
            <p><em>通用专长（先决：等级4+，施法或契约魔法特性）<br></em>你获得以下增益。<br><strong>属性值提升Ability Score Increase。</strong>你的智力、感知或魅力提升1，至多提升至20。</p>
            <h3 id="Actor">演员（奥秘版） Actor</h3>
            <p><em>通用专长（先决：等级4+，魅力13+）<br></em>你获得以下增益。<br><strong>属性值提升Ability Score Increase。</strong>你的魅力提升1，至多提升至20。</p>
            </body></html>""",
        )

        # 第三方样本：跨来源重印 Iron Hero（尖塔Ⅰ vs 铳士）+ 血族专长
        _write_gbk(
            os.path.join(self.repo_root, "第三方", "瓦尔达的秘密尖塔", "玩家包1", "专长.htm"),
            """<html><body>
            <h2>专长 Feats</h2>
            <p><strong><font color=#800000>铁血英雄 Iron Hero</font></strong><br><em>通用专长（先决：等级4+）</em><br>你获得以下增益。<br><strong>属性值提升Ability Score Increase。</strong>你的力量或体质提升1。</p>
            </body></html>""",
        )
        _write_gbk(
            os.path.join(self.repo_root, "第三方", "瓦尔达的秘密尖塔", "铳士", "专长.htm"),
            """<html><body>
            <h2>专长 Feats</h2>
            <p><strong><font color=#800000>铁血英雄 Iron Hero</font></strong><br><em>通用专长（先决：等级4+）</em><br>你获得以下增益。<br><strong>属性值提升Ability Score Increase。</strong>你的力量或体质提升1。</p>
            </body></html>""",
        )
        _write_gbk(
            os.path.join(self.repo_root, "第三方", "吸血鬼：避世潜藏", "专长", "血族专长.htm"),
            """<html><body>
            <h2>血族专长 Kindred Feats</h2>
            <h3>自我控制 Self-Control</h3>
            <p><em>血族专长（先决：等级2+，血族职业）</em><br><strong>属性值提升Ability Score Increase。</strong>你的感知提升1，至多提升至20。</p>
            </body></html>""",
        )

        self.official_profile = replace(
            feat_gen.OFFICIAL_PROFILE,
            feat_files=["玩家手册2024/专长/sample_b.htm", "启封奥秘/第一章/专长/sample_a.htm"],
        )
        self.third_profile = replace(
            feat_gen.THIRD_PROFILE,
            feat_files=[
                "第三方/瓦尔达的秘密尖塔/玩家包1/专长.htm",
                "第三方/瓦尔达的秘密尖塔/铳士/专长.htm",
                "第三方/吸血鬼：避世潜藏/专长/血族专长.htm",
            ],
        )
        self.walker = _make_fake_walker(self.repo_root)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_official_mode_parsing_legacy_and_protection(self) -> None:
        third_file = os.path.join(self.out_dir, "合作专长大全.htm")
        _write_gbk(third_file, "SENTINEL_THIRD_FEAT")

        rep = feat_gen.run_profile(
            self.official_profile,
            base_dir=self.gen_dir,
            quiet=True,
            walker=self.walker,
        )
        # 输出保护：合作表纹丝不动
        self.assertEqual(_read_gbk(third_file), "SENTINEL_THIRD_FEAT")

        # 统计验证：6 条输出（5 独立 + 1 legacy），各来源之和 == 6
        self.assertEqual(rep.output_total, 6)
        self.assertEqual(rep.unique_count, 5)
        self.assertEqual(rep.legacy_entries, 1)
        self.assertEqual(rep.parse_errors, 0)
        stats = {s.source_tag: (s.total, s.current, s.legacy) for s in rep.source_stats}
        self.assertEqual(stats["PHB24"], (4, 3, 1))
        self.assertEqual(stats["AU"], (2, 2, 0))
        self.assertEqual(sum(s.total for s in rep.source_stats), rep.output_total)

        html = _read_gbk(os.path.join(self.out_dir, "5E专长大全.htm"))
        # 模板占位符全部替换完毕
        self.assertNotIn("{{", html)
        # 复选与属性提升正确提取，且分类列不保留“专长”二字
        self.assertIn('tags="起源 无属 无先决 可复选 PHB24"', html)
        self.assertIn('<TD>起源</TD>', html)
        self.assertIn('<TD>通用</TD>', html)
        self.assertNotIn('<TD>起源专长</TD>', html)
        self.assertNotIn('<TD>通用专长</TD>', html)
        self.assertIn('tags="通用 任意属 等级4+ 可复选 PHB24"', html)
        self.assertIn('tags="通用 任意属 等级4+ 单选 PHB24"', html)
        self.assertIn('tags="通用 智力 感知 魅力 等级4+ 施法要求 单选 AU"', html)
        # 跨来源重印：AU 较新为现行，PHB24 较旧标 class="legacy" 且排在表尾
        self.assertIn('<a href="启封奥秘/第一章/专长/sample_a.htm#Actor">演员（奥秘版）Actor</a>', html)
        self.assertIn('<a class="legacy" href="玩家手册2024/专长/sample_b.htm#Actor">演员Actor</a>', html)
        self.assertLess(html.index("Resilient"), html.index('class="legacy"'))

    def test_third_mode_parsing_legacy_and_protection(self) -> None:
        official_file = os.path.join(self.out_dir, "5E专长大全.htm")
        _write_gbk(official_file, "SENTINEL_OFFICIAL_FEAT")

        rep = feat_gen.run_profile(
            self.third_profile,
            base_dir=self.gen_dir,
            quiet=True,
            walker=self.walker,
        )
        self.assertEqual(_read_gbk(official_file), "SENTINEL_OFFICIAL_FEAT")

        # Iron Hero 跨尖塔Ⅰ/铳士合并为单条，同时标出两个来源且不画删除线
        self.assertEqual(rep.output_total, 2)
        self.assertEqual(rep.unique_count, 2)
        self.assertEqual(rep.legacy_entries, 0)
        stats = {s.source_tag: s.total for s in rep.source_stats}
        self.assertEqual(stats["尖塔Ⅰ、铳士"], 1)
        self.assertEqual(stats["吸血鬼"], 1)
        self.assertEqual(sum(s.total for s in rep.source_stats), rep.output_total)

        html = _read_gbk(os.path.join(self.out_dir, "合作专长大全.htm"))
        self.assertNotIn("{{", html)
        self.assertNotIn('class="legacy"', html)
        self.assertEqual(html.count("Iron_Hero"), 1)
        self.assertIn('tags="通用 力量 体质 等级4+ 单选 尖塔Ⅰ 铳士"', html)
        self.assertIn('<TD>尖塔Ⅰ、铳士</TD>', html)
        self.assertIn('tags="血族 感知 其他先决 单选 吸血鬼"', html)

    def test_dry_run_writes_nothing(self) -> None:
        rep = feat_gen.run_profile(
            self.official_profile,
            base_dir=self.gen_dir,
            quiet=True,
            dry_run=True,
            walker=self.walker,
        )
        self.assertEqual(rep.written_files, [])
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, "5E专长大全.htm")))
        text = feat_gen.format_report([rep], dry_run=True)
        self.assertIn("Dry-Run", text)

    def test_helper_edge_cases(self) -> None:
        self.assertEqual(
            feat_gen.extract_ability_increase("属性值提升Ability Score Increase。你龙纹专长使用的施法属性提升1，至多提升至20。"),
            ("施法属性", ["任意属"]),
        )
        self.assertEqual(
            feat_gen.extract_prereq_tags("等级4+，力量或敏捷13+"),
            ["等级4+", "属性要求"],
        )
        self.assertEqual(
            feat_gen.extract_prereq_tags("战斗风格特性"),
            ["战斗风格先决"],
        )

    def test_2014_and_beyond_drops_parsing_and_legacy(self) -> None:
        # Beyond Drops 样本（位面契约专长）
        _write_gbk(
            os.path.join(self.repo_root, "其他", "beyond drops", "26.5", "专长.htm"),
            """<html><body>
            <h3>妖精契约 Fey Pact</h3>
            <p><em>位面契约专长（先决：不具有其他位面契约专长）</em><br>你获得以下增益。</p>
            </body></html>""",
        )
        # PHB14 样本（含 2014 深红 <p>、Mobile -> Speedy 更名重印、无重印 2014 专长）
        _write_gbk(
            os.path.join(self.repo_root, "玩家手册", "自定义选项", "专长.html"),
            """<html><body><div class="Section0">
            <p><span style="COLOR: rgb(128,0,0)">机动性 Mobile</span></p>
            <p>你移动迅速，速度增加10尺。</p>
            <p><span style="COLOR: rgb(128,0,0)">语言学家 Linguist</span></p>
            <p>你精通语言：· 你的智力增加1，上限为20。</p>
            </div></body></html>""",
        )
        # PHB24 Speedy 样本（替代 Mobile）
        _write_gbk(
            os.path.join(self.repo_root, "玩家手册2024", "专长", "speedy.htm"),
            """<html><body>
            <p><b><font color=#800000>迅捷 Speedy</font><br></b><i>通用专长（先决：等级4+，敏捷或体质13+）<br></i>你获得以下增益。</p>
            <ul><li><div><b>属性值提升Ability Score Increase。</b>你的敏捷或体质提升1，至多提升至20。</div></li></ul>
            </body></html>""",
        )
        # 塔莎 2014 样本（带 Legacy 角标）+ 斯翠海文多余外层 <font size=5> 样本
        _write_gbk(
            os.path.join(self.repo_root, "塔莎的万事坩埚", "玩家选项", "专长.html"),
            """<html><body>
            <p><font color=#800000><strong>大厨 Chef</strong></font><em><sup>Legacy</sup></em><br>· 你的体质或感知增加1，上限为20。</p>
            </body></html>""",
        )
        _write_gbk(
            os.path.join(self.repo_root, "斯翠海文：混沌研习", "玩家选项", "专长.html"),
            """<html><body><font color=#800000 size=5>
            <p><font color=#000000 size=3><strong><font color=#800000>斯翠海文学徒Strixhaven Initiate</font></strong><br></font></font>你习得戏法。</p>
            </body></html>""",
        )

        prof = replace(
            feat_gen.OFFICIAL_PROFILE,
            feat_files=[
                "玩家手册2024/专长/speedy.htm",
                "其他/beyond drops/26.5/专长.htm",
                "玩家手册/自定义选项/专长.html",
                "塔莎的万事坩埚/玩家选项/专长.html",
                "斯翠海文：混沌研习/玩家选项/专长.html",
            ],
        )
        rep = feat_gen.run_profile(prof, base_dir=self.gen_dir, quiet=True, walker=self.walker)
        self.assertEqual(rep.parse_errors, 0)
        # 5 条输出（Speedy 现行 + Mobile 旧版 + Fey Pact + Linguist + Chef + Strixhaven Initiate = 6 条，独立 5 条）
        self.assertEqual(rep.output_total, 6)
        self.assertEqual(rep.unique_count, 5)
        self.assertEqual(rep.legacy_entries, 1)

        stats = {s.source_tag: (s.total, s.current, s.legacy) for s in rep.source_stats}
        self.assertEqual(stats["Drops"], (1, 1, 0))
        self.assertEqual(stats["PHB24"], (1, 1, 0))
        self.assertEqual(stats["PHB14"], (2, 1, 1))
        self.assertEqual(stats["TCE"], (1, 1, 0))
        self.assertEqual(stats["SCC"], (1, 1, 0))

        html = _read_gbk(os.path.join(self.out_dir, "5E专长大全.htm"))
        self.assertIn('tags="位面契约 无属 其他先决 单选 Drops"', html)
        self.assertIn('tags="2014 智力 无先决 单选 PHB14"', html)
        self.assertIn('tags="2014 体质 感知 无先决 单选 TCE"', html)
        self.assertIn('斯翠海文学徒Strixhaven Initiate', html)
        self.assertIn('<a class="legacy" href="玩家手册/自定义选项/专长.html#Mobile">机动性Mobile</a>', html)

    def test_embedded_2014_feats_in_mixed_race_pages(self) -> None:
        _write_gbk(
            os.path.join(self.repo_root, "艾伯伦：从终末战争中崛起", "第一章", "种族", "精灵.htm"),
            """<html><body>
            <h2>精灵 Elves</h2>
            <p>种族背景介绍段落。</p>
            <p><strong><font color=#800000>专长：英魂之刃 Revenant Blade</font></strong><br><em>先决：精灵</em><br>你获得以下增益：</p>
            <ul><li>你的敏捷或力量提升1，至多提升至20。</li></ul>
            <h3>五国的精灵 Elves of the Five Nations</h3>
            <p>不该被当作专长抓取的普通章节。</p>
            </body></html>""",
        )
        _write_gbk(
            os.path.join(self.repo_root, "魔邓肯的众敌卷册", "玩家可用种族", "侏儒亚种（玩家可选）.html"),
            """<html><body><div>
            <p><b><span>地底侏儒 Deep Gnome</span></b></p>
            <p>普通种族描述。</p>
            <p><b><span>斯涅布力魔法 <span>Svirfneblin Magic</span></span></b></p>
            <p><i><span>先决条件：侏儒（地底侏儒）</span></i></p>
            <p><span>你继承了你祖先的天生施法能力。</span></p>
            </div></body></html>""",
        )

        prof = replace(
            feat_gen.OFFICIAL_PROFILE,
            feat_files=[
                "艾伯伦：从终末战争中崛起/第一章/种族/精灵.htm",
                "魔邓肯的众敌卷册/玩家可用种族/侏儒亚种（玩家可选）.html",
            ],
        )
        rep = feat_gen.run_profile(prof, base_dir=self.gen_dir, quiet=True, walker=self.walker)
        self.assertEqual(rep.output_total, 2)
        self.assertEqual(rep.parse_errors, 0)
        html = _read_gbk(os.path.join(self.out_dir, "5E专长大全.htm"))
        self.assertIn('tags="2014 力量 敏捷 其他先决 单选 ERLW"', html)
        self.assertIn("英魂之刃Revenant Blade", html)
        self.assertIn('tags="2014 无属 其他先决 单选 MTF"', html)
        self.assertIn("斯涅布力魔法Svirfneblin Magic", html)
        self.assertNotIn("五国的精灵", html)
        self.assertNotIn("地底侏儒Deep Gnome", html)


if __name__ == "__main__":
    unittest.main()
