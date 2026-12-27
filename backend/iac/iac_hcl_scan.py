"""純函式的 HCL 掃描器：切出賦值、區塊與文字範圍，供遮蔽使用。

不是完整的 HCL 解析器。貼上的內容可能寫不完整，因此任何文字都要有結果：

- 沒有結尾的字串與運算式到該行結尾，沒有結尾的 heredoc 到檔案結尾，之後照常掃描。
- 每一步只從目前位置比對、不遞迴；行尾、成對括號與 heredoc 的結尾只算一次，
  因此時間隨內容長度等比例增加。
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass

# 片段種類
(
    NEWLINE,
    COMMENT,
    WORD,
    NUMBER,
    STRING,  # 雙引號字串的開頭；對應的結尾是 STRING_END
    STRING_END,
    QUOTED,  # 單引號文字，HCL 沒有這種寫法，但使用者會貼上
    HEREDOC,
    HEREDOC_END,
    INTERP,  # ${ 或 %{
    INTERP_END,
    OPEN,
    CLOSE,
    ASSIGN,
    COLON,
    QUESTION,
    COMMA,
    DOT,
    COMPARE,  # == 與 !=
    ARROW,
    OPERATOR,
    BAD,  # 不是 HCL 的符號，或沒有成對的括號
) = range(22)
_CLOSING = frozenset((CLOSE, STRING_END, HEREDOC_END, INTERP_END))

_SPACE = re.compile(r"[ \t\r\f\v\u00a0\ufeff]+")
_WORD = re.compile(r"[^\W\d][\w-]*")
_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
_SYMBOL = re.compile(r"==|!=|<=|>=|=>|&&|\|\||\.\.\.|[=:?,.+\-*/%<>!~]")
_REST_OF_LINE = re.compile(r"[^\n]*")
_QUOTED = re.compile(r"'[^'\\\n]*(?:\\[^\n][^'\\\n]*)*'?")
_HEREDOC = re.compile(r'<<-?[ \t]*"?([^\W\d][\w-]*)"?')
_STRING_TEXT = re.compile(
    r'[^"\\$%\n]*(?:(?:\\[^\n]|\\(?=\n|\Z)|\$\$\{|%%\{|[$%](?!\{))[^"\\$%\n]*)*'
)
_HEREDOC_TEXT = re.compile(r"[^$%]*(?:(?:\$\$\{|%%\{|[$%](?!\{))[^$%]*)*")
_SYMBOL_KINDS = {
    "=": ASSIGN,
    ":": COLON,
    "?": QUESTION,
    ",": COMMA,
    ".": DOT,
    "==": COMPARE,
    "!=": COMPARE,
    "=>": ARROW,
}
_PAIRS = {"(": ")", "[": "]", "{": "}"}
_CLOSERS = {")": "(", "]": "[", "}": "{"}


@dataclass(frozen=True)
class Assignment:
    """一筆賦值。``first``／``last`` 是值的片段範圍（不含 ``last``），其餘是字元位置。"""

    key: str
    key_start: int
    start: int
    end: int
    key_token: int
    first: int
    last: int


@dataclass(frozen=True)
class Block:
    type: str
    labels: tuple[str, ...]
    open: int


@dataclass(frozen=True)
class TextRegion:
    """字串、heredoc 或註解的內容。``jumps`` 是其中 ${…} 的起點與結尾。"""

    start: int
    end: int
    single_line: bool
    jumps: dict[int, int]


@dataclass(frozen=True)
class Embedded:
    """夾在文字裡的一筆賦值。

    ``expansion`` 為 ``brace``（${…}）或 ``shell``（$名稱、$數字、$(…)、反引號），
    只在整個值（有引號）或第一段（沒有引號）恰好是一個展開時才有值。
    """

    key: str
    alternate_key: str
    quote: str
    start: int
    segment_end: int
    end: int
    expansion: str


class Scan:
    """掃描結果。片段以平行的清單保存；索引 ``i`` 的片段是 ``content[starts[i]:ends[i]]``。"""

    def __init__(self, content: str) -> None:
        self.content = content
        self.kinds: list[int] = []
        self.starts: list[int] = []
        self.ends: list[int] = []
        # 開頭片段對應的結尾；反向亦同。
        self.mates: dict[int, int] = {}
        # 沒有結尾的大括號：視為到外層結尾為止。
        self.unclosed: set[int] = set()
        # 沒有結尾的 heredoc。
        self.open_heredocs: set[int] = set()
        # 從某個片段開始，同一層的下一個結尾（換行、逗號、外層括號）。
        self.stops: list[int] = []
        # 從某個片段開始，同一層第一個沒有結尾的片段；沒有則為 -1。
        self.broken: list[int] = []
        # 往前第一個不是換行與註解的片段。
        self.solid_before: list[int] = []
        self.assignments: list[Assignment] = []
        self.by_separator: dict[int, Assignment] = {}
        self.blocks: list[Block] = []
        self.by_brace: dict[int, Block] = {}
        self.texts: list[TextRegion] = []
        self.lines = LineEnds(content)

    def text(self, token: int) -> str:
        return self.content[self.starts[token] : self.ends[token]]

    def after(self, token: int) -> int:
        """同一層的下一個片段：遇到成對的開頭時跳到結尾之後。"""
        mate = self.mates.get(token)
        if mate is None or mate < token:
            return token + 1
        return mate if token in self.unclosed else mate + 1


def scan(content: str) -> Scan:
    result = Scan(content)
    _Lexer(result).run()
    _link(result)
    _collect(result)
    _collect_texts(result)
    return result


class _Lexer:
    """切出片段並配對。

    字串裡的 ${…} 可以跨行。跨行後才發現沒有結尾時，回到字串開頭改以單行重切；
    退回過的範圍之後一律以單行處理，因此每個位置最多重切固定次數。
    """

    def __init__(self, result: Scan) -> None:
        self.out = result
        self.content = result.content
        self.size = len(result.content)
        # 堆疊的每一項：（開頭字元, 片段索引, 範圍結尾, 外層字串在堆疊的位置）
        self.stack: list[tuple[str, int, int, int]] = []
        self.counts: list[dict[str, int]] = [{"(": 0, "[": 0, "{": 0}]
        self.single_line_until = 0
        # 上次找註解結尾的起點與結果；中間的位置答案都相同，不必重找。
        self.comment_search = (0, -1)
        self.lines: dict[str, list[int]] | None = None

    def add(self, kind: int, start: int, end: int) -> int:
        out = self.out
        out.kinds.append(kind)
        out.starts.append(start)
        out.ends.append(end)
        return len(out.kinds) - 1

    def run(self) -> None:
        pos = 0
        while True:
            top = self.stack[-1] if self.stack else None
            limit = top[2] if top else self.size
            if top and top[0] == '"':
                pos = self.string_text(pos, limit)
            elif top and top[0] == "<":
                pos = self.heredoc_text(pos, limit)
            elif pos < limit:
                pos = self.code(pos, limit)
            elif not self.in_template():
                break
            else:
                pos = self.interp_ran_out(pos)
        self.close_brackets(len(self.out.kinds))

    # -- 堆疊 ---------------------------------------------------------------

    def in_template(self) -> bool:
        return len(self.counts) > 1

    def string_root(self) -> int:
        """目前位置所在的最外層字串；不在字串裡時為 -1。"""
        return self.stack[-1][3] if self.stack else -1

    def close_brackets(self, closer: int) -> None:
        """目前這一層還沒關的括號都沒有結尾。"""
        while self.stack and self.stack[-1][0] in _PAIRS:
            self.drop_bracket(closer)

    def drop_bracket(self, closer: int) -> None:
        char, token, _limit, _root = self.stack.pop()
        self.counts[-1][char] -= 1
        if char == "{":
            self.out.mates[token] = closer
            self.out.unclosed.add(token)
        else:
            self.out.kinds[token] = BAD

    def pair(self, opener: int, closer: int) -> None:
        self.out.mates[opener] = closer
        self.out.mates[closer] = opener

    # -- 程式碼 -------------------------------------------------------------

    def code(self, pos: int, limit: int) -> int:
        content = self.content
        char = content[pos]
        if char == "\n":
            root = self.string_root()
            if root >= 0 and pos < self.single_line_until:
                return self.fail_string(root, pos)
            self.add(NEWLINE, pos, pos + 1)
            return pos + 1
        match = _SPACE.match(content, pos, limit)
        if match:
            return match.end()
        match = _WORD.match(content, pos, limit)
        if match:
            self.add(WORD, pos, match.end())
            return match.end()
        if char in _PAIRS:
            token = self.add(OPEN, pos, pos + 1)
            self.stack.append((char, token, limit, self.string_root()))
            self.counts[-1][char] += 1
            return pos + 1
        if char in _CLOSERS:
            return self.close(pos, _CLOSERS[char])
        if char == '"':
            token = self.add(STRING, pos, pos + 1)
            root = self.string_root()
            self.stack.append(('"', token, limit, root if root >= 0 else len(self.stack)))
            return pos + 1
        if char == "#" or content.startswith("//", pos, limit):
            end = _REST_OF_LINE.match(content, pos, limit).end()
            self.add(COMMENT, pos, end)
            return end
        if content.startswith("/*", pos, limit):
            return self.block_comment(pos, limit)
        if char == "<" and self.string_root() < 0:
            match = _HEREDOC.match(content, pos, limit)
            if match:
                return self.heredoc(pos, match, limit)
        match = _NUMBER.match(content, pos, limit)
        if match:
            self.add(NUMBER, pos, match.end())
            return match.end()
        if char == "'":
            end = _QUOTED.match(content, pos, limit).end()
            self.add(QUOTED, pos, end)
            return end
        match = _SYMBOL.match(content, pos, limit)
        if match:
            self.add(_SYMBOL_KINDS.get(match.group(), OPERATOR), pos, match.end())
            return match.end()
        self.add(BAD, pos, pos + 1)
        return pos + 1

    def close(self, pos: int, opener: str) -> int:
        if self.counts[-1][opener]:
            closer = len(self.out.kinds)
            while self.stack[-1][0] != opener:
                self.drop_bracket(closer)
            _char, token, _limit, _root = self.stack.pop()
            self.counts[-1][opener] -= 1
            self.pair(token, self.add(CLOSE, pos, pos + 1))
        elif opener == "{" and self.in_template():
            self.end_interp(pos, pos + 1)
        else:
            self.add(BAD, pos, pos + 1)
        return pos + 1

    def block_comment(self, pos: int, limit: int) -> int:
        searched, end = self.comment_search
        if not searched <= pos + 2 <= end:
            end = self.content.find("*/", pos + 2)
            end = self.size if end < 0 else end
            self.comment_search = (pos + 2, end)
        line_end = _REST_OF_LINE.match(self.content, pos, limit).end()
        # 改以單行重切的字串裡，註解也不能跨行，否則會一直回到字串開頭。
        single_line = self.string_root() >= 0 and pos < self.single_line_until
        if end + 2 > limit or (single_line and end > line_end):
            # 沒有結尾：只有這一行當成註解，後面照常掃描。
            end = line_end
        else:
            end += 2
        self.add(COMMENT, pos, end)
        return end

    # -- heredoc ------------------------------------------------------------

    def heredoc(self, pos: int, match: re.Match[str], limit: int) -> int:
        token = self.add(HEREDOC, pos, match.end())
        line = self.marker_line(match.group(1), match.end())
        if line < 0 or line >= limit:
            end = _REST_OF_LINE.match(self.content, match.end(), limit).end()
            self.pair(token, self.add(HEREDOC_END, end, end))
            self.out.open_heredocs.add(token)
            return end
        self.stack.append(("<", token, line, -1))
        return match.end()

    def marker_line(self, marker: str, pos: int) -> int:
        if self.lines is None:
            self.lines = {}
            start = 0
            for line in self.content.split("\n"):
                self.lines.setdefault(line.strip(), []).append(start)
                start += len(line) + 1
        found = self.lines.get(marker, [])
        index = bisect_right(found, pos)
        return found[index] if index < len(found) else -1

    def heredoc_text(self, pos: int, limit: int) -> int:
        token = self.stack[-1][1]
        end = _HEREDOC_TEXT.match(self.content, pos, limit).end()
        if end < limit:
            return self.start_interp(end, limit)
        return self.end_heredoc(token, limit)

    def end_heredoc(self, token: int, line: int) -> int:
        self.stack.pop()
        end = _REST_OF_LINE.match(self.content, line).end()
        while end > line and self.content[end - 1].isspace():
            end -= 1
        self.pair(token, self.add(HEREDOC_END, line, end))
        return end

    # -- 字串與插值 ---------------------------------------------------------

    def string_text(self, pos: int, limit: int) -> int:
        end = _STRING_TEXT.match(self.content, pos, limit).end()
        if end < limit and self.content[end] == '"':
            _char, token, _limit, _root = self.stack.pop()
            self.pair(token, self.add(STRING_END, end, end + 1))
            return end + 1
        if end < limit and self.content[end] != "\n":
            return self.start_interp(end, limit)
        return self.fail_string(self.string_root(), end)

    def start_interp(self, pos: int, limit: int) -> int:
        token = self.add(INTERP, pos, pos + 2)
        self.stack.append(("$", token, limit, self.string_root()))
        self.counts.append({"(": 0, "[": 0, "{": 0})
        return pos + 2

    def end_interp(self, start: int, end: int) -> None:
        self.close_brackets(len(self.out.kinds))
        _char, token, _limit, _root = self.stack.pop()
        self.counts.pop()
        self.pair(token, self.add(INTERP_END, start, end))

    def interp_ran_out(self, pos: int) -> int:
        root = self.string_root()
        if root >= 0:
            return self.fail_string(root, pos)
        # heredoc 裡的 ${ 沒有結尾：從那裡起到 heredoc 結尾都當成文字。
        while self.stack[-1][0] != "$":
            self.stack.pop()
        _char, token, _limit, _root = self.stack.pop()
        self.counts.pop()
        self.truncate(token)
        _char, opener, line, _root = self.stack[-1]
        return self.end_heredoc(opener, line)

    def fail_string(self, root: int, pos: int) -> int:
        """最外層字串在 ``pos`` 仍沒有結尾。"""
        token = self.stack[root][1]
        start = self.out.starts[token]
        if self.content.find("\n", start, pos) >= 0:
            while len(self.stack) > root:
                if self.stack.pop()[0] == "$":
                    self.counts.pop()
            # 字串外層的括號數量不受影響：括號只算在各自的插值裡。
            self.truncate(token)
            self.single_line_until = pos
            return start
        while len(self.stack) > root:
            char, opener, _limit, _root = self.stack[-1]
            if char == '"':
                self.stack.pop()
                self.pair(opener, self.add(STRING_END, pos, pos))
            else:
                self.end_interp(pos, pos)
        return pos

    def truncate(self, token: int) -> None:
        out = self.out
        for index in range(token, len(out.kinds)):
            out.mates.pop(index, None)
            out.unclosed.discard(index)
            out.open_heredocs.discard(index)
        del out.kinds[token:]
        del out.starts[token:]
        del out.ends[token:]


def _link(out: Scan) -> None:
    """一次算好每個片段同一層的結尾，之後不必為每筆賦值重找。"""
    kinds = out.kinds
    mates = out.mates
    unclosed = out.unclosed
    size = len(kinds)
    # 換行不算結尾的地方：小括號、中括號與插值裡。
    inline = bytearray(size)
    frames: list[tuple[int, int]] = []
    current = 0
    for index in range(size):
        while frames and frames[-1][0] == index:
            current = frames.pop()[1]
        inline[index] = current
        kind = kinds[index]
        if kind in (OPEN, INTERP, STRING, HEREDOC):
            frames.append((mates[index], current))
            current = 0 if kind == OPEN and out.content[out.starts[index]] == "{" else 1

    stops = [size] * (size + 1)
    broken = [-1] * (size + 1)
    for index in range(size - 1, -1, -1):
        kind = kinds[index]
        if kind in _CLOSING:
            stops[index] = index
            continue
        if kind == NEWLINE and not inline[index]:
            stops[index] = index
            continue
        if kind == COMMA and (inline[index] or _ends_item(out, index)):
            stops[index] = index
            continue
        follow = index + 1
        mate = mates.get(index)
        if mate is not None:
            follow = mate if index in unclosed else mate + 1
        if kind == COMMENT and stops[follow] == follow:
            stops[index] = index
            continue
        stops[index] = stops[follow]
        broken[index] = (
            index if index in unclosed or index in out.open_heredocs else broken[follow]
        )
    out.stops = stops
    out.broken = broken

    solid = -1
    for index in range(size):
        if kinds[index] not in (NEWLINE, COMMENT):
            solid = index
        out.solid_before.append(solid)


def _ends_item(out: Scan, comma: int) -> bool:
    """大括號或最外層的逗號，後面是新的一筆才算結尾；否則是沒有引號的文字的一部分。"""
    kinds = out.kinds
    follow = comma + 1
    if follow >= len(kinds):
        return True
    kind = kinds[follow]
    if kind not in (WORD, NUMBER, STRING, QUOTED, OPEN):
        return kind in (NEWLINE, COMMENT, CLOSE, INTERP_END)
    follow = out.after(follow)
    return follow < len(kinds) and kinds[follow] in (ASSIGN, COLON)


class _Level:
    """收集賦值時，一層括號裡的狀態。"""

    __slots__ = ("closer", "header", "in_for", "previous", "questions", "single")

    def __init__(self, closer: int, in_for: bool, single: bool) -> None:
        self.closer = closer
        self.in_for = in_for
        self.single = single
        self.previous = -1
        self.questions = 0
        # 這一項開頭的片段，最多留四個；用來認出「種類 "名稱" {」。
        self.header: list[int] = []


def _collect(out: Scan) -> None:
    kinds = out.kinds
    size = len(kinds)
    line_end = out.lines
    levels = [_Level(size, False, False)]
    index = 0
    while index < size:
        while levels[-1].closer == index:
            levels.pop()
            levels[-1].previous = index
        level = levels[-1]
        kind = kinds[index]
        if kind in (OPEN, INTERP, STRING, HEREDOC):
            brace = kind == OPEN and out.content[out.starts[index]] == "{"
            if brace:
                _add_block(out, level.header, index)
            if len(level.header) < 4:
                level.header.append(index)
            follow = index + 1
            in_for = follow < size and kinds[follow] == WORD and out.text(follow) == "for"
            levels.append(_Level(out.mates[index], in_for, not brace))
        elif kind == NEWLINE:
            if not level.single:
                level.previous = -1
                level.questions = 0
                level.header = []
        elif kind == COMMA:
            level.previous = -1
            level.header = []
        elif kind == COMMENT:
            pass
        else:
            if kind == QUESTION:
                level.questions += 1
            elif kind == COLON and level.in_for:
                level.in_for = level.questions > 0
                level.questions = max(0, level.questions - 1)
            elif kind == COLON and level.questions:
                level.questions -= 1
            elif kind in (ASSIGN, COLON) and level.previous >= 0:
                _add_assignment(out, level.previous, index, line_end)
            level.previous = index
            # 結尾片段由它的開頭代表，不重複列入。
            if len(level.header) < 4 and kind not in _CLOSING:
                level.header.append(index)
        index += 1


def _add_block(out: Scan, header: list[int], brace: int) -> None:
    if not 1 <= len(header) <= 3 or out.kinds[header[0]] != WORD:
        return
    labels: list[str] = []
    for token in header[1:]:
        if out.kinds[token] == STRING:
            labels.append(out.content[out.ends[token] : out.starts[out.mates[token]]])
        elif out.kinds[token] == WORD:
            labels.append(out.text(token))
        else:
            return
    block = Block(out.text(header[0]), tuple(labels), brace)
    out.blocks.append(block)
    out.by_brace[brace] = block


def _add_assignment(out: Scan, previous: int, separator: int, line_end: LineEnds) -> None:
    kinds = out.kinds
    size = len(kinds)
    key_token = previous
    if kinds[previous] in (WORD, NUMBER):
        key = out.text(previous)
    elif kinds[previous] == QUOTED:
        key = out.text(previous).strip("'")
    elif kinds[previous] in (STRING_END, CLOSE):
        key_token = out.mates[previous]
        inner = key_token
        if kinds[previous] == CLOSE:
            # ("名稱") 與 項目["名稱"]
            inner = key_token + 1
            if kinds[inner] != STRING or out.mates[inner] != previous - 1:
                inner = -1
        key = out.content[out.ends[inner] : out.starts[out.mates[inner]]] if inner >= 0 else ""
    else:
        key = ""

    first = separator + 1
    while first < size and kinds[first] in (NEWLINE, COMMENT):
        first += 1
    if first > separator + 1 and not _starts_value(out, first):
        first = separator + 1
    last = out.stops[first] if first < size else size
    start = out.starts[first] if first < last else out.ends[separator]
    end = start
    if first < last:
        end = out.ends[out.solid_before[last - 1]]
        broken = out.broken[first]
        if broken in out.open_heredocs:
            end = len(out.content)
        elif broken >= 0:
            end = line_end.after(out.starts[broken])
    item = Assignment(key, out.starts[key_token], start, max(start, end), key_token, first, last)
    out.assignments.append(item)
    out.by_separator[separator] = item


def _starts_value(out: Scan, first: int) -> bool:
    """等號後換行才寫的值；下一行若是新的賦值或區塊就不是。"""
    kinds = out.kinds
    size = len(kinds)
    if first >= size or kinds[first] not in (STRING, HEREDOC, QUOTED, OPEN, WORD, NUMBER):
        return False
    follow = out.after(first)
    if kinds[first] == WORD and follow < size:
        # 種類 "名稱" {、種類 { 與一般句子
        if kinds[follow] in (WORD, STRING) or out.content[out.starts[follow]] == "{":
            return False
    # a.b = … 與 a["b"] = … 也是新的賦值。
    while follow < size and (
        kinds[follow] == DOT
        or kinds[follow - 1] == DOT
        or (kinds[follow] == OPEN and out.content[out.starts[follow]] == "[")
    ):
        follow = out.after(follow)
    return follow >= size or kinds[follow] not in (ASSIGN, COLON)


def _collect_texts(out: Scan) -> None:
    content = out.content
    for token, kind in enumerate(out.kinds):
        start, end = out.ends[token], out.ends[token]
        jumps: dict[int, int] = {}
        if kind in (STRING, HEREDOC):
            closer = out.mates[token]
            end = out.starts[closer]
            inner = token + 1
            while inner < closer:
                jumps[out.starts[inner]] = out.ends[out.mates[inner]]
                inner = out.mates[inner] + 1
        elif kind == QUOTED:
            start = out.starts[token] + 1
            if end > start and content[end - 1] == "'":
                end -= 1
        elif kind == COMMENT:
            start = out.starts[token] + (1 if content[out.starts[token]] == "#" else 2)
            if content.startswith("/*", out.starts[token]) and content.endswith(
                "*/", start, end
            ):
                end -= 2
        else:
            continue
        if start < end:
            out.texts.append(TextRegion(start, end, kind in (STRING, QUOTED), jumps))


class LineEnds:
    """查行尾。換行位置整份檔案只找一次，巢狀的各段文字共用。"""

    def __init__(self, content: str) -> None:
        self.content = content
        self.size = len(content)
        self.trimmed: dict[int, int] = {}
        self.breaks = [match.start() for match in re.finditer("\n", content)]

    def after(self, pos: int) -> int:
        index = bisect_left(self.breaks, pos)
        return self.breaks[index] if index < len(self.breaks) else self.size

    def without_blanks(self, end: int) -> int:
        """從 ``end`` 往前修掉空白的位置。同一個結尾只算一次，不必每筆賦值重掃。"""
        found = self.trimmed.get(end)
        if found is None:
            found = end
            while found and self.content[found - 1] in " \t\r":
                found -= 1
            self.trimmed[end] = found
        return found


# -- 夾在文字裡的賦值 ---------------------------------------------------------

_KEY = re.compile(r"[\w-]+")
_BLANK = re.compile(r"[ \t\r]*")
# 等號到值之間：空白，以及 shell 用行尾反斜線接到下一行的寫法。
_VALUE_GAP = re.compile(r"[ \t\r]*(?:\\\r?\n[ \t\r]*)*")
_LINE_PREFIX = re.compile(r"[ \t\r#/*;]+")
_OTHER = re.compile(r"[^\w\-\n\\$\"' \t\r#/*;]+")
_VARIABLE = re.compile(r"\$(?:[A-Za-z_]\w*|\d+)")
_SEGMENT = re.compile(r"[^\s;,\"'\\]*(?:\\(?![\"'])[^\s;,\"'\\]*)*")
_SEGMENT_IN_STRING = re.compile(r"[^\s;,\"'\\]*(?:\\(?![\"'nrt])[^\s;,\"'\\]*)*")
_PAIR_TEXT = re.compile(r"[^(){}`]+")
_UNTIL_QUOTE = {
    '"': re.compile(r'[^"\\]*(?:\\.[^"\\]*)*', re.DOTALL),
    "'": re.compile(r"[^'\\]*(?:\\.[^'\\]*)*", re.DOTALL),
    # 外層字串裡的 \" ；兩個反斜線之後的 \" 仍是值的一部分。
    '\\"': re.compile(r'[^\\]*(?:(?:\\\\\\.|\\\\|\\[^"\\])[^\\]*)*', re.DOTALL),
}


def find_embedded(
    content: str,
    start: int,
    end: int,
    visit: Callable[[Embedded], bool],
    *,
    wants: Callable[[str], bool] = bool,
    single_line: bool = False,
    jumps: dict[int, int] | None = None,
    lines: LineEnds | None = None,
) -> None:
    """由前往後找出文字裡的賦值，逐筆交給 ``visit``。

    ``wants`` 回傳 False 的鍵名不讀值。``visit`` 回傳 True 表示這個值已處理，
    從值的結尾繼續；否則從值的開頭繼續，才找得到值裡面的賦值。

    ``jumps`` 是 ${…} 的範圍，裡面的程式碼與字串由各自的掃描處理，這裡一律跳過，
    巢狀再深每個位置也只掃一次。
    """
    scanner = _TextScanner(content, start, end, single_line, jumps or {}, lines or LineEnds(content))
    scanner.run(visit, wants)


class _Jumps:
    """由前往後跳過 ${…}。位置可能落在中間（前一個值的結尾），因此不只比對開頭。"""

    def __init__(self, jumps: dict[int, int]) -> None:
        self.ranges = sorted(jumps.items())
        self.index = 0

    def past(self, pos: int) -> int:
        """``pos`` 在某個 ${…} 裡時回傳它的結尾，否則回傳 ``pos``。"""
        ranges = self.ranges
        while self.index < len(ranges) and ranges[self.index][1] <= pos:
            self.index += 1
        if self.index < len(ranges) and ranges[self.index][0] <= pos:
            return ranges[self.index][1]
        return pos


class _TextScanner:
    def __init__(
        self,
        content: str,
        start: int,
        end: int,
        single_line: bool,
        jumps: dict[int, int],
        lines: LineEnds,
    ) -> None:
        self.content = content
        self.start = start
        self.end = end
        self.single_line = single_line
        self.jumps = jumps
        self.lines = lines
        self.unclosed_quotes: set[str] = set()
        self.pairs: dict[int, int] | None = None

    def run(self, visit: Callable[[Embedded], bool], wants: Callable[[str], bool]) -> None:
        content = self.content
        end = self.end
        pos = self.start
        # 行首只有縮排、註解符號與「- 」時，冒號才算賦值。
        line_start = True
        escaped = ""
        jumps = _Jumps(self.jumps)
        while pos < end:
            after = jumps.past(pos)
            if after > pos:
                line_start = False
                escaped = ""
                pos = after
                continue
            word = _KEY.match(content, pos, end)
            if word:
                key = word.group()
                found = self.value_start(word.end(), line_start)
                prefix, escaped = escaped, ""
                line_start = line_start and not key.strip("-")
                pos = word.end()
                if found is None:
                    continue
                # 不在字串裡時，\token 的 \t 是文字，不是跳脫字元。
                other = "" if self.single_line or not prefix else prefix + key
                if not (wants(key) or (other and wants(other))):
                    continue
                item = self.read(key, other, *found)
                pos = item.end if visit(item) else max(found[0], pos)
                continue
            escaped = ""
            char = content[pos]
            if char == "\n":
                line_start = True
                pos += 1
            elif char == "\\":
                follow = content[pos + 1 : pos + 2] if pos + 1 < end else ""
                if follow and follow in "nrt":
                    line_start = line_start or follow != "t"
                    escaped = follow
                    pos += 2
                else:
                    pos += 1
            elif char in "\"'":
                pos += 1
            else:
                blank = _LINE_PREFIX.match(content, pos, end)
                if blank:
                    pos = blank.end()
                else:
                    line_start = False
                    other_text = _OTHER.match(content, pos, end)
                    pos = other_text.end() if other_text else pos + 1

    def value_start(self, pos: int, line_start: bool) -> tuple[int, str] | None:
        """鍵名之後若是賦值，回傳值的開頭與引號。"""
        content = self.content
        end = self.end
        if content.startswith('\\"', pos, end):
            pos += 2
        elif pos < end and content[pos] in "\"'":
            pos += 1
        pos = _BLANK.match(content, pos, end).end()
        if pos >= end or content[pos] not in "=:":
            return None
        colon = content[pos] == ":"
        if content.startswith("==", pos, end):
            return None
        pos = _VALUE_GAP.match(content, pos + 1, end).end()
        if pos >= end or content[pos] == "\n":
            return None
        if content.startswith('\\"', pos, end):
            return pos + 2, '\\"'
        if content[pos] in "\"'":
            return pos + 1, content[pos]
        return (pos, "") if line_start or not colon else None

    def read(self, key: str, other: str, start: int, quote: str) -> Embedded:
        content = self.content
        expansion, after = self.expansion(start)
        if quote:
            end = self.quote_end(start, quote)
            kind = expansion if after == end else ""
            if quote == "'" and kind != "brace":
                kind = ""
            return Embedded(key, other, quote, start, end, end, kind)
        if self.single_line:
            end = self.end
            segment = _SEGMENT_IN_STRING
        else:
            end = self.line_end(start)
            segment = _SEGMENT
        end = max(start, self.lines.without_blanks(end))
        if expansion and segment.match(content, after, self.end).end() == after:
            return Embedded(key, other, "", start, after, max(after, end), expansion)
        cut = segment.match(content, start, self.end).end()
        return Embedded(key, other, "", start, min(cut, end), end, "")

    def line_end(self, pos: int) -> int:
        return min(self.lines.after(pos), self.end)

    def quote_end(self, start: int, quote: str) -> int:
        """同一種引號的位置；同一行沒有時往下找，都沒有就到行尾。"""
        content = self.content
        line = self.line_end(start)
        if quote in self.unclosed_quotes:
            return line
        found = _UNTIL_QUOTE[quote].match(content, start, self.end).end()
        if not content.startswith(quote, found, self.end):
            self.unclosed_quotes.add(quote)
            return line
        if found > line:
            # 值跨行。結尾的引號後面還有文字時，可能其實是下一筆的引號，整行一起算。
            last = self.line_end(found)
            if any(char.isalnum() for char in content[found:last]):
                return last
        return found

    def expansion(self, pos: int) -> tuple[str, int]:
        """從 ``pos`` 開始的展開種類與結尾；不是展開時為空字串。"""
        content = self.content
        end = self.end
        if pos in self.jumps:
            return "brace", self.jumps[pos]
        if pos >= end or content[pos] not in "$`":
            return "", -1
        if content.startswith(("${", "$${"), pos, end):
            close = self.pair_of(content.index("{", pos))
            return ("brace", close + 1) if close >= 0 else ("", -1)
        if content.startswith("$(", pos, end) or content[pos] == "`":
            close = self.pair_of(pos + 1 if content[pos] == "$" else pos)
            return ("shell", close + 1) if close >= 0 else ("", -1)
        match = _VARIABLE.match(content, pos, end)
        return ("shell", match.end()) if match else ("", -1)

    def pair_of(self, pos: int) -> int:
        if self.pairs is None:
            self.pairs = self.find_pairs()
        return self.pairs.get(pos, -1)

    def find_pairs(self) -> dict[int, int]:
        content = self.content
        pairs: dict[int, int] = {}
        opened: dict[str, list[int]] = {"(": [], "{": []}
        tick = -1
        pos = self.start
        jumps = _Jumps(self.jumps)
        while pos < self.end:
            after = jumps.past(pos)
            if after > pos:
                pos = after
                continue
            match = _PAIR_TEXT.match(content, pos, self.end)
            if match:
                pos = match.end()
                continue
            char = content[pos]
            if char in opened:
                opened[char].append(pos)
            elif char == "`":
                # 每個反引號都對應下一個，不管它是開頭還是結尾。
                if tick >= 0:
                    pairs[tick] = pos
                tick = pos
            elif opened[_CLOSERS[char]]:
                pairs[opened[_CLOSERS[char]].pop()] = pos
            pos += 1
        return pairs
