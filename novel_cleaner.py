# -*- coding: utf-8 -*-
"""
小说工具箱（本地版）  v3.0
------------------------------------------------------------------
三个功能，全部本地运行，不联网、不要账号、不限大小：
  ① 清理广告 / 乱码   —— 去推广水印、网址、乱码、重复段落、整理章节与空行
  ② 找出重复文件      —— 按字节或（清理广告后的）正文找完全相同的文件
  ③ 对比小说版本      —— 同一本书的多个版本比字数/章数/末章/时间，留下最新最全的

v3 变化：版本对比只分析“真有多版本”的书、用轻量统计代替全文清理（快很多）、
        全程有进度和取消按钮、界面改成扁平卡片风格。

安全原则：先预览，再手动确认；删除默认只是“移到备份文件夹”，随时能搬回来。

命令行：
  python novel_cleaner.py                                    # 界面
  python novel_cleaner.py --cli "文件夹" [--out "输出目录"]    # 清理广告
  python novel_cleaner.py --dupscan "文件夹"                  # 只看重复文件
  python novel_cleaner.py --verscan "文件夹"                  # 只看版本对比
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field

APP_TITLE = "小说工具箱"
VERSION = "3.1"

COLORS = {
    "bg": "#f4f5f7",
    "card": "#ffffff",
    "text": "#1d2129",
    "muted": "#86909c",
    "border": "#e5e8ef",
    "accent": "#2f6bff",
    "accent_dark": "#1f52d6",
    "soft": "#eef3ff",
    "ok": "#0e7a54",
    "bad": "#c0392b",
    "head": "#fafbfc",
}

# ================================================================ 清理规则

DEFAULT_AD_WORDS = [
    "请记住本站", "记住本站", "本站域名", "本站地址", "一秒记住", "更新最快",
    "最快更新", "无弹窗", "免费阅读", "全文阅读", "手机版阅读", "手机用户请",
    "加入书签", "加入书架", "投推荐票", "求月票", "求收藏", "求订阅", "求推荐票",
    "点击收藏", "方便下次阅读", "百度搜索", "搜索关键词", "笔趣阁", "顶点小说",
    "uu看书", "新笔趣阁", "全本小说", "TXT下载", "txt下载", "手打", "转载",
    "本书由", "更多精彩", "请点击下一页", "本章未完", "内容加载中", "章节错误",
    "微信公众号", "微信搜索", "QQ群", "书友群", "天才一秒", "章节内容慢",
    "正在手打中", "如果被浏览器", "广告", "小说网", "文学网", "首发",
    "手机阅读", "阅读网址", "书友们", "推荐一本", "喜欢这本书",
]

AD_LINE_MAX = 80

URL_RE = re.compile(
    r"(https?://|www\.|[A-Za-z0-9][A-Za-z0-9\-]*\.(?:com|net|org|cc|cn|me|info|xyz|top|vip|la|tv|biz|co)\b)",
    re.I,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
SYMBOL_LINE_RE = re.compile(
    r"^[\s\-=_*~#·.。—─━※★☆◆◇■□▲△○●◎@#$%^&+|\\/<>\[\]{}()（）【】「」『』…、,，;；:：!！?？\"'“”‘’]{2,}$"
)
CHAPTER_RE = re.compile(
    r"^\s*第\s*([0-9０-９零一二三四五六七八九十百千万两]{1,9})\s*([章节回卷集部篇])\s*[、.．:：\-—]?\s*(.*)$"
)
# 番外 / 外传 / 尾声 这类附加内容：不算章数，但能说明这本书更全
EXTRA_RE = re.compile(r"^(?:番外|外传|番外篇|尾声|后记|附记|完本感言|作者的话|全文完|终章\s*[、.．:：]?\s*番外)")
# 模板水印：出现在正文里只剥掉这几个字，不当正文计字
TEMPLATE_RE = re.compile(
    r"(本书由|本书来自|本文件来自|本站域名|更多精彩|更多小说|请记住|最新章节|手机阅读|免费阅读|"
    r"全文阅读|txt下载|TXT下载|无弹窗|uu看书|UU看书|笔趣阁|顶点小说|新笔趣阁|首发|转载|"
    r"正在手打中|章节内容慢|天才一秒|一秒记住|最新网址|备用网址|小说网|文学网|阅读网)"
)
# 净字数容差：相对 3%，同时封顶，短文件用更小的绝对阈值
TOL_REL = 0.03
TOL_ABS = 3000        # 长文：3% 与 3000 取小
TOL_ABS_SMALL = 60    # 短文（净字数 < 2000）：绝对差最多 60 字才算“差不多”
GARBLE_RE = re.compile(r"[\ufffd\u0000-\u0008\u000b\u000c\u000e-\u001f]")
CJK_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff])[ \t\u3000]+(?=[\u4e00-\u9fff])")
PAGINATION_RE = re.compile(
    r"(本章未完[，,]?\s*请?点击下一页.*$"
    r"|请?点击下一页继续阅读.*$"
    r"|（本章完）\s*$"
    r"|\(本章完\)\s*$)"
)
BRACKET_RE = re.compile(r"（[^）]{0,60}）|\([^)]{0,60}\)|【[^】]{0,60}】|\[[^\]]{0,60}\]")
TAIL_ASK_RE = re.compile(r"[，,、\s　]*(?:求[^，,、\s　]{0,6}){1,4}\s*$")

ENC_TRY = ("utf-8", "gb18030")

_AD_RE_CACHE = {}


class Cancelled(Exception):
    """用户点了取消。"""


@dataclass
class Options:
    drop_ad_lines: bool = True
    drop_url_lines: bool = True
    drop_symbol_lines: bool = True
    strip_pagination: bool = True
    remove_garble: bool = True
    strip_spaces: bool = True
    remove_cjk_spaces: bool = False
    fix_chapter_titles: bool = True
    dedup_paragraphs: bool = False
    remove_all_blank: bool = False
    keep_original_encoding: bool = False
    ad_words: list = field(default_factory=lambda: list(DEFAULT_AD_WORDS))

    def to_dict(self):
        d = self.__dict__.copy()
        d["ad_words"] = list(self.ad_words)
        return d

    @classmethod
    def from_dict(cls, d):
        opt = cls()
        for k, v in (d or {}).items():
            if hasattr(opt, k):
                setattr(opt, k, v)
        return opt


# ================================================================ 通用工具


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def human_time(ts: float) -> str:
    try:
        ts = float(ts)
        if ts <= 0 or ts > 253402300799:  # 0 或 9999 年之后都当异常
            return "—"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    except Exception:
        return "—"


def detect_and_decode(raw: bytes):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace"), "utf-8-sig"
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    for enc in ENC_TRY:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("gb18030", errors="replace"), "gb18030"


def read_text(path: str):
    with open(path, "rb") as f:
        return detect_and_decode(f.read())


def file_hash(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def ad_re(words):
    """把所有广告词合成一个正则，比逐个 in 判断快一个数量级。"""
    key = tuple(words)
    if key in _AD_RE_CACHE:
        return _AD_RE_CACHE[key]
    items = sorted({w for w in words if w}, key=len, reverse=True)
    r = re.compile("|".join(re.escape(w) for w in items)) if items else None
    if len(_AD_RE_CACHE) > 8:
        _AD_RE_CACHE.clear()
    _AD_RE_CACHE[key] = r
    return r


def is_junk(s: str, rx) -> bool:
    """整行是广告/网址/纯符号 → 视为垃圾行（快速统计用，不做全文清理）。"""
    n = len(s)
    if rx is not None and n <= AD_LINE_MAX and rx.search(s):
        return True
    if n <= 200 and ("." in s or "@" in s or "://" in s):
        if URL_RE.search(s) or EMAIL_RE.search(s):
            return True
    if n <= 40 and SYMBOL_LINE_RE.match(s):
        return True
    return False


def tolerance(net_max: int) -> int:
    """净字数差在这个范围内就算“差不多”，交给超集/结构证据判断。"""
    rel = max(1, int(round(net_max * TOL_REL)))
    cap = TOL_ABS if net_max >= 2000 else TOL_ABS_SMALL
    return min(rel, cap)


def count_alnum(s: str) -> int:
    """Unicode 里的字母/数字/汉字个数——用来判断两行是不是“同一句内容”。"""
    return sum(1 for ch in s if ch.isalnum())


def count_chars(s: str) -> int:
    """净字数口径：去掉空白后的字符数（含标点）。

    不用“只数字母汉字”，因为对话、诗歌这类标点密集的内容会被算少一大截，
    两本书的标点密度不同就会误判谁更全。
    """
    return sum(1 for ch in s if not ch.isspace())


# 拼音／拉丁化版本的识别线：字母太多、汉字太少。第一次只用来“请用户自己看”，不自动删。
PINYIN_LATIN = 0.35
PINYIN_HAN_MAX = 0.50
NORMAL_HAN = 0.85


def count_han_latin(s: str):
    """返回（汉字数，字母数）。拼音带调号（ā ǔ ǚ）也算字母。"""
    han = lat = 0
    for ch in s:
        o = ord(ch)
        if 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF:
            han += 1
        elif ch.isalpha():
            lat += 1
    return han, lat


def line_net(s: str, rx):
    """单行的净字数：行内广告只剥掉片段，剩下的正文照常计字。

    返回 (净字数, 是否噪声行)。
    """
    t = URL_RE.sub("", s)
    t = EMAIL_RE.sub("", t)
    if rx is not None:
        t = rx.sub("", t)
    t = TEMPLATE_RE.sub("", t)
    if SYMBOL_LINE_RE.match(s) or (t and count_alnum(t) == 0):
        return 0, True  # 纯符号/分隔线/一串标点，不算正文
    n = count_chars(t)
    if n == 0:
        return 0, True
    if len(s) <= AD_LINE_MAX and rx is not None and rx.search(s) and count_alnum(t) <= 12:
        return 0, True  # 整行基本就是一句广告
    if len(s) <= 200 and URL_RE.search(s) and count_alnum(t) <= 12:
        return 0, True
    return n, False


def line_key(s: str) -> str:
    """只保留字母数字汉字，用来判断两行是不是同一行内容。"""
    return "".join(ch for ch in s.lower() if ch.isalnum())


def body_line_set(text: str, rx):
    """正文行集合（每行内容长度 >= 8 才收），用来判断 A 是否包含 B 的全部正文。"""
    out = set()
    for raw in text.split("\n"):
        s = raw.strip(" \t\u3000\u00a0")
        if not s:
            continue
        if s[0] == "第" and CHAPTER_RE.match(s):
            continue
        n, noise = line_net(s, rx)
        if noise or n < 8:
            continue
        k = line_key(s)
        if len(k) >= 8:
            out.add(k)
    return out


def collect_files(paths, exts=(".txt",), recursive=True, on_step=None):
    files = []
    reported = 0
    for p in paths:
        if os.path.isdir(p):
            if recursive:
                for root, dirs, names in os.walk(p):
                    dirs[:] = [d for d in dirs
                               if not d.startswith("重复文件备份") and d != "清理结果"]
                    for n in names:
                        if exts is None or n.lower().endswith(tuple(exts)):
                            files.append(os.path.join(root, n))
                    if on_step and len(files) - reported >= 1000:
                        reported = len(files)
                        on_step(len(files))
            else:
                for n in os.listdir(p):
                    fp = os.path.join(p, n)
                    if os.path.isfile(fp) and (exts is None or n.lower().endswith(tuple(exts))):
                        files.append(fp)
        elif os.path.isfile(p):
            files.append(p)
    seen, out = set(), []
    for f in files:
        k = os.path.normcase(os.path.abspath(f))
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


# ================================================================ ① 清理


def clean_chapter_title(title: str) -> str:
    title = BRACKET_RE.sub("", title)
    title = TAIL_ASK_RE.sub("", title)
    return title.strip(" 　、.．:：-—_·")


def format_chapter(line: str) -> str:
    m = CHAPTER_RE.match(line)
    if not m:
        return line
    num, unit, title = m.group(1), m.group(2), clean_chapter_title(m.group(3))
    num = num.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    return f"第{num}{unit} {title}" if title else f"第{num}{unit}"


def clean_text(text: str, opt: Options):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")

    ad_words = [w.strip() for w in opt.ad_words if w and w.strip()]
    rx = ad_re(ad_words) if opt.drop_ad_lines else None

    stats = {
        "lines_in": len(lines),
        "chars_in": sum(len(x) for x in lines),
        "removed_ad": 0,
        "removed_url": 0,
        "removed_symbol": 0,
        "removed_dup": 0,
        "samples": [],
    }

    def note(reason: str, content: str):
        stats[reason] += 1
        if len(stats["samples"]) < 30:
            stats["samples"].append(content[:120])

    kept = []
    seen = set()
    strip_spaces = opt.strip_spaces
    remove_garble = opt.remove_garble
    strip_pagination = opt.strip_pagination
    drop_url = opt.drop_url_lines
    drop_ad = opt.drop_ad_lines
    drop_symbol = opt.drop_symbol_lines
    fix_titles = opt.fix_chapter_titles
    cjk_spaces = opt.remove_cjk_spaces
    dedup = opt.dedup_paragraphs

    for raw in lines:
        line = raw.strip(" \t\u3000\u00a0") if strip_spaces else raw
        if not line:
            kept.append("")
            continue

        if remove_garble and ("\ufffd" in line or GARBLE_RE.search(line)):
            line = GARBLE_RE.sub("", line).strip(" \t\u3000")
            if not line:
                continue

        is_chapter = line[0] == "第" and bool(CHAPTER_RE.match(line))
        if is_chapter and fix_titles:
            line = format_chapter(line)

        if strip_pagination and ("本章" in line or "下一页" in line):
            m = PAGINATION_RE.search(line)
            if m:
                line = line[: m.start()].strip(" 　，,【】（）()「」『』-—_")
                if not line:
                    note("removed_ad", m.group(0))
                    continue

        if not is_chapter:
            if drop_url and ("." in line or "@" in line or "://" in line):
                if URL_RE.search(line) or EMAIL_RE.search(line):
                    note("removed_url", line)
                    continue

            if drop_ad and len(line) <= AD_LINE_MAX and rx is not None and rx.search(line):
                note("removed_ad", line)
                continue

            if drop_symbol and len(line) <= 40 and SYMBOL_LINE_RE.match(line):
                note("removed_symbol", line)
                continue

        if cjk_spaces:
            line = CJK_SPACE_RE.sub("", line)

        if dedup and not is_chapter and len(line) >= 15:
            key = re.sub(r"\s+", "", line)
            if key in seen:
                note("removed_dup", line)
                continue
            seen.add(key)

        kept.append(line)

    final = []
    pending_blank = False
    remove_all_blank = opt.remove_all_blank
    for line in kept:
        if line == "":
            if remove_all_blank:
                continue
            if not final or final[-1] == "":
                continue
            final.append("")
            pending_blank = False
            continue

        if fix_titles and line[0] == "第" and CHAPTER_RE.match(line):
            if final and final[-1] != "" and not remove_all_blank:
                final.append("")
            final.append(line)
            pending_blank = not remove_all_blank
            continue

        if pending_blank and final and final[-1] != "":
            final.append("")
        pending_blank = False
        final.append(line)

    while final and final[-1] == "":
        final.pop()

    result = "\n".join(final)
    if result:
        result += "\n"

    stats["chars_out"] = len(result)
    stats["lines_out"] = len(final)
    return result, stats


def clean_file(path: str, out_path: str, opt: Options):
    with open(path, "rb") as f:
        raw = f.read()
    text, enc = detect_and_decode(raw)
    cleaned, stats = clean_text(text, opt)
    stats["encoding"] = enc
    out_enc = enc if (opt.keep_original_encoding and enc != "utf-8-sig") else "utf-8"
    data = cleaned.encode("utf-8") if out_enc == "utf-8" else cleaned.encode(out_enc, errors="replace")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    stats["out_path"] = out_path
    return stats


def build_out_path(src: str, out_dir: str, suffix: str = "") -> str:
    name = os.path.splitext(os.path.basename(src))[0] + (suffix or "") + ".txt"
    if out_dir:
        return os.path.join(out_dir, name)
    return os.path.join(os.path.dirname(src), "清理结果", name)


# ================================================================ ② 重复文件


def content_hash_light(path: str, rx) -> str:
    """只看正文：跳过广告行、网址行、纯符号行和空行，再算指纹。"""
    text, _ = read_text(path)
    h = hashlib.sha1()
    for raw in text.split("\n"):
        s = raw.strip(" \t\u3000\u00a0")
        if not s or is_junk(s, rx):
            continue
        h.update(s.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def scan_duplicates(files, ignore_ads=False, opt=None, on_progress=None, should_cancel=None):
    opt = opt or Options()
    rx = ad_re(opt.ad_words)

    if ignore_ads:
        keep = []
        for f in files:
            try:
                if os.path.getsize(f) > 0:
                    keep.append(f)
            except OSError:
                pass
        by_size = {0: keep}
    else:
        by_size = {}
        for f in files:
            try:
                sz = os.path.getsize(f)
            except OSError:
                continue
            if sz <= 0:  # 空文件内容不算重复，别混进列表里凑数
                continue
            by_size.setdefault(sz, []).append(f)

    total = sum(len(v) for v in by_size.values() if len(v) > 1)
    groups, done = [], 0

    for size, fl in by_size.items():
        if len(fl) < 2:
            continue
        by_hash = {}
        for f in fl:
            if should_cancel and should_cancel():
                raise Cancelled()
            try:
                h = content_hash_light(f, rx) if ignore_ads else file_hash(f)
            except OSError:
                continue
            by_hash.setdefault(h, []).append(f)
            done += 1
            if on_progress:
                on_progress(done, max(total, 1), f)
        for h, g in by_hash.items():
            if len(g) > 1:
                g.sort(key=lambda p: (-os.path.getmtime(p), p))
                groups.append(g)

    groups.sort(key=lambda g: (-os.path.getsize(g[0]) * (len(g) - 1), g[0]))
    return groups


# ================================================================ ③ 版本对比

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def num_to_int(s: str) -> int:
    s = s.strip().translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if s.isdigit():
        return int(s)
    total = section = num = 0
    for ch in s:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
        elif ch == "十":
            section += (num or 1) * 10
            num = 0
        elif ch == "百":
            section += (num or 1) * 100
            num = 0
        elif ch == "千":
            section += (num or 1) * 1000
            num = 0
        elif ch == "万":
            total += (section + num) * 10000
            section = num = 0
    return total + section + num


def novel_metrics(text: str, rx=None):
    """轻量统计：一遍扫描同时算净字数、章数、最大章号、番外篇数、正文重复行占比。

    · chars 是**净字数**：剥掉广告片段、网址、模板水印、纯符号行、空行之后，
      只数字母数字汉字；行内广告只剥片段，不会整行丢掉正文。
    · last_num 取全文出现过的**最大**章号（番外常从「第1章」重新编号），
      但它只是“声明”，不参与主排序，只当提示。
    · dup_ratio 是正文重复行占比：只用来打低置信标记，不扣净字数。
    """
    chars = 0
    uniq_chars = 0
    chapters = 0
    last_num = 0
    last_title = ""
    extra = 0
    han_total = 0
    lat_total = 0
    seen = set()
    for raw in text.split("\n"):
        s = raw.strip(" \t\u3000\u00a0")
        if not s:
            continue
        m = CHAPTER_RE.match(s) if s[0] == "第" else None
        if m:
            chapters += 1
            n = num_to_int(m.group(1))
            if 0 < n <= 5000 and n > last_num:  # 5000 以上基本是广告里混进来的假章号
                last_num = n
                last_title = s[:40]
            continue
        if len(s) <= 40 and EXTRA_RE.match(s):
            extra += 1
            continue
        n, noise = line_net(s, rx)
        if noise or n == 0:
            continue
        chars += n
        h, l = count_han_latin(s)
        han_total += h
        lat_total += l
        k = line_key(s)
        if len(k) >= 8:
            if k in seen:
                continue
            seen.add(k)
            uniq_chars += n
        else:
            uniq_chars += n
    dup_ratio = (1 - uniq_chars / chars) if chars else 0.0
    han_ratio = (han_total / chars) if chars else 0.0
    latin_ratio = (lat_total / chars) if chars else 0.0
    return {"chars": chars, "chapters": chapters, "last_num": last_num,
            "last_title": last_title, "extra": extra, "dup_ratio": round(dup_ratio, 4),
            "han_ratio": round(han_ratio, 4), "latin_ratio": round(latin_ratio, 4)}


VERSION_NOISE = re.compile(
    r"(全本|完结|精校|校对|无错版|错字修正|最新|完整版|典藏|珍藏|修正版|txt|TXT|下载|合集|"
    r"最新章节|全文阅读|免费阅读|完本|未删节|无删减|合集版|上下册|上部|下部|完结版|"
    r"新版|旧版|老版|更新版|修订版|修订|精修版|加强版|加长版|最终版)"
)
NAME_NOISE = re.compile(r"(副本|复制|复件|备份|copy|COPY|\(1\)|（1）| - )")


AUTHOR_RE = re.compile(
    r"(?:作\s*者|作\s*家)\s*[:：\s]*([^\)）\]】\-_|/\\\s]{1,24})"
    r"|(?:著\s*者|著)\s*[:：]\s*([^\)）\]】\-_|/\\\s]{1,24})"
    r"|(?<![A-Za-z])(?:by|BY|By)(?![A-Za-z])\s*[:：\s]*([^\)）\]】\-_|/\\\s]{1,24})"
)


def extract_author(name: str) -> str:
    """从文件名里取作者（作者/作家/著/BY 都认），取不到返回空。
    用来避免“同名不同作者”被并成一组而误删。"""
    s = os.path.splitext(os.path.basename(name))[0]
    m = AUTHOR_RE.search(s)
    if not m:
        return ""
    raw_ = next((g for g in m.groups() if g), "") or ""
    a = re.split(r"[\(（\[【]", raw_)[0]
    a = a.replace("》", "")
    return re.sub(r"[\s_\-—·.。,，、]+", "", a).lower()


def norm_book_name(name: str) -> str:
    s = os.path.splitext(os.path.basename(name))[0].lower()
    s = re.sub(r"^\d{8,}[_\-]?", "", s)
    s = AUTHOR_RE.sub("", s)
    s = s.replace("《", "").replace("》", "")
    s = re.sub(r"[\(（][^\)）]*[\)）]",
               lambda m: "" if (" " in m.group(0) or "\u3000" in m.group(0)) else m.group(0), s)
    s = re.sub(r"[\(（\[【][^\)）\]】]{0,20}[\)）\]】]", "", s)
    s = VERSION_NOISE.sub("", s)
    s = NAME_NOISE.sub("", s)
    s = re.sub(r"[\s_\-—·.。,，、]+", "", s)
    s = re.sub(r"[vV]\d{1,2}$", "", s)
    s = re.sub(r"第[0-9一二三四五六七八九十]{1,3}版$", "", s)
    s = re.sub(r"(版|集|季)$", "", s)
    s = s.strip(")）】]·.。,，、")
    return s or os.path.splitext(os.path.basename(name))[0].lower()


def book_key(path: str):
    """分组键：书名 + 作者。作者不同就不并组，宁可不比也不误删。"""
    return (norm_book_name(path), extract_author(path))


def group_versions(files):
    """把文件按“同一本书”分组，供版本对比使用。

    先按书名聚，再看作者：
    - 作者都能识别且互相不同 → 按作者拆成多组（同名不同作者，绝不并组）
    - 只有一边能识别出作者 → 仍然并组（文件名缺作者是最常见的情况，否则永远比不了）
    - 一个都识别不出 → 并组
    """
    by_name = {}
    for f in files:
        by_name.setdefault(norm_book_name(f), []).append(f)
    groups = []
    for _, fl in by_name.items():
        if len(fl) < 2:
            continue
        authors, unknown = {}, []
        for f in fl:
            a = extract_author(f)
            if a:
                authors.setdefault(a, []).append(f)
            else:
                unknown.append(f)
        if len(authors) >= 2:
            groups.extend(authors.values())
            if unknown:
                groups.append(unknown)  # 认不出作者，也不硬塞给别人
        else:
            groups.append(fl)
    return groups


def name_penalty(path: str) -> int:
    n = os.path.basename(path)
    return 1 if (re.search(r"[\(（\[【]", n) or NAME_NOISE.search(n)) else 0


def build_plan(files):
    """分组 + 只查文件大小（不读内容），返回 ([(path,size)...], 多版本组数, 总字节)。"""
    todo = group_versions(files)
    rows, total = [], 0
    for fl in todo:
        for f in fl:
            try:
                sz = os.path.getsize(f)
            except OSError:
                sz = 0
            rows.append((f, sz))
            total += sz
    return rows, len(todo), total


def plan_versions(files):
    """不读文件内容的预估：返回 (多版本组数, 需要读的文件数, 总字节数)。"""
    rows, n_groups, total = build_plan(files)
    return n_groups, len(rows), total


def scan_versions(files, on_progress=None, should_cancel=None, opt=None,
                  cache=None, on_plan=None, plan=None, deep=False, auto=False):
    """只分析“确实有两个以上版本”的书，其余文件直接跳过——这是变快的核心。

    on_progress(done_bytes, total_bytes, path)：按字节报进度，前端才能算出剩余时间。
    cache: {path: {"size","mtime","m"}}，命中的文件不用再读盘。
    plan: 复用 build_plan() 的结果，避免重复 stat。
    """
    opt = opt or Options()
    rx = ad_re(opt.ad_words)
    cache = cache if cache is not None else {}

    if plan is None:
        plan_rows, n_groups, total = build_plan(files)
    else:
        plan_rows, n_groups, total = plan
    plan = plan_rows
    if on_plan:
        on_plan(n_groups, len(plan), total)

    stats, done, hit = {}, 0, 0
    for f, sz in plan:
        if should_cancel and should_cancel():
            raise Cancelled()
        try:
            st = os.stat(f)
        except OSError:
            done += sz
            continue
        ck = cache.get(f)
        metric = None
        if ck and ck.get("size") == st.st_size and abs(ck.get("mtime", 0.0) - st.st_mtime) < 1.0:
            metric = ck.get("m")
            hit += 1
        if metric is None:
            try:
                text, _ = read_text(f)
            except OSError:
                done += sz
                continue
            metric = novel_metrics(text, rx)
            cache[f] = {"size": st.st_size, "mtime": st.st_mtime, "m": metric}
        stats[f] = {"path": f, "size": st.st_size, "mtime": st.st_mtime, **metric}
        done += sz
        if on_progress:
            on_progress(min(done, total), max(total, 1), f)

    groups = []
    for fl in group_versions([f for f, _ in plan if f in stats]):
        rows = [stats[f] for f in fl]
        if len(rows) < 2:
            continue

        rows.sort(key=lambda r: -r["chars"])
        groups.append(_judge_group(rows, rx, deep=deep, auto=auto))

    groups.sort(key=lambda g: g["rows"][0]["path"])
    return groups


def _avg_per_chapter(r) -> float:
    return r["chars"] / r["chapters"] if r["chapters"] else 0.0


def _hint(r, best) -> str:
    """给结论补一句人话：为什么它会输/为什么拿不准。最多两条，别写成小作文。"""
    bits = []
    if r["chapters"] and best["chapters"]:
        if r["chapters"] > best["chapters"]:
            bits.append(f"多 {r['chapters'] - best['chapters']} 章")
        elif r["chapters"] < best["chapters"]:
            bits.append(f"少 {best['chapters'] - r['chapters']} 章")
    if r.get("extra") and not best.get("extra"):
        bits.append(f"它有番外{r['extra']}篇")
    elif best.get("extra") and not r.get("extra"):
        bits.append("它没有番外")
    ar, ab = _avg_per_chapter(r), _avg_per_chapter(best)
    if ar and ab:
        ratio = ar / ab
        if ratio >= 1.5:
            bits.append(f"每章字数多 {ratio:.1f} 倍（疑似并章/重排）")
        elif ratio <= 0.67:
            bits.append(f"每章字数只有 {ratio:.0%}（疑似删节）")
    if r["last_num"] and best["last_num"] and r["last_num"] != best["last_num"]:
        bits.append(f"章号 {r['last_num']} vs {best['last_num']}")
    if r["chars"] < best["chars"] and r.get("dup_ratio", 0) >= 0.5:
        bits.append(f"正文重复行占 {r['dup_ratio']:.0%}（很可能是水印/凑字数）")
    return "，".join(bits[:2])

def _pin_split(rows):
    """同一组里既有“拼音/拉丁化版”又有正常汉字版时，返回 (拼音版们, 正常版们)。

    只认两头的强特征：字母 ≥35% 且汉字 ≤50% 算拼音版；汉字 ≥85% 算正常版。
    中间地带的（注音混排、夹英文段落）不触发，照旧走自动判定。
    """
    pin = [r for r in rows
           if r.get("latin_ratio", 0) >= PINYIN_LATIN and r.get("han_ratio", 1) <= PINYIN_HAN_MAX]
    norm = [r for r in rows if r.get("han_ratio", 0) >= NORMAL_HAN]
    if pin and norm:
        return pin, norm
    return [], []


# 深度扫描的相似度阈值
SIM_COVER_FULL = 0.95   # 覆盖率 ≥ 95%：正文完整覆盖
SIM_JAC_SIMILAR = 0.60  # 重合度 ≥ 60%：高度相似
SIM_JAC_PARTIAL = 0.30  # 覆盖率/重合度 ≥ 30%：正文部分重叠


def pair_similarity(a_set, b_set):
    """(覆盖率, 重合度)。覆盖率 = 共同行 ÷ 较少那本的行数；重合度 = 共同行 ÷ 两边总行数。"""
    if not a_set or not b_set:
        return 0.0, 0.0
    inter = len(a_set & b_set)
    cover = inter / min(len(a_set), len(b_set))
    jac = inter / len(a_set | b_set)
    return round(cover, 4), round(jac, 4)


def sim_label(cover, jac, equal, superset):
    """给一组两本之间的相似度打一个人看得懂的标签。只作参考，不参与自动删除。"""
    if equal:
        return "完全相同"
    if superset:
        return "完整包含"
    if cover >= SIM_COVER_FULL:
        return "正文完整覆盖"
    if jac >= SIM_JAC_SIMILAR:
        return "高度相似"
    if max(cover, jac) >= SIM_JAC_PARTIAL:
        return "正文部分重叠"
    return "无法确认"


def _judge_group(rows, rx, deep=False, auto=False):
    """决定一组里留哪个、哪些只是“待确认”。

    判定顺序：拼音版并排（交给用户）→ 净字数显著差异 → 超集关系 → 内容完全相同 → 低置信不自动删。
    章号、章数、番外、文件名、时间只写进结论当提示，不单独决定删除。
    deep=True 时额外算覆盖率/重合度并打相似度标签，标签只作参考，不放宽删除规则。
    auto=True 时，低置信组也按净字数留最全，其余直接进可移除（默认 False，保持谨慎）。
    """
    for r in rows:
        r.setdefault("pending", False)
        r.setdefault("keep", False)

    # ⓪ 拼音版 / 正常版并排：这种只能人眼看，程序一个都不动
    pin, _norm = _pin_split(rows)
    if pin:
        for r in rows:
            r["keep"] = False
            r["pending"] = True
            lat = r.get("latin_ratio", 0) * 100
            han = r.get("han_ratio", 0) * 100
            if r in pin:
                r["reason"] = f"疑似拼音版：字母占 {lat:.0f}%、汉字 {han:.0f}% · 两版都留着，你自己看一眼"
            elif r in _norm:
                r["reason"] = f"正常版：汉字占 {han:.0f}% · 两版都留着，你自己看一眼"
            else:
                r["reason"] = "两版都留着，你自己看一眼"
            r["auto_keep"] = False
        rows.sort(key=lambda r: -r.get("han_ratio", 0))
        author = next((extract_author(x["path"]) for x in rows if extract_author(x["path"])), "")
        return {"name": norm_book_name(rows[0]["path"]), "author": author,
                "rows": rows, "low": False, "manual": True}

    top = rows[0]  # 净字数最多的
    tol = tolerance(top["chars"])
    cluster = [r for r in rows if top["chars"] - r["chars"] <= tol]
    rest = [r for r in rows if top["chars"] - r["chars"] > tol]

    # 深度扫描：整组正文行集合先备好，后面算覆盖率/重合度用（不影响自动判定）
    deep_sets = {}
    if deep:
        for r in rows:
            try:
                text, _ = read_text(r["path"])
                deep_sets[r["path"]] = body_line_set(text, rx)
            except OSError:
                deep_sets[r["path"]] = None

    # ① 净字数差超过容差：直接由净字数决定，这是最硬的证据
    for r in rest:
        r["keep"] = False
        r["pending"] = False
        diff = top["chars"] - r["chars"]
        r["reason"] = f"旧版：净字数少 {diff}"
        h = _hint(r, top)
        if h:
            r["reason"] += f"（{h}）"

    low_conf = False
    if len(cluster) == 1:
        w0 = cluster[0]
        w0["keep"] = True
        w0["reason"] = f"最全：净字数 {w0['chars']}"
        if w0["chapters"]:
            w0["reason"] += f" · {w0['chapters']}章 · 末章第{w0['last_num']}章"
        if w0.get("extra"):
            w0["reason"] += f" · 番外{w0['extra']}篇"
    else:
        # ② 净字数在容差内：先看谁包含谁的正文，再看是否完全相同
        sets = {}
        for r in cluster:
            if deep:
                sets[r["path"]] = deep_sets.get(r["path"])
                continue
            try:
                text, _ = read_text(r["path"])
                sets[r["path"]] = body_line_set(text, rx)
            except OSError:
                sets[r["path"]] = None

        ok = [r for r in cluster if sets[r["path"]]]
        winner, why = None, ""
        if len(ok) == len(cluster):
            # 超集：某一本的每一行都能在另一本里找到
            def covers(a, b):
                return sets[a["path"]] is not None and sets[b["path"]] is not None and sets[b["path"]] <= sets[a["path"]]
            for r in ok:
                others = [o for o in ok if o is not r]
                if all(covers(r, o) for o in others) and any(len(sets[r["path"]] - sets[o["path"]]) > 0 for o in others):
                    winner, why = r, "正文覆盖了其他版本的全部内容"
                    break
            if winner is None and all(sets[r["path"]] == sets[cluster[0]["path"]] for r in ok):
                winner = max(ok, key=lambda r: r["mtime"])
                why = "内容完全相同，保留时间较新的那份"

        if winner is not None:
            for r in cluster:
                r["keep"] = r is winner
                r["pending"] = False
                if r is winner:
                    r["reason"] = f"最全：净字数 {r['chars']}，{why}"
                else:
                    diff = winner["chars"] - r["chars"]
                    if diff <= 0:
                        r["reason"] = why
                    else:
                        r["reason"] = f"旧版：净字数少 {diff}，{why}"
                    h = _hint(r, winner)
                    if h:
                        r["reason"] += f"（{h}）"
        else:
            # ③ 没有强证据：低置信，一个都不自动删（auto 模式下按字数放手处理）
            low_conf = True
            best = max(cluster, key=lambda r: (r["chars"], r["mtime"]))
            for r in cluster:
                r["keep"] = r is best
                r["pending"] = not r["keep"]
                pct = (best["chars"] - r["chars"]) / max(best["chars"], 1) * 100
                if r is best:
                    h = _hint(best, max([o for o in cluster if o is not best] or [best],
                                        key=lambda o: o["chars"]))
                    r["reason"] = f"低置信：净字数最多，但与其他版本只差 {pct:.1f}%"
                    if h:
                        r["reason"] += f"（{h}）"
                    r["reason"] += "，按字数保留" if auto else "，没有自动删除其他版本"
                else:
                    h = _hint(r, best)
                    if auto:
                        r["pending"] = False
                        r["reason"] = f"低置信自动：净字数少 {pct:.1f}%，按字数留最全（建议先备份）"
                        if h:
                            r["reason"] += f"（{h}）"
                    else:
                        r["reason"] = f"待确认：净字数差 {pct:.1f}%"
                        if h:
                            r["reason"] += f"（{h}）"
                        r["reason"] += "，未自动删除"

    missing_author = len({extract_author(x["path"]) for x in rows} - {""}) > 0
    for r in rows:
        r["auto_keep"] = r["keep"]
        if missing_author and not extract_author(r["path"]):
            r["reason"] += " · 缺作者"

    # 深度扫描：以净字数最多的那本为参照，给其余版本算覆盖率/重合度和标签
    if deep:
        ref = max(rows, key=lambda r: r["chars"])
        ref_set = deep_sets.get(ref["path"])
        for r in rows:
            if r is ref:
                r["sim_cover"], r["sim_jac"], r["sim_label"] = 1.0, 1.0, "完全相同"
                continue
            rs = deep_sets.get(r["path"])
            if not ref_set or not rs:
                r["sim_label"] = ""
                continue
            cover, jac = pair_similarity(ref_set, rs)
            r["sim_cover"], r["sim_jac"] = cover, jac
            r["sim_label"] = sim_label(cover, jac, ref_set == rs, rs <= ref_set)
    else:
        for r in rows:
            r.setdefault("sim_label", "")

    rows.sort(key=lambda r: (not r["keep"], r["pending"], -r["chars"]))
    author = next((extract_author(x["path"]) for x in rows if extract_author(x["path"])), "")
    return {"name": norm_book_name(rows[0]["path"]), "author": author,
            "rows": rows, "low": low_conf, "manual": False}


# ================================================================ 删除 / 备份


def send_to_recycle_bin(paths):
    if not paths:
        return True
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    src = "\0".join(os.path.abspath(p) for p in paths) + "\0\0"
    op = SHFILEOPSTRUCTW(None, FO_DELETE, src, None, 0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


def execute_removals(paths, mode, root_dir):
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return 0, [], ""
    if mode == "backup":
        parent = os.path.dirname(os.path.normpath(root_dir)) or root_dir
        dest = os.path.join(parent, "重复文件备份_" + time.strftime("%Y%m%d_%H%M%S"))
        os.makedirs(dest, exist_ok=True)
        ok, fails = 0, []
        for p in paths:
            base, ext = os.path.splitext(os.path.basename(p))
            tgt = os.path.join(dest, base + ext)
            i = 1
            while os.path.exists(tgt):
                tgt = os.path.join(dest, f"{base}_{i}{ext}")
                i += 1
            try:
                shutil.move(p, tgt)
                ok += 1
            except Exception as e:
                fails.append((p, str(e)))
        return ok, fails, dest
    if mode == "trash":
        if send_to_recycle_bin(paths):
            return len(paths), [], ""
    ok, fails = 0, []
    for p in paths:
        try:
            os.remove(p)
            ok += 1
        except Exception as e:
            fails.append((p, str(e)))
    return ok, fails, ""


# ================================================================ 命令行


def run_cli(argv):
    args = argv[:]
    out = ""
    if "--out" in args:
        i = args.index("--out")
        out = args[i + 1]
        del args[i:i + 2]
    paths = [a for a in args if not a.startswith("--")]
    if not paths:
        print('用法: --cli "文件夹" [--out "输出目录"] / --dupscan "文件夹" / --verscan "文件夹"')
        return 1
    files = collect_files(paths)
    if not files:
        print("没找到 txt 文件。")
        return 1
    opt = Options()
    print(f"共 {len(files)} 个文件")
    t0 = time.time()
    for i, f in enumerate(files, 1):
        try:
            op = build_out_path(f, out)
            if os.path.normcase(os.path.abspath(op)) == os.path.normcase(os.path.abspath(f)):
                op = build_out_path(f, out, suffix="_清理")
            st = clean_file(f, op, opt)
            print(f"[{i}/{len(files)}] {os.path.basename(f)}  {st['lines_in']}→{st['lines_out']}行  "
                  f"广告{st['removed_ad']} 网址{st['removed_url']} 符号{st['removed_symbol']} "
                  f"去重{st['removed_dup']}  减少{st['chars_in'] - st['chars_out']}字")
        except Exception as e:
            print(f"[{i}/{len(files)}] 失败 {f}: {e}")
    print(f"完成，用时 {time.time() - t0:.1f} 秒。")
    return 0


def run_dupscan(argv):
    paths = [a for a in argv if not a.startswith("--")]
    files = collect_files(paths, exts=None if "--all" in argv else (".txt",))
    print(f"扫描 {len(files)} 个文件…")
    t0 = time.time()
    groups = scan_duplicates(files, ignore_ads="--ignore-ads" in argv)
    if not groups:
        print("没有发现完全相同的文件。")
        return 0
    waste = 0
    for i, g in enumerate(groups, 1):
        sz = os.path.getsize(g[0])
        waste += sz * (len(g) - 1)
        print(f"\n组 {i}（{len(g)} 个，每个 {human_size(sz)}）")
        for p in g:
            print(f"   {human_time(os.path.getmtime(p))}  {p}")
    print(f"\n共 {len(groups)} 组，可释放约 {human_size(waste)}，用时 {time.time() - t0:.1f} 秒")
    return 0


def run_verscan(argv):
    paths = [a for a in argv if not a.startswith("--")]
    files = collect_files(paths)
    print(f"扫描 {len(files)} 个文件…")
    t0 = time.time()
    groups = scan_versions(files)
    if not groups:
        print("没有发现同名多版本的书。")
    for g in groups:
        print(f"\n《{g['name']}》 —— {len(g['rows'])} 个版本")
        for r in g["rows"]:
            flag = "保留" if r["keep"] else ("待确认" if r.get("pending") else "旧版")
            print(f"  [{flag}] {os.path.basename(r['path'])}  {r['chars']}字 {r['chapters']}章 "
                  f"末章第{r['last_num']}章 {human_time(r['mtime'])}  {r['reason']}")
    print(f"\n用时 {time.time() - t0:.1f} 秒")
    return 0


# ================================================================ 界面


def apply_theme(root):
    from tkinter import font as tkfont
    from tkinter import ttk

    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass

    families = set(tkfont.families())
    fam = ("微软雅黑" if "微软雅黑" in families
           else ("Microsoft YaHei" if "Microsoft YaHei" in families else "TkDefaultFont"))

    root.configure(bg=COLORS["bg"])
    st.configure(".", background=COLORS["bg"], foreground=COLORS["text"], font=(fam, 10))
    st.configure("TFrame", background=COLORS["bg"])
    st.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=(fam, 10))
    st.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=(fam, 9))

    st.configure("TButton", background="#eff3f8", foreground=COLORS["text"],
                 bordercolor="#d3d9e3", lightcolor="#d3d9e3", darkcolor="#d3d9e3",
                 borderwidth=1, focusthickness=0, relief="flat", padding=(14, 6), font=(fam, 10))
    st.map("TButton",
           background=[("disabled", "#f5f7fa"), ("pressed", "#e4e9f4"), ("active", "#e9eefb")],
           foreground=[("disabled", "#bcc2cc")])
    st.configure("Accent.TButton", background=COLORS["accent"], foreground="#ffffff",
                 bordercolor=COLORS["accent"], lightcolor=COLORS["accent"], darkcolor=COLORS["accent"],
                 padding=(16, 8), font=(fam, 10, "bold"))
    st.map("Accent.TButton",
           background=[("disabled", "#a9c0ff"), ("pressed", COLORS["accent_dark"]),
                       ("active", COLORS["accent_dark"])])

    st.configure("TCheckbutton", background=COLORS["card"], foreground=COLORS["text"],
                 focusthickness=0, font=(fam, 10), padding=(2, 4))
    st.map("TCheckbutton", background=[("active", COLORS["card"])],
           indicatorcolor=[("selected", COLORS["accent"]), ("!selected", "#ffffff")])
    st.configure("Card.TCheckbutton", background=COLORS["card"])

    st.configure("TEntry", fieldbackground="#ffffff", bordercolor=COLORS["border"],
                 lightcolor=COLORS["border"], darkcolor=COLORS["border"], padding=(8, 6))
    st.configure("TCombobox", fieldbackground="#ffffff", bordercolor=COLORS["border"],
                 lightcolor=COLORS["border"], darkcolor=COLORS["border"], padding=(8, 6), arrowsize=14)

    st.configure("TNotebook", background=COLORS["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    st.configure("TNotebook.Tab", background="#e9ecf2", foreground=COLORS["muted"],
                 padding=(20, 9), font=(fam, 10), borderwidth=0)
    st.map("TNotebook.Tab",
           background=[("selected", COLORS["bg"])],
           lightcolor=[("selected", COLORS["bg"]), ("!selected", "#e9ecf2")],
           darkcolor=[("selected", COLORS["bg"]), ("!selected", "#e9ecf2")],
           bordercolor=[("selected", COLORS["bg"]), ("!selected", "#dfe4ec")],
           foreground=[("selected", COLORS["accent"])],
           font=[("selected", (fam, 10, "bold"))])

    st.configure("Treeview", background=COLORS["card"], fieldbackground=COLORS["card"],
                 foreground=COLORS["text"], rowheight=30, borderwidth=0, font=(fam, 10))
    st.configure("Treeview.Heading", background=COLORS["head"], foreground=COLORS["muted"],
                 relief="flat", borderwidth=0, font=(fam, 9, "bold"), padding=(10, 8))
    st.map("Treeview.Heading", background=[("active", "#f2f4f7")])
    st.map("Treeview", background=[("selected", COLORS["soft"])],
           foreground=[("selected", "#12233f")])

    st.configure("TProgressbar", background=COLORS["accent"], troughcolor="#e6e9f0",
                 borderwidth=0, thickness=10)
    st.configure("TSeparator", background=COLORS["border"])
    return fam


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    CONFIG = os.path.join(app_dir(), "配置.json")
    CACHE = os.path.join(app_dir(), "扫描缓存.json")
    FAM = {"name": "微软雅黑"}

    def card(parent, title=None, subtitle=None, pad=(16, 14)):
        outer = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["border"],
                         highlightthickness=1, bd=0)
        inner = tk.Frame(outer, bg=COLORS["card"])
        inner.pack(fill="both", expand=True, padx=pad[0], pady=pad[1])
        if title:
            head = tk.Frame(inner, bg=COLORS["card"])
            head.pack(fill="x", pady=(0, 10))
            tk.Label(head, text=title, bg=COLORS["card"], fg=COLORS["text"],
                     font=(FAM["name"], 10, "bold")).pack(side="left")
            if subtitle:
                tk.Label(head, text="   " + subtitle, bg=COLORS["card"], fg=COLORS["muted"],
                         font=(FAM["name"], 9)).pack(side="left", pady=(2, 0))
        return outer, inner

    def check(parent, text, var, cmd=None, bg=None, wrap=0):
        return tk.Checkbutton(parent, text=text, variable=var, command=cmd,
                              bg=bg or COLORS["card"], activebackground=bg or COLORS["card"],
                              fg=COLORS["text"], activeforeground=COLORS["text"],
                              selectcolor="#ffffff", font=(FAM["name"], 10),
                              anchor="w", justify="left", wraplength=wrap,
                              bd=0, highlightthickness=0, padx=0, pady=2, cursor="hand2")

    def flat_text(parent, height=6, font_size=10):
        return tk.Text(parent, height=height, wrap="word", bd=0, highlightthickness=1,
                       highlightbackground=COLORS["border"], highlightcolor=COLORS["border"],
                       bg="#ffffff", fg=COLORS["text"], insertbackground=COLORS["text"],
                       font=(FAM["name"], font_size), padx=10, pady=8,
                       spacing1=2, spacing3=3, relief="flat")

    # ---------------- ① 清理页
    class CleanTab(ttk.Frame):
        RULES = [
            ("drop_ad_lines", "删除广告 / 推广行"),
            ("drop_url_lines", "删除含网址 / 邮箱的行"),
            ("drop_symbol_lines", "删除纯符号分隔行"),
            ("strip_pagination", "清除“本章未完 / 下一页”"),
            ("remove_garble", "清除乱码字符"),
            ("strip_spaces", "去行首尾空白 / 全角空格"),
            ("fix_chapter_titles", "规范化章节标题"),
            ("remove_cjk_spaces", "去汉字之间的空格"),
            ("dedup_paragraphs", "删除全文重复段落"),
            ("remove_all_blank", "删除所有空行"),
        ]

        def __init__(self, parent, app):
            super().__init__(parent)
            self.app = app
            self.files = []
            self.busy = False
            self.build()

        def build(self):
            wrap = tk.Frame(self, bg=COLORS["bg"])
            wrap.pack(fill="both", expand=True, padx=2, pady=8)

            c1, b1 = card(wrap, "1 · 选择要清理的文件", "支持整个文件夹批量，含子文件夹")
            c1.pack(fill="x", pady=(0, 10))
            bar = tk.Frame(b1, bg=COLORS["card"])
            bar.pack(fill="x")
            ttk.Button(bar, text="添加文件", command=self.add_files).pack(side="left")
            ttk.Button(bar, text="添加文件夹", command=self.add_folder).pack(side="left", padx=8)
            ttk.Button(bar, text="移除选中", command=self.remove_sel).pack(side="left")
            ttk.Button(bar, text="清空", command=self.clear).pack(side="left", padx=8)
            self.count_lbl = tk.Label(bar, text="已选 0 个文件", bg=COLORS["card"],
                                      fg=COLORS["muted"], font=(FAM["name"], 9))
            self.count_lbl.pack(side="right")

            box = tk.Frame(b1, bg=COLORS["card"])
            box.pack(fill="x", pady=(10, 0))
            self.listbox = tk.Listbox(box, height=3, selectmode="extended", activestyle="none",
                                      bd=0, highlightthickness=1,
                                      highlightbackground=COLORS["border"],
                                      highlightcolor=COLORS["border"],
                                      bg="#fbfcfe", fg=COLORS["text"],
                                      selectbackground=COLORS["soft"],
                                      selectforeground=COLORS["text"],
                                      font=(FAM["name"], 9), relief="flat")
            sb = ttk.Scrollbar(box, orient="vertical", command=self.listbox.yview)
            self.listbox.configure(yscrollcommand=sb.set)
            self.listbox.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")

            c2, b2 = card(wrap, "2 · 清理规则", "勾选即生效，可随时改")
            c2.pack(fill="x", pady=(0, 10))
            grid = tk.Frame(b2, bg=COLORS["card"])
            grid.pack(fill="x")
            self.vars = {}
            for i, (key, label) in enumerate(self.RULES):
                v = tk.BooleanVar(value=getattr(self.app.opt, key))
                self.vars[key] = v
                check(grid, label, v, self.sync_opt).grid(
                    row=i // 2, column=i % 2, sticky="w", padx=(0, 30), pady=3)

            tk.Label(b2, text="额外广告关键词（逗号分隔，看到漏网的广告就填这里）",
                     bg=COLORS["card"], fg=COLORS["muted"],
                     font=(FAM["name"], 9)).pack(anchor="w", pady=(12, 4))
            self.extra_entry = flat_text(b2, height=2, font_size=9)
            self.extra_entry.pack(fill="x")
            self.extra_entry.insert("1.0", "、".join(self.app.opt.ad_words[len(DEFAULT_AD_WORDS):]))

            row = tk.Frame(b2, bg=COLORS["card"])
            row.pack(fill="x", pady=(12, 0))
            tk.Label(row, text="输出目录", bg=COLORS["card"], fg=COLORS["text"],
                     font=(FAM["name"], 10)).pack(side="left")
            self.out_var = tk.StringVar(value="")
            ttk.Entry(row, textvariable=self.out_var).pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(row, text="浏览", command=self.pick_out).pack(side="left")
            tk.Label(row, text="留空＝原目录\\清理结果", bg=COLORS["card"],
                     fg=COLORS["muted"], font=(FAM["name"], 9)).pack(side="left", padx=8)
            self.keep_enc = tk.BooleanVar(value=self.app.opt.keep_original_encoding)
            check(row, "保留原编码", self.keep_enc, self.sync_opt).pack(side="left")

            act = tk.Frame(wrap, bg=COLORS["bg"])
            act.pack(fill="x", pady=(0, 10))
            self.run_btn = ttk.Button(act, text="开始清理", style="Accent.TButton", command=self.run)
            self.run_btn.pack(side="left")
            self.preview_btn = ttk.Button(act, text="预览效果", command=self.preview)
            self.preview_btn.pack(side="left", padx=8)
            self.prog = ttk.Progressbar(act, mode="determinate")
            self.prog.pack(side="left", fill="x", expand=True, padx=(4, 12))
            self.status = tk.Label(act, text="就绪", bg=COLORS["bg"], fg=COLORS["muted"],
                                   font=(FAM["name"], 9))
            self.status.pack(side="right")

            c3, b3 = card(wrap, "3 · 预览 / 处理结果")
            c3.pack(fill="both", expand=True)
            self.text = flat_text(b3, height=6)
            sb2 = ttk.Scrollbar(b3, orient="vertical", command=self.text.yview)
            self.text.configure(yscrollcommand=sb2.set)
            self.text.pack(side="left", fill="both", expand=True)
            sb2.pack(side="right", fill="y")

        def sync_opt(self):
            for k, v in self.vars.items():
                setattr(self.app.opt, k, bool(v.get()))
            self.app.opt.keep_original_encoding = bool(self.keep_enc.get())
            self.app.opt.ad_words = self.current_ad_words()

        def current_ad_words(self):
            words = list(DEFAULT_AD_WORDS)
            for w in re.split(r"[,，、;；\n]+", self.extra_entry.get("1.0", "end")):
                w = w.strip()
                if w and w not in words:
                    words.append(w)
            return words

        def refresh(self):
            self.listbox.delete(0, "end")
            for f in self.files:
                self.listbox.insert("end", "  " + f)
            self.count_lbl.configure(text=f"已选 {len(self.files)} 个文件")

        def add_files(self):
            fs = filedialog.askopenfilenames(title="选择 TXT 小说",
                                             filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
            if fs:
                self.files = collect_files(list(self.files) + list(fs))
                self.refresh()

        def add_folder(self):
            d = filedialog.askdirectory(title="选择文件夹（含子文件夹里的 txt）")
            if d:
                self.files = collect_files(list(self.files) + [d])
                self.refresh()

        def remove_sel(self):
            idx = set(self.listbox.curselection())
            self.files = [f for i, f in enumerate(self.files) if i not in idx]
            self.refresh()

        def clear(self):
            self.files = []
            self.refresh()

        def pick_out(self):
            d = filedialog.askdirectory(title="选择输出目录")
            if d:
                self.out_var.set(d)

        def preview(self):
            if not self.files:
                messagebox.showinfo(APP_TITLE, "先添加要清理的文件。", parent=self)
                return
            self.sync_opt()
            f = self.files[0]
            try:
                text, enc = read_text(f)
                cleaned, st = clean_text(text, self.app.opt)
            except Exception as e:
                messagebox.showerror(APP_TITLE, f"读取失败：{e}", parent=self)
                return
            sep = "─" * 70
            head = (f"文件：{os.path.basename(f)}     原编码：{enc}\n"
                    f"行数：{st['lines_in']} → {st['lines_out']}    "
                    f"字符：{st['chars_in']} → {st['chars_out']}"
                    f"（减少 {st['chars_in'] - st['chars_out']}）\n"
                    f"删除统计：广告行 {st['removed_ad']}   网址行 {st['removed_url']}   "
                    f"符号行 {st['removed_symbol']}   重复段落 {st['removed_dup']}\n" + sep + "\n")
            body = cleaned
            if len(body) > 4000:
                body = body[:4000] + "\n…（仅显示前 4000 字，实际处理整个文件）"
            removed = ""
            if st["samples"]:
                removed = "\n" + sep + "\n【被删掉的内容示例】\n" + "\n".join(
                    "  · " + s for s in st["samples"][:15])
            self.text.delete("1.0", "end")
            self.text.insert("1.0", head + body + removed)
            self.text.see("1.0")
            self.status.configure(text="预览完成（未修改任何文件）")

        def run(self):
            if self.busy:
                return
            if not self.files:
                messagebox.showinfo(APP_TITLE, "先添加要清理的文件。", parent=self)
                return
            self.sync_opt()
            out_dir = self.out_var.get().strip().strip('"')
            jobs = []
            for f in self.files:
                op = build_out_path(f, out_dir)
                if os.path.normcase(os.path.abspath(op)) == os.path.normcase(os.path.abspath(f)):
                    op = build_out_path(f, out_dir, suffix="_清理")
                jobs.append((f, op))
            self.busy = True
            self.run_btn.configure(state="disabled")
            self.preview_btn.configure(state="disabled")
            self.prog.configure(maximum=len(jobs), value=0)
            self.text.delete("1.0", "end")
            threading.Thread(target=self.worker, args=(jobs,), daemon=True).start()

        def worker(self, jobs):
            ok = fail = si = so = 0
            t0 = time.time()
            for i, (src, dst) in enumerate(jobs, 1):
                try:
                    st = clean_file(src, dst, self.app.opt)
                    ok += 1
                    si += st["chars_in"]
                    so += st["chars_out"]
                    self.app.post("clean", "line",
                                  f"✓ {os.path.basename(src)}    {st['lines_in']}→{st['lines_out']} 行    "
                                  f"广告 {st['removed_ad']}   网址 {st['removed_url']}   "
                                  f"符号 {st['removed_symbol']}   去重 {st['removed_dup']}    →  {dst}")
                except Exception as e:
                    fail += 1
                    self.app.post("clean", "line", f"✗ {os.path.basename(src)}    失败：{e}")
                self.app.post("clean", "progress", i, len(jobs))
            self.app.post("clean", "done", ok, fail, si, so, time.time() - t0)

        def handle(self, kind, args):
            if kind == "line":
                self.text.insert("end", args[0] + "\n")
                self.text.see("end")
            elif kind == "progress":
                i, n = args
                self.prog.configure(value=i)
                self.status.configure(text=f"处理中 {i}/{n}")
            elif kind == "done":
                ok, fail, si, so, sec = args
                self.busy = False
                self.run_btn.configure(state="normal")
                self.preview_btn.configure(state="normal")
                self.status.configure(text=f"完成，用时 {sec:.1f} 秒")
                self.text.insert("end", f"\n{'─' * 70}\n完成：成功 {ok} 个，失败 {fail} 个。"
                                        f"字符 {si} → {so}，共减少 {si - so} 字，用时 {sec:.1f} 秒。\n")
                self.text.see("end")
                messagebox.showinfo(
                    APP_TITLE,
                    f"处理完成！成功 {ok} 个，失败 {fail} 个。\n共减少 {si - so} 个字符，"
                    f"用时 {sec:.1f} 秒。\n\n"
                    f"输出位置：{self.out_var.get().strip() or '原文件同目录下的「清理结果」文件夹'}",
                    parent=self)

    # ---------------- ②③ 共用
    class GroupTab(ttk.Frame):
        COLS = ()
        TITLE = ""
        HINT = ""

        def __init__(self, parent, app, key):
            super().__init__(parent)
            self.app = app
            self.key = key
            self.root_dir = ""
            self.busy = False
            self.groups = []
            self.items = {}
            self.cancel_evt = threading.Event()
            self.build()

        def do_scan(self, files, cb, cancel):
            raise NotImplementedError

        def fill_group(self, gid, g):
            raise NotImplementedError

        def group_label(self, i, g):
            raise NotImplementedError

        def build(self):
            wrap = tk.Frame(self, bg=COLORS["bg"])
            wrap.pack(fill="both", expand=True, padx=2, pady=8)

            c0, b0 = card(wrap, self.TITLE, self.HINT, pad=(16, 12))
            c0.pack(fill="x", pady=(0, 10))
            self.hint_holder = b0

            bar = tk.Frame(wrap, bg=COLORS["bg"])
            bar.pack(fill="x", pady=(0, 8))
            self.scan_btn = ttk.Button(bar, text="选择文件夹并扫描", style="Accent.TButton",
                                       command=self.scan)
            self.scan_btn.pack(side="left")
            self.cancel_btn = ttk.Button(bar, text="取消", command=self.cancel, state="disabled")
            self.cancel_btn.pack(side="left", padx=8)
            self.auto_btn = ttk.Button(bar, text="恢复自动建议", command=self.auto_choose)
            self.auto_btn.pack(side="left")
            self.keep_btn = ttk.Button(bar, text="保留选中项", command=self.keep_selected)
            self.keep_btn.pack(side="left", padx=8)
            tk.Label(bar, text="双击某行可切换 保留 / 移除", bg=COLORS["bg"], fg=COLORS["muted"],
                     font=(FAM["name"], 9)).pack(side="left", padx=6)
            self.sum_lbl = tk.Label(bar, text="", bg=COLORS["bg"], fg=COLORS["muted"],
                                    font=(FAM["name"], 9))
            self.sum_lbl.pack(side="right")

            c1, b1 = card(wrap, pad=(1, 1))
            self.tree = ttk.Treeview(b1, columns=[c[0] for c in self.COLS], show="tree headings",
                                     height=8)
            self.tree.column("#0", width=470, minwidth=240, anchor="w", stretch=True)
            self.tree.heading("#0", text="文件 / 分组")
            for key, title, width, anchor in self.COLS:
                self.tree.column(key, width=width, anchor=anchor, stretch=False)
                self.tree.heading(key, text=title)
            sb = ttk.Scrollbar(b1, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=sb.set)
            self.tree.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            self.tree.bind("<Double-1>", self.on_double)
            self.tree.tag_configure("group", font=(FAM["name"], 10, "bold"), background="#f7f9fc")
            self.tree.tag_configure("keep_even", foreground=COLORS["ok"], background="#ffffff")
            self.tree.tag_configure("keep_odd", foreground=COLORS["ok"], background="#fafbfd")
            self.tree.tag_configure("drop_even", foreground=COLORS["bad"], background="#ffffff")
            self.tree.tag_configure("drop_odd", foreground=COLORS["bad"], background="#fafbfd")

            c2, b2 = card(wrap, "执行", "一定会先弹确认框，只有你点“是”才动手")
            c2.pack(side="bottom", fill="x", pady=(0, 10))
            row = tk.Frame(b2, bg=COLORS["card"])
            row.pack(fill="x")
            tk.Label(row, text="处理方式", bg=COLORS["card"], fg=COLORS["text"],
                     font=(FAM["name"], 10)).pack(side="left")
            self.mode = tk.StringVar(value="移到备份文件夹（推荐，可随时找回）")
            ttk.Combobox(row, textvariable=self.mode, width=32, state="readonly",
                         values=["移到备份文件夹（推荐，可随时找回）", "移到系统回收站", "直接永久删除"]
                         ).pack(side="left", padx=8)
            self.exec_btn = ttk.Button(row, text="执行（先确认）", style="Accent.TButton",
                                       command=self.do_exec)
            self.exec_btn.pack(side="left", padx=6)
            self.prog = ttk.Progressbar(row, mode="determinate", length=220)
            self.prog.pack(side="left", padx=6)
            self.status = tk.Label(row, text="等待扫描", bg=COLORS["card"], fg=COLORS["muted"],
                                   font=(FAM["name"], 9))
            self.status.pack(side="right")

            self.log = flat_text(self, height=3, font_size=9)
            self.log.configure(bg="#fbfcfe")
            self.log.pack(side="bottom", fill="x", padx=2, pady=(0, 0))
            c1.pack(fill="both", expand=True, pady=(0, 10))

        def set_busy(self, busy):
            self.busy = busy
            self.scan_btn.configure(state="disabled" if busy else "normal")
            self.exec_btn.configure(state="disabled" if busy else "normal")
            self.auto_btn.configure(state="disabled" if busy else "normal")
            self.keep_btn.configure(state="disabled" if busy else "normal")
            self.cancel_btn.configure(state="normal" if busy else "disabled")

        def cancel(self):
            self.cancel_evt.set()
            self.status.configure(text="正在取消…")

        def scan(self):
            if self.busy:
                return
            d = filedialog.askdirectory(title="选择要扫描的文件夹")
            if not d:
                return
            self.scan_dir(d)

        def scan_dir(self, d):
            if self.busy:
                return
            self.root_dir = d
            self.cancel_evt.clear()
            self.set_busy(True)
            self.tree.delete(*self.tree.get_children())
            self.log.delete("1.0", "end")
            self.prog.configure(value=0)
            self.status.configure(text="正在列出文件…")
            self._t0 = time.time()
            self._last_log = 0.0
            threading.Thread(target=self._scan_worker, args=(d,), daemon=True).start()

        def pre_estimate(self, files):
            """返回 (要处理的文件数, 字节数)；子类可覆写成更精确的估计。"""
            tot = 0
            for f in files:
                try:
                    tot += os.path.getsize(f)
                except OSError:
                    pass
            return len(files), tot

        def ask_big(self, n, b):
            """工作线程里问 UI：这次扫描很大，要不要继续。"""
            self._ask_yes = False
            self._ask_evt = threading.Event()
            self.app.post(self.key, "ask", n, b)
            self._ask_evt.wait(900)
            return bool(self._ask_yes)

        def _scan_worker(self, root):
            try:
                def step(n):
                    self.app.post(self.key, "log", f"已找到 {n} 个文件…")

                files = collect_files([root], exts=(".txt",) if not self.app.scan_all else None,
                                      on_step=step)
                if not files:
                    self.app.post(self.key, "error", "这个文件夹里没找到可以处理的文件。")
                    return
                self.app.post(self.key, "log", f"共 {len(files)} 个文件，正在分组…")
                self.app.post(self.key, "phase", "正在分组、统计要读的大小…")

                try:
                    n_work, n_bytes = self.pre_estimate(files)
                except Exception:
                    n_work, n_bytes = 0, 0
                if (n_bytes > 3 * 1024 ** 3 or n_work > 8000) and not self.ask_big(n_work, n_bytes):
                    self.app.post(self.key, "cancelled")
                    return

                def cb(done, total, name, unit="files"):
                    self.app.post(self.key, "progress", done, total, name, unit)

                def cancel():
                    return self.cancel_evt.is_set()

                groups = self.do_scan(files, cb, cancel)
                try:
                    self.app.save_cache()
                except Exception:
                    pass
                self.app.post(self.key, "scanned", groups)
            except Cancelled:
                self.app.post(self.key, "cancelled")
            except Exception:
                self.app.post(self.key, "error", traceback.format_exc(limit=3))

        def handle(self, kind, args):
            if kind == "progress":
                done, total, name = args[0], args[1], args[2]
                unit = args[3] if len(args) > 3 else "files"
                self.prog.configure(value=min(done, total), maximum=max(total, 1))
                el = max(time.time() - getattr(self, "_t0", time.time()), 0.2)
                rate = done / el
                left = (total - done) / rate if rate > 0 else 0
                if unit == "bytes":
                    head = f"已分析 {human_size(done)} / {human_size(total)}"
                else:
                    head = f"已分析 {done}/{total} 个"
                self.status.configure(text=f"{head} · 约剩 {int(left)} 秒")
                if (done >= total or done > total * 0.02) and time.time() - getattr(self, "_last_log", 0) > 2.5:
                    self._last_log = time.time()
                    self.log.insert("end", f"  {head}：{os.path.basename(name)}\n")
                    self.log.see("end")
            elif kind == "phase":
                self.status.configure(text=args[0] if args else "正在分组…")
            elif kind == "ask":
                n, b = args[0], args[1]
                secs = int(b / (40 * 1024 * 1024)) + 1
                ok = messagebox.askyesno(
                    APP_TITLE,
                    f"这次扫描范围比较大：\n\n要分析 {n} 个文件，约 {human_size(b)}。\n"
                    f"普通硬盘大概要 {secs} 秒到 {max(2, secs // 2)} 分钟左右。\n\n"
                    "只要进度条和“已分析…”的数字在动，就说明它在干活，随时可以点「取消」。\n\n"
                    "要继续吗？", parent=self)
                self._ask_yes = bool(ok)
                if hasattr(self, "_ask_evt"):
                    self._ask_evt.set()
            elif kind == "log":
                self.log.insert("end", args[0] + "\n")
                self.log.see("end")
            elif kind == "scanned":
                self.groups = args[0]
                self.render()
            elif kind == "cancelled":
                self.set_busy(False)
                self.status.configure(text="已取消")
                self.log.insert("end", "已取消，没有改动任何文件。\n")
            elif kind == "error":
                self.set_busy(False)
                self.status.configure(text="出错")
                messagebox.showerror(APP_TITLE, args[0], parent=self)
            elif kind == "line":
                self.log.insert("end", args[0] + "\n")
                self.log.see("end")
            elif kind == "done":
                self.set_busy(False)
                self.prune()
                self.render()
                messagebox.showinfo(APP_TITLE, args[0], parent=self)

        def render(self):
            """结果很多时分批插入，避免几千组一次性塞进表格把界面顶住。"""
            self.tree.delete(*self.tree.get_children())
            self.items = {}
            self._render_i = 0
            self._render_open = len(self.groups) <= 30
            self._render_step()

        def _render_step(self):
            total = len(self.groups)
            end = min(self._render_i + 120, total)
            for i in range(self._render_i, end):
                g = self.groups[i]
                gid = f"g{i}"
                self.tree.insert("", "end", iid=gid, text=self.group_label(i, g),
                                 open=self._render_open, tags=("group",))
                self.items[gid] = g
                self.fill_group(gid, g)
            self._render_i = end
            if end < total:
                self.prog.configure(maximum=total, value=end)
                self.status.configure(text=f"正在显示结果 {end}/{total} 组…")
                self.after(10, self._render_step)
                return
            self.set_busy(False)
            self.update_summary()
            self.status.configure(text=f"扫描完成：{len(self.groups)} 组")
            self.prog.configure(value=1, maximum=1)

        def update_summary(self):
            total = removed = 0
            waste = 0
            for g in self.groups:
                for r in g["rows"]:
                    total += 1
                    if not r["keep"]:
                        removed += 1
                        waste += r.get("size", 0)
            self.sum_lbl.configure(
                text=f"{len(self.groups)} 组 · {total} 个文件    保留 {total - removed}    "
                     f"移除 {removed}    可省 {human_size(waste)}")

        def refresh_group(self, gid):
            g = self.items.get(gid)
            if not g:
                return
            for child in self.tree.get_children(gid):
                self.tree.delete(child)
            self.fill_group(gid, g)

        def tag_for(self, keep, idx):
            return ("keep_" if keep else "drop_") + ("even" if idx % 2 == 0 else "odd")

        def on_double(self, event):
            sel = self.tree.selection()
            if not sel:
                return
            iid = sel[0]
            parent = self.tree.parent(iid)
            if not parent:
                return
            g = self.items[parent]
            idx = int(iid.split("_")[-1])
            rows = g["rows"]
            if 0 <= idx < len(rows):
                rows[idx]["keep"] = not rows[idx]["keep"]
            self.refresh_group(parent)
            self.update_summary()

        def keep_selected(self):
            sel = self.tree.selection()
            if not sel:
                messagebox.showinfo(APP_TITLE, "先在列表里选中要保留的那个文件。", parent=self)
                return
            iid = sel[0]
            parent = self.tree.parent(iid) or iid
            if parent == iid:
                return
            g = self.items[parent]
            idx = int(iid.split("_")[-1])
            for j, r in enumerate(g["rows"]):
                r["keep"] = (j == idx)
            self.refresh_group(parent)
            self.update_summary()

        def auto_choose(self):
            for g in self.groups:
                rows = g["rows"]
                if not rows:
                    continue
                best = max(rows, key=lambda r: (r.get("last_num", 0), r.get("chapters", 0),
                                                r.get("chars", 0), r.get("mtime", 0)))
                for r in rows:
                    r["keep"] = r is best
            for gid in self.tree.get_children():
                self.refresh_group(gid)
            self.update_summary()

        def prune(self):
            keep = []
            for g in self.groups:
                rows = [r for r in g["rows"] if os.path.exists(r["path"])]
                if len(rows) >= 2:
                    g["rows"] = rows
                    keep.append(g)
            self.groups = keep

        def do_exec(self):
            if self.busy:
                return
            victims = [r["path"] for g in self.groups for r in g["rows"] if not r["keep"]]
            victims = [p for p in victims if os.path.exists(p)]
            if not victims:
                messagebox.showinfo(APP_TITLE, "没有需要处理的文件。", parent=self)
                return
            size = sum(os.path.getsize(p) for p in victims)
            names = "\n".join("  " + os.path.basename(p) for p in victims[:10])
            if len(victims) > 10:
                names += f"\n  …等共 {len(victims)} 个"
            mode = self.mode.get()
            if not messagebox.askyesno(
                    APP_TITLE,
                    f"确认要处理这些文件吗？\n\n{names}\n\n共 {len(victims)} 个，约 {human_size(size)}\n"
                    f"方式：{mode}\n\n（只有你点“是”才会动手）", parent=self, icon="warning"):
                self.log.insert("end", "已取消，什么都没动。\n")
                return
            self.set_busy(True)
            self.status.configure(text="正在处理…")
            threading.Thread(target=self._exec_worker, args=(victims, mode), daemon=True).start()

        def _exec_worker(self, victims, mode):
            m = "backup" if mode.startswith("移到备份") else ("trash" if "回收站" in mode else "delete")
            try:
                ok, fails, dest = execute_removals(victims, m, self.root_dir)
                for p, e in fails:
                    self.app.post(self.key, "line", f"✗ {os.path.basename(p)}：{e}")
                msg = f"完成：处理 {ok} 个，失败 {len(fails)} 个。"
                if m == "backup" and dest:
                    msg += f"\n\n已移到备份文件夹：\n{dest}\n\n想找回就往回搬。"
                elif m == "trash":
                    msg += "\n\n已放进系统回收站，可从回收站还原。"
                elif m == "delete":
                    msg += "\n\n已永久删除，无法恢复。"
                self.app.post(self.key, "done", msg)
            except Exception:
                self.app.post(self.key, "error", traceback.format_exc(limit=3))

    # ---------------- ② 重复文件
    class DupTab(GroupTab):
        COLS = (("size", "大小", 110, "e"), ("time", "修改时间", 150, "w"),
                ("state", "处理", 90, "center"))
        TITLE = "找出重复文件"
        HINT = "内容完全相同的文件成组列出，每组默认保留修改时间最新的那个"

        def __init__(self, parent, app):
            self.ignore_ads = tk.BooleanVar(value=False)
            super().__init__(parent, app, "dup")

        def build(self):
            super().build()
            opt = tk.Frame(self.hint_holder, bg=COLORS["card"])
            opt.pack(fill="x", pady=(8, 0))
            check(opt, "忽略广告 / 空行差异后再比对（能抓出“同一本书不同水印”）",
                  self.ignore_ads).pack(side="left")

        def do_scan(self, files, cb, cancel):
            raw = scan_duplicates(files, ignore_ads=self.ignore_ads.get(),
                                  opt=self.app.opt, on_progress=cb, should_cancel=cancel)
            groups = []
            for g in raw:
                rows = [{"path": p, "keep": i == 0, "size": os.path.getsize(p),
                         "mtime": os.path.getmtime(p)} for i, p in enumerate(g)]
                groups.append({"rows": rows})
            return groups

        def group_label(self, i, g):
            rows = g["rows"]
            sizes = [r["size"] for r in rows]
            total, big = sum(sizes), max(sizes)
            if len(set(sizes)) == 1:
                head = f"组 {i + 1}    {len(rows)} 个完全相同 · 每个 {human_size(big)}"
            else:
                head = (f"组 {i + 1}    {len(rows)} 个正文相同 · "
                        f"{human_size(min(sizes))}~{human_size(big)}")
            return head + f" · 可省 {human_size(total - big)}"

        def fill_group(self, gid, g):
            for i, r in enumerate(g["rows"]):
                self.tree.insert(gid, "end", iid=f"{gid}_{i}", text=os.path.basename(r["path"]),
                                 values=(human_size(r["size"]), human_time(r["mtime"]),
                                         "保留" if r["keep"] else "移除"),
                                 tags=(self.tag_for(r["keep"], i),))

    # ---------------- ③ 版本对比
    class VerTab(GroupTab):
        COLS = (("chars", "字数", 90, "e"), ("chap", "章数", 70, "e"),
                ("last", "最后一章", 90, "e"), ("time", "修改时间", 140, "w"),
                ("state", "结论", 260, "w"))
        TITLE = "对比小说版本"
        HINT = "同一书名的多个文件放在一起比字数、章数、末章；默认只移走旧版，保留最新最全的"

        def __init__(self, parent, app):
            super().__init__(parent, app, "ver")

        def pre_estimate(self, files):
            plan = build_plan(files)
            n_groups, n_files, n_bytes = plan[1], len(plan[0]), plan[2]
            self._plan = plan
            self.app.post(self.key, "log",
                          f"分好组：{n_groups} 组有多版本，共 {n_files} 个文件"
                          f"（{human_size(n_bytes)}）")
            return n_files, n_bytes

        def do_scan(self, files, cb, cancel):
            def plan(n_groups, n_files, nbytes):
                self.app.post(self.key, "log",
                              f"需要对比 {n_groups} 组、共 {n_files} 个文件"
                              f"（{human_size(nbytes)}），开始逐个分析…")

            def progress(done, total, name):
                cb(done, total, name, "bytes")

            return scan_versions(files, on_progress=progress, should_cancel=cancel,
                                 opt=self.app.opt, cache=self.app.scan_cache, on_plan=plan,
                                 plan=getattr(self, "_plan", None))

        def group_label(self, i, g):
            who = f"  作者：{g['author']}" if g.get("author") else ""
            return f"《{g['name']}》{who}     共 {len(g['rows'])} 个版本"

        def fill_group(self, gid, g):
            for i, r in enumerate(g["rows"]):
                try:
                    self.tree.insert(
                        gid, "end", iid=f"{gid}_{i}", text=os.path.basename(r["path"]),
                        values=(f"{r['chars']}",
                                f"{r['chapters']}" if r["chapters"] else "—",
                                f"第{r['last_num']}章" if r["last_num"] else "—",
                                human_time(r["mtime"]),
                                ("保留 · " + r["reason"]) if r["keep"] else ("移除 · " + r["reason"])),
                        tags=(self.tag_for(r["keep"], i),))
                except Exception:
                    continue

    # ---------------- 主窗口
    class App:
        def __init__(self, root):
            self.root = root
            self.msg = queue.Queue()
            self.scan_all = False
            self.opt = self.load_config()
            self.scan_cache = self.load_cache()

            root.title(f"{APP_TITLE} v{VERSION}")
            root.geometry("1150x900")
            root.minsize(1000, 720)
            FAM["name"] = apply_theme(root)

            head = tk.Frame(root, bg=COLORS["card"], height=66)
            head.pack(fill="x")
            head.pack_propagate(False)
            txt = tk.Frame(head, bg=COLORS["card"])
            txt.pack(side="left", padx=18)
            tk.Label(txt, text=APP_TITLE, bg=COLORS["card"], fg=COLORS["text"],
                     font=(FAM["name"], 15, "bold")).pack(anchor="w", pady=(10, 0))
            tk.Label(txt, text="清理广告  ·  找重复  ·  比版本", bg=COLORS["card"],
                     fg=COLORS["muted"], font=(FAM["name"], 9)).pack(anchor="w")
            badge = tk.Frame(head, bg=COLORS["soft"])
            badge.pack(side="right", padx=18)
            tk.Label(badge, text="   本地运行 · 免登录 · 不联网   ", bg=COLORS["soft"],
                     fg=COLORS["accent"], font=(FAM["name"], 9)).pack(padx=6, pady=6)
            tk.Frame(root, bg=COLORS["border"], height=1).pack(fill="x")

            body = tk.Frame(root, bg=COLORS["bg"])
            body.pack(fill="both", expand=True, padx=14, pady=(6, 0))

            self.nb = ttk.Notebook(body)
            self.nb.pack(fill="both", expand=True)
            self.clean_tab = CleanTab(self.nb, self)
            self.dup_tab = DupTab(self.nb, self)
            self.ver_tab = VerTab(self.nb, self)
            self.nb.add(self.clean_tab, text="① 清理广告 / 乱码")
            self.nb.add(self.dup_tab, text="② 找出重复文件")
            self.nb.add(self.ver_tab, text="③ 对比小说版本")

            foot = tk.Frame(root, bg=COLORS["bg"])
            foot.pack(fill="x", padx=16, pady=(2, 8))
            self.scan_all_var = tk.BooleanVar(value=False)
            check(foot, "② ③ 页扫描时包含非 txt 文件", self.scan_all_var,
                  self.toggle_scan_all, bg=COLORS["bg"]).pack(side="left")
            tk.Label(foot, text="所有处理都在本机完成，不上传、不需要账号",
                     bg=COLORS["bg"], fg=COLORS["muted"],
                     font=(FAM["name"], 9)).pack(side="right")

            _tab = os.environ.get("NOVEL_TAB", "")
            if _tab.isdigit():
                try:
                    self.nb.select(int(_tab))
                except Exception:
                    pass

            _auto = os.environ.get("NOVEL_AUTOSCAN", "")
            if _auto and os.path.isdir(_auto):
                self.root.after(500, lambda: self.ver_tab.scan_dir(_auto))

            self.root.after(120, self.poll)

        def toggle_scan_all(self):
            self.scan_all = bool(self.scan_all_var.get())

        def load_config(self):
            try:
                with open(CONFIG, "r", encoding="utf-8") as f:
                    return Options.from_dict(json.load(f))
            except Exception:
                return Options()

        def save_config(self):
            try:
                self.opt.ad_words = self.clean_tab.current_ad_words()
                with open(CONFIG, "w", encoding="utf-8") as f:
                    json.dump(self.opt.to_dict(), f, ensure_ascii=False, indent=2)
            except Exception:
                pass

        def post(self, tab, kind, *args):
            self.msg.put((tab, kind) + args)

        def load_cache(self):
            try:
                with open(CACHE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}

        def save_cache(self):
            try:
                tmp = CACHE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.scan_cache, f, ensure_ascii=False)
                os.replace(tmp, CACHE)
            except Exception:
                pass

        def poll(self):
            while True:
                try:
                    tab, kind, *args = self.msg.get_nowait()
                except queue.Empty:
                    break
                target = {"clean": self.clean_tab, "dup": self.dup_tab, "ver": self.ver_tab}.get(tab)
                if target:
                    try:
                        target.handle(kind, args)
                    except Exception:
                        traceback.print_exc()
                        try:
                            target.set_busy(False)
                            target.status.configure(text="出错了，可以重试")
                        except Exception:
                            pass
            if self.root.winfo_exists():
                self.root.after(120, self.poll)

    root = tk.Tk()
    app = App(root)

    def on_close():
        app.save_config()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


def main():
    argv = sys.argv[1:]
    if argv:
        if argv[0] == "--cli":
            sys.exit(run_cli(argv[1:]))
        if argv[0] == "--dupscan":
            sys.exit(run_dupscan(argv[1:]))
        if argv[0] == "--verscan":
            sys.exit(run_verscan(argv[1:]))
        if argv[0] in ("-h", "--help"):
            print(__doc__)
            return
    try:
        run_gui()
    except Exception:
        traceback.print_exc()
        print("\n界面启动失败，可以改用命令行模式。")


if __name__ == "__main__":
    main()