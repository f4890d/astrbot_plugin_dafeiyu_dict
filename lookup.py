"""查字、查词、查成语、查歇后语的纯标准库实现。

数据来自 chinese-xinhua（https://github.com/pwxcoo/chinese-xinhua），
已预先灌进 SQLite：F:\\dafeiyu\\tools\\dict\\dict.db
表：words(字) / ciyu(词) / idioms(成语) / xiehouyu(歇后语)

输出刻意压短：这是给聊天机器人塞进上下文用的，不是给人看的词典页。
"""

from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from pathlib import Path

# 默认放在插件自己的 data/ 目录下；也可以用环境变量或插件配置指向别处。
DEFAULT_DB = Path(os.environ.get("DAFEIYU_DICT_DB") or (Path(__file__).resolve().parent / "data" / "dict.db"))

_SPLIT = re.compile(r"[\s,，、;；/|]+")
_CLEAN = re.compile(r"\s+")
# 原始数据里混着网站推广句，带上很难看
_JUNK = re.compile(r"(搜索与|成语接龙|查找以|更多释义|请记住本站|本站|郑码|笔顺)")
# 数据里的拼音用的是 ɡ(U+0261)、ɑ 这类字母，得先归一到 a-z
_LATIN_FIX = str.maketrans({"ɡ": "g", "ɑ": "a", "ɛ": "e", "ɵ": "o", "ɨ": "i", "ʉ": "u", "ə": "e", "ɔ": "o"})


def _denoise(text: str) -> str:
    lines = [ln for ln in str(text or "").splitlines() if not _JUNK.search(ln)]
    return "\n".join(lines).strip()


def _trim(text: str, limit: int = 220) -> str:
    text = _CLEAN.sub(" ", _denoise(text or "")).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "……"


def _connect(db) -> sqlite3.Connection:
    path = Path(db)
    if not path.exists():
        raise FileNotFoundError(f"字典文件不见了：{path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def toneless(text: str) -> str:
    """拼音归一：hàng xiè -> hangxie；也接受 hang4 xie4、hànɡ 里的特殊字母、lv→lü。"""
    s = str(text or "").translate(_LATIN_FIX).replace("v", "ü").replace("V", "Ü")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[0-9]", "", s)
    return re.sub(r"[^a-z]", "", s.lower())


def _rank(ch: str) -> int:
    """越小越常用：0=GB2312 一级常用字，1=二级，9=生僻。"""
    try:
        b = ch.encode("gb2312")
    except UnicodeEncodeError:
        return 9
    return 0 if 0xB0 <= b[0] <= 0xD7 else 1


def _char(conn, q: str, limit: int) -> str | None:
    row = conn.execute(
        "SELECT pinyin, radicals, strokes, explanation FROM words WHERE word=?",
        (q,),
    ).fetchone()
    if not row:
        return None
    pinyin, radicals, strokes, expl = row
    bits = []
    if pinyin:
        bits.append(f"读音 {pinyin}")
    if radicals:
        bits.append(f"部首 {radicals}")
    if strokes:
        bits.append(f"{strokes} 画")
    head = f"【{q}】" + ("｜".join(bits) if bits else "")
    body = _trim(expl, limit)
    return f"{head}\n{body}" if body else head


def _one(conn: sqlite3.Connection, q: str, limit: int = 220) -> str:
    if len(q) == 1:
        got = _char(conn, q, limit)
        if got:
            return got

    row = conn.execute("SELECT explanation FROM ciyu WHERE word=?", (q,)).fetchone()
    if row:
        return f"【{q}】{_trim(row[0], limit)}"

    row = conn.execute(
        "SELECT pinyin, explanation, example FROM idioms WHERE word=?", (q,)
    ).fetchone()
    if row:
        pinyin, expl, example = row
        head = f"【{q}】" + (f"（{pinyin}）" if pinyin else "")
        parts = [head, _trim(expl, limit)]
        if example and example.strip() not in ("无", "—", "-", "()"):
            parts.append(f"例：{_trim(example, 90)}")
        return "\n".join(p for p in parts if p)

    row = conn.execute("SELECT answer FROM xiehouyu WHERE riddle=?", (q,)).fetchone()
    if row:
        return f"歇后语「{q}」——{_trim(row[0], 90)}"

    guesses: list[str] = []
    for table, label in (("idioms", "成语"), ("ciyu", "词")):
        for (w,) in conn.execute(
            f"SELECT word FROM {table} WHERE word LIKE ? LIMIT 5", (f"%{q}%",)
        ).fetchall():
            guesses.append(f"{w}（{label}）")
        if len(guesses) >= 6:
            break
    if guesses:
        return f"没查到「{q}」。相近的有：{'、'.join(guesses[:6])}"

    if len(q) >= 2:
        pieces = [_char(conn, ch, 110) for ch in q[:4]]
        joined = "\n".join(p for p in pieces if p)
        if joined:
            return f"「{q}」整条没查到，拆开看：\n{joined}"

    return f"没查到「{q}」。可能是生僻写法，或者打错字了。"


def lookup(query: str, db=None, limit: int = 5) -> str:
    """查一个或多个字/词/成语/歇后语，返回给人看的短文字。"""
    q = str(query or "").strip()
    if not q:
        return "要查什么？给我一个字或者词。"
    items = [x for x in _SPLIT.split(q) if x][: max(1, int(limit))]
    conn = _connect(db or DEFAULT_DB)
    try:
        return "\n\n".join(_one(conn, item) for item in items)
    finally:
        conn.close()


def read_aloud(text: str, db=None, limit: int = 40) -> str:
    """给一段文字里每个字标上读音，认不出的字原样留着。"""
    body = re.sub(r"\s+", "", str(text or ""))[: max(1, int(limit))]
    if not body:
        return "要注音的文字呢？"
    conn = _connect(db or DEFAULT_DB)
    try:
        out = []
        for ch in body:
            row = conn.execute("SELECT pinyin FROM words WHERE word=?", (ch,)).fetchone()
            py = (row[0] or "").split("，")[0].strip() if row else ""
            out.append(f"{ch}（{py}）" if py else ch)
        return "".join(out)
    finally:
        conn.close()


# ── 反向查：知道怎么说、想不起怎么写 ──────────────────────────────

_PINYINISH = re.compile(r"^[A-Za-z\u00c0-\u024f\u0250-\u02af0-9\s'’]+$")

# 反查用的全表索引：按 (库路径, 修改时间) 缓存，查过的不用每次重扫 14000 字 + 30000 成语。
_INDEX_CACHE: dict[tuple[str, float], tuple[list, dict]] = {}


def _pinyin_index(db):
    """返回 (成语列表, 按读音分组的字表)；字表已按常用程度排好。"""
    path = Path(db)
    key = (str(path), path.stat().st_mtime)
    got = _INDEX_CACHE.get(key)
    if got is not None:
        return got
    conn = _connect(path)
    try:
        idioms_raw = conn.execute("SELECT word, pinyin, explanation FROM idioms").fetchall()
        chars = conn.execute("SELECT word, pinyin, strokes FROM words").fetchall()
        freq = dict(conn.execute("SELECT word, n FROM charfreq"))
    finally:
        conn.close()
    idioms = [(w, py, ex, toneless(py or "")) for w, py, ex in idioms_raw]
    by_py: dict[str, list] = {}
    for w, py, st in chars:
        k = toneless(py or "")
        if k:
            by_py.setdefault(k, []).append((w, int(st) if str(st).isdigit() else 99))
    for lst in by_py.values():
        lst.sort(key=lambda t: (-freq.get(t[0], 0), t[1]))
    if len(_INDEX_CACHE) >= 4:
        _INDEX_CACHE.clear()
    _INDEX_CACHE[key] = (idioms, by_py)
    return _INDEX_CACHE[key]


def _char_brief(row, limit: int = 46) -> str:
    w, py, rad, st, expl = row
    info = f"{w} {py}".strip()
    extra = "｜".join(x for x in (rad, f"{st}画" if st else "") if x)
    if extra:
        info += f"（{extra}）"
    brief = _trim(expl, limit)
    return f"{info}：{brief}" if brief else info


def find_word(query: str, db=None, limit: int = 8) -> str:
    """知道读音（或大概意思）但想不起是哪个字时用：按拼音或释义反查。"""
    q = str(query or "").strip().strip('"“”\'‘’').strip()
    if not q:
        return "想找什么字？给我拼音，或者一句大概的意思。"

    db_path = db or DEFAULT_DB
    conn = _connect(db_path)
    try:
        if _PINYINISH.match(q) and toneless(q):
            syllables = [toneless(p) for p in re.split(r"[\s'’]+", q) if toneless(p)]
            flat = "".join(syllables)
            idioms, by_py = _pinyin_index(db_path)

            # 1) 整串拼音正好是某条成语的读音（或是它开头）
            exact = [r for r in idioms if r[3] == flat][:5]
            if exact:
                out = [f"读音是「{q}」的成语："]
                out += [f"{w}（{py}）：{_trim(ex, 50)}" for w, py, ex, _ in exact]
                return "\n".join(out)
            if len(syllables) >= 2 and len(flat) >= 4:
                prefixed = [r for r in idioms if r[3].startswith(flat)][:4]
                if prefixed:
                    out = [f"以「{q}」开头的成语："]
                    out += [f"{w}（{py}）：{_trim(ex, 46)}" for w, py, ex, _ in prefixed]
                    return "\n".join(out)

            lines = [f"读音「{q}」可能是这些字（按常用程度排，最多十四个）："]
            found = False
            for syl in syllables[:4]:
                cands = by_py.get(syl, [])[:14]
                if not cands:
                    continue
                found = True
                lines.append(f"  {syl}：" + " ".join(w for w, _ in cands))
            if found:
                lines.append("哪个像就发给我，我给你解释和用法。")
                return "\n".join(lines)
            return f"没有读音是「{q}」的字。"

        # 3) 中文：按释义关键词找字 / 找词
        rows = conn.execute(
            "SELECT word, pinyin, radicals, strokes, explanation FROM words WHERE explanation LIKE ? LIMIT ?",
            (f"%{q}%", max(1, int(limit))),
        ).fetchall()
        if rows:
            rows.sort(key=lambda r: (0 if r[0] in q else 1, _rank(r[0])))
            return f"释义里提到「{q}」的字：\n" + "\n".join(_char_brief(r, 60) for r in rows[:6])

        rows = conn.execute(
            "SELECT word, explanation FROM ciyu WHERE explanation LIKE ? LIMIT ?",
            (f"%{q}%", max(1, int(limit))),
        ).fetchall()
        if rows:
            return f"释义里提到「{q}」的词：\n" + "\n".join(f"{w}：{_trim(ex, 60)}" for w, ex in rows[:6])

        return f"按「{q}」没找到对应的字或词。"
    finally:
        conn.close()


def stats(db=None) -> dict:
    conn = _connect(db or DEFAULT_DB)
    try:
        return {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("words", "ciyu", "idioms", "xiehouyu")
        }
    finally:
        conn.close()
