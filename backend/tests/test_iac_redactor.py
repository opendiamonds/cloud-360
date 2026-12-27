"""
@purpose IaC redactor：引號賦值改為 Secret Manager 參考，明文不進輸出、log、zip
@story US4.1 US5.2 BR1.6 BR1.7
"""

from __future__ import annotations

import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from iac.iac_generate import generate_module_tree, resources_from_diagram_summary
from iac.iac_log import log_event
from iac.iac_redact import SECRET_MANAGER_REFERENCE, redact_files, redact_text
from iac.iac_session import IacWorkspaceSession
from iac.iac_types import FileEntry, Resource
from iac.iac_zip import build_module_zip

_TOKEN = "cloud360-fixture-plaintext-9f3a"
_REF = SECRET_MANAGER_REFERENCE
_IAC = Path(__file__).resolve().parents[1] / "iac"


def _ok_runner(files, timeout):
    from types import SimpleNamespace

    return SimpleNamespace(returncode=0, stdout='{"results":{"failed_checks":[]}}')


class IacRedactorTests(unittest.TestCase):
    def test_quoted_assignment_is_replaced(self):
        """
        @purpose 引號內的 password 賦值改成參考運算式
        @given password = "<plaintext>"
        @step 呼叫 redact_files
        @pass 內容含 Secret Manager 參考且不含明文
        @story US4.1
        """
        result = redact_files([FileEntry("main.tf", f'password = "{_TOKEN}"\n')])
        self.assertIn(SECRET_MANAGER_REFERENCE, result.files[0].content)
        self.assertNotIn(_TOKEN, result.files[0].content)
        self.assertEqual(result.rewritten_paths, ["main.tf"])

    def test_plaintext_absent_from_output_log_and_zip(self):
        """
        @purpose 改寫後的內容、log 樣本與 zip 都不含注入明文
        @given 草稿含 password 賦值，且已有成功掃描
        @step session.rewrite，並把草稿壓成 zip
        @pass 明文不在內容、log、zip
        @story US4.1 US5.2
        """
        session = IacWorkspaceSession()
        session.agent_invoke = lambda summary: "note"
        draft = session.generate(1, 1, [Resource("web", "aws", "node")])
        draft.files = [
            FileEntry("main.tf", f'password = "{_TOKEN}"\n'),
            FileEntry("variables.tf", 'variable "name_prefix" { default = "cloud360" }\n'),
            FileEntry("outputs.tf", 'output "module_ready" { value = true }\n'),
        ]
        session.scan(1, 1, runner=_ok_runner)
        with self.assertLogs("cloud360.iac", level="INFO") as captured:
            _result, updated = session.rewrite(1, 1)
        blob = build_module_zip(updated.files)
        joined = "\n".join(captured.output)
        self.assertNotIn(_TOKEN, updated.files[0].content)
        self.assertNotIn(_TOKEN, joined)
        self.assertNotIn(_TOKEN.encode("utf-8"), blob)

    def test_rewritten_paths_lists_only_changed_files(self):
        """
        @purpose rewritten_paths 只列有改到的檔
        @given 一個含密文、一個不含
        @step 呼叫 redact_files
        @pass 清單只有 main.tf，variables.tf 內容不變
        @story US4.1
        """
        untouched = 'variable "name_prefix" { default = "cloud360" }\n'
        result = redact_files(
            [
                FileEntry("main.tf", f'password = "{_TOKEN}"\n'),
                FileEntry("variables.tf", untouched),
            ]
        )
        self.assertEqual(result.rewritten_paths, ["main.tf"])
        self.assertEqual(result.files[1].content, untouched)

    def test_unchanged_file_is_omitted_from_rewritten_paths(self):
        """
        @purpose 完全沒有密文的檔不進 rewritten_paths
        @given 只有註解的 main.tf
        @step 呼叫 redact_files
        @pass rewritten_paths 為空且內容不變
        @story US4.1
        """
        original = "# no secret here\n"
        result = redact_files([FileEntry("main.tf", original)])
        self.assertEqual(result.rewritten_paths, [])
        self.assertEqual(result.files[0].content, original)

    def test_multiple_files_with_assignments(self):
        """
        @purpose 多個檔的賦值都會改
        @given main.tf 與 outputs.tf 各有一個 token
        @step 呼叫 redact_files
        @pass 兩個路徑都在 rewritten_paths，兩份內容都不含明文
        @story US4.1
        """
        result = redact_files(
            [
                FileEntry("main.tf", f'api_key = "{_TOKEN}"\n'),
                FileEntry("outputs.tf", f'token = "{_TOKEN}"\n'),
            ]
        )
        self.assertEqual(result.rewritten_paths, ["main.tf", "outputs.tf"])
        for entry in result.files:
            self.assertNotIn(_TOKEN, entry.content)

    def test_router_and_agent_have_no_apply_or_secret_write(self):
        """
        @purpose router 與 agent 原始碼沒有 apply、destroy、PutSecret、boto3
        @given iac_router.py 與 iac_agent.py
        @step 讀取原始碼
        @pass 四個禁用片段都不存在
        @story BR1.7
        """
        text = (_IAC / "iac_router.py").read_text(encoding="utf-8")
        text += (_IAC / "iac_agent.py").read_text(encoding="utf-8")
        for banned in ("/apply", "/destroy", "PutSecret", "boto3"):
            self.assertNotIn(banned, text)
        generate_module_tree([])

    def test_reference_is_not_a_cloud_call(self):
        """
        @purpose 遮罩結果是參考運算式，不是明文回聲
        @given 固定明文
        @step redact_files
        @pass 參考字串出現，明文字串不出現
        @story BR1.6
        """
        result = redact_files([FileEntry("main.tf", f'secret = "{_TOKEN}"\n')])
        self.assertEqual(
            result.files[0].content,
            f"secret = {SECRET_MANAGER_REFERENCE}\n",
        )


def _main(content: str) -> str:
    """只有 main.tf 時的遮蔽結果。"""
    return redact_files([FileEntry("main.tf", content)]).files[0].content


class IacRedactionRuleTests(unittest.TestCase):
    def _check(self, rows):
        for before, after in rows:
            with self.subTest(before=before):
                self.assertEqual(_main(before), before if after is None else after)

    def test_secret_keys_are_masked(self):
        """
        @purpose 「必須遮蔽」清單的每種鍵名都換成參照
        @given FR13.3 的 16 種鍵名，值是虛構明文；另加數字值與常見大小寫寫法
        @step 對每一種鍵名呼叫 redact_files
        @pass 內容恰好是「鍵名 = 參照」
        @story US5.3 AC5.3.1 BR1.1 BR1.2 BR3.1
        """
        keys = (
            "password db_password master_password admin_password secret client_secret secret_key "
            "secret_string api_key access_key access_key_id aws_access_key_id token auth_token "
            "private_key connection_string DBPassword clientSecret API_KEY aws-access-key-id"
        ).split()
        rows = [(f'{key} = "{_TOKEN}"\n', f"{key} = {_REF}\n") for key in keys]
        self._check(rows + [("password = 12345678\n", f"password = {_REF}\n")])

    def test_ordinary_settings_are_kept(self):
        """
        @purpose 「不得改寫」清單的內容一字不變
        @given FR13.3 的九種鍵名，以及布林值、時間單位、參照、空字串與不完整的字詞
        @step 對每一筆呼叫 redact_files
        @pass 內容完全相同，rewritten_paths 為空
        @story US5.3 AC5.3.2 BR1.1 BR1.2 BR3.5
        """
        rows = [
            "password_length = 16",
            'password_policy = "strict"',
            'secret_arn = "arn:fixture"',
            'secret_name = "app/db"',
            'secret_id = "app"',
            "token_ttl = 3600",
            'token_expiry = "1h"',
            "access_token_validity = 60",
            'private_key_path = "keys/app.pem"',
            "manage_master_user_password = true",
            'access_token = "hours"',
            "password = random_password.db.result",
            "password = null",
            'password = ""',
            'passwords = "x"',
            'tokenizer = "x"',
        ]
        for row in rows:
            with self.subTest(row=row):
                result = redact_files([FileEntry("main.tf", row + "\n")])
                self.assertEqual(result.files[0].content, row + "\n")
                self.assertEqual(result.rewritten_paths, [])

    def test_value_examples(self):
        """
        @purpose 規格的替換範例逐列成立
        @given functional-spec.md「替換範例」第一張表，以及 BR1.3～BR1.6 的邊界
        @step 對每一列呼叫 redact_files
        @pass 結果與表格相同；不改的列一字不變
        @story US5.3 AC5.3.1 AC5.3.2 BR1.2 BR1.3 BR1.4 BR1.5 BR1.6 BR2.1 BR3.1
        """
        self._check(
            [
                ('db_password = "example-value"\n', f"db_password = {_REF}\n"),
                ('"clientSecret" : "example-value"\n', f'"clientSecret" : {_REF}\n'),
                ('password = base64encode("example-value")\n', f"password = {_REF}\n"),
                ("password = lower(var.db_password)\n", None),
                ('password = jsondecode(var.config)["password"]\n', None),
                ('private_key = file("keys/app.pem")\n', None),
                ('password = "${var.a}-example"\n', f"password = {_REF}\n"),
                ('password = "${var.a}"\n', None),
                ('password = replace(random_password.db.result, "/", "_")\n', None),
                ('private_key = templatefile("k.tpl", {})\n', None),
                ('secret_string = jsonencode({ "username" = var.u, "password" = var.p })\n', None),
                (
                    'secret_string = jsonencode({ username = "admin", password = random_password.db.result })\n',
                    f"secret_string = jsonencode({{ username = {_REF}, password = random_password.db.result }})\n",
                ),
                ("token = aaa.bbb.ccc\n", f"token = {_REF}\n"),
                ("password = example\n", f"password = {_REF}\n"),
                ('password = "${upper("example")}"\n', f"password = {_REF}\n"),
                ('password = var.env == "x1" ? var.a : var.b\n', None),
                ('password = var.env == "x1" ? "example" : var.b\n', f"password = {_REF}\n"),
                ('password = lookup(var.m, "db", "example")\n', f"password = {_REF}\n"),
                ('password = lookup(var.m, "db", "")\n', None),
                ('password = join("-", ["example", var.a])\n', f'password = join("-", [{_REF}, var.a])\n'),
                ("tokens = [for s in var.list : s.token]\n", None),
                ("token = [for s in var.list : s.name if s.on]\n", None),
                ('token = [for s in ["example"] : s]\n', f"token = [for s in [{_REF}] : s]\n"),
                (
                    'password_policy = { min = 8, password = "example" }\n',
                    f"password_policy = {{ min = 8, password = {_REF} }}\n",
                ),
                ('secret = { note = "example", key_name = "k" }\n', f'secret = {{ note = {_REF}, key_name = "k" }}\n'),
                ("password = <<EOT\nexample\nEOT\nnext = 1\n", f"password = {_REF}\nnext = 1\n"),
                ("password = <<-EOT\n  example\n  EOT\n", f"password = {_REF}\n"),
                (r'password = "a\"b"' + "\n", f"password = {_REF}\n"),
                ("password = abc,def\n", f"password = {_REF}\n"),
                ("password = 'a # b'\n", f"password = {_REF}\n"),
                ('password = "example" # note\n', f"password = {_REF} # note\n"),
            ]
        )

    def test_embedded_examples(self):
        """
        @purpose 夾在 heredoc、字串與註解裡的賦值換成 REDACTED，參照與比較不變
        @given functional-spec.md「替換範例」第二張表，以及跳脫引號的 JSON
        @step 分別放進 heredoc 與註解後呼叫 redact_files
        @pass 只有值換成 REDACTED，鍵名、分隔符號與引號保留
        @story US5.3 AC5.3.1 AC5.3.2 BR2.3 BR3.4
        """
        rows = [
            ("export DB_PASSWORD=example", "export DB_PASSWORD=REDACTED"),
            ("CONNECTION_STRING=Name=a;AccountKey=example", "CONNECTION_STRING=REDACTED"),
            ("password = example two", "password = REDACTED"),
            ("  - password: abc,def", "  - password: REDACTED"),
            ("PASSWORD='$example'", "PASSWORD='REDACTED'"),
            ('password="$1-example"', 'password="REDACTED"'),
            ("DB_PASSWORD=$1", None),
            ("TOKEN=$(get-token --name x)", None),
            ("password='${var.p}'", None),
            ('[ "$TOKEN" == "" ]', None),
            ("TOKEN=$(get-token)example", "TOKEN=REDACTED"),
            ('{"password": "example", "user": "a"}', '{"password": "REDACTED", "user": "a"}'),
            ("password_length=16", None),
            ("password=12345678 # x", "password=REDACTED # x"),
            ("token=aaa.bbb.ccc", "token=REDACTED"),
            ("token=var.t", None),
            ("  password: true", None),
            ('  "secret": {', None),
            ("password=REDACTED", None),
        ]
        for before, after in rows:
            expected = before if after is None else after
            with self.subTest(before=before):
                self.assertEqual(
                    _main(f"x = <<EOT\n{before}\nEOT\n"), f"x = <<EOT\n{expected}\nEOT\n"
                )
                self.assertEqual(_main(f"# {before}\ny = 1\n"), f"# {expected}\ny = 1\n")
        self._check(
            [
                ('x = "run password=example"\n', 'x = "run password=REDACTED"\n'),
                (
                    "x = <<EOT\nexport PASSWORD=\\\n  example\nEOT\n",
                    "x = <<EOT\nexport PASSWORD=\\\n  REDACTED\nEOT\n",
                ),
                (r'x = "{\"token\": \"example\"}"' + "\n", r'x = "{\"token\": \"REDACTED\"}"' + "\n"),
                (r'x = "a\npassword=example\nb"' + "\n", r'x = "a\npassword=REDACTED"' + "\n"),
                ('x = "password=${var.p}"\n', None),
                ('x = "${jsonencode({ password = "example" })}"\n', f'x = "${{jsonencode({{ password = {_REF} }})}}"\n'),
                (
                    'x = <<EOT\n${jsonencode({ password = lower(var.p) })}\nEOT\n',
                    None,
                ),
            ]
        )

    def test_unterminated_values_are_masked(self):
        """
        @purpose 寫不完整的值也遮蔽，後面的賦值不會被略過
        @given 沒有結尾的字串、heredoc、括號、註解與區塊
        @step 對每一種呼叫 redact_files
        @pass 字串與運算式遮到行尾、heredoc 遮到檔案結尾，後面的明文也找不到
        @story US5.3 AC5.3.1 BR2.4
        """
        self._check(
            [
                ('password = "example\ntoken = "example"\n', f"password = {_REF}\ntoken = {_REF}\n"),
                ("password = <<EOT\nexample\ntoken = 1\n", f"password = {_REF}"),
                ('password = foo("example"\nx = 1\n', f"password = {_REF}\nx = 1\n"),
                ('password = { a = "example"\nx = 1\n', f"password = {_REF}\nx = 1\n"),
                ('x = "open\npassword = "example"\n', f'x = "open\npassword = {_REF}\n'),
                ('/* open\npassword = "example"\n', f"/* open\npassword = {_REF}\n"),
                ("x = <<EOT\npassword=example\n", f"x = <<EOT\npassword={_REF}\n"),
                (
                    'variable "db_password" {\n  default = "example"\n',
                    'variable "db_password" {\n  sensitive = true\n',
                ),
            ]
        )

    def test_value_on_the_next_line(self):
        """
        @purpose 等號後換行才寫的值也遮蔽；下一行其實是別的設定時不動它
        @given 下一行分別是清單、函式、字詞、數字，以及新的賦值與區塊
        @step 呼叫 redact_files
        @pass 找不到明文；新的賦值、區塊與參照一字不變
        @story US5.3 AC5.3.1 BR2.4
        """
        for value in ('["example"]', 'lower("example")', '("example")', "example", "12345678", "{ a = \"example\" }", '"example" b = 1', '["example"] b = 1'):
            with self.subTest(value=value):
                result = _main(f"password =\n  {value}\nregion = \"tw\"\n")
                self.assertNotIn(value.strip('"'), result)
                self.assertNotIn("example", result)
                self.assertIn('region = "tw"\n', result)
        for rest in (
            'region = "tw"\n',
            'tags["a"] = "tw"\n',
            'a.b = "tw"\n',
            "username: tw\n",
            '("a") = "tw"\n',
            'resource "a_b" "c" {\n  region = "tw"\n}\n',
            'locals {\n  region = "tw"\n}\n',
            "var.x\n",
            "lower(var.x)\n",
            "[var.x]\n",
            "}\n",
        ):
            with self.subTest(rest=rest):
                self.assertEqual(_main(f"password =\n{rest}"), f"password =\n{rest}")

    def test_variable_defaults_are_removed(self):
        """
        @purpose 變數預設值含明文時刪掉 default 並標示敏感；沒有明文時不變
        @given 沒有、已有與設為 false 的 sensitive，物件預設值，以及只有夾帶賦值的文字
        @step 對每一種呼叫 redact_files
        @pass default 不見、sensitive 為 true；夾帶的賦值只換成 REDACTED
        @story US5.3 AC5.3.1 BR2.2 BR3.2
        """
        self._check(
            [
                (
                    'variable "db_password" {\n  type    = string\n  default = "example"\n}\n',
                    'variable "db_password" {\n  type    = string\n  sensitive = true\n}\n',
                ),
                (
                    'variable "db_password" {\n  default   = "example"\n  sensitive = false\n}\n',
                    'variable "db_password" {\n  sensitive = true\n}\n',
                ),
                (
                    'variable "db_password" {\n  sensitive = true\n  default = "example" # n\n}\n',
                    'variable "db_password" {\n  sensitive = true\n  # n\n}\n',
                ),
                ('variable "db_password" { default = "example" }\n', 'variable "db_password" { sensitive = true }\n'),
                (
                    'variable "db" {\n  default = {\n    user     = "u"\n    password = "example"\n  }\n}\n',
                    'variable "db" {\n  sensitive = true\n}\n',
                ),
                ('variable "password_length" {\n  default = 16\n}\n', None),
                ('variable "db_password" {\n  default = null\n}\n', None),
                ('variable "note" {\n  default = "password=example"\n}\n', 'variable "note" {\n  default = "password=REDACTED"\n}\n'),
            ]
        )

    def test_terraform_block_settings_are_removed(self):
        """
        @purpose terraform 區塊裡的明文整筆刪除，其他設定不變
        @given backend 設定含明文，以及寫在同一行的物件
        @step 呼叫 redact_files
        @pass 該筆不見，前後的設定一字不變
        @story US5.3 AC5.3.1 BR3.3
        """
        self._check(
            [
                (
                    'terraform {\n  backend "s3" {\n    bucket     = "b"\n    access_key = "example"\n    key        = "k"\n  }\n}\n',
                    'terraform {\n  backend "s3" {\n    bucket     = "b"\n    key        = "k"\n  }\n}\n',
                ),
                (
                    'terraform {\n  x = { a = 1, token = "example", b = 2 }\n}\n',
                    "terraform {\n  x = { a = 1, b = 2 }\n}\n",
                ),
            ]
        )

    def test_outputs_using_masked_values_become_sensitive(self):
        """
        @purpose 輸出用到這次變成敏感的值時標示為敏感，跨檔案並沿著 local 追
        @given 三個檔案：變數預設值含明文、local 逐層引用、資源屬性引用變數，以及無關的輸出
        @step 呼叫 redact_files
        @pass 相關的輸出都有 sensitive = true；無關的輸出與已標示的輸出一字不變
        @story US5.3 AC5.3.1 BR2.2 BR3.5 BR3.7
        """
        outputs = (
            'output "db_password" {\n  value = "example"\n}\n'
            'output "direct" {\n  value = var.db_password\n}\n'
            'output "chain" { value = "x-${local.second}" }\n'
            'output "attr" {\n  value     = aws_db_instance.db[0].password # n\n  sensitive = false\n}\n'
            'output "done" {\n  value     = var.db_password\n  sensitive = true\n}\n'
            'output "other" {\n  value = aws_db_instance.db[0].endpoint\n}\n'
        )
        result = redact_files(
            [
                FileEntry(
                    "main.tf",
                    "locals {\n  second = local.first\n  first  = { p = var.db_password }\n}\n"
                    'resource "aws_db_instance" "db" {\n  password = var.db_password\n}\n',
                ),
                FileEntry("variables.tf", 'variable "db_password" {\n  default = "example"\n}\n'),
                FileEntry("outputs.tf", outputs),
            ]
        )
        self.assertEqual(result.rewritten_paths, ["variables.tf", "outputs.tf"])
        self.assertEqual(
            result.files[2].content,
            f'output "db_password" {{\n  value = {_REF}\n  sensitive = true\n}}\n'
            'output "direct" {\n  value = var.db_password\n  sensitive = true\n}\n'
            'output "chain" {\n  value = "x-${local.second}"\n  sensitive = true\n}\n'
            'output "attr" {\n  value     = aws_db_instance.db[0].password # n\n  sensitive = true\n}\n'
            'output "done" {\n  value     = var.db_password\n  sensitive = true\n}\n'
            'output "other" {\n  value = aws_db_instance.db[0].endpoint\n}\n',
        )

    def test_text_redaction_for_notes(self):
        """
        @purpose AI 文字只遮蔽夾帶的賦值，其他句子不變
        @given 含加引號、環境變數與清單寫法的說明文字
        @step 呼叫 redact_text
        @pass 值換成 REDACTED，其餘一字不變，重複執行結果相同
        @story US5.3 AC5.3.3 BR4.6
        """
        note = '建議改用輪替。\n\n`password = "example"`\n- api_key: example\nexport TOKEN=example\n密碼長度 password_length = 16\n'
        expected = note.replace('"example"', '"REDACTED"').replace(": example", ": REDACTED")
        expected = expected.replace("TOKEN=example", "TOKEN=REDACTED")
        self.assertEqual(redact_text(note), expected)
        self.assertEqual(redact_text(expected), expected)


# 隨機資料測試的對照表。預期結果由「選了哪一種鍵名、值與寫法」查表決定，不呼叫被測的函式。
_SECRET_WORDS = ["password", "secret", "api_key", "access_key", "token", "private_key", "connection_string"]
_SUFFIXES = ["length", "policy", "arn", "name", "id", "ttl", "expiry", "validity", "path"]
_WORDS = ["db", "app", "admin", "main", "blue"]
_STYLES = {
    "snake": "_".join,
    "kebab": "-".join,
    "upper": lambda words: "_".join(words).upper(),
    "camel": lambda words: words[0] + "".join(word.capitalize() for word in words[1:]),
    "pascal": lambda words: "".join(word.capitalize() for word in words),
}


@st.composite
def _keys(draw):
    """回傳（鍵名, 種類）；種類為 plain、kept、ends（以機密字樣結尾）、inside 或 token。"""
    before = draw(st.lists(st.sampled_from(_WORDS), max_size=2))
    kind = draw(st.sampled_from(["plain", "kept", "ends", "inside", "token"]))
    secret = "token" if kind == "token" else draw(st.sampled_from([w for w in _SECRET_WORDS if w != "token"]))
    words = {
        "plain": [*before, "region"],
        "kept": [*before, *secret.split("_"), draw(st.sampled_from(_SUFFIXES))],
        "ends": [*before, *secret.split("_")],
        "inside": [*before, *secret.split("_"), "value"],
        "token": [*before, "token"],
    }[kind]
    # access_key_id 是例外：以 _id 結尾仍要遮蔽。
    if words[-3:] == ["access", "key", "id"]:
        kind = "inside"
    return _STYLES[draw(st.sampled_from(sorted(_STYLES)))](words), kind


_ALWAYS = {"ends", "inside", "token"}
# 值的種類 →（寫法, 要遮蔽的鍵名種類）
_VALUES = {
    "string": ('"{s}"', _ALWAYS),
    "bare": ("{s}", _ALWAYS),
    "mixed": ('"${{var.a}}-{s}"', _ALWAYS),
    "call": ('base64encode("{s}")', _ALWAYS),
    "choice": ('var.a ? "{s}" : var.b', _ALWAYS),
    "number": ("12345678", {"ends", "token"}),
    "unit": ('"hours"', {"ends", "inside"}),
    "reference": ("var.{s}", set()),
    "template": ('"${{var.{s}}}"', set()),
    "resource": ("random_password.{s}.result", set()),
    "function": ('replace(var.{s}, "/", "_")', set()),
    "boolean": ("true", set()),
    "empty": ('""', set()),
}
_CODE_FORMS = [
    "{k} = {v}\n",
    '"{k}" : {v}\n',
    'resource "aws_x" "y" {{\n  a = 1\n  {k} = {v} # note\n}}\n',
    "x = {{ a = 1, {k} = {v}, b = 2 }}\n",
    'x = "${{jsonencode([{{ {k} = {v} }}])}}"\n',
    'x = "open\n{k} = {v}\n',
]
_TEXT_VALUES = {
    "string": ('"{s}"', '"REDACTED"', _ALWAYS),
    "single": ("'${s}'", "'REDACTED'", _ALWAYS),
    "bare": ("{s};x y", "REDACTED", _ALWAYS),
    "number": ("12345678", "REDACTED", {"ends", "token"}),
    "unit": ("hours", "REDACTED", {"ends", "inside"}),
    "expansion": ("$(get {s})", "", set()),
    "variable": ('"${s}"', "", set()),
}
_TEXT_FORMS = ["export {k}={v}", "{k} = {v}", "  - {k}: {v}", "# {k}: {v}"]
_LITERALS = st.from_regex(r"zz[a-z0-9]{6,12}", fullmatch=True)


class IacRedactorProperties(unittest.TestCase):
    @given(_keys(), st.sampled_from(sorted(_VALUES)), st.sampled_from(_CODE_FORMS), _LITERALS)
    @settings(max_examples=600, deadline=None)
    def test_code_assignments_follow_the_decision_table(self, key, value, form, literal):
        """
        @purpose 任意鍵名、值與寫法的組合都符合判定表
        @given 隨機選的鍵名種類、值的種類與寫法；預期結果查測試內的對照表
        @step 組成內容後呼叫 redact_files
        @pass 要遮蔽時只有值換成參照，否則一字不變
        @story US5.3 AC5.3.4 BR1.1 BR1.2 BR1.3 BR1.4
        """
        name, kind = key
        text, masked_for = _VALUES[value]
        original = text.format(s=literal)
        expected = _REF if kind in masked_for else original
        self.assertEqual(
            _main(form.format(k=name, v=original)), form.format(k=name, v=expected)
        )

    @given(_keys(), st.sampled_from(sorted(_TEXT_VALUES)), st.sampled_from(_TEXT_FORMS), _LITERALS)
    @settings(max_examples=400, deadline=None)
    def test_embedded_assignments_follow_the_decision_table(self, key, value, form, literal):
        """
        @purpose 夾在 heredoc 裡的賦值也符合判定表
        @given 隨機選的鍵名種類、值的種類與寫法；預期結果查測試內的對照表
        @step 放進 heredoc 後呼叫 redact_files
        @pass 要遮蔽時值換成 REDACTED，否則一字不變
        @story US5.3 AC5.3.4 BR2.3 BR3.4
        """
        name, kind = key
        text, replaced, masked_for = _TEXT_VALUES[value]
        original = text.format(s=literal)
        expected = replaced if kind in masked_for else original
        wrap = "x = <<EOT\n{}\nEOT\n"
        self.assertEqual(
            _main(wrap.format(form.format(k=name, v=original))),
            wrap.format(form.format(k=name, v=expected)),
        )

    @given(
        st.lists(
            st.one_of(
                st.sampled_from(
                    [
                        "password", "db_token", "=", ":", " ", "\n", '"', "'", "{", "}", "(", ")",
                        "[", "]", "${", "$(", "`", ",", "<<EOT\n", "\nEOT\n", "/*", "*/", "#", "\\",
                        'variable "db_password" {', 'output "x" {', "default =", "value =", "var.x",
                        "terraform {", "locals {", "local.a", "a =", "for s in", "?", "==", "sensitive = false",
                    ]
                ),
                st.text(max_size=4),
            ),
            max_size=30,
        ).map("".join)
    )
    @settings(max_examples=600, deadline=None)
    def test_masking_twice_changes_nothing_more(self, content):
        """
        @purpose 對任何文字都有結果，再遮蔽一次不會再改
        @given 由機密鍵名、符號與任意字元隨機組成的內容
        @step 連續呼叫 redact_files 兩次；redact_text 亦同
        @pass 第二次的內容相同，rewritten_paths 為空
        @story US5.3 BR3.6 NFR7.2
        """
        first = redact_files([FileEntry("main.tf", content)])
        second = redact_files(first.files)
        self.assertEqual(second.files, first.files)
        self.assertEqual(second.rewritten_paths, [])
        note = redact_text(content)
        self.assertEqual(redact_text(note), note)

    @given(
        st.text(alphabet=st.characters(exclude_characters="psatkPSATK", exclude_categories=["Cs"]), max_size=200)
    )
    @settings(max_examples=200, deadline=None)
    def test_text_without_secret_words_is_unchanged(self, content):
        """
        @purpose 沒有機密字樣的內容一字不變
        @given 任意文字，字元集合拼不出任何機密字樣
        @step 呼叫 redact_files
        @pass 內容相同，rewritten_paths 為空
        @story US5.3 AC5.3.2 BR3.5
        """
        result = redact_files([FileEntry("main.tf", content)])
        self.assertEqual(result.files[0].content, content)
        self.assertEqual(result.rewritten_paths, [])

    @given(
        st.lists(
            st.tuples(
                st.sampled_from(["aws", "gcp", "azure"]),
                st.sampled_from(
                    ["EC2", "S3", "RDS", "Secrets Manager", "Cloud SQL", "GKE", "Virtual Machine",
                     "Azure SQL Database", "Key Vault", "db_password", "token store", "VPC"]
                ),
            ),
            max_size=8,
        )
    )
    @settings(max_examples=100, deadline=None)
    def test_generated_modules_are_unchanged(self, nodes):
        """
        @purpose 產生器對各雲資源的輸出一字不變
        @given 隨機組合的三雲服務節點，包含名稱帶機密字樣的節點
        @step 產生三個檔案後呼叫 redact_files
        @pass 檔案完全相同，rewritten_paths 為空
        @story US5.3 AC5.3.2 NFR10.3
        """
        summary = {
            "nodes": [
                {"id": str(index), "label": label, "style": cloud}
                for index, (cloud, label) in enumerate(nodes)
            ]
        }
        files = generate_module_tree(resources_from_diagram_summary(summary))
        result = redact_files(files)
        self.assertEqual(result.files, files)
        self.assertEqual(result.rewritten_paths, [])

    @given(st.from_regex(r"pw-[a-z0-9]{6,12}", fullmatch=True))
    @settings(max_examples=30, deadline=None)
    def test_random_token_is_absent(self, token):
        """
        @purpose 任意 password 字面值都不留在輸出，且該檔列入改寫路徑
        @given pw- 開頭的 token
        @step redact_files
        @pass 輸出不含 token，rewritten_paths 含 main.tf
        @story US4.1
        """
        result = redact_files([FileEntry("main.tf", f'password = "{token}"\n')])
        self.assertNotIn(token, result.files[0].content)
        self.assertIn("main.tf", result.rewritten_paths)


if __name__ == "__main__":
    unittest.main()
