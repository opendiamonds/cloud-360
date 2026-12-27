"""
@purpose IaC 掃描器：找出每一種寫法的賦值、區塊與夾在文字裡的賦值，寫不完整的內容也不會停下來
@story US5.3 BR2.1 BR2.2 BR2.3 BR2.4
"""

from __future__ import annotations

import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from iac.iac_hcl_scan import find_embedded, scan


def _pairs(content: str) -> list[tuple[str, str]]:
    """每筆賦值的鍵名與值的原文。"""
    return [(a.key, content[a.start : a.end]) for a in scan(content).assignments]


def _embedded(text: str, **options) -> list[tuple[str, str, str]]:
    """文字裡每筆賦值的鍵名、引號與值；找到後從值的結尾繼續。"""
    found: list[tuple[str, str, str]] = []

    def visit(item) -> bool:
        found.append((item.key, item.quote, text[item.start : item.end]))
        return True

    find_embedded(text, 0, len(text), visit, **options)
    return found


# 隨機內容偏重會影響切詞的符號，才走得到各種寫不完整的情形。
_FRAGMENTS = st.lists(
    st.one_of(
        st.sampled_from(
            [
                '"', "'", "\\", "${", "}", "{", "(", ")", "[", "]", "=", ":", ",", "\n", " ",
                "<<EOT\n", "<<-EOT\n", "\nEOT\n", "/*", "*/", "#", "//", "$(", "`", "password",
                "for", "in", "?", "==", "x", "variable \"db_password\" {", "$${", "%{", "=>", "1",
            ]
        ),
        st.text(max_size=3),
    ),
    max_size=40,
).map("".join)


class IacHclScanTests(unittest.TestCase):
    def test_key_and_separator_forms(self):
        """
        @purpose 鍵名加不加引號、用等號或冒號，都找得到賦值
        @given 六種鍵名與分隔符號的寫法
        @step 掃描每一種寫法
        @pass 鍵名去掉引號，值的範圍含引號、不含行尾註解
        @story US5.3 AC5.3.1 BR2.1
        """
        for content, key, value in [
            ('db_password = "v"\n', "db_password", '"v"'),
            ('"db-password" = "v"\n', "db-password", '"v"'),
            ('"clientSecret" : "v"\n', "clientSecret", '"v"'),
            ('token: "v" # note\n', "token", '"v"'),
            ('("token") = "v"\n', "token", '"v"'),
            ('PASSWORD="v"', "PASSWORD", '"v"'),
        ]:
            with self.subTest(content=content):
                self.assertEqual(_pairs(content), [(key, value)])

    def test_value_forms_cover_the_whole_value(self):
        """
        @purpose 跳脫引號、heredoc、跨行運算式與插值裡的引號，都取到完整的值
        @given 每種值後面都接另一筆賦值
        @step 掃描
        @pass 值的範圍完整，後面那筆也找得到
        @story US5.3 AC5.3.1 BR2.1
        """
        for value in [
            r'"a \"b\" c"',
            r'"end \\"',
            '<<EOT\nline one\n  EOT inside\nEOT',
            '<<-EOT\n    line one\n    EOT',
            'join("-", [\n  "a",\n  "b", # note\n])',
            '"${lookup(var.m, "k")}-x"',
            '"${\n  var.a\n}"',
            'var.a ? "x" : "y"',
        ]:
            content = f"first = {value}\nsecond = 2\n"
            with self.subTest(value=value):
                self.assertEqual(_pairs(content), [("first", value), ("second", "2")])

    def test_nested_objects_and_function_arguments(self):
        """
        @purpose 賦值在任何層級都找得到，包含函式參數與字串插值裡的物件
        @given 物件、清單、jsonencode 與插值各一
        @step 掃描
        @pass 每一筆的鍵名與值都正確，條件式與 for 的冒號不算賦值
        @story US5.3 BR2.1
        """
        content = (
            'a = { b = [{ "c" : 1, d = 2 }] }\n'
            "e = jsonencode({ f = var.x })\n"
            'g = "${jsonencode({ h = 3 })}"\n'
            "i = [for s in var.list : s]\n"
            "j = var.a ? b : c\n"
        )
        pairs = dict(_pairs(content))
        self.assertEqual(set(pairs), set("abcdefghij"))
        self.assertEqual(pairs["c"], "1")
        self.assertEqual(pairs["d"], "2")
        self.assertEqual(pairs["f"], "var.x")
        self.assertEqual(pairs["h"], "3")

    def test_block_types_and_labels(self):
        """
        @purpose 區塊的種類與名稱可供變數預設值與輸出使用
        @given variable、output、resource、locals 與 terraform 區塊
        @step 掃描
        @pass 種類與名稱依序列出；物件不算區塊
        @story US5.3 BR2.2
        """
        content = (
            'variable "db_password" { default = "v" }\n'
            'output "x" {\n  value = { a = 1 }\n}\n'
            'resource "aws_db_instance" "db" {\n  timeouts {\n  }\n}\n'
            "locals {\n}\nterraform {\n}\n"
        )
        blocks = [(b.type, b.labels) for b in scan(content).blocks]
        self.assertEqual(
            blocks,
            [
                ("variable", ("db_password",)),
                ("output", ("x",)),
                ("resource", ("aws_db_instance", "db")),
                ("timeouts", ()),
                ("locals", ()),
                ("terraform", ()),
            ],
        )

    def test_text_regions_include_strings_heredocs_and_comments(self):
        """
        @purpose 字串、heredoc 與三種註解的內容都會交給文字掃描
        @given 五個位置各放一個記號
        @step 掃描並取出文字範圍
        @pass 五個記號都在某一段文字範圍裡
        @story US5.3 BR2.3
        """
        content = (
            'a = "in-string"\nb = <<EOT\nin-heredoc\nEOT\n'
            "# in-hash\n// in-slash\n/* in\nblock-comment */\n"
        )
        joined = "|".join(content[r.start : r.end] for r in scan(content).texts)
        for mark in ("in-string", "in-heredoc", "in-hash", "in-slash", "block-comment"):
            self.assertIn(mark, joined)

    def test_embedded_forms(self):
        """
        @purpose 文字裡的三種賦值寫法都找得到，比較符號不算
        @given 加引號、等號不加引號、行首冒號，以及比較與句中的冒號
        @step 掃描文字
        @pass 鍵名、引號與值的範圍符合 BR2.3
        @story US5.3 AC5.3.1 BR2.3
        """
        for text, expected in [
            ("export K=v", [("K", "", "v")]),
            ("K = one two\nnext", [("K", "", "one two")]),
            ("K=a;b=c", [("K", "", "a;b=c")]),
            ("  - K: a,b", [("K", "", "a,b")]),
            ("# K: v", [("K", "", "v")]),
            ('{"K": "v", "L" : "w"}', [("K", '"', "v"), ("L", '"', "w")]),
            (r"{\"K\": \"v\"}", [("K", '\\"', "v")]),
            ("K='v' next", [("K", "'", "v")]),
            ('[ "$K" == "" ] && [ $K != v ] && [ $K <= v ]', []),
            ("see K: v", []),
            ("K=", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(_embedded(text), expected)

    def test_embedded_expansions_keep_their_pairs(self):
        """
        @purpose 指令代換取到成對的結尾，後面緊接文字時不算單獨的一段
        @given 完整、含空白與緊接文字的寫法
        @step 掃描文字並讀取 expansion
        @pass 只有整個值恰好是一個展開時才有 expansion
        @story US5.3 BR2.3
        """
        cases = {
            "K=$(get --name (x) y) z": "shell",
            "K=${var.p}": "brace",
            "K=$1": "shell",
            "K=$NAME; next": "shell",
            "K=`get x`": "shell",
            "K='${var.p}'": "brace",
            'K="$NAME"': "shell",
            "K=$(get)x": "",
            "K=$(get": "",
            'K="$1-x"': "",
        }
        for text, expected in cases.items():
            seen: list[str] = []
            find_embedded(text, 0, len(text), lambda item: seen.append(item.expansion) or True)
            with self.subTest(text=text):
                self.assertEqual(seen, [expected])

    def test_unterminated_content_keeps_scanning(self):
        """
        @purpose 寫不完整時，值取到規定的結尾，後面的賦值仍找得到
        @given 沒有結尾的字串、插值、heredoc、括號、註解與區塊
        @step 掃描
        @pass 字串與運算式到行尾，heredoc 到檔案結尾，後面的 token 都在清單中
        @story US5.3 BR2.4
        """
        for broken, expected in [
            ('a = "no end', '"no end'),
            ('a = "${var.x', '"${var.x'),
            ("a = <<EOT\nline", None),
            ("a = foo(1", "foo(1"),
            ("a = { b", "{ b"),
            ("/* note\na = 1", "1"),
            ('variable "v" {\n  a = 1', "1"),
            ('a = "${var.x /* note\nmore */ y', '"${var.x /* note'),
        ]:
            content = f'{broken}\ntoken = "v"\n'
            pairs = _pairs(content)
            with self.subTest(broken=broken):
                found = dict(pairs)
                want = content[content.index("<<") :] if expected is None else expected
                self.assertEqual(found["a"], want)
                self.assertEqual(found["token"], '"v"')

    def test_deep_nesting_has_a_result(self):
        """
        @purpose 一萬層巢狀不會讓掃描失敗
        @given 物件、清單、函式與插值各一萬層
        @step 掃描
        @pass 每一種都有結果，物件最裡層的賦值找得到
        @story US5.3 NFR7.2
        """
        depth = 10_000
        content = "a = " + "{ a = " * depth + "1" + " }" * depth
        self.assertEqual(len(scan(content).assignments), depth + 1)
        for opening, closing in [("[", "]"), ("f(", ")"), ('"${', '}"'), ("{", "")]:
            text = "a = " + opening * depth + "1" + closing * depth + "\nb = 2\n"
            with self.subTest(opening=opening):
                self.assertIn("a", [a.key for a in scan(text).assignments])


class IacHclScanProperties(unittest.TestCase):
    @given(_FRAGMENTS)
    @settings(max_examples=400, deadline=None)
    def test_any_text_has_ordered_results(self, content):
        """
        @purpose 任何文字都有結果，位置不重疊且在範圍內
        @given 由引號、括號、heredoc 記號與任意字元隨機組成的內容
        @step 掃描程式碼與文字
        @pass 切出的片段依序排列、互不重疊；每筆賦值與文字範圍都在內容長度內
        @story US5.3 BR2.4 NFR7.2
        """
        result = scan(content)
        cursor = 0
        for start, end in zip(result.starts, result.ends):
            self.assertLessEqual(cursor, start)
            self.assertLessEqual(start, end)
            cursor = end
        self.assertLessEqual(cursor, len(content))
        for item in result.assignments:
            self.assertTrue(0 <= item.key_start < item.start <= item.end <= len(content))
        for region in result.texts:
            self.assertTrue(0 <= region.start <= region.end <= len(content))
        ends: list[int] = []

        def visit(item) -> bool:
            self.assertTrue(0 < item.start <= item.end <= len(content))
            self.assertTrue(not ends or item.start >= ends[-1])
            ends.append(item.end)
            return True

        find_embedded(content, 0, len(content), visit)


if __name__ == "__main__":
    unittest.main()
