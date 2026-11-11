"""把 chinese-xinhua 的四个 JSON 灌进 SQLite。

用法：
    python scripts/build_db.py                         # ./data/*.json -> ./data/dict.db
    python scripts/build_db.py --src D:\dict --out D:\dict\dict.db

产物大小约 60 MB（VACUUM 后）。跑一次大约 40 秒，内存峰值 ~1.5 GB。
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

SCHEMA = """
DROP TABLE IF EXISTS words;
DROP TABLE IF EXISTS ciyu;
DROP TABLE IF EXISTS idioms;
DROP TABLE IF EXISTS xiehouyu;

CREATE TABLE words (
  word TEXT PRIMARY KEY,
  oldword TEXT,
  strokes TEXT,
  pinyin TEXT,
  radicals TEXT,
  explanation TEXT,
  more TEXT
);
CREATE TABLE ciyu (
  word TEXT PRIMARY KEY,
  explanation TEXT
);
CREATE TABLE idioms (
  word TEXT PRIMARY KEY,
  pinyin TEXT,
  explanation TEXT,
  example TEXT
);
CREATE TABLE xiehouyu (
  riddle TEXT PRIMARY KEY,
  answer TEXT
);
CREATE INDEX idx_ciyu_word ON ciyu(word);
CREATE INDEX idx_idioms_word ON idioms(word);
"""


def clean(s) -> str:
    if not s:
        return ""
    s = str(s).replace("\r", "\n")
    s = re.sub(r"[ \t\u3000]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def load_json(src: Path, name: str):
    p = src / f"{name}.json"
    t = time.time()
    data = json.loads(p.read_text(encoding="utf-8"))
    print(f"{name}: {len(data)} 条, 读取 {time.time() - t:.1f}s", flush=True)
    return data


def main() -> int:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(here / "data"), help="四个 json 所在目录")
    ap.add_argument("--out", default=str(here / "data" / "dict.db"), help="输出的 sqlite 路径")
    args = ap.parse_args()

    src, db = Path(args.src), Path(args.out)
    for n in ("word", "ci", "idiom", "xiehouyu"):
        if not (src / f"{n}.json").exists():
            print(f"缺少 {src / (n + '.json')}，先跑 fetch_data.py")
            return 1
    db.parent.mkdir(parents=True, exist_ok=True)
    if db.exists():
        db.unlink()

    conn = sqlite3.connect(db)
    conn.executescript(SCHEMA)

    words = load_json(src, "word")
    conn.executemany(
        "INSERT OR REPLACE INTO words VALUES (?,?,?,?,?,?,?)",
        [
            (
                clean(w.get("word")),
                clean(w.get("oldword")),
                clean(w.get("strokes")),
                clean(w.get("pinyin")),
                clean(w.get("radicals")),
                clean(w.get("explanation")),
                clean(w.get("more")),
            )
            for w in words
            if w.get("word")
        ],
    )
    conn.commit()
    del words

    ci = load_json(src, "ci")
    conn.executemany(
        "INSERT OR REPLACE INTO ciyu VALUES (?,?)",
        [(clean(c.get("ci")), clean(c.get("explanation"))) for c in ci if c.get("ci")],
    )
    conn.commit()
    del ci

    idioms = load_json(src, "idiom")
    conn.executemany(
        "INSERT OR REPLACE INTO idioms VALUES (?,?,?,?)",
        [
            (
                clean(i.get("word")),
                clean(i.get("pinyin")),
                clean(i.get("explanation")),
                clean(i.get("example")),
            )
            for i in idioms
            if i.get("word")
        ],
    )
    conn.commit()
    del idioms

    xhy = load_json(src, "xiehouyu")
    conn.executemany(
        "INSERT OR REPLACE INTO xiehouyu VALUES (?,?)",
        [(clean(x.get("riddle")), clean(x.get("answer"))) for x in xhy if x.get("riddle")],
    )
    conn.commit()
    del xhy

    conn.execute("VACUUM")
    conn.close()
    print(f"OK {db} {db.stat().st_size / 1048576:.1f} MB", flush=True)

    conn = sqlite3.connect(db)
    for t in ("words", "ciyu", "idioms", "xiehouyu"):
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t}: {n}")
    row = conn.execute("SELECT pinyin, strokes, radicals FROM words WHERE word='龘'").fetchone()
    print("  查 龘:", row)
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
