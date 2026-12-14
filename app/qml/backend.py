# -*- coding: utf-8 -*-
"""#FYP — QML 版后端。

全部业务逻辑从原 Widgets 版移植（库文件读写、云端拉取合并、
发布、segno 二维码、分类/搜索/翻页），不依赖旧 Widgets 版。

数据文件（文案库.json / 设置.json）落点与原版一致：
冻结（exe）时放 exe 同目录，源码运行时放程序目录
（即本文件所在 qml/ 的上一级），不可写时退 LOCALAPPDATA。
测试可用环境变量 CAPTIONQR_DATA_DIR 指定数据目录、
CAPTIONQR_NO_NET=1 关闭网络拉取（同步为纯手动：点「刷新」才拉）。
"""
import base64
import html as _html_mod
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
# vendored segno 在上一级目录（源码运行）；冻结时由 PyInstaller 打包
for _p in (os.path.dirname(_HERE), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import segno
from segno import DataOverflowError

from PySide6.QtCore import (
    QAbstractListModel, QByteArray, QModelIndex, QObject, Qt, QThread,
    QTimer, Property, Signal, Slot,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QSyntaxHighlighter,
    QTextCharFormat,
)
from PySide6.QtQuick import QQuickImageProvider

BRAND = "#0F4889"
CATS = ("美剧", "综艺", "动漫")
VIEWER_URL = "https://ryoki824-fyp-view.static.hf.space/index.html"
# 手机版（伪装 App / PWA，Janes 2026-12-12 定）：扫一次码存主屏幕，
# 手机自己选剧/复制/隔空投送/存通讯录，云端自动更新；与原扫码
# 通道并存、按习惯选。电脑版只提供安装入口（二维码+链接）。
PWA_URL = "https://ryoki824-fyp-view.static.hf.space/app.html"
LIB_NAME = "文案库.json"
SET_NAME = "设置.json"
REPO_ID = "Ryoki824/fyp-library"
PULL_URL_DEFAULT = ("https://hf-mirror.com/%s/resolve/main/%s"
                    % (REPO_ID, urllib.parse.quote(LIB_NAME)))
# 拉库走多源轮试：国内源排前面（GitHub 镜像仓 + jsDelivr CDN，国内
# 有节点、不吃网络环境），HF 系三源作后备（hf-mirror 在部分网络下
# 不可达，2026-12-07 Janes 实测必须开代理才拉得到），任一成功即可。
GH_MIRROR = "jeanstlin/fyp-mirror"
PULL_URLS = (
    "https://cdn.jsdelivr.net/gh/%s@main/library.json" % GH_MIRROR,
    "https://fastly.jsdelivr.net/gh/%s@main/library.json" % GH_MIRROR,
    "https://gcore.jsdelivr.net/gh/%s@main/library.json" % GH_MIRROR,
    PULL_URL_DEFAULT,
    "https://ryoki824-fyp-view.static.hf.space/library.json",
    "https://huggingface.co/%s/resolve/main/%s"
    % (REPO_ID, urllib.parse.quote(LIB_NAME)),
)
SPACE_REPO_ID = "Ryoki824/fyp-view"

# 程序自更新（Janes 2026-12-07：免得每轮都重 build Setup）：壳
# （exe）只在入口/依赖变化时才重打；日常迭代只换程序目录
# app/qml/ 下的两个文本文件——FYPQml 启动时优先加载那里的
# 外置副本（且只加载不比内嵌旧的），本文件与 Main.qml 经此
# 通道更新。APP_BUILD 每轮递增，仓库 app/app_version.txt 同步。
APP_BUILD = "r26"
APP_REPO_ID = "Ryoki824/fyp"
APP_BASES = (
    "https://cdn.jsdelivr.net/gh/%s@main/app" % GH_MIRROR,
    "https://fastly.jsdelivr.net/gh/%s@main/app" % GH_MIRROR,
    "https://gcore.jsdelivr.net/gh/%s@main/app" % GH_MIRROR,
    "https://hf-mirror.com/%s/resolve/main/app" % APP_REPO_ID,
    "https://huggingface.co/%s/resolve/main/app" % APP_REPO_ID,
)
APP_FILES = ("backend.py", "Main.qml")

SAMPLE = {
    "id": "sample",
    "title": "示例剧（可删除）",
    "text": "她被全家抛弃后，靠自己一步步逆袭！最后一集看哭了\n"
            "#逆袭 #短剧推荐 #drama #foryou #fyp",
    "updated": 0,
}


# ------------------------------------------------ paths
def _app_dir():
    override = os.environ.get("CAPTIONQR_DATA_DIR")
    if override:
        os.makedirs(override, exist_ok=True)
        return override
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(_HERE)


def _fallback_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "#FYP")
    os.makedirs(d, exist_ok=True)
    return d


_DATA_HOME = []


def _data_home():
    """数据文件的新家（Janes 2026-12-07：安装目录要干净，根目录只留
    #FYP.exe、卸载器和 app 文件夹，杂七杂八都收进 app）。
    冻结版 = <程序目录>/app（可写才算）；开发版返回 None 走老规则。
    结果缓存，避免每次调用都探一遍盘。"""
    if _DATA_HOME:
        return _DATA_HOME[0]
    home = None
    if getattr(sys, "frozen", False):
        d = os.path.join(_app_dir(), "app")
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".captionqr_probe")
            with open(probe, "w") as f:
                f.write("x")
            os.remove(probe)
            home = d
        except OSError:
            home = None
    _DATA_HOME.append(home)
    return home


def _data_file(name):
    """数据文件落点：冻结版统一进 app/，老位置（程序根目录 /
    LOCALAPPDATA）已有的文件首次访问时迁进 app/；app 不可写时
    退回老规则（程序根目录优先、再退 LOCALAPPDATA）。"""
    p_root = os.path.join(_app_dir(), name)
    pf = os.path.join(_fallback_dir(), name)
    home = _data_home()
    if home:
        p = os.path.join(home, name)
        if os.path.isfile(p):
            return p
        for legacy in (p_root, pf):
            if os.path.isfile(legacy):
                try:
                    os.replace(legacy, p)
                    return p
                except OSError:
                    return legacy
        return p
    if os.path.isfile(p_root):
        return p_root
    if os.path.isfile(pf):
        return pf
    try:
        probe = os.path.join(_app_dir(), ".captionqr_probe")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return p_root
    except OSError:
        return pf


def _sweep_root_icons():
    """老版本 Setup 把 fyp.ico 放在安装根目录：新位置（app/）已有
    图标时，把根目录那份清掉，让根目录只剩 exe、卸载器和 app。"""
    if not getattr(sys, "frozen", False):
        return
    root_ico = os.path.join(_app_dir(), "fyp.ico")
    app_ico = os.path.join(_app_dir(), "app", "fyp.ico")
    try:
        if os.path.isfile(root_ico) and os.path.isfile(app_ico):
            os.remove(root_ico)
    except OSError:
        pass


def library_path():
    return _data_file(LIB_NAME)


def settings_path():
    return _data_file(SET_NAME)


def logo_path():
    """#FYP 图标文件：源码运行时在程序目录，冻结时在打包资源根。"""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(os.path.join(getattr(sys, "_MEIPASS", ""),
                                  "fyp.png"))
        cands.append(os.path.join(os.path.dirname(sys.executable),
                                  "fyp.png"))
    cands.append(os.path.join(os.path.dirname(_HERE), "fyp.png"))
    cands.append(os.path.join(_HERE, "fyp.png"))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


# ------------------------------------------------ library
def _clean_shows(raw):
    shows = []
    for x in raw or []:
        if isinstance(x, dict) and "title" in x and "text" in x:
            cat = str(x.get("cat") or "美剧")
            shows.append({
                "id": str(x.get("id") or
                          "s%d" % int(time.time() * 1000 + len(shows))),
                "title": str(x["title"]),
                "text": str(x["text"]),
                "en": str(x.get("en") or ""),
                "cat": cat if cat in CATS else "美剧",
                "updated": int(x.get("updated") or 0),
            })
    return shows


def parse_library(raw_bytes):
    """库文件字节 → (shows, rev, removed)。兼容旧版纯列表格式。"""
    data = json.loads(raw_bytes.decode("utf-8"))
    if isinstance(data, list):
        return _clean_shows(data), 0, []
    shows = _clean_shows(data.get("shows"))
    removed = [str(t) for t in data.get("removed") or []]
    return shows, int(data.get("rev") or 0), removed


def dump_library(shows, rev, removed=None):
    payload = {"rev": rev, "updated_at": int(time.time()),
               "shows": shows, "removed": removed or []}
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def load_library(path):
    if not os.path.isfile(path):
        return [dict(SAMPLE, updated=int(time.time()))], 0
    try:
        with open(path, "rb") as f:
            shows, rev, _ = parse_library(f.read())
        return shows, rev
    except (OSError, ValueError):
        return [dict(SAMPLE, updated=int(time.time()))], 0


def save_library(path, shows, rev=0):
    with open(path, "wb") as f:
        f.write(dump_library(shows, rev))


def merge_library(shows, incoming):
    """手动导入合并：按剧名，同名更新、新名新增。返回 (新增, 更新)。"""
    added = updated = 0
    by_title = {s["title"]: s for s in shows}
    for x in _clean_shows(incoming):
        if x["title"] in by_title:
            t = by_title[x["title"]]
            t["text"] = x["text"]
            t["en"] = x.get("en", "")
            t["cat"] = x.get("cat", "美剧")
            t["updated"] = x["updated"]
            updated += 1
        else:
            shows.append(x)
            by_title[x["title"]] = x
            added += 1
    return added, updated


def merge_cloud(shows, cloud_shows, removed_titles):
    """云端拉取合并：云端同名覆盖、removed 名单删除、
    本地独有的剧保留。返回 (新增, 更新, 删除)。"""
    added = updated = deleted = 0
    by_title = {s["title"]: s for s in shows}
    for x in cloud_shows:
        if x["title"] in by_title:
            t = by_title[x["title"]]
            if (t["text"] != x["text"] or t.get("en", "") != x.get("en", "")
                    or t.get("cat") != x.get("cat")):
                t["text"] = x["text"]
                t["en"] = x.get("en", "")
                t["cat"] = x.get("cat", "美剧")
                t["updated"] = x["updated"]
                updated += 1
        else:
            shows.append(x)
            by_title[x["title"]] = x
            added += 1
    for t in removed_titles:
        if t in by_title:
            shows.remove(by_title[t])
            deleted += 1
    return added, updated, deleted


def _b64url(text):
    return base64.urlsafe_b64encode(
        text.encode("utf-8")).decode("ascii").rstrip("=")


def make_payload(title, text, web_mode=True):
    """二维码内容。网页模式：打开文案页（复制/分享按钮）；
    文案太长装不进网址时退回纯文本。返回 (内容, 是否网页)。"""
    if web_mode:
        url = "%s#n=%s&t=%s" % (VIEWER_URL, _b64url(title),
                                _b64url(text))
        if len(url) <= 2400:
            return url, True
    return text, False


def load_settings(path):
    s = {"pull_url": PULL_URL_DEFAULT, "token": "", "auto_pull": True,
         "web_mode": True, "favs": [],
         # 公共盘监视（Janes 2026-12-14）：局域网共享文件夹一级子
         # 文件夹=剧名，新剧进待搜清单推云端 pending.json。
         "watch_dir": "", "watch_items": [], "watch_ignored": [],
         # Janes 2026-12-14 给定三类公共盘路径，预置可改可增删
         "watch_dirs": [
             {"path": r"\\192.168.1.106\团队文件-公共硬盘\美剧",
              "cat": "美剧"},
             {"path": r"\\192.168.1.106\团队文件-公共硬盘\动漫",
              "cat": "动漫"},
             {"path": r"\\192.168.1.106\团队文件-公共硬盘\综艺",
              "cat": "综艺"},
         ],
         "common_tags": ["#fyp", "#foryou", "#foryoupage", "#tiktok",
                         "#viral", "#tvclips", "#mustwatch", "#clips"]}
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            s.update({k: got[k] for k in s if k in got})
    except (OSError, ValueError):
        pass
    return s


def save_settings(path, s):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


def make_qr_png(text, scale=10):
    """文案 → 二维码 PNG 字节。超容量抛 DataOverflowError。"""
    qr = segno.make(text, error="m", encoding="utf-8", mode="byte")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def utf8_len(text):
    return len(text.encode("utf-8"))


def disp_of(s):
    en = s.get("en", "")
    return "%s（%s）" % (s["title"], en) if en else s["title"]


# ------------------------------------------------ 通讯录 vCard
# 与手机版一致（Janes 2026-12-12）：名字 = 文案+标签，不带剧名；
# 电脑版出 vCard 二维码（手机扫码存通讯录）+ 保存 .vcf 文件投送。
def _vcf_escape(text):
    return (text.replace("\\", "\\\\").replace("\r\n", "\\n")
            .replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;"))


def _vcf_fold(line):
    out, cur = "", ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 73:
            out += cur + "\r\n "
            cur = ch
        else:
            cur += ch
    return out + cur


def make_vcf(s):
    name = (s.get("text") or "").strip() or s.get("title", "")
    return "\r\n".join([
        "BEGIN:VCARD", "VERSION:3.0",
        _vcf_fold("FN:" + _vcf_escape(name)),
        _vcf_fold("N:" + _vcf_escape(name) + ";;;;"),
        "END:VCARD"]) + "\r\n"


def vcf_filename(s):
    safe = re.sub(r'[\\/:*?"<>|]', "_", s.get("title", "") or "文案")
    return "#FYP_%s.vcf" % safe


# ------------------------------------------------ 公共盘监视
# Janes 2026-12-14：公共盘（局域网共享）有新剧文件夹时自动发现，
# 与文案库比对去重，新剧进待搜清单推云端 pending.json，Ye 后台
# 搜文案入库，手机自动拉新。提取不准的进待确认、不自动推。
_WATCH_SKIP = {"$recycle.bin", "system volume information",
               "found.000", ".trashes", "@eadir"}
_WATCH_STRIP_RE = [
    re.compile(r"[\[\(（【][^\]\)）】]*[\]\)）】]"),          # 括号注释
    re.compile(r"(?i)\b(19|20)\d{2}\b"),                    # 年份
    re.compile(r"(?i)\bS\d{1,2}(E\d{1,3})?\b"),            # S03 / S03E16
    re.compile(r"(?i)\bSeason\s*\d{1,2}\b"),
    re.compile(r"第[一二三四五六七八九十\d]+季"),
    re.compile(r"(?i)\b(2160p|1080p|720p|480p|4k|8k|hdr10?|dv)\b"),
    re.compile(r"(?i)\b(web[- ]?dl|webrip|bluray|bdrip|hdtv|dvdrip|"
               r"x26[45]|h\.?26[45]|hevc|avc|aac|ddp?\d?\.?\d?|"
               r"atmos|remux|proper|repack|internal|limited)\b"),
    re.compile(r"(中英字幕|中文字幕|英文字幕|双字幕|中字|字幕|"
               r"全集|完结|更新至?\d+集?|第\d+集)"),
]
_CJK_RE = re.compile(r"[一-鿿]")


def _norm_name(s):
    s = (s or "").lower()
    s = re.sub(r"[\s\-_·・:：,，.。'’\"“”()（）\[\]【】!！?？&+]", "", s)
    return s


def parse_folder_name(folder):
    """文件夹名 → (剧名, 中文名, 英文名, 可信)。剥年份/季号/画质
    等后缀；剥完太短或残留怪 token 时可信=False（进待确认）。"""
    raw = (folder or "").strip()
    s = raw.replace(".", " ").replace("_", " ")
    for rx in _WATCH_STRIP_RE:
        s = rx.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—·")
    cn = "".join(re.findall(r"[一-鿿][一-鿿0-9 ]*", s)).strip()
    cn = re.sub(r"\s+", "", cn)
    en = re.sub(r"[一-鿿]", " ", s)
    en = re.sub(r"\s+", " ", en).strip(" -–—·")
    # 英文残留若只剩数字/单字母碎片，视为没提取出英文名
    if en and not re.search(r"[A-Za-z]{2,}", en):
        en = ""
    name = cn or en
    confident = bool(name) and len(_norm_name(name)) >= 2
    # 残留可疑 token（纯数字串、过长无空格串）→ 不可信
    if confident and re.search(r"\d{4,}", s):
        confident = False
    if confident and cn and en and len(en) <= 2:
        en = ""
    return name, cn, en, confident


def _name_in_library(name, cn, en, shows):
    import difflib
    cands = [_norm_name(x) for x in (name, cn, en) if x]
    cands = [c for c in cands if len(c) >= 2]
    if not cands:
        return False
    for s in shows:
        for key in (s.get("title", ""), s.get("en", "")):
            k = _norm_name(key)
            if len(k) < 2:
                continue
            for c in cands:
                if c == k:
                    return True
                # 包含匹配只对够长的名字：短英文名（Show 等）子串
                # 命中别的剧名是误判
                if min(len(c), len(k)) >= 5 and (c in k or k in c):
                    return True
                if difflib.SequenceMatcher(None, c, k).ratio() >= 0.86:
                    return True
    return False


def scan_watch_dir(watch_dir, shows, ignored, cat="美剧"):
    """扫一级子文件夹 → (新条目列表, 错误串)。纯函数可测；
    共享断开/无权限返回错误串，不抛。"""
    if not watch_dir:
        return [], ""
    try:
        with os.scandir(watch_dir) as it:
            entries = list(it)
    except OSError as e:
        return [], "公共盘连不上（%s），恢复后自动再扫" % (
            e.strerror or e)
    ignored_norm = {_norm_name(x) for x in ignored or []}
    out = []
    for ent in entries:
        try:
            if not ent.is_dir():
                continue
        except OSError:
            continue
        folder = ent.name
        if folder.startswith(".") or folder.lower() in _WATCH_SKIP:
            continue
        if _norm_name(folder) in ignored_norm:
            continue
        name, cn, en, confident = parse_folder_name(folder)
        if _name_in_library(name, cn, en, shows):
            continue
        if _norm_name(folder) in {_norm_name(x["folder"])
                                  for x in out}:
            continue
        out.append({
            "folder": folder, "name": name or folder,
            "cn": cn, "en": en, "cat": cat,
            "key": cat + "/" + folder,
            "status": "pending" if confident else "confirm",
            "found_at": int(time.time()), "pushed": False,
        })
    out.sort(key=lambda x: x["folder"].lower())
    return out, ""


def pending_payload(items, token):
    """待搜清单 → HF fyp-library 的 pending.json commit 请求。
    Ye 后台读 https://huggingface.co/Ryoki824/fyp-library/
    resolve/main/pending.json，搜文案入库后清掉已处理项。"""
    pend = [{"name": x["name"], "cn": x.get("cn", ""),
             "en": x.get("en", ""), "folder": x["folder"],
             "cat": x.get("cat", "美剧"),
             "found_at": x.get("found_at", 0)}
            for x in items if x.get("status") == "pending"]
    body = json.dumps(
        {"updated_at": int(time.time()), "source": "desktop-watch",
         "pending": pend},
        ensure_ascii=False, indent=2).encode("utf-8")
    lines = [
        {"key": "header",
         "value": {"summary": "待搜新剧 %d 部" % len(pend)}},
        {"key": "file",
         "value": {"content": base64.b64encode(body).decode("ascii"),
                   "path": "pending.json", "encoding": "base64"}},
    ]
    data = ("\n".join(json.dumps(x, ensure_ascii=False)
                      for x in lines)).encode("utf-8")
    url = "https://huggingface.co/api/models/%s/commit/main" % REPO_ID
    headers = {"Authorization": "Bearer " + token,
               "Content-Type": "application/x-ndjson"}
    return url, data, headers


class _ScanWorker(QThread):
    done = Signal(object, str)

    def __init__(self, watch_dirs, shows, ignored):
        super().__init__()
        # watch_dirs: [{"path":..., "cat":...}, ...]
        self._dirs = list(watch_dirs or [])
        self._shows = [dict(s) for s in shows]
        self._ignored = list(ignored or [])

    def run(self):
        items, errs = [], []
        for d in self._dirs:
            got, err = scan_watch_dir(d.get("path", ""), self._shows,
                                      self._ignored,
                                      d.get("cat", "美剧"))
            items.extend(got)
            if err:
                errs.append("%s：%s" % (d.get("cat", ""), err))
        # 全部连不上才算错误；部分连不上带已扫到的结果一起报一行
        self.done.emit(items, "；".join(errs))


# ------------------------------------------------ network
class NetWorker(QThread):
    done = Signal(bytes)
    failed = Signal(str)
    progress = Signal(float)

    def __init__(self, url, data=None, headers=None):
        super().__init__()
        self.url = url
        self.data = data
        self.headers = headers or {}

    def run(self):
        try:
            req = urllib.request.Request(self.url, data=self.data,
                                         headers=self.headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                total = int(r.headers.get("Content-Length") or 0)
                chunks = []
                got = 0
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    got += len(chunk)
                    if total > 0:
                        self.progress.emit(got / total)
                self.done.emit(b"".join(chunks))
        except Exception as e:  # 网络问题一律收敛成一行状态
            self.failed.emit(str(e)[:120])


def publish_payload(shows, rev, removed, token):
    """拼 HF commit API 的请求体（NDJSON）。"""
    body = dump_library(shows, rev, removed)
    lines = [
        {"key": "header",
         "value": {"summary": "发布文案库 rev %d" % rev}},
        {"key": "file",
         "value": {"content": base64.b64encode(body).decode("ascii"),
                   "path": LIB_NAME, "encoding": "base64"}},
    ]
    data = ("\n".join(json.dumps(x, ensure_ascii=False)
                      for x in lines)).encode("utf-8")
    url = "https://huggingface.co/api/models/%s/commit/main" % REPO_ID
    headers = {"Authorization": "Bearer " + token,
               "Content-Type": "application/x-ndjson"}
    return url, data, headers


def space_payload(shows, rev, removed, token):
    """同一份库同步到 fyp-view Space 的 library.json（拉库后备源）。"""
    body = dump_library(shows, rev, removed)
    lines = [
        {"key": "header",
         "value": {"summary": "同步文案库 rev %d" % rev}},
        {"key": "file",
         "value": {"content": base64.b64encode(body).decode("ascii"),
                   "path": "library.json", "encoding": "base64"}},
    ]
    data = ("\n".join(json.dumps(x, ensure_ascii=False)
                      for x in lines)).encode("utf-8")
    url = "https://huggingface.co/api/spaces/%s/commit/main" % SPACE_REPO_ID
    headers = {"Authorization": "Bearer " + token,
               "Content-Type": "application/x-ndjson"}
    return url, data, headers


# ------------------------------------------------ list model
class ShowModel(QAbstractListModel):
    SID = Qt.UserRole + 1
    TITLE = Qt.UserRole + 2
    EN = Qt.UserRole + 3
    CAT = Qt.UserRole + 4
    TEXT = Qt.UserRole + 5
    DISP = Qt.UserRole + 6
    FIRSTLINE = Qt.UserRole + 7
    CHECKED = Qt.UserRole + 8

    def __init__(self, backend):
        super().__init__(backend)
        self._bk = backend
        self._src = None  # None = 主列表（_visible）；多选网格模型另行指定

    def _rows(self):
        return self._src() if self._src is not None else self._bk._visible

    def roleNames(self):
        return {
            self.SID: QByteArray(b"sid"),
            self.TITLE: QByteArray(b"title"),
            self.EN: QByteArray(b"en"),
            self.CAT: QByteArray(b"cat"),
            self.TEXT: QByteArray(b"text"),
            self.DISP: QByteArray(b"disp"),
            self.FIRSTLINE: QByteArray(b"firstLine"),
            self.CHECKED: QByteArray(b"checked"),
        }

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows())

    def data(self, index, role=Qt.DisplayRole):
        rows = self._rows()
        if not index.isValid() or index.row() >= len(rows):
            return None
        s = rows[index.row()]
        if role == self.SID:
            return s["id"]
        if role == self.TITLE:
            return s["title"]
        if role == self.EN:
            return s.get("en", "")
        if role == self.CAT:
            return s.get("cat", "美剧")
        if role == self.TEXT:
            return s["text"]
        if role == self.DISP:
            return disp_of(s)
        if role == self.FIRSTLINE:
            return (s["text"].split("\n")[0] or "")[:40]
        if role == self.CHECKED:
            # 勾只表示一件事：已固定进显示列表、且不是当前
            # 选中（Janes 2026-12-07：逻辑闭环——选中归选中
            # 显示（底色+左条、无勾），进列表归勾（无选中
            # 显示），两个标记互斥，同一行只许出现一个）。
            return s["id"] in self._bk._checked \
                and s["id"] != self._bk.current_id
        return None

    # -- granular helpers used by Backend for add/remove animations --
    def reset_all(self):
        self.beginResetModel()
        self.endResetModel()

    def insert_at(self, row):
        self.beginInsertRows(QModelIndex(), row, row)
        self.endInsertRows()

    def remove_at(self, row):
        self.beginRemoveRows(QModelIndex(), row, row)
        self.endRemoveRows()

    def refresh_row(self, row):
        idx = self.index(row, 0)
        self.dataChanged.emit(idx, idx)


# ------------------------------------------------ QR image provider
class QrImageProvider(QQuickImageProvider):
    """image://qr/cur<N> 普通码，image://qr/full<N> 全屏大码。"""

    def __init__(self, backend):
        super().__init__(QQuickImageProvider.Image)
        self._bk = backend

    def requestImage(self, pid, size, requestedSize):
        img = QImage()
        if pid.startswith("install"):
            data = self._bk.install_qr_png()
        elif pid.startswith("vcf"):
            data = self._bk.vcf_qr_png()
        elif pid.startswith("cell/"):
            data = self._bk.cell_qr_png(pid.split("/")[1])
        else:
            data = self._bk.qr_png(full=pid.startswith("full"))
        if data:
            img.loadFromData(data)
        return img


# ------------------------------------------------ backend bridge
TAG_BLUE = "#2563EB"
_TAG_RE = re.compile(r"#[\w]+")


class TagHighlighter(QSyntaxHighlighter):
    """文案编辑框：#标签 实时染成品牌蓝（只改显示格式，不动文本本身）。
    Janes 2026-12-07：标签为蓝色、带 # 且空格隔开，避免被视为同一个标签。"""

    def __init__(self, doc):
        super().__init__(doc)
        self._fmt = QTextCharFormat()
        self._fmt.setForeground(QColor(TAG_BLUE))

    def highlightBlock(self, text):
        if not text:
            return
        # setFormat 的下标按文档的 UTF-16 码元计，Python 下标按码点
        # 计：文本里只要有 emoji（一个占两个码元），后面的下标就
        # 整体错位，标签尾巴少染几个字、开头多染到表情和空格上
        # （Janes 连着几版报「仍然存在」的正是这个）。先建一张
        # 码点下标 -> UTF-16 下标对照表，再按表套格式。
        offsets = [0] * (len(text) + 1)
        u = 0
        for i, ch in enumerate(text):
            offsets[i] = u
            u += 2 if ord(ch) > 0xFFFF else 1
        offsets[len(text)] = u
        for m in _TAG_RE.finditer(text):
            s = offsets[m.start()]
            self.setFormat(s, offsets[m.end()] - s, self._fmt)


def attach_tag_highlighter(root):
    """把 TagHighlighter 挂到 objectName=textArea 的 SaArea 内层 TextEdit 上。
    返回 highlighter（调用方须持有引用防 GC），找不到时返回 None。"""
    from PySide6.QtCore import QObject
    area = root.findChild(QObject, "textArea")
    if area is None:
        return None
    for child in area.findChildren(QObject):
        if child.metaObject().className() == "QQuickTextEdit":
            quick_doc = child.property("textDocument")
            doc = quick_doc.textDocument()
            hl = TagHighlighter(doc)
            # QQuickTextDocument/QTextDocument 的 Python 包装被回收会连带删掉
            # C++ 文档对象——引用挂在 highlighter 上保活（调用方持有 hl）。
            hl._keepalive = (quick_doc, doc)
            return hl
    return None


def tags_to_html(raw):
    """纯文本 -> StyledText：先反转义（老数据里混着的实体先还原），
    然后在原文上先切出标签、再逐段转义——绝不能在转义后的文本上
    找标签：escape 会把 ' 变成 &#x27;，里面的 # 会被误当标签，
    实体被拆碎后标记就漏成了可见文字（2026-12-07 现场）。"""
    s = _html_mod.unescape(raw or "")
    out = []
    pos = 0
    for m in _TAG_RE.finditer(s):
        out.append(_html_mod.escape(s[pos:m.start()]))
        out.append('<font color="%s">%s</font>'
                   % (TAG_BLUE, _html_mod.escape(m.group(0))))
        pos = m.end()
    out.append(_html_mod.escape(s[pos:]))
    return "".join(out).replace("\n", "<br/>")


class Backend(QObject):
    currentChanged = Signal()
    editChanged = Signal()
    qrChanged = Signal()
    statusChanged = Signal()
    revChanged = Signal()
    categoryChanged = Signal()
    countsChanged = Signal()
    favsChanged = Signal()
    tagsChanged = Signal()
    tokenRequired = Signal()
    busyChanged = Signal()
    startupSettled = Signal()
    multiChanged = Signal()
    appUpdateChanged = Signal()
    watchChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        _sweep_root_icons()
        self.lib_path = library_path()
        self.set_path = settings_path()
        self.settings = load_settings(self.set_path)
        self.shows, self._rev = load_library(self.lib_path)
        self.current_id = self.shows[0]["id"] if self.shows else None
        # 编辑对象独立于显示选中（Janes 2026-12-07）：格子里点
        # 「编辑」只把那部剧装进右侧编辑区，中间显示（选中、
        # 分页、网格顺序）原地不动；None = 跟随当前选中。
        self._edit_id = None
        self.category = "全部"
        self.search = ""
        self._favs = [x for x in self.settings.get("favs", [])
                      if isinstance(x, str)]
        self._visible = []
        self.model = ShowModel(self)
        # 多选同屏（Janes 2026-12-07）：勾选顺序即网格顺序；不持久化。
        self._checked = []
        self._page = 0
        self._swap_target = ""
        self._cell_qr_cache = {}
        self._qr_tag = 0
        self.checked_model = ShowModel(self)
        self.checked_model._src = self._checked_shows
        self._net = None
        self._net2 = None
        self._workers = set()
        # 程序自更新状态
        self._app_manual = False
        self._app_remote = ""
        self._app_base = ""
        self._app_active = False
        self._app_progress = -1.0
        self._app_idx = 0
        self._app_dl = {}
        self._app_checked = False
        self._restart_needed = False
        # 启动拉库是否已收尾（成功/已是最新/失败都算）：启动页等它。
        # NO_NET 时没有首拉，一开始就是收尾状态。
        self._startup_settled = bool(os.environ.get("CAPTIONQR_NO_NET"))
        self._status = ""
        # 公共盘监视状态
        self._watch_status = ""
        self._watch_scanning = False
        self._token_purpose = "publish"
        self._qr_version = 0
        self._qr_cache = {}
        self._probe_cache = {}
        self._qr_error = ""
        self._qr_meta = ""
        self._nav_dir = 0
        self._rebuild_visible()
        self._recompute_qr()
        self._sync_checked([self.current_id] if self.current_id else [])
        self._set_status("文案库第 %d 版 · 共 %d 部"
                         % (self._rev, len(self.shows)))
        # 公共盘监视：启动后扫一次，之后每 30 分钟扫（无新剧静默，
        # 共享断开只在设置页留一行状态，不刷屏）。
        self._watch_timer = QTimer(self)
        self._watch_timer.setInterval(30 * 60 * 1000)
        self._watch_timer.timeout.connect(
            lambda: self._scan_watch(manual=False))
        self._watch_timer.start()
        if self.settings.get("watch_dirs"):
            QTimer.singleShot(8000,
                              lambda: self._scan_watch(manual=False))
        # 同步（Janes 2026-12-05 定）：启动时自动拉一次最新库；
        # 之后只有点「刷新」才再拉（原 10 分钟定时拉已砍）。
        # 2026-12-07 起首拉改由启动页驱动：FYPQml 显示启动页后调
        # begin_startup()，拉库的十几秒藏在启动页里，拉完再进主界面。

    # ---------- helpers ----------
    def _cur(self):
        for s in self.shows:
            if s["id"] == self.current_id:
                return s
        return None

    def _edit(self):
        """右侧编辑区正在编辑的剧：默认跟随当前选中，
        格子「编辑」可单独指定（显示不动）。"""
        if self._edit_id:
            for s in self.shows:
                if s["id"] == self._edit_id:
                    return s
        return self._cur()

    def _set_edit(self, sid):
        if sid != self._edit_id:
            self._edit_id = sid
            self.editChanged.emit()

    def _persist(self):
        try:
            save_library(self.lib_path, self.shows, self._rev)
        except OSError:
            self.lib_path = os.path.join(_fallback_dir(), LIB_NAME)
            save_library(self.lib_path, self.shows, self._rev)

    def _persist_settings(self):
        try:
            save_settings(self.set_path, self.settings)
        except OSError:
            self.set_path = os.path.join(_fallback_dir(), SET_NAME)
            save_settings(self.set_path, self.settings)

    def _rebuild_visible(self):
        q = self.search.strip().lower()
        out = []
        for s in self.shows:
            if self.category != "全部" \
                    and s.get("cat", "美剧") != self.category:
                continue
            if q and q not in s["title"].lower() \
                    and q not in s.get("en", "").lower() \
                    and q not in s["text"].lower():
                continue
            out.append(s)
        self._visible = out
        self.countsChanged.emit()
        self.favsChanged.emit()

    def _refresh_model(self):
        self._rebuild_visible()
        self.model.reset_all()

    def _visible_index(self, s):
        try:
            return self._visible.index(s)
        except ValueError:
            return -1

    def _set_status(self, text):
        if text != self._status:
            self._status = text
            self.statusChanged.emit()

    def _recompute_qr(self):
        """与原版 _show_current 的二维码/元信息口径一致。"""
        s = self._cur()
        self._qr_error = ""
        self._qr_meta = ""
        if s is None:
            self._qr_meta = "从左边选一部剧，或点「+ 添加剧」"
        else:
            payload, is_web = make_payload(s["title"], s["text"], True)
            hit = self._probe_cache.get(payload)
            if hit is not None:
                self._qr_error, self._qr_meta = hit
            else:
                try:
                    make_qr_png(payload, scale=2)  # 只为探容量
                    meta = "%d 字" % len(s["text"])
                    if utf8_len(payload) > 1500:
                        meta += " · 码较密，扫时离屏幕近一点"
                    if is_web:
                        meta += " · 扫码打开文案页，可复制 / 分享"
                    else:
                        meta += " · 纯文本码（文案太长或网页模式已关）"
                    self._qr_meta = meta
                except DataOverflowError:
                    self._qr_error = "文案太长，二维码装不下，删减到约 700 字以内"
                    self._qr_meta = "超出二维码容量（当前 %d 字）" % len(s["text"])
                if len(self._probe_cache) > 32:
                    self._probe_cache.clear()
                self._probe_cache[payload] = (self._qr_error, self._qr_meta)
        self._qr_version += 1
        self._qr_tag += 1
        self.qrChanged.emit()
        self.currentChanged.emit()
        self._nav_dir = 0

    def qr_png(self, full=False):
        s = self._cur()
        if s is None or self._qr_error:
            return b""
        payload, _w = make_payload(s["title"], s["text"], True)
        scale = 16 if full else 11
        key = (payload, scale)
        if key not in self._qr_cache:
            try:
                png = make_qr_png(payload, scale=scale)
            except DataOverflowError:
                return b""
            if len(self._qr_cache) > 8:
                self._qr_cache.pop(next(iter(self._qr_cache)))
            self._qr_cache[key] = png
        return self._qr_cache[key]

    # ---------- 多选同屏 ----------
    def _paged(self):
        """分页模式（Janes 2026-12-07 定）：当前选中剧不在
        显示列表（未固定）里、且列表里至少有一部已固定剧
        时，中间区分两页——第一页单码显示当前选中，第二页
        才是显示列表，靠标题行中间的圆点切换；选中剧已在
        列表里则不分页，照旧一页网格（选中恒居第一格）。"""
        return bool(self._checked) and self.current_id is not None \
            and self.current_id not in self._checked \
            and any(s["id"] == self.current_id for s in self.shows)

    def _grid_ids(self):
        """网格实际展示的剧：分页时只有已固定剧（选中剧在
        第一页单码，不进网格）；不分页时选中剧恒为第一格，
        已固定剧按固定顺序跟随。选中不自动固定——固定仍
        靠行尾 →/✓、右键菜单与格子替换。上限 9 格。"""
        if self._paged():
            return list(self._checked)[:9]
        ids = []
        if self.current_id is not None and any(
                s["id"] == self.current_id for s in self.shows):
            ids.append(self.current_id)
        for sid in self._checked:
            if sid not in ids:
                ids.append(sid)
        return ids[:9]

    def _checked_shows(self):
        by_id = {s["id"]: s for s in self.shows}
        return [by_id[i] for i in self._grid_ids() if i in by_id]

    def cell_qr_png(self, sid):
        """多选网格里单个格子的码（与主码同一载荷口径，按文案哈希缓存）。"""
        s = next((x for x in self.shows if x["id"] == sid), None)
        if s is None:
            return b""
        key = (sid, hash(s["text"]))
        if key not in self._cell_qr_cache:
            payload, _w = make_payload(s["title"], s["text"], True)
            try:
                png = make_qr_png(payload, scale=9)
            except DataOverflowError:
                png = b""
            if len(self._cell_qr_cache) > 24:
                self._cell_qr_cache.clear()
            self._cell_qr_cache[key] = png
        return self._cell_qr_cache[key]

    def _sync_checked(self, refresh_ids=()):
        if not self._paged():
            self._page = 0
        self.checked_model.reset_all()
        for sid in refresh_ids:
            s = next((x for x in self._visible if x["id"] == sid), None)
            if s is not None:
                self.model.refresh_row(self._visible.index(s))
        self.multiChanged.emit()

    # ---------- properties ----------
    def _get_model(self):
        return self.model

    showsModel = Property(QObject, _get_model, constant=True)

    def _get_current_id(self):
        return self.current_id or ""

    currentId = Property(str, _get_current_id, notify=currentChanged)

    def _cur_field(self, key, default=""):
        s = self._cur()
        return s.get(key, default) if s else default

    currentTitle = Property(str, lambda self: self._cur_field("title"),
                            notify=currentChanged)
    currentEn = Property(str, lambda self: self._cur_field("en"),
                         notify=currentChanged)
    currentCat = Property(str, lambda self: self._cur_field("cat", "美剧"),
                          notify=currentChanged)
    currentText = Property(str, lambda self: self._cur_field("text"),
                           notify=currentChanged)

    def _get_current_text_html(self):
        return tags_to_html(self._cur_field("text"))

    # 二维码下方预览专用：标签蓝色（编辑框与 QR 载荷仍用 currentText 原文）
    currentTextHtml = Property(str, _get_current_text_html,
                               notify=currentChanged)

    # ---------- 编辑区（对象可独立于显示选中） ----------
    def _edit_field(self, key, default=""):
        s = self._edit()
        return s.get(key, default) if s else default

    editId = Property(str,
                      lambda self: (self._edit() or {}).get("id", ""),
                      notify=editChanged)
    editTitle = Property(str, lambda self: self._edit_field("title"),
                         notify=editChanged)
    editEn = Property(str, lambda self: self._edit_field("en"),
                      notify=editChanged)
    editText = Property(str, lambda self: self._edit_field("text"),
                        notify=editChanged)
    editCat = Property(str, lambda self: self._edit_field("cat", "美剧"),
                       notify=editChanged)
    hasEdit = Property(bool, lambda self: self._edit() is not None,
                       notify=editChanged)

    @Slot(str)
    def editCell(self, sid):
        """格子「编辑」：只换编辑对象，中间显示原地不动。"""
        if any(s["id"] == sid for s in self.shows):
            self._set_edit(sid)

    def _get_disp(self):
        s = self._cur()
        return disp_of(s) if s else ""

    currentDisp = Property(str, _get_disp, notify=currentChanged)

    def _get_has_current(self):
        return self._cur() is not None

    hasCurrent = Property(bool, _get_has_current, notify=currentChanged)

    def _get_pos_text(self):
        s = self._cur()
        if s is None:
            return ""
        idx = self._visible_index(s)
        return "%d / %d" % ((idx if idx >= 0 else 0) + 1,
                            len(self._visible))

    posText = Property(str, _get_pos_text, notify=currentChanged)

    def _get_current_row(self):
        s = self._cur()
        return self._visible_index(s) if s is not None else -1

    currentRow = Property(int, _get_current_row, notify=currentChanged)

    def _get_export_url(self):
        from PySide6.QtCore import QUrl
        return QUrl.fromLocalFile(
            os.path.join(os.path.expanduser("~"), LIB_NAME)).toString()

    exportUrl = Property(str, _get_export_url, constant=True)

    def _get_can_prev(self):
        s = self._cur()
        return s is not None and self._visible_index(s) > 0

    canPrev = Property(bool, _get_can_prev, notify=currentChanged)

    def _get_can_next(self):
        s = self._cur()
        if s is None:
            return False
        idx = self._visible_index(s)
        return 0 <= idx < len(self._visible) - 1

    canNext = Property(bool, _get_can_next, notify=currentChanged)

    def _get_qr_source(self):
        return "image://qr/cur%d" % self._qr_version

    qrSource = Property(str, _get_qr_source, notify=qrChanged)

    def _get_qr_full_source(self):
        return "image://qr/full%d" % self._qr_version

    qrFullSource = Property(str, _get_qr_full_source, notify=qrChanged)

    pwaUrl = Property(str, lambda self: PWA_URL, constant=True)
    installQrSource = Property(str, lambda self: "image://qr/install",
                               constant=True)

    def _get_vcf_qr_source(self):
        return "image://qr/vcf%d" % self._qr_version

    vcfQrSource = Property(str, _get_vcf_qr_source, notify=qrChanged)
    vcfQrError = Property(str, lambda self: self._vcf_qr_error(),
                          notify=qrChanged)

    def _get_vcf_url(self):
        from PySide6.QtCore import QUrl
        s = self._cur()
        name = vcf_filename(s) if s else "#FYP.vcf"
        return QUrl.fromLocalFile(
            os.path.join(os.path.expanduser("~"), name)).toString()

    vcfUrl = Property(str, _get_vcf_url, notify=currentChanged)
    qrError = Property(str, lambda self: self._qr_error, notify=qrChanged)
    qrMeta = Property(str, lambda self: self._qr_meta, notify=qrChanged)
    navDir = Property(int, lambda self: self._nav_dir,
                      notify=currentChanged)
    statusText = Property(str, lambda self: self._status,
                          notify=statusChanged)
    rev = Property(int, lambda self: self._rev, notify=revChanged)
    categoryName = Property(str, lambda self: self.category,
                            notify=categoryChanged)
    busy = Property(bool, lambda: self._net_busy(),
                    notify=busyChanged)
    def _get_startup_done(self):
        return self._startup_settled

    startupDone = Property(bool, _get_startup_done,
                           notify=startupSettled)
    def _get_logo_url(self):
        p = logo_path()
        if not p:
            return ""
        from PySide6.QtCore import QUrl
        return QUrl.fromLocalFile(p).toString()

    logoUrl = Property(str, _get_logo_url, constant=True)

    def _get_band_logo_url(self):
        p = logo_path()
        if not p:
            return ""
        cand = os.path.join(os.path.dirname(p), "fyp_band.png")
        if not os.path.isfile(cand):
            return self._get_logo_url()
        from PySide6.QtCore import QUrl
        return QUrl.fromLocalFile(cand).toString()

    bandLogoUrl = Property(str, _get_band_logo_url, constant=True)

    def _get_band_logo_grey_url(self):
        """横版 logo 的灰版（设置页更新进度扫色用，与启动页同一语言）：
        灰度 + 白洗，生成一次缓存到数据目录，源图更新了才重做。"""
        p = logo_path()
        if not p:
            return ""
        src = os.path.join(os.path.dirname(p), "fyp_band.png")
        if not os.path.isfile(src):
            src = p
        out = _data_file("fyp_band_grey_v3.png")
        try:
            if (os.path.isfile(out)
                    and os.path.getmtime(out) >= os.path.getmtime(src)):
                from PySide6.QtCore import QUrl
                return QUrl.fromLocalFile(out).toString()
            from PySide6.QtGui import QImage, QColor
            img = QImage(src).convertToFormat(
                QImage.Format.Format_ARGB32)
            for y in range(img.height()):
                for x in range(img.width()):
                    c = img.pixelColor(x, y)
                    if c.alpha() == 0:
                        continue
                    g = int(0.299 * c.red() + 0.587 * c.green()
                            + 0.114 * c.blue())
                    # 白字也要压成灰：整体压暗，白 -> 浅灰、彩影 -> 中灰，
                    # 白卡上才读得出一个完整的灰 logo（白洗会把白字洗没）
                    g = g * 72 // 100
                    img.setPixelColor(x, y, QColor(g, g, g, c.alpha()))
            img.save(out, "PNG")
        except Exception:
            return ""
        from PySide6.QtCore import QUrl
        return QUrl.fromLocalFile(out).toString()

    bandLogoGreyUrl = Property(str, _get_band_logo_grey_url, constant=True)

    # ---------- selection / navigation ----------
    @Slot(str)
    def selectShow(self, sid):
        if not any(s["id"] == sid for s in self.shows):
            return
        old = self.current_id
        # 选中动作永远先看选中本身：分页时回到第一页单码。
        self._page = 0
        if sid != self.current_id:
            self._nav_dir = 0
            self.current_id = sid
            self._recompute_qr()
        # 选中决定显示列表第一格（不自动固定）：网格重排，
        # 新旧当前剧两行的勾标记各刷新一次。
        self._sync_checked([x for x in (old, sid) if x])
        # 选中变化时编辑区跟随新选中（格子「编辑」的单独
        # 指定只活到下一次选中变化为止）。
        self._set_edit(self.current_id)

    @Slot(int)
    def step(self, d):
        s = self._cur()
        if s is None:
            return
        idx = self._visible_index(s)
        if idx < 0:
            return
        i = idx + d
        if i < 0 or i >= len(self._visible):
            return
        self._nav_dir = 1 if d > 0 else -1
        old = self.current_id
        self._page = 0
        self.current_id = self._visible[i]["id"]
        self._recompute_qr()
        self._sync_checked([x for x in (old, self.current_id) if x])
        self._set_edit(self.current_id)

    @Slot(str)
    def setCategory(self, name):
        if name == self.category:
            return
        self.category = name
        self.categoryChanged.emit()
        self._refresh_model()
        s = self._cur()
        old = self.current_id
        if (s is None or self._visible_index(s) < 0) and self._visible:
            self.current_id = self._visible[0]["id"]
        self._recompute_qr()
        self._sync_checked([x for x in (old, self.current_id) if x])
        self._set_edit(self.current_id)

    @Slot(str)
    def setSearch(self, text):
        if text == self.search:
            return
        self.search = text
        self._refresh_model()
        # 与原版一致：搜索只刷新列表，不动当前剧与详情
        self.currentChanged.emit()

    # ---------- editing ----------
    @Slot(result=str)
    def addShow(self):
        s = {"id": "s%d" % int(time.time() * 1000), "title": "新剧",
             "text": "", "en": "",
             "cat": self.category if self.category in CATS else "美剧",
             "updated": int(time.time())}
        self.shows.insert(0, s)
        self._rebuild_visible()
        row = self._visible_index(s)
        if row >= 0:
            self.model.insert_at(row)
        else:
            self.model.reset_all()
        self.current_id = s["id"]
        self._persist()
        self._recompute_qr()
        self._sync_checked([s["id"]])
        self._set_edit(self.current_id)
        return s["id"]

    @Slot(str, str, str, str, result=str)
    def saveShow(self, title, en, cat, text):
        s = self._edit()
        if s is None:
            return "no-current"
        title = title.strip()
        if not title:
            return "empty-title"
        s["title"] = title
        s["en"] = en.strip()
        s["cat"] = cat if cat in CATS else "美剧"
        s["text"] = text
        s["updated"] = int(time.time())
        self._persist()
        row = self._visible_index(s)
        self._rebuild_visible()
        new_row = self._visible_index(s)
        if row >= 0 and new_row == row:
            self.model.refresh_row(row)
        elif row >= 0 and new_row < 0:
            self.model.remove_at(row)
        elif row < 0 and new_row >= 0:
            self.model.insert_at(new_row)
        else:
            self.model.reset_all()
        self._recompute_qr()
        # 编辑对象若正在网格里显示，格子标题跟着刷新一行
        grid = self._checked_shows()
        if s in grid:
            self.checked_model.refresh_row(grid.index(s))
        self._set_status("已保存「%s」（本地，点「发布文案库」同步给同事）"
                         % title)
        return ""

    @Slot(str)
    def deleteShow(self, sid):
        target = None
        for s in self.shows:
            if s["id"] == sid:
                target = s
                break
        if target is None:
            return
        idx = self.shows.index(target)
        row = self._visible_index(target)
        self.shows.remove(target)
        if sid in self._checked:
            self._checked.remove(sid)
            if self._swap_target == sid:
                self._swap_target = ""
            self._sync_checked([sid])
        self._rebuild_visible()
        if row >= 0:
            self.model.remove_at(row)
        else:
            self.model.reset_all()
        if self.current_id == sid:
            self.current_id = (
                self.shows[min(idx, len(self.shows) - 1)]["id"]
                if self.shows else None)
        if self._edit_id == sid:
            self._set_edit(self.current_id)
        self._persist()
        self._recompute_qr()
        self._sync_checked([x for x in (sid, self.current_id) if x])

    def _get_cat_counts(self):
        counts = {"all": len(self.shows)}
        for name in ("美剧", "综艺", "动漫"):
            counts[name] = sum(1 for s in self.shows
                               if s.get("cat", "美剧") == name)
        return counts

    catCounts = Property("QVariantMap", _get_cat_counts,
                         notify=countsChanged)

    filterCount = Property(int, lambda self: len(self._visible),
                           notify=countsChanged)

    def _get_fav_list(self):
        by_id = {s["id"]: s for s in self.shows}
        out = []
        for fid in self._favs:
            s = by_id.get(fid)
            if s is not None:
                out.append({"id": s["id"], "title": s["title"],
                            "en": s.get("en", "")})
        return out

    favIds = Property("QVariantList", lambda self: list(self._favs),
                      notify=favsChanged)
    favList = Property("QVariantList", _get_fav_list, notify=favsChanged)

    # 多选同屏：checkedIds 供右键菜单判读，gridActive>=2 部时中间换网格。
    checkedIds = Property("QVariantList", lambda self: list(self._checked),
                          notify=multiChanged)
    checkedCount = Property(int, lambda self: len(self._grid_ids()),
                            notify=multiChanged)
    gridActive = Property(
        bool,
        lambda self: (self._page == 1) if self._paged()
        else len(self._grid_ids()) >= 2,
        notify=multiChanged)
    paged = Property(bool, lambda self: self._paged(),
                     notify=multiChanged)
    displayPage = Property(int, lambda self: self._page,
                           notify=multiChanged)
    swapTarget = Property(str, lambda self: self._swap_target,
                          notify=multiChanged)
    qrTag = Property(int, lambda self: self._qr_tag, notify=qrChanged)

    def _get_checked_model(self):
        return self.checked_model

    checkedModel = Property(QObject, _get_checked_model, constant=True)

    commonTags = Property(
        "QVariantList",
        lambda self: list(self.settings.get("common_tags", [])),
        notify=tagsChanged)

    @Slot(str)
    def addTag(self, tag):
        tag = (tag or "").strip().split()[0] if (tag or "").strip() else ""
        if not tag:
            return
        if not tag.startswith("#"):
            tag = "#" + tag
        tags = list(self.settings.get("common_tags", []))
        if tag not in tags:
            tags.append(tag)
            self.settings["common_tags"] = tags
            self._persist_settings()
            self.tagsChanged.emit()

    @Slot(str)
    def removeTag(self, tag):
        tags = list(self.settings.get("common_tags", []))
        if tag in tags:
            tags.remove(tag)
            self.settings["common_tags"] = tags
            self._persist_settings()
            self.tagsChanged.emit()

    @Slot(str)
    def toggleFav(self, sid):
        s = next((x for x in self.shows if x["id"] == sid), None)
        if s is None:
            return
        if sid in self._favs:
            self._favs.remove(sid)
            self._set_status("已移出常用：%s" % s["title"])
        else:
            self._favs.append(sid)
            self._set_status("已加入常用：%s" % s["title"])
        self.settings["favs"] = list(self._favs)
        self._persist_settings()
        self.favsChanged.emit()

    @Slot(int)
    def setPage(self, i):
        """分页圆点切换：0 = 当前选中单码页，1 = 显示列表页。
        只在分页模式下有效。"""
        if not self._paged() or i not in (0, 1) or i == self._page:
            return
        self._page = i
        self._sync_checked()

    @Slot(str)
    def cellRemove(self, sid):
        """格子里的「删除」：已固定的取消固定；未固定的
        当前剧（靠选中占第一格）则把选中让给第一部已
        固定剧，第一格随之消失。"""
        if sid in self._checked:
            self.toggleCheck(sid)
        elif sid == self.current_id and self._checked:
            self.selectShow(self._checked[0])

    @Slot(str)
    def toggleCheck(self, sid):
        """加入/取消多选（格子里的「删除」也是取消选择，不删剧目）。"""
        s = next((x for x in self.shows if x["id"] == sid), None)
        if s is None:
            return
        if sid in self._checked:
            self._checked.remove(sid)
            if self._swap_target == sid:
                self._swap_target = ""
            self._set_status("已移出显示列表：%s" % s["title"])
        else:
            if len(self._checked) >= 9:
                self._set_status("显示列表最多 9 部")
                return
            self._checked.append(sid)
            self._set_status("已加入显示列表：%s（共 %d 部）"
                             % (s["title"], len(self._checked)))
        self._sync_checked([sid])

    @Slot(str)
    def beginSwap(self, sid):
        if self._swap_target == sid:
            self._swap_target = ""
            self._set_status("已取消切换剧")
        else:
            s = next((x for x in self.shows if x["id"] == sid), None)
            if s is None:
                return
            self._swap_target = sid
            self._set_status("点列表里的一部剧，替换《%s》" % s["title"])
        self.multiChanged.emit()

    @Slot(str)
    def doSwap(self, new_sid):
        tgt = self._swap_target
        self._swap_target = ""
        if tgt and tgt == self.current_id \
                and tgt not in self._checked and new_sid != tgt:
            # 第一格是未固定的当前剧：替换它 = 选中新剧，
            # 新剧自然顶到第一格。
            self.selectShow(new_sid)
            self.multiChanged.emit()
            return
        if not tgt or tgt not in self._checked or new_sid == tgt:
            self.multiChanged.emit()
            return
        s = next((x for x in self.shows if x["id"] == new_sid), None)
        if s is None:
            self.multiChanged.emit()
            return
        if new_sid in self._checked:
            self._set_status("《%s》已在显示列表里" % s["title"])
            self.multiChanged.emit()
            return
        self._checked[self._checked.index(tgt)] = new_sid
        self._set_status("已替换为《%s》" % s["title"])
        self._sync_checked([tgt, new_sid])

    @Slot(str)
    def gotoShow(self, sid):
        s = next((x for x in self.shows if x["id"] == sid), None)
        if s is None:
            return
        if self.search:
            self.setSearch("")
        if self.category != "全部" \
                and s.get("cat", "美剧") != self.category:
            self.setCategory("全部")
        self.selectShow(sid)

    def install_qr_png(self):
        """手机版安装二维码（PWA_URL，内容固定，缓存一份）。"""
        if getattr(self, "_install_qr", None) is None:
            try:
                self._install_qr = make_qr_png(PWA_URL, scale=11)
            except Exception:
                self._install_qr = b""
        return self._install_qr

    @Slot()
    def copyPwaUrl(self):
        QGuiApplication.clipboard().setText(PWA_URL)
        self._set_status("手机版链接已复制")

    # ---------- 通讯录（与手机版一致：名字 = 文案+标签） ----------
    def vcf_qr_png(self):
        """当前剧 vCard 二维码：手机扫码直接存通讯录。超容量返回空。"""
        s = self._cur()
        if s is None:
            return b""
        key = (s["id"], s.get("text", ""))
        if getattr(self, "_vcf_qr_key", None) != key:
            try:
                self._vcf_qr = make_qr_png(make_vcf(s), scale=11)
            except Exception:
                self._vcf_qr = b""
            self._vcf_qr_key = key
        return self._vcf_qr

    def _vcf_qr_error(self):
        s = self._cur()
        if s is None:
            return "先选一部剧"
        return "" if self.vcf_qr_png() else "文案太长，二维码装不下，保存文件投送吧"

    @Slot(str, result=str)
    def saveVcf(self, path):
        s = self._cur()
        if s is None:
            return "先选一部剧。"
        try:
            with open(path, "wb") as f:
                f.write(make_vcf(s).encode("utf-8"))
        except OSError:
            return "保存失败：写不进那个位置。"
        self._set_status("联系人文件已保存：%s" % path)
        return ""

    @Slot()
    def copyCurrentText(self):
        s = self._cur()
        if s is None:
            return
        QGuiApplication.clipboard().setText(s["text"])
        self._set_status("文案已复制，去粘贴吧")

    @Slot(str)
    def copyDisp(self, sid):
        for s in self.shows:
            if s["id"] == sid:
                QGuiApplication.clipboard().setText(disp_of(s))
                self._set_status("已复制剧名：%s" % disp_of(s))
                return

    # ---------- import / export ----------
    @Slot(str, result=str)
    def importLibrary(self, path):
        try:
            with open(path, "rb") as f:
                incoming, _rev, _rm = parse_library(f.read())
        except (OSError, ValueError):
            return "导入失败：这不是一个文案库文件。"
        added, updated = merge_library(self.shows, incoming)
        self._persist()
        if self._cur() is None and self.shows:
            self.current_id = self.shows[0]["id"]
        self._refresh_model()
        self._recompute_qr()
        self._sync_checked([self.current_id] if self.current_id else [])
        self._set_status("已导入：新增 %d 部，更新 %d 部" % (added, updated))
        return ""

    @Slot(str, result=str)
    def exportLibrary(self, path):
        try:
            save_library(path, self.shows, self._rev)
        except OSError:
            return "导出失败：写不进那个位置。"
        self._set_status("已导出到 %s" % path)
        return ""

    # ---------- cloud ----------
    def _net_busy(self):
        # 只问还被托管的线程：已结束并 deleteLater 的旧线程对象
        # 再调 isRunning() 会抛 RuntimeError（C++ 对象已删）。
        return any(w.isRunning() for w in list(self._workers))

    def _spawn_net(self, worker):
        """启动网络线程并托管到它真正结束：引用先收进 _workers，
        finished 后才释放并 deleteLater。2026-12-07 全机闪退的根源：
        拉库失败自动换下一个源时 self._net 被立刻覆盖，上一个
        QThread 还没跑完就失去最后一个引用、被销毁，连带整个进程
        崩掉——第一个源连不上就必崩（国内不挂代理时 hf-mirror
        正好连不上）。此后所有 NetWorker 一律经这里启动。"""
        self._workers.add(worker)

        def _cleanup(w=worker):
            self._workers.discard(w)
            if self._net is w:
                self._net = None
            if self._net2 is w:
                self._net2 = None
            w.deleteLater()
            self.busyChanged.emit()

        worker.finished.connect(_cleanup)
        worker.start()
        self.busyChanged.emit()
        return worker

    @Slot()
    def refreshLibrary(self):
        if self._net_busy():
            return
        self._set_status("正在刷新文案库…")
        self._auto_pull()

    def begin_startup(self):
        """启动页显示出来后调用：开始首拉。已收尾（如 NO_NET）直接返回。"""
        if self._startup_settled:
            return
        self._auto_pull()
        # _auto_pull 因忙/NO_NET 静默返回时不能让启动页永远等下去
        if self._net_busy() is False:
            self._settle_startup()

    def _settle_startup(self):
        if not self._startup_settled:
            self._startup_settled = True
            self.startupSettled.emit()
        # 启动收尾后顺带查一次程序更新（只查不下，有新版才出声）
        if not self._app_checked:
            self._app_checked = True
            QTimer.singleShot(1500, self._check_app_update)

    # ---------- 程序自更新 ----------
    appUpdateAvailable = Property(
        bool,
        lambda self: bool(self._app_remote)
        and self._app_remote != APP_BUILD
        and not self._restart_needed,
        notify=appUpdateChanged)
    appRestartNeeded = Property(bool, lambda self: self._restart_needed,
                                notify=appUpdateChanged)
    appBuild = Property(str, lambda self: APP_BUILD, constant=True)
    appRemote = Property(str, lambda self: self._app_remote,
                         notify=appUpdateChanged)
    appDlActive = Property(bool, lambda self: self._app_active,
                           notify=appUpdateChanged)
    appUpdateProgress = Property(float, lambda self: self._app_progress,
                                 notify=appUpdateChanged)

    def _set_app_progress(self, frac):
        self._app_progress = frac
        self.appUpdateChanged.emit()

    def _check_app_update(self):
        if os.environ.get("CAPTIONQR_NO_NET"):
            return
        self._app_idx = 0
        self._app_check_try()

    def _app_check_try(self):
        w = NetWorker(APP_BASES[self._app_idx]
                      + "/app_version.txt?r=%d" % int(time.time()))
        w.done.connect(self._on_app_version)
        w.failed.connect(self._on_app_version_failed)
        self._spawn_net(w)

    def _on_app_version_failed(self, _e):
        if self._app_idx + 1 < len(APP_BASES):
            self._app_idx += 1
            self._app_check_try()
        elif self._app_manual:
            self._app_manual = False
            self._set_status("检查更新失败：所有源都连不上，请检查网络后重试")
        # 自动检查全灭静默：程序更新检查不打扰用户

    def _on_app_version(self, raw):
        v = raw.decode("utf-8", "replace").strip()
        if not v:
            return
        self._app_remote = v
        self._app_base = APP_BASES[self._app_idx]
        self.appUpdateChanged.emit()
        if v != APP_BUILD:
            self._set_status(
                "程序有新版（%s）：点右上角「更新程序」，不用重装" % v)
        elif self._app_manual:
            self._set_status("程序已是最新（%s）" % APP_BUILD)
        self._app_manual = False

    @Slot()
    def checkAppUpdateNow(self):
        """设置页手动检查：有结果（新版/已是最新/失败）都出声。"""
        if os.environ.get("CAPTIONQR_NO_NET") or self._restart_needed:
            return
        self._app_manual = True
        self._app_idx = 0
        self._set_status("正在检查程序更新…")
        self._app_check_try()

    @Slot()
    def applyAppUpdate(self):
        if not self._app_remote or self._restart_needed or self._app_active:
            return
        self._set_status("正在下载程序更新…")
        self._app_dl = {}
        self._app_active = True
        self._set_app_progress(0.0)
        # 源序：答出版本号的源优先，其余依次兜底——单个源断连不许
        # 让整次更新失败（2026-12-07 现场：镜像源中途断连直接报错）
        bases = [self._app_base] if self._app_base else []
        bases += [b for b in APP_BASES if b not in bases]
        self._app_bases = bases
        self._app_dl_try("backend.py", 0)

    def _app_dl_try(self, name, base_idx):
        if base_idx >= len(self._app_bases):
            self._app_active = False
            self._set_app_progress(-1.0)
            self._set_status("程序更新下载失败：所有下载源都不可用")
            return
        idx = APP_FILES.index(name)
        w = NetWorker("%s/qml/%s?r=%d"
                      % (self._app_bases[base_idx], name,
                         int(time.time())))
        w.progress.connect(
            lambda f: self._set_app_progress((idx + f) / len(APP_FILES)))
        w.done.connect(lambda raw, n=name: self._on_app_file(n, raw))
        w.failed.connect(
            lambda e, n=name, i=base_idx: self._app_dl_try(n, i + 1))
        self._spawn_net(w)

    def _on_app_file(self, name, raw):
        self._app_dl[name] = raw
        if name == "backend.py":
            self._app_dl_try("Main.qml", 0)
            return
        # 两件齐了才落地：先校验（能编译、带版本号），再逐个换
        try:
            src = self._app_dl["backend.py"].decode("utf-8")
            compile(src, "backend.py", "exec")
            if "APP_BUILD" not in src:
                raise ValueError("bad backend")
            if "backend" not in self._app_dl["Main.qml"].decode("utf-8"):
                raise ValueError("bad qml")
        except Exception:
            self._app_active = False
            self._set_app_progress(-1.0)
            self._set_status("程序更新校验失败，已放弃（仍用当前版本）")
            return
        d = os.path.join(_app_dir(), "app", "qml")
        try:
            os.makedirs(d, exist_ok=True)
            for fn in APP_FILES:
                p = os.path.join(d, fn)
                if os.path.isfile(p):
                    with open(p, "rb") as f:
                        old = f.read()
                    with open(p + ".bak", "wb") as f:
                        f.write(old)
                tmp = p + ".new"
                with open(tmp, "wb") as f:
                    f.write(self._app_dl[fn])
                os.replace(tmp, p)
        except OSError as e:
            self._app_active = False
            self._set_app_progress(-1.0)
            self._set_status("程序更新写入失败：%s" % e)
            return
        self._app_active = False
        self._set_app_progress(-1.0)
        self._restart_needed = True
        self.appUpdateChanged.emit()
        self._set_status("程序已更新到 %s，重启后生效" % self._app_remote)

    @Slot()
    def restartApp(self):
        from PySide6.QtCore import QProcess
        from PySide6.QtWidgets import QApplication
        args = [a for a in sys.argv[1:] if a != "--selftest"]
        if getattr(sys, "frozen", False):
            # 子进程等父进程彻底退出（含引导器删完临时目录）才初始化
            # Qt——光剥环境变量还不够稳，等待握手把竞态整类消掉
            args = ["--fyp-wait-pid", str(os.getpid())] + args
            # onefile 自重启必须剥掉父进程的 PyInstaller 环境变量
            # （_PYI_APPLICATION_HOME_DIR 等）：子进程继承的话会去用
            # 父进程的临时解压目录，父进程一退出目录被删，子进程就
            # 加载不到 Qt 平台插件（"no Qt platform plugin" 弹窗）。
            # 剥干净后子进程自己重新解压、独立启动，不再赛跑。
            from PySide6.QtCore import QProcessEnvironment
            env = QProcessEnvironment.systemEnvironment()
            for key in list(env.keys()):
                if key.startswith("_PYI") or key in (
                        "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
                    env.remove(key)
            proc = QProcess()
            proc.setProgram(sys.executable)
            proc.setArguments(args)
            proc.setWorkingDirectory(_app_dir())
            proc.setProcessEnvironment(env)
            proc.startDetached()
        else:
            QProcess.startDetached(
                sys.executable,
                [os.path.join(_HERE, "FYPQml.py")] + args, _app_dir())
        QApplication.quit()

    def _auto_pull(self):
        if self._net_busy() or os.environ.get("CAPTIONQR_NO_NET"):
            return
        self._pull_idx = 0
        self._pull_try()

    def _pull_try(self):
        url = PULL_URLS[self._pull_idx]
        sep = "&" if "?" in url else "?"
        self._net = NetWorker(url + sep + "r=%d" % int(time.time()))
        self._net.done.connect(self._on_pull_done)
        self._net.failed.connect(self._on_pull_failed)
        self._spawn_net(self._net)

    def _on_pull_failed(self, e):
        if self._pull_idx + 1 < len(PULL_URLS):
            self._pull_idx += 1
            self._pull_try()
        else:
            self._set_status("检查更新失败：所有源都连不上，请检查网络后点刷新重试")
            self._settle_startup()

    def _on_pull_done(self, raw):
        try:
            cloud_shows, cloud_rev, removed = parse_library(raw)
        except ValueError:
            self._set_status("检查更新失败：云端库格式不对")
            self._settle_startup()
            return
        if cloud_rev <= self._rev:
            self._set_status("文案库已是最新（第 %d 版）" % self._rev)
            self._settle_startup()
            return
        keep_id = self.current_id
        added, updated, deleted = merge_cloud(self.shows, cloud_shows,
                                              removed)
        # 待搜清单里已入库的清掉（Ye 搜完发布后自动消失）
        wi = self.settings.get("watch_items") or []
        if wi:
            kept = [x for x in wi if not _name_in_library(
                x.get("name", ""), x.get("cn", ""), x.get("en", ""),
                self.shows)]
            if len(kept) != len(wi):
                self.settings["watch_items"] = kept
                self._persist_settings()
                self.watchChanged.emit()
        self._rev = cloud_rev
        self.revChanged.emit()
        self._persist()
        if self._cur() is None and self.shows:
            self.current_id = self.shows[0]["id"]
        else:
            self.current_id = keep_id
        self._sync_checked([self.current_id] if self.current_id else [])
        self._refresh_model()
        self._recompute_qr()
        # 云端更新可能改了编辑中的剧：通知编辑区按干净/脏规则处理
        self.editChanged.emit()
        self._set_status(
            "文案库已更新到第 %d 版：新增 %d 部，更新 %d 部，删除 %d 部"
            % (cloud_rev, added, updated, deleted))
        self._settle_startup()

    # ---------- 公共盘监视 ----------
    watchDirs = Property(
        "QVariantList",
        lambda self: list(self.settings.get("watch_dirs") or []),
        notify=watchChanged)
    watchStatus = Property(str, lambda self: self._watch_status,
                           notify=watchChanged)
    watchItems = Property(
        "QVariantList",
        lambda self: list(self.settings.get("watch_items") or []),
        notify=watchChanged)
    watchPendingCount = Property(
        int,
        lambda self: sum(1 for x in
                         (self.settings.get("watch_items") or [])
                         if x.get("status") == "pending"),
        notify=watchChanged)

    @staticmethod
    def _clean_watch_path(path):
        p = (path or "").strip()
        # FolderDialog 给 file:// URL：UNC 是 file://server/share，
        # 还原成 \\server\share；本地盘 file:///D:/x → D:/x。
        if p.startswith("file://"):
            rest = urllib.parse.unquote(p[7:])
            if rest.startswith("/") and len(rest) > 2 and rest[2] == ":":
                p = rest[1:]
            elif rest.startswith("/"):
                p = rest
            else:
                p = "\\\\" + rest.replace("/", "\\")
        return p

    @Slot(str, str)
    def addWatchDir(self, path, cat):
        p = self._clean_watch_path(path)
        if not p:
            return
        dirs = self.settings.get("watch_dirs") or []
        if not any(d.get("path") == p for d in dirs):
            dirs.append({"path": p,
                         "cat": cat if cat in CATS else "美剧"})
            self.settings["watch_dirs"] = dirs
            self._persist_settings()
            self.watchChanged.emit()
        self._scan_watch(manual=True)

    @Slot(int, str, str)
    def updateWatchDir(self, idx, path, cat):
        dirs = self.settings.get("watch_dirs") or []
        if 0 <= idx < len(dirs):
            dirs[idx] = {"path": self._clean_watch_path(path),
                         "cat": cat if cat in CATS else "美剧"}
            self.settings["watch_dirs"] = dirs
            self._persist_settings()
            self.watchChanged.emit()
            self._scan_watch(manual=True)

    @Slot(int)
    def removeWatchDir(self, idx):
        dirs = self.settings.get("watch_dirs") or []
        if 0 <= idx < len(dirs):
            del dirs[idx]
            self.settings["watch_dirs"] = dirs
            self._persist_settings()
            self.watchChanged.emit()

    @Slot()
    def scanWatchNow(self):
        self._scan_watch(manual=True)

    def _scan_watch(self, manual):
        dirs = [d for d in (self.settings.get("watch_dirs") or [])
                if d.get("path")]
        if not dirs or self._watch_scanning:
            if manual and not dirs:
                self._watch_status = "还没添加监视文件夹"
                self.watchChanged.emit()
            return
        self._watch_scanning = True
        if manual:
            self._watch_status = "正在扫描公共盘…"
            self.watchChanged.emit()
        w = _ScanWorker(dirs, self.shows,
                        self.settings.get("watch_ignored") or [])
        w.done.connect(
            lambda items, err, m=manual:
            self._on_watch_scanned(items, err, m))
        self._workers.add(w)
        w.finished.connect(lambda w=w: (self._workers.discard(w),
                                        w.deleteLater()))
        w.start()

    def _on_watch_scanned(self, items, err, manual):
        self._watch_scanning = False
        if err and not items:
            # 共享全断开：只留一行状态，自动扫描不打扰主状态栏，
            # 旧待搜清单保留不清空。
            self._watch_status = err
            self.watchChanged.emit()
            return
        old = self.settings.get("watch_items") or []
        old_by = {(x.get("key") or x.get("folder", "")): x
                  for x in old}
        merged = []
        new_pending = 0
        for x in items:
            prev = old_by.get(x.get("key") or x["folder"])
            if prev:
                x["found_at"] = prev.get("found_at", x["found_at"])
                x["pushed"] = bool(prev.get("pushed"))
                if prev.get("status") == "pending":
                    x["status"] = "pending"
            elif x["status"] == "pending":
                new_pending += 1
            merged.append(x)
        self.settings["watch_items"] = merged
        self._persist_settings()
        n_pend = sum(1 for x in merged if x["status"] == "pending")
        n_conf = len(merged) - n_pend
        if merged:
            self._watch_status = "待搜 %d 部%s" % (
                n_pend, " · 待确认 %d 部" % n_conf if n_conf else "")
        else:
            self._watch_status = "公共盘没有新剧"
        if err:
            self._watch_status += "（" + err + "）"
        self.watchChanged.emit()
        if new_pending:
            self._set_status("公共盘发现 %d 部新剧，已进待搜清单"
                             % new_pending)
            if self.settings.get("token") \
                    and not os.environ.get("CAPTIONQR_NO_NET"):
                self._do_push_pending(self.settings["token"])
        elif manual and not merged:
            self._set_status("公共盘没有新剧")

    @Slot(str)
    def confirmWatchItem(self, key):
        for x in self.settings.get("watch_items") or []:
            if (x.get("key") or x.get("folder")) == key:
                x["status"] = "pending"
        self._persist_settings()
        self.watchChanged.emit()

    @Slot(str)
    def ignoreWatchItem(self, key):
        items = self.settings.get("watch_items") or []
        gone = [x for x in items
                if (x.get("key") or x.get("folder")) == key]
        self.settings["watch_items"] = [
            x for x in items
            if (x.get("key") or x.get("folder")) != key]
        ignored = self.settings.get("watch_ignored") or []
        for x in gone:
            if x.get("folder") not in ignored:
                ignored.append(x.get("folder"))
        self.settings["watch_ignored"] = ignored
        self._persist_settings()
        self.watchChanged.emit()

    @Slot()
    def pushPending(self):
        token = self.settings.get("token") or ""
        if not token:
            self._token_purpose = "pending"
            self.tokenRequired.emit()
            return
        self._do_push_pending(token)

    def _do_push_pending(self, token):
        items = self.settings.get("watch_items") or []
        if not any(x.get("status") == "pending" for x in items):
            self._watch_status = "没有待搜新剧，不用推"
            self.watchChanged.emit()
            return
        url, data, headers = pending_payload(items, token)
        w = NetWorker(url, data=data, headers=headers)
        w.done.connect(lambda _r: self._on_pending_pushed())
        w.failed.connect(
            lambda e: self._set_status("待搜清单推送失败：%s" % e))
        self._spawn_net(w)
        self._set_status("正在推送待搜清单…")

    def _on_pending_pushed(self):
        for x in self.settings.get("watch_items") or []:
            if x.get("status") == "pending":
                x["pushed"] = True
        self._persist_settings()
        self.watchChanged.emit()
        self._set_status("待搜清单已推云端，搜到文案入库后手机自动更新")

    @Slot()
    def publish(self):
        token = self.settings.get("token") or ""
        if not token:
            self._token_purpose = "publish"
            self.tokenRequired.emit()
            return
        self._do_publish(token)

    @Slot(str)
    def setTokenAndPublish(self, token):
        token = token.strip()
        if not token:
            return
        self.settings["token"] = token
        self._persist_settings()
        if getattr(self, "_token_purpose", "publish") == "pending":
            self._token_purpose = "publish"
            self._do_push_pending(token)
        else:
            self._do_publish(token)

    def _do_publish(self, token):
        if self._net_busy():
            self._set_status("上一个网络操作还没完成")
            return
        new_rev = self._rev + 1
        url, data, headers = publish_payload(self.shows, new_rev, [],
                                             token)
        self._net = NetWorker(url, data=data, headers=headers)
        self._net.done.connect(lambda _r: self._on_published(new_rev, token))
        self._net.failed.connect(
            lambda e: self._set_status("发布失败：%s" % e))
        self._spawn_net(self._net)
        self._set_status("正在发布第 %d 版…" % new_rev)

    def _on_published(self, new_rev, token):
        self._rev = new_rev
        self.revChanged.emit()
        self._persist()
        self._set_status("已发布文案库第 %d 版，同事端点「刷新」即可更新"
                         % new_rev)
        # 后备源同步（best-effort）：失败不影响主发布，只在状态栏留一行。
        url, data, headers = space_payload(self.shows, new_rev, [], token)
        self._net2 = NetWorker(url, data=data, headers=headers)
        self._net2.failed.connect(
            lambda e: self._set_status(
                "已发布第 %d 版，但后备源同步失败：%s" % (new_rev, e)))
        self._spawn_net(self._net2)
