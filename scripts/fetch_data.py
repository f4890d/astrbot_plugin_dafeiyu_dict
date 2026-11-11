"""下载 chinese-xinhua 的四个 JSON 到 data/ 目录。

用法：
    python scripts/fetch_data.py            # 默认下到 ./data
    python scripts/fetch_data.py --dir D:\dict

国内直连 raw.githubusercontent.com 经常超时，脚本会依次尝试：
  1. gh-proxy 镜像（默认 https://gh.dpik.top/）
  2. 直连 GitHub
任一成功就继续下一个文件；四个都拿到才算成功。
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/{name}.json"
MIRRORS = ["https://gh.dpik.top/" + RAW, "https://ghproxy.net/" + RAW, RAW]
FILES = ["word", "ci", "idiom", "xiehouyu"]
UA = {"User-Agent": "Mozilla/5.0 (astrbot-plugin-dict data fetcher)"}


def fetch(name: str, out: Path) -> bool:
    target = out / f"{name}.json"
    if target.exists() and target.stat().st_size > 1024:
        print(f"[skip] {target.name} 已存在（{target.stat().st_size / 1048576:.1f} MB）")
        return True
    for url in MIRRORS:
        try:
            print(f"[get ] {url.split('/')[2]} -> {target.name}", flush=True)
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if len(data) < 1024:
                print("       返回太小，换下一个源")
                continue
            target.write_bytes(data)
            print(f"[ok  ] {target.name} {len(data) / 1048576:.1f} MB")
            return True
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"       失败：{e}")
    print(f"[fail] {name} 四个源都没拿到")
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="下载 chinese-xinhua 数据")
    ap.add_argument("--dir", default=str(Path(__file__).resolve().parent.parent / "data"))
    args = ap.parse_args()
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    ok = all(fetch(n, out) for n in FILES)
    print("完成" if ok else "有文件没下来，重跑一遍或手动下载")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
