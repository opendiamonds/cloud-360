"""
@purpose IaC 遮蔽的處理時間：特製內容也隨長度等比例增加
@story US5.3 NFR7.1 NFR7.2
"""

from __future__ import annotations

import time
import unittest

from iac.iac_redact import SECRET_MANAGER_REFERENCE, redact_files, redact_text
from iac.iac_types import FileEntry

_MB = 1024 * 1024
_MAX_SECONDS = 10
_MAX_GROWTH = 3
# 先用小份試一次：時間成平方成長時，這裡就會失敗，不必等大份跑完。
_SMALL = 64 * 1024
_MAX_SMALL_SECONDS = 2


def _repeat(piece: str):
    return lambda size: piece * (size // len(piece))


def _numbered(line: str):
    """每一行的編號都不同；``{n}`` 是這一行，``{p}`` 是上一行。"""
    length = len(line.format(n=10_000, p=10_000))
    return lambda size: "".join(line.format(n=i, p=i - 1) for i in range(1, size // length))


def _locals_backwards(size: int) -> str:
    """local 由後往前宣告，從含明文預設值的變數一路接到輸出。"""
    line = "  a{} = local.a{}\n"
    count = size // len(line.format(10_000, 10_000))
    chain = "".join(line.format(i, i - 1) for i in range(count, 0, -1))
    return (
        f'output "last" {{\n  value = local.a{count}\n}}\n'
        f"locals {{\n{chain}  a0 = var.db_password\n}}\n"
        'variable "db_password" {\n  default = "example"\n}\n'
    )


def _outputs(size: int) -> str:
    return 'variable "db_password" {\n  default = "example"\n}\n' + _numbered(
        'output "o{n}" {{ value = var.db_password }}\n'
    )(size)


_CONTENTS = {
    "沒有結尾的引號": _repeat('password = "abc\n'),
    "同一行沒有結尾的插值": _repeat('a = "${'),
    "跨行沒有結尾的插值": _repeat('a = "${\n'),
    "沒有結尾的小括號": _repeat("password = f(\n"),
    "同一行沒有結尾的大括號": _repeat("password={"),
    "沒有結尾的大括號": _repeat("a = {\n"),
    "沒有結尾的區塊": _repeat('resource "a_b" "c" {\n'),
    "結尾字詞各不相同的 heredoc": _numbered("x{n} = <<M{n}\n"),
    "沒有結尾的註解": _repeat("/* password = x\n"),
    "插值裡跨行的註解": lambda size: 'a = "${ /*\n' * (size // 11) + "*/\n",
    "單一超長字詞": lambda size: "a" * size,
    "超長全大寫鍵名": lambda size: "A" * size + ' = "x"\n',
    "同一行大量賦值": _repeat("a=password="),
    "同一行大量不改的賦值": _repeat("password=var.x "),
    "同一行大量物件欄位": lambda size: "x = { " + 'password = "v", ' * (size // 16) + "}\n",
    "terraform 同一行大量刪除": lambda size: "terraform { x = { "
    + 'password = "v", ' * (size // 16)
    + "} }\n",
    "大量空白": lambda size: "password =" + " " * size + '"x"\n',
    "每個鍵名後面都有空白": _repeat("password" + " " * 200),
    "heredoc 裡同一行大量賦值": lambda size: "x = <<EOT\n"
    + "password=$x a=" * (size // 14)
    + "\nEOT\n",
    "文字裡沒有結尾的引號": lambda size: "x = <<EOT\n"
    + "password='$(a password=\"${b " * (size // 26)
    + "\nEOT\n",
    "註解裡大量不改的賦值加很長的行尾空白": lambda size: "# "
    + "password=true " * (size // 28)
    + " " * (size // 2),
    "heredoc 裡大量不改的賦值加很長的行尾空白": lambda size: "x = <<EOT\n"
    + "password=$x," * (size // 24)
    + "\r" * (size // 2)
    + "\nEOT\n",
    "字串裡大量不改的賦值加很長的行尾空白": lambda size: 'x = "'
    + "password=true " * (size // 28)
    + "\t" * (size // 2)
    + '"\n',
    "大量接續到下一行的賦值": _repeat("password=\\\n"),
    "大量換行才寫的值": _repeat("password =\nvar.x\n"),
    "清單裡大量換行才寫的值": lambda size: "x = [" + "password =\n" * (size // 11) + "]\n",
    "反向宣告的 local 串接": _locals_backwards,
    "大量輸出": _outputs,
    "正常的巢狀物件": lambda size: "secret_string = "
    + "{ a = " * (size // 8)
    + "var.x"
    + " }" * (size // 8)
    + "\n",
    "巢狀的函式": lambda size: "password = " + "f(" * (size // 3) + "var.x" + ")" * (size // 3),
    "巢狀插值裡沒有結尾的引號": lambda size: "x = <<EOT\n"
    + 'api-key:\\" ${;' * (size // 14)
    + "\nEOT\n",
    "巢狀插值裡的跳脫引號": lambda size: 'a = "${'
    + 'password ${ password=")api-key=\\"]' * (size // 33),
    "每一層都沒有結尾，最後是很長的空白": lambda size: "x = {\n"
    + '\\"password\\"=${\t' * (size // 32)
    + "\r" * (size // 2),
    "巢狀插值裡的反引號": lambda size: "x='" + 'a=`x`}\\"password\\":`\'${' * (size // 24),
    "每一層字串都有賦值": lambda size: "x = "
    + "\"password=' ${" * (size // 28)
    + "var.x"
    + '}"' * (size // 28),
    "每一層字串都有不改的賦值": lambda size: "x = "
    + '"password=true ${' * (size // 38)
    + "var.x"
    + '}"' * (size // 38),
    "巢狀的樣板指令": lambda size: "x = " + '".%{if password=\'' * (size // 17),
    "巢狀的插值": lambda size: "password = " + '"${' * (size // 5) + "var.x" + '}"' * (size // 5),
}


def _seconds(content: str) -> float:
    """檔案與說明文字各遮蔽一次，取較久的時間。"""
    started = time.perf_counter()
    redact_files([FileEntry("main.tf", content)])
    middle = time.perf_counter()
    redact_text(content)
    return max(middle - started, time.perf_counter() - middle)


class IacRedactLimitTests(unittest.TestCase):
    def test_time_grows_with_length(self):
        """
        @purpose 特製內容不會拖住伺服器
        @given 38 種特製內容，各 64 KB、0.5 MB 與 1 MB
        @step 由小到大各執行一次遮蔽
        @pass 64 KB 不超過 2 秒，1 MB 不超過 10 秒且不超過 0.5 MB 的 3 倍
        @story US5.3 NFR7.1
        """
        for name, build in _CONTENTS.items():
            with self.subTest(name=name):
                self.assertLessEqual(_seconds(build(_SMALL)), _MAX_SMALL_SECONDS)
                half = _seconds(build(_MB // 2))
                full = _seconds(build(_MB))
                self.assertLessEqual(full, _MAX_SECONDS)
                # 太短的時間受系統排程影響大，不比較倍數。
                if full > 0.2:
                    self.assertLessEqual(full, half * _MAX_GROWTH)

    def test_chain_and_outputs_are_marked_at_scale(self):
        """
        @purpose 很長的引用串接仍追得到輸出
        @given 約 1,000 個反向宣告的 local，以及大量輸出引用同一個變數
        @step 執行遮蔽
        @pass 串接結尾的輸出與每一個輸出都標示為敏感
        @story US5.3 BR3.7 NFR7.1
        """
        chain = redact_files([FileEntry("main.tf", _locals_backwards(20_000))]).files[0].content
        self.assertIn("sensitive = true", chain.split("locals {")[0])
        content = _outputs(20_000)
        many = redact_files([FileEntry("main.tf", content)]).files[0].content
        self.assertEqual(many.count("sensitive = true"), content.count("output ") + 1)

    def test_deep_nesting_is_masked(self):
        """
        @purpose 一萬層巢狀仍會遮蔽最裡層的值
        @given 物件、清單與函式各一萬層，最裡層是虛構明文
        @step 執行遮蔽
        @pass 找不到明文
        @story US5.3 NFR7.2
        """
        depth = 10_000
        for opening, closing in [("{ a = ", " }"), ("[", "]"), ("f(", ")"), ('"${', '}"')]:
            content = "password = " + opening * depth + '"example"' + closing * depth + "\n"
            with self.subTest(opening=opening):
                result = redact_files([FileEntry("main.tf", content)]).files[0].content
                self.assertNotIn("example", result)
                self.assertIn(SECRET_MANAGER_REFERENCE, result)


if __name__ == "__main__":
    unittest.main()
