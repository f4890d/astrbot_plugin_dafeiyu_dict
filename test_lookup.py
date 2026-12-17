# -*- coding: utf-8 -*-
"""dict 插件自测：只依赖标准库；查库的用例在找不到 dict.db 时自动跳过。"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lookup import DEFAULT_DB, find_word, lookup, read_aloud, toneless  # noqa: E402

FAILED = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + f"{name}: {got!r}" + ("" if ok else f" != {want!r}"))
    if not ok:
        FAILED.append(name)


def contains(name, text, needle):
    ok = needle in text
    print(("  ok   " if ok else "  FAIL ") + f"{name}: {needle!r} {'在' if ok else '不在'}结果里")
    if not ok:
        FAILED.append(name)


def main():
    print("== 拼音归一 ==")
    check("带声调", toneless("hàng xiè"), "hangxie")
    check("IPA ɡ", toneless("hànɡ xiè"), "hangxie")
    check("数字调", toneless("hang4 xie4"), "hangxie")
    check("ü", toneless("lǜ"), "lu")
    check("v 当 ü", toneless("lv"), "lu")
    check("大写", toneless("Mào Dié"), "maodie")

    db = Path(os.environ.get("DAFEIYU_DICT_DB") or DEFAULT_DB)
    if not db.exists():
        print(f"跳过查库用例：{db} 不存在")
    else:
        print("== find_word ==")
        contains("IPA ɡ 查成语", find_word("hànɡ xiè", db=db), "沆瀣一气")
        contains("带引号", find_word('"mào dié"', db=db), "耄")
        contains("v 当 ü", find_word("lv", db=db), "lu：")
        first = find_word("氤氲", db=db).splitlines()[1] if len(find_word("氤氲", db=db).splitlines()) > 1 else ""
        contains("释义里自己的字排前面", first, "氤")
        find_word("mao die", db=db)
        t0 = time.perf_counter()
        find_word("mao die", db=db)
        print(f"  缓存后第二次用时 {time.perf_counter() - t0:.2f} 秒")

        print("== lookup / read_aloud ==")
        contains("查词", lookup("耄耋", db=db), "耄耋")
        contains("注音", read_aloud("耄耋", db=db), "mào")

    print()
    if FAILED:
        print("FAILED:", FAILED)
        sys.exit(1)
    print("ALL OK")


if __name__ == "__main__":
    main()
