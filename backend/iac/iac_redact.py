"""純函式的機密遮蔽。

依鍵名與值的判定表，把草稿裡的明文換成 Secret Manager 的參照寫法。
規則編號（BR…）見 iac-redaction 單元的 functional-design/rules.md。

本模組不連外、不寫日誌；結果只有遮蔽後的檔案與檔名。每個步驟的時間都隨內容長度
等比例增加，也不用遞迴，因此特製的內容不會拖住伺服器。
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from iac.iac_hcl_scan import (
    ARROW,
    ASSIGN,
    BAD,
    CLOSE,
    COLON,
    COMMA,
    COMMENT,
    COMPARE,
    DOT,
    HEREDOC,
    INTERP,
    INTERP_END,
    NEWLINE,
    NUMBER,
    OPEN,
    OPERATOR,
    QUESTION,
    QUOTED,
    STRING,
    STRING_END,
    WORD,
    Assignment,
    Embedded,
    LineEnds,
    Scan,
    find_embedded,
    scan,
)
from iac.iac_types import FileEntry, Redaction

SECRET_MANAGER_REFERENCE = (
    "data.aws_secretsmanager_secret_version.cloud360.secret_string"
)
MASKED_TEXT = "REDACTED"

_SECRET_WORDS = (
    "password",
    "secret",
    "api_key",
    "access_key",
    "token",
    "private_key",
    "connection_string",
)
_KEPT_SUFFIXES = (
    "_length",
    "_policy",
    "_arn",
    "_name",
    "_id",
    "_ttl",
    "_expiry",
    "_validity",
    "_path",
)
_TIME_UNITS = frozenset(("seconds", "minutes", "hours", "days"))
_CONSTANTS = frozenset(("true", "false", "null"))
_KEYWORDS = _CONSTANTS | {"for", "in", "if", "else", "endif", "endfor"}
_REFERENCE_ROOTS = frozenset(
    ("var", "local", "data", "module", "each", "self", "count", "path")
)
# BR1.4：這些參數是路徑或比對用的文字，不是機密的值。
_PLAIN_ARGUMENTS = {
    "file": 0,
    "filebase64": 0,
    "fileexists": 0,
    "templatefile": 0,
    "regex": 0,
    "regexall": 0,
    "lookup": 1,
    "replace": 1,
    "trim": 1,
    "trimprefix": 1,
    "trimsuffix": 1,
    "startswith": 1,
    "endswith": 1,
}
_NUMBER_TEXT = re.compile(r"-?\d+(?:\.\d+)?")
_ACCESSOR_TEXT = re.compile(
    r"(?:var|local|data|module|each|self|count|path)"
    r"(?:\.[\w*-]+|\[[^\[\]]*\])+"
)
_SPACES = re.compile(r"[ \t\r]*")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
# 一次遮蔽後通常就穩定；寫不完整的內容可能因此重新配對，再做一次直到不變。
_MAX_PASSES = 6

_NORMAL, _DEFAULT, _TERRAFORM = range(3)


def redact_files(files: list[FileEntry]) -> Redaction:
    """遮蔽一組檔案；``rewritten_paths`` 只列內容有改變的檔案。"""
    contents = [entry.content for entry in files]
    for _ in range(_MAX_PASSES):
        redacted = _redact_once(contents)
        if redacted == contents:
            break
        contents = redacted
    rewritten = [
        FileEntry(entry.path, content) for entry, content in zip(files, contents)
    ]
    paths = [
        entry.path for entry, after in zip(files, rewritten) if entry.content != after.content
    ]
    return Redaction(files=rewritten, rewritten_paths=paths)


def redact_text(text: str) -> str:
    """遮蔽一段說明文字裡夾帶的賦值（BR4.6）。"""
    for _ in range(_MAX_PASSES):
        edits = _Edits()
        _redact_region(text, 0, len(text), edits)
        redacted = edits.apply(text)
        if redacted == text:
            break
        text = redacted
    return text


# -- 鍵名 ---------------------------------------------------------------------


def _normalize(key: str) -> str:
    """BR1.1：連字號與大小寫交界換成底線，連續大寫視為一個字。"""
    out: list[str] = []
    size = len(key)
    for index, char in enumerate(key):
        if char == "-":
            out.append("_")
            continue
        if char.isupper() and index:
            before = key[index - 1]
            starts_word = before.islower() or before.isdigit()
            ends_acronym = (
                before.isupper() and index + 1 < size and key[index + 1].islower()
            )
            if starts_word or ends_acronym:
                out.append("_")
        out.append(char.lower())
    return "".join(out)


def _has_secret_word(name: str) -> bool:
    padded = f"_{name}_"
    return any(f"_{word}_" in padded for word in _SECRET_WORDS)


def _ends_with_secret_word(name: str) -> bool:
    return any(f"_{name}".endswith(f"_{word}") for word in _SECRET_WORDS)


def _is_kept(name: str) -> bool:
    """BR1.2 第 3 列。"""
    if f"_{name}".endswith("_access_key_id"):
        return False
    return name.endswith(_KEPT_SUFFIXES)


def _must_judge(name: str) -> bool:
    return _has_secret_word(name) and not _is_kept(name)


def _is_time_unit(name: str, value: str) -> bool:
    """BR1.2 第 4 列。"""
    return value in _TIME_UNITS and f"_{name}".endswith("_token")


# -- 修改 ---------------------------------------------------------------------


class _Edits:
    """要改的範圍。最後由前往後一次組出新內容；落在較大範圍裡的修改會捨棄。"""

    def __init__(self) -> None:
        self.items: list[tuple[int, int, str]] = []

    def add(self, start: int, end: int, text: str) -> None:
        self.items.append((start, end, text))

    def apply(self, content: str) -> str:
        if not self.items:
            return content
        self.items.sort(key=lambda item: (item[0], -item[1]))
        merged: list[tuple[int, int, str]] = []
        for start, end, text in self.items:
            if merged:
                last_start, last_end, last_text = merged[-1]
                if start < last_end:
                    if end > last_end:
                        merged[-1] = (last_start, end, last_text)
                    continue
                if (start, end) == (last_start, last_end):
                    continue
            merged.append((start, end, text))
        parts: list[str] = []
        cursor = 0
        for start, end, text in merged:
            parts.append(content[cursor:start])
            parts.append(text)
            cursor = end
        parts.append(content[cursor:])
        return "".join(parts)


# -- 夾在文字裡的賦值 ---------------------------------------------------------


def _redact_region(
    content: str,
    start: int,
    end: int,
    edits: _Edits,
    *,
    single_line: bool = False,
    jumps: dict[int, int] | None = None,
    lines: LineEnds | None = None,
) -> None:
    def visit(item: Embedded) -> bool:
        masked_until = _embedded_mask_end(content, item)
        if masked_until is None:
            return False
        edits.add(item.start, masked_until, MASKED_TEXT)
        # 只遮第一段時，同一行後面的內容仍要繼續找。
        return masked_until == item.end

    find_embedded(
        content,
        start,
        end,
        visit,
        wants=lambda key: _must_judge(_normalize(key)),
        single_line=single_line,
        jumps=jumps,
        lines=lines,
    )


def _embedded_mask_end(content: str, item: Embedded) -> int | None:
    """BR2.3：回傳要遮到哪裡；不改時為 None。"""
    name = _normalize(item.key)
    if not _must_judge(name):
        name = _normalize(item.alternate_key)
    if item.expansion or item.start >= item.end:
        return None
    segment = content[item.start : item.segment_end]
    if not segment or segment == MASKED_TEXT or _is_time_unit(name, segment):
        return None
    if item.quote:
        return item.end
    if segment in _CONSTANTS or _ACCESSOR_TEXT.fullmatch(segment):
        return None
    if _NUMBER_TEXT.fullmatch(segment):
        return item.segment_end if _ends_with_secret_word(name) else None
    if segment in _TIME_UNITS:
        return item.segment_end
    # 物件或清單的開頭，值在後面幾行（BR1.2 第 6 列）。
    if item.end == item.start + 1 and content[item.start] in "{[":
        return None
    return item.end


# -- 程式碼裡的賦值 -----------------------------------------------------------


@dataclass
class _Variable:
    """variable 區塊裡會影響替換的賦值。"""

    label: str
    masked: list[tuple[Assignment, int]] = field(default_factory=list)
    sensitive: list[Assignment] = field(default_factory=list)


@dataclass
class _Output:
    label: str
    brace: int
    value: Assignment | None = None
    sensitive: list[Assignment] = field(default_factory=list)


@dataclass(frozen=True)
class _Context:
    """一段程式碼的位置。"""

    place: int = _NORMAL
    # 區塊種類；只有它的直接內容才用區塊名稱當鍵名。
    block: str = ""
    labels: tuple[str, ...] = ()
    top: bool = False
    # 目前的定義，例如 ("local", 名稱)；值被換掉時它就變成敏感。
    owner: tuple | None = None
    variable: _Variable | None = None
    output: _Output | None = None
    assignment: Assignment | None = None


class _File:
    """單一檔案的遮蔽。"""

    def __init__(self, content: str) -> None:
        self.content = content
        self.scan: Scan = scan(content)
        self.edits = _Edits()
        self.variables: list[_Variable] = []
        self.outputs: list[_Output] = []
        # （定義, 片段起點, 片段結尾）
        self.definitions: list[tuple[tuple, int, int]] = []
        self.sources: set[tuple] = set()
        self.for_names: dict[str, int] = defaultdict(int)
        # 待處理的範圍：（起點, 結尾, 沿用的鍵名, 位置），或要結束的 for 變數。
        self.pending: list[tuple] = []

    # -- 走訪 ---------------------------------------------------------------

    def run(self) -> None:
        self.push(0, len(self.scan.kinds), "", _Context(top=True))
        while self.pending:
            item = self.pending.pop()
            if len(item) == 1:
                for name in item[0]:
                    self.for_names[name] -= 1
                continue
            start, end, inherited, context = item
            if not self.walk_for(start, end, inherited, context):
                self.walk(start, end, inherited, context)
        for variable in self.variables:
            self.finish_variable(variable)
        for region in self.scan.texts:
            _redact_region(
                self.content,
                region.start,
                region.end,
                self.edits,
                single_line=region.single_line,
                jumps=region.jumps,
                lines=self.scan.lines,
            )

    def push(self, start: int, end: int, inherited: str, context: _Context) -> None:
        if start < end:
            self.pending.append((start, end, inherited, context))

    def push_inside(self, token: int, inherited: str, context: _Context) -> None:
        """處理一個成對片段的內容。"""
        self.push(token + 1, self.scan.mates[token], inherited, context)

    def walk(self, start: int, end: int, inherited: str, context: _Context) -> None:
        """逐項處理同一層的內容。"""
        out = self.scan
        kinds = out.kinds
        cursor = start
        while cursor < end:
            if kinds[cursor] in (NEWLINE, COMMENT):
                cursor += 1
                continue
            stop = min(out.stops[cursor], end)
            if stop <= cursor:
                cursor += 1
                continue
            frames: list[int] = []
            token = cursor
            found: Assignment | None = None
            while token < stop:
                if kinds[token] in (ASSIGN, COLON):
                    found = out.by_separator.get(token)
                    if found:
                        break
                elif kinds[token] in (OPEN, STRING, HEREDOC, INTERP):
                    frames.append(token)
                token = out.after(token)
            if found:
                for frame in frames:
                    self.push_frame(frame, _Context(place=context.place, owner=context.owner))
                self.assignment(found, end, inherited, context)
                cursor = max(token + 1, min(found.last, end))
                continue
            if inherited:
                self.judge(cursor, stop, inherited, context)
            else:
                for frame in frames:
                    self.push_frame(frame, context)
            cursor = stop

    def push_frame(self, token: int, context: _Context) -> None:
        """沒有鍵名可沿用的成對片段；區塊在這裡認出種類。"""
        block = self.scan.by_brace.get(token)
        if block is None:
            inner = _Context(
                context.place,
                owner=context.owner,
                variable=context.variable,
                output=context.output,
                assignment=context.assignment,
            )
            if token in self.scan.unclosed:
                inner = _Context(context.place, top=context.top, owner=context.owner)
            self.push_inside(token, "", inner)
            return
        labels = block.labels
        top = context.top
        nested_top = top and token in self.scan.unclosed
        if block.type == "variable" and len(labels) == 1:
            variable = _Variable(labels[0])
            self.variables.append(variable)
            inner = _Context(block="variable", labels=labels, top=nested_top, variable=variable)
        elif block.type == "output" and len(labels) == 1:
            output = _Output(labels[0], token)
            self.outputs.append(output)
            inner = _Context(block="output", labels=labels, top=nested_top, output=output)
        elif block.type in ("resource", "data") and len(labels) == 2:
            inner = _Context(block=block.type, labels=labels, top=nested_top)
        elif block.type == "locals" and not labels and top:
            inner = _Context(block="locals", top=nested_top)
        elif block.type == "terraform" and not labels and top:
            inner = _Context(_TERRAFORM, top=nested_top)
        elif context.block in ("resource", "data"):
            # 資源裡的巢狀區塊，例如 master_user { … }，整塊算同一個屬性。
            name = labels[0] if block.type == "dynamic" and labels else block.type
            owner = (context.block, *context.labels, name)
            if token not in self.scan.unclosed:
                self.definitions.append((owner, token, self.scan.mates[token]))
            inner = _Context(top=nested_top, owner=owner)
        else:
            inner = _Context(context.place, top=nested_top, owner=context.owner)
        self.push_inside(token, "", inner)

    def assignment(
        self, item: Assignment, end: int, inherited: str, context: _Context
    ) -> None:
        """一筆賦值：決定鍵名與位置，再判斷值。"""
        name = _normalize(item.key)
        place = context.place
        owner = context.owner
        last = min(item.last, end)
        if context.block == "variable":
            if item.key == "default":
                name = _normalize(context.labels[0])
                place = _DEFAULT
            elif item.key == "sensitive":
                context.variable.sensitive.append(item)
        elif context.block == "output":
            if item.key == "value":
                name = _normalize(context.labels[0])
                owner = self.output_node(context.output)
                context.output.value = item
                self.definitions.append((owner, item.first, last))
            elif item.key == "sensitive":
                context.output.sensitive.append(item)
        elif context.block == "locals":
            owner = ("local", item.key)
            self.definitions.append((owner, item.first, last))
        elif context.block:
            owner = (context.block, *context.labels, item.key)
            self.definitions.append((owner, item.first, last))

        inner = _Context(
            place,
            owner=owner,
            variable=context.variable if place == _DEFAULT else None,
            output=context.output if context.block == "output" else None,
            assignment=context.assignment if place == _DEFAULT and context.assignment else item,
        )
        judged = ""
        if _must_judge(name):
            judged = name
        elif not _is_kept(name):
            judged = inherited
        if judged:
            self.judge(item.first, last, judged, inner, item.end)
        else:
            unclosed_top = context.top and item.first in self.scan.unclosed
            if unclosed_top:
                inner = _Context(place, top=True, owner=owner, assignment=item)
            self.push(item.first, last, "", inner)

    @staticmethod
    def output_node(output: _Output) -> tuple:
        return ("output", id(output))

    def walk_for(self, start: int, end: int, inherited: str, context: _Context) -> bool:
        """[for …] 與 {for …}：來源、條件與結果分開判斷。"""
        out = self.scan
        kinds = out.kinds
        if start == 0 or kinds[start - 1] != OPEN or kinds[start] != WORD:
            return False
        if out.text(start) != "for":
            return False
        names: list[str] = []
        token = start + 1
        while token < end and not (kinds[token] == WORD and out.text(token) == "in"):
            if kinds[token] == WORD:
                names.append(out.text(token))
            token = out.after(token)
        source = token + 1
        colon = source
        questions = 0
        while colon < end:
            if kinds[colon] == QUESTION:
                questions += 1
            elif kinds[colon] == COLON:
                if not questions:
                    break
                questions -= 1
            colon = out.after(colon)
        if colon >= end:
            return False
        for name in names:
            self.for_names[name] += 1
        # 結束記號要排在裡面的範圍之後才取出。
        self.pending.append((names,))
        arrow = colon + 1
        while arrow < end and kinds[arrow] != ARROW:
            arrow = out.after(arrow)
        body = colon + 1
        judged = inherited
        if arrow < end:
            key = arrow - 1
            if kinds[key] == STRING_END:
                name = _normalize(
                    self.content[out.ends[out.mates[key]] : out.starts[key]]
                )
                if _must_judge(name):
                    judged = name
                elif _is_kept(name):
                    judged = ""
            self.push(body, arrow, "", context)
            body = arrow + 1
        for first, last, name in ((source, colon, inherited), (body, end, judged)):
            if name:
                self.judge(first, last, name, context)
            else:
                self.push(first, last, "", context)
        return True

    # -- 判斷 ---------------------------------------------------------------

    def judge(
        self, first: int, last: int, name: str, context: _Context, end: int | None = None
    ) -> None:
        """BR1.2：值要整個換掉、只換裡面的一部分，或不改。"""
        out = self.scan
        kinds = out.kinds
        while first < last and kinds[first] in (NEWLINE, COMMENT):
            first += 1
        if first >= last:
            return
        start = out.starts[first]
        if end is None:
            end = self.value_end(first, last)
        whole = (first, last, start, end)
        broken = out.broken[first]
        if broken >= last:
            broken = -1

        while True:
            tail = out.solid_before[last - 1]
            kind = kinds[first]
            single = first == tail or out.mates.get(first) == tail
            if broken >= 0:
                break
            if single and kind in (STRING, HEREDOC, QUOTED):
                # 先看插值：巢狀很深時，不必每一層都取一次整段內容。
                inner = self.only_interp(first)
                if inner < 0:
                    text = self.string_value(first)
                    if text and not (kind == STRING and _is_time_unit(name, text)):
                        self.mask(whole, context)
                    return
                # 字串恰好是一個 ${…}：以裡面的運算式判斷。
                first, last = inner + 1, out.mates[inner]
                while first < last and kinds[first] in (NEWLINE, COMMENT):
                    first += 1
                if first >= last:
                    return
                continue
            if single and kind == OPEN and self.char(first) in "{[":
                self.push_inside(first, name, _within(context))
                return
            if kind == NUMBER and first == tail:
                if _ends_with_secret_word(name):
                    self.mask(whole, context)
                return
            if kind == OPERATOR and self.char(first) == "-" and first + 1 == tail:
                if kinds[tail] == NUMBER:
                    if _ends_with_secret_word(name):
                        self.mask(whole, context)
                    return
            if kind == WORD and first == tail:
                text = out.text(first)
                if text in _CONSTANTS or _is_time_unit(name, text):
                    return
            break

        frames = None if broken >= 0 else self.expression(first, last, name)
        if frames is None:
            self.mask(whole, context)
            if broken >= 0:
                self.resume_after(broken, end, last, context)
            return
        for frame, inherited in frames:
            self.push_inside(frame, inherited, _within(context))

    def value_end(self, first: int, last: int) -> int:
        out = self.scan
        return out.ends[max(first, out.solid_before[last - 1])]

    def resume_after(self, broken: int, end: int, last: int, context: _Context) -> None:
        """沒有結尾的括號只遮到行尾，後面幾行照常處理（BR2.4）。"""
        starts = self.scan.starts
        token = broken + 1
        while token < last and starts[token] < end:
            token += 1
        self.push(token, last, "", _Context(context.place, top=context.top))

    def expression(self, first: int, last: int, name: str) -> list[tuple[int, str]] | None:
        """BR1.4：有明文字串時回傳 None；否則回傳裡面要另外處理的物件、清單與字串。"""
        out = self.scan
        kinds = out.kinds
        inside: list[tuple[int, str]] = []
        # 目前所在的括號：（結尾, 函式名稱, 第幾個參數, 外層是否不計入）
        calls: list[tuple[int, str, int, bool]] = []
        plain = False
        operands = 0
        previous = -1
        function = ""
        token = first
        while token < last:
            while calls and calls[-1][0] == token:
                plain = calls.pop()[3]
            kind = kinds[token]
            follow = token + 1
            if kind in (NEWLINE, COMMENT):
                token = follow
                continue
            if kind in (BAD, ASSIGN):
                return None
            if kind == COMMA and calls:
                closer, called, position, outer = calls[-1]
                calls[-1] = (closer, called, position + 1, outer)
                plain = outer or _PLAIN_ARGUMENTS.get(called) == position + 1
            elif kind == WORD:
                operands += 1
                if kinds[previous] == DOT and previous >= 0:
                    pass  # 取值的欄位名稱，例如 f(x).name
                elif follow < last and kinds[follow] == OPEN and self.char(follow) == "(":
                    function = out.text(token)
                elif out.text(token) not in _KEYWORDS:
                    follow, reference, indexes = self.accessor(token, last)
                    literal = not reference and not self.for_names[out.text(token)]
                    if literal and not plain and not self.compared(previous, follow, last):
                        return None
                    inside.extend((index, "") for index in indexes)
                    previous = follow - 1
                    token = follow
                    continue
            elif kind == NUMBER:
                operands += 1
            elif kind in (STRING, HEREDOC, QUOTED):
                operands += 1
                follow = out.after(token)
                inner = self.only_interp(token)
                if inner >= 0 and not plain:
                    calls.append((out.mates[inner], "", 0, plain))
                    token = inner + 1
                    previous = inner
                    continue
                if not plain and not self.compared(previous, follow, last):
                    text = self.string_value(token)
                    if len(text) > 3 or any(char.isalnum() for char in text):
                        return None
                if kind != QUOTED:
                    inside.append((token, ""))
            elif kind == OPEN:
                operands += 1
                char = self.char(token)
                if char == "(":
                    calls.append((out.mates[token], function, 0, plain))
                    plain = plain or _PLAIN_ARGUMENTS.get(function) == 0
                else:
                    index = char == "[" and previous >= 0 and kinds[previous] in (
                        CLOSE,
                        STRING_END,
                        WORD,
                    )
                    inside.append((token, "" if index or plain else name))
                    follow = out.after(token)
                function = ""
            previous = follow - 1
            token = follow
        return inside if operands else None

    def compared(self, previous: int, follow: int, last: int) -> bool:
        """== 與 != 兩側的文字是比對用的，不是值。"""
        kinds = self.scan.kinds
        return (previous >= 0 and kinds[previous] == COMPARE) or (
            follow < last and kinds[follow] == COMPARE
        )

    def accessor(self, token: int, last: int) -> tuple[int, bool, list[int]]:
        """BR1.3：從 ``token`` 開始的取值，回傳結尾、是不是參照，以及索引的位置。"""
        out = self.scan
        kinds = out.kinds
        root = out.text(token)
        attributes = 0
        indexes: list[int] = []
        cursor = token + 1
        while cursor < last:
            if kinds[cursor] == DOT and cursor + 1 < last:
                if kinds[cursor + 1] not in (WORD, NUMBER) and self.char(cursor + 1) != "*":
                    break
                attributes += 1
                cursor += 2
            elif (
                kinds[cursor] == OPEN
                and self.char(cursor) == "["
                and cursor in out.mates
            ):
                indexes.append(cursor)
                cursor = out.after(cursor)
            else:
                break
        if root in _REFERENCE_ROOTS:
            return cursor, attributes + len(indexes) > 0, indexes
        return cursor, "_" in root and attributes >= 2, indexes

    def char(self, token: int) -> str:
        return self.content[self.scan.starts[token]]

    def string_value(self, token: int) -> str:
        """字串的內容；只還原判斷時需要的跳脫字元。"""
        out = self.scan
        if out.kinds[token] == QUOTED:
            return out.text(token).strip("'")
        text = self.content[out.ends[token] : out.starts[out.mates[token]]]
        if out.kinds[token] == HEREDOC:
            return text.strip()
        if len(text) <= 6 and "\\" in text:
            text = re.sub(r"\\(.)", lambda match: _ESCAPES.get(match[1], match[0]), text)
        return text

    def only_interp(self, token: int) -> int:
        """字串恰好是一個 ${…} 時回傳它的位置，否則為 -1。"""
        out = self.scan
        if out.kinds[token] not in (STRING, HEREDOC):
            return -1
        inner = token + 1
        closer = out.mates[token]
        if inner >= closer or out.mates[inner] + 1 != closer or self.char(inner) != "$":
            return -1
        before = self.content[out.ends[token] : out.starts[inner]]
        after = self.content[out.ends[closer - 1] : out.starts[closer]]
        return -1 if before.strip() or after.strip() or (
            out.kinds[token] == STRING and (before or after)
        ) else inner

    # -- 替換 ---------------------------------------------------------------

    def mask(self, value: tuple[int, int, int, int], context: _Context) -> None:
        _first, _last, start, end = value
        if context.place == _DEFAULT and context.variable is not None:
            item = context.assignment
            context.variable.masked.append((item, max(item.end, end)))
            return
        if context.place == _TERRAFORM and context.assignment is not None:
            item = context.assignment
            self.remove(item, max(item.end, end))
            return
        self.edits.add(start, end, SECRET_MANAGER_REFERENCE)
        if context.owner is not None:
            self.sources.add(context.owner)

    def remove(self, item: Assignment, end: int) -> None:
        """刪掉一筆賦值；整行只有它時連同該行。"""
        content = self.content
        out = self.scan
        start = item.key_start
        after = _SPACES.match(content, end).end()
        before = item.key_token - 1
        own_line = before < 0 or out.kinds[before] == NEWLINE
        if own_line and (after == len(content) or content[after] == "\n"):
            start = 0 if before < 0 else out.ends[before]
            end = min(after + 1, len(content))
        elif content.startswith(",", after):
            end = _SPACES.match(content, after + 1).end()
        elif content.startswith("#", after) or content.startswith("//", after):
            end = after
        self.edits.add(start, end, "")

    def finish_variable(self, variable: _Variable) -> None:
        """BR3.2：刪掉 default，並標示為敏感。"""
        if not variable.masked:
            return
        spans: dict[int, tuple[Assignment, int]] = {}
        for item, end in variable.masked:
            known = spans.get(item.key_start)
            spans[item.key_start] = (item, max(end, known[1] if known else 0))
        already = self.mark_true(variable.sensitive)
        for index, (item, end) in enumerate(spans.values()):
            if index == 0 and not variable.sensitive:
                self.edits.add(item.key_start, end, "sensitive = true")
            else:
                self.remove(item, end)
        if not already:
            self.sources.add(("var", variable.label))

    def mark_true(self, items: list[Assignment]) -> bool:
        """把既有的 sensitive 改成 true；原本就是 true 時回傳 True。"""
        already = bool(items)
        for item in items:
            if self.content[item.start : item.end] != "true":
                already = False
                self.edits.add(item.start, item.end, "true")
        return already

    def finish_output(self, output: _Output) -> None:
        """BR3.7：標示輸出為敏感。"""
        item = output.value
        if item is None:
            return
        if output.sensitive:
            self.mark_true(output.sensitive)
            return
        out = self.scan
        content = self.content
        closer = out.mates[output.brace]
        opened = output.brace + 1 == item.key_token
        if opened and closer < len(out.kinds) and item.last == closer:
            # 寫在同一行的區塊只能有一個屬性，展開成多行。
            self.edits.add(out.ends[output.brace], item.key_start, "\n  ")
            self.edits.add(item.end, out.starts[closer], "\n  sensitive = true\n")
            return
        before = item.key_token - 1
        indent = "  "
        if out.kinds[before] == NEWLINE:
            indent = content[out.ends[before] : item.key_start]
        end = content.find("\n", item.end)
        end = len(content) if end < 0 else end
        self.edits.add(end, end, f"\n{indent}sensitive = true")

    # -- 引用關係 -----------------------------------------------------------

    def references(self) -> list[tuple[tuple, tuple]]:
        """每筆（定義, 被引用的對象）。片段只走一次，歸給最裡層的定義。"""
        out = self.scan
        kinds = out.kinds
        found: list[tuple[tuple, tuple]] = []
        active: list[tuple[tuple, int]] = []
        definitions = sorted(self.definitions, key=lambda item: (item[1], -item[2]))
        following = 0
        size = len(kinds)
        for token in range(size):
            while following < len(definitions) and definitions[following][1] <= token:
                owner, _start, end = definitions[following]
                active.append((owner, end))
                following += 1
            while active and active[-1][1] <= token:
                active.pop()
            if not active or kinds[token] != WORD:
                continue
            if token and kinds[token - 1] == DOT:
                continue
            target = self.target(token, size)
            if target:
                found.append((active[-1][0], target))
        return found

    def target(self, token: int, size: int) -> tuple | None:
        """取值指向的對象，忽略索引。"""
        out = self.scan
        kinds = out.kinds
        parts = [out.text(token)]
        wanted = {"var": 2, "local": 2, "data": 4}.get(parts[0], 3)
        if wanted == 3 and "_" not in parts[0]:
            return None
        cursor = token + 1
        while cursor + 1 < size and len(parts) < wanted:
            if kinds[cursor] == DOT and kinds[cursor + 1] in (WORD, NUMBER, OPERATOR):
                if kinds[cursor + 1] == WORD:
                    parts.append(out.text(cursor + 1))
                cursor += 2
            elif kinds[cursor] == OPEN and self.char(cursor) == "[" and cursor in out.mates:
                cursor = out.after(cursor)
            else:
                break
        if wanted == 2:
            return tuple(parts) if len(parts) == 2 else None
        kind = "data" if wanted == 4 else "resource"
        names = parts[1:] if wanted == 4 else parts
        if len(names) < 2:
            return None
        # 沒有指明屬性時，引用的是整個資源。
        return (kind, names[0], names[1], names[2] if len(names) > 2 else None)


def _within(context: _Context) -> _Context:
    """進入值的裡面：保留位置與定義，不再是區塊的直接內容。"""
    return _Context(
        context.place,
        owner=context.owner,
        variable=context.variable,
        output=context.output,
        assignment=context.assignment,
    )


def _redact_once(contents: list[str]) -> list[str]:
    files = [_File(content) for content in contents]
    sources: set[tuple] = set()
    for item in files:
        item.run()
        sources |= item.sources
    if sources:
        _mark_outputs(files, sources)
    return [item.edits.apply(item.content) for item in files]


def _mark_outputs(files: list[_File], sources: set[tuple]) -> None:
    """BR3.7：從變成敏感的項目往外走，每個項目只走一次。"""
    used_by: dict[tuple, list[tuple]] = defaultdict(list)
    for item in files:
        for owner, target in item.references():
            used_by[target].append(owner)
    reached = set(sources)
    queue = list(sources)
    while queue:
        node = queue.pop()
        targets = [node]
        if node[0] in ("resource", "data") and node[-1] is not None:
            targets.append((*node[:-1], None))
        for target in targets:
            for owner in used_by.pop(target, ()):
                if owner not in reached:
                    reached.add(owner)
                    queue.append(owner)
    for item in files:
        for output in item.outputs:
            if item.output_node(output) in reached:
                item.finish_output(output)
