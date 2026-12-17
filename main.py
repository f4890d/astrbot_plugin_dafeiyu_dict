"""给小鲸鱼一本字典。

她会遇到不认识的字——读消息时卡住、写东西时拿不准读音、听到一个词想确认意思。
以前只能猜，猜错了就是一句错话。

这个插件给她三个工具：
- lookup_word：查字 / 查词 / 查成语 / 查歇后语（一次最多 5 个）
- read_aloud：把一段短文字逐字标上读音
- find_word：知道怎么说、想不起怎么写时反查——给拼音或一句大概的意思，出候选字

数据全在本地 SQLite（chinese-xinhua，14,810 字 / 264,374 词 / 30,895 成语 / 14,031 歇后语），
不联网、不花钱、不调模型。
"""

from __future__ import annotations

import os
import sys

from astrbot import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star
from astrbot.core.config.astrbot_config import AstrBotConfig

try:  # 正常按包导入
    from .lookup import DEFAULT_DB, find_word, lookup, read_aloud, stats
except ImportError:  # 某些加载方式下没有包上下文
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from lookup import DEFAULT_DB, find_word, lookup, read_aloud, stats  # type: ignore


class DafeiyuDict(Star):
    """她的字典。"""

    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.conf = config or {}
        self.db = str(self.conf.get("db_path") or DEFAULT_DB).strip() or str(DEFAULT_DB)
        # 给工具输出设个上限：这些东西是塞进上下文的，不是给人看的词典页。
        # 一条回复里塞两三千字，等于白烧一半前缀缓存。
        try:
            self.max_chars = max(200, min(4000, int(self.conf.get("max_chars") or 900)))
        except (TypeError, ValueError):
            self.max_chars = 900

    def _clip(self, text: str) -> str:
        text = str(text or "")
        if len(text) <= self.max_chars:
            return text
        return text[: self.max_chars].rstrip() + "\n……（后面还长，先看这些）"

    # ── 工具 ──────────────────────────────────────────────────────────
    @filter.llm_tool(name="lookup_word")
    async def lookup_word(self, event: AstrMessageEvent, word: str) -> str:
        """查字、查词、查成语、查歇后语。遇到不认识的字、拿不准读音的字、没把握的成语或词，
        先查一下再说话，别猜。也可以一次查几个，用空格或逗号隔开（最多 5 个）。

        Args:
            word(string): 要查的内容，比如「氤氲」「耄耋」「沆瀣一气」，多个用空格隔开
        """
        try:
            return self._clip(lookup(word, db=self.db))
        except FileNotFoundError as e:
            logger.error(f"[字典] {e}")
            return "字典文件不见了，我查不了，跟主人说一声。"
        except Exception as e:  # noqa: BLE001
            logger.error(f"[字典] 查词出错: {type(e).__name__}: {str(e)[:80]}")
            return "查的时候出了点问题，这次没查到。换个写法再试一次，或者直接跟主人说。"

    @filter.llm_tool(name="read_aloud")
    async def read_aloud_tool(self, event: AstrMessageEvent, text: str) -> str:
        """给一段短的文字逐字标上读音，用来确认一句话里那些生僻字怎么念。别拿它念整篇文章，一次最多 40 个字。

        Args:
            text(string): 要注音的文字，比如「耄耋之年，沆瀣一气」
        """
        try:
            return self._clip(read_aloud(text, db=self.db))
        except FileNotFoundError as e:
            logger.error(f"[字典] {e}")
            return "字典文件不见了，我查不了，跟主人说一声。"
        except Exception as e:  # noqa: BLE001
            logger.error(f"[字典] 注音出错: {type(e).__name__}: {str(e)[:80]}")
            return "注音这次没成，可能是字太生。你把那几句发我，我按单个字慢慢标。"

    @filter.llm_tool(name="find_word")
    async def find_word_tool(self, event: AstrMessageEvent, query: str) -> str:
        """知道怎么说、却想不起是哪个字的时候用。写东西卡住、脑子里有个音但写不出来、
        或者只记得大概意思（比如「形容水面辽阔」），都可以用这个反查候选字。
        给拼音就按读音找字，给中文就按释义找字。

        Args:
            query(string): 拼音（可以不带声调，多音节用空格隔开，比如「mao die」）或者一句大概的意思
        """
        try:
            return self._clip(find_word(query, db=self.db))
        except FileNotFoundError as e:
            logger.error(f"[字典] {e}")
            return "字典文件不见了，我查不了，跟主人说一声。"
        except Exception as e:  # noqa: BLE001
            logger.error(f"[字典] 反查出错: {type(e).__name__}: {str(e)[:80]}")
            return "反查这次没出结果。你把读音或意思再换个说法给我，我再试。"

    async def terminate(self):
        """插件卸载时调用。这里没有需要清理的东西。"""
        try:
            s = stats(self.db)
            logger.info(f"[字典] 卸载，库里 {s}")
        except Exception:  # noqa: BLE001
            pass
