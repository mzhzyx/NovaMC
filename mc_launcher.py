# -*- coding: utf-8 -*-
"""
NovaMC Launcher - 单文件 Minecraft Java 版启动器
功能: 微软/Xbox 正版登录、离线登录、官方/镜像游戏下载器、私服直连、内存优化工具、现代动效 UI
python MC_Launcher.py 运行；PyInstaller 打包为单文件 exe
"""
import os
import re
import io
import sys
import html as html_mod
import json
import time
import uuid
import ctypes
import hashlib
import base64
import shutil
import socket
import zipfile
import platform
import threading
import subprocess
import datetime
import random
import math
import traceback
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, urlencode, unquote

import requests

try:
    import pyi_splash  # PyInstaller 启动画面：双击 exe 后由引导程序立即显示
except Exception:
    pyi_splash = None


def ui_scale_factor():
    """3.1.3：按物理分辨率与 Windows 缩放计算 UI 缩放，低像素屏不再内部过大。"""
    override = os.environ.get("NOVAMC_UI_SCALE")
    if override:
        try:
            return round(max(0.60, min(1.30, float(override))), 3)
        except Exception:
            pass
    if os.name != "nt":
        return 1.0
    try:
        user32 = ctypes.windll.user32
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
        w = int(user32.GetSystemMetrics(0))
        h = int(user32.GetSystemMetrics(1))
        try:
            dpi = int(user32.GetDpiForSystem())
        except Exception:
            try:
                hdc = user32.GetDC(0)
                dpi = int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))
                user32.ReleaseDC(0, hdc)
            except Exception:
                dpi = 96
        # 以 1080p 为 0.85、1440p 为 1.0；再抵消 Windows 125%/150% 缩放
        if h >= 1400:
            target = 1.0
        elif h >= 1080:
            target = 0.85
        elif h >= 900:
            target = 0.82
        elif h >= 768:
            target = 0.78
        else:
            target = 0.72
        factor = target * 96.0 / max(96, dpi)
        return round(max(0.60, min(1.30, factor)), 3)
    except Exception:
        return 1.0


UI_SCALE = ui_scale_factor()
# 必须在 QApplication 创建前设置；Qt 会把所有字体、间距、固定尺寸统一缩放。
os.environ.setdefault("QT_SCALE_FACTOR", str(UI_SCALE))

# 3.2.2：用户可调字体倍率。默认 1.59（较 3.2.0 的 1.06 放大 50%），范围 0.85~2.00。
# 与 UI_SCALE 叠加：实际字号 = 基准字号 × UI_SCALE × FONT_SCALE。
FONT_MIN, FONT_MAX, FONT_DEFAULT = 0.85, 2.00, 1.59


def load_font_scale():
    try:
        return round(max(FONT_MIN, min(FONT_MAX,
                        float(load_cfg().get("font_scale", FONT_DEFAULT)))), 2)
    except Exception:
        return FONT_DEFAULT

FONT_SCALE = load_font_scale()


def fs(n):
    """3.2.0：把基准字号按用户字体倍率缩放（QSS 里的 px 字号走这里）。"""
    return max(8, int(round(n * FONT_SCALE)))


def fpt(n):
    """3.2.0：QFont 用的 point 字号，按用户字体倍率缩放。"""
    return max(7, int(round(n * FONT_SCALE)))

from PySide6.QtCore import (
    Qt, QThread, Signal, QObject, QTimer, QPropertyAnimation, QEasingCurve,
    QRect, QRectF, QPoint, QSize, Property, QParallelAnimationGroup, QEvent, QUrl, QProcess
)
from PySide6.QtGui import (
    QColor, QBrush, QPainter, QPainterPath, QFont, QLinearGradient, QCursor,
    QPen, QDesktopServices, QFontDatabase, QImage, QPixmap, QIcon, QFontMetrics, QMovie
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QLineEdit, QComboBox, QSlider, QProgressBar, QListWidget, QGridLayout,
    QListWidgetItem, QPlainTextEdit, QFileDialog, QMessageBox, QDialog,
    QCheckBox, QSpinBox, QGraphicsDropShadowEffect, QSizePolicy, QAbstractItemView,
    QTabWidget, QMenu, QButtonGroup, QAbstractButton, QGraphicsOpacityEffect, QScrollArea, QSplashScreen,
    QAbstractScrollArea, QScrollBar,
    QColorDialog, QToolButton, QStyle, QStyleOptionButton,
    QSystemTrayIcon, QGraphicsBlurEffect
)

VER = "4.0.1"
# 4.0.0 BETA：显示用版本标签（VER 保持纯数字以便版本比较）
VER_LABEL = "4.0.1"
# 3.0.7：启动页纯文字等待最少停留 3 秒，游戏启动纯文字等待最少停留 5 秒
STARTUP_MIN_MS = 3000
LAUNCH_MIN_MS = 5000
# 3.0.2：主页不再展示紫色大字版本号，LATEST_RELEASE 仅用于内部版本清单与文案
LATEST_RELEASE = "26.3"
# 3.0.6：打包时 exe 名为 NovaMC_Lite_3.0.6，运行时据此切换到精简功能集
LITE = "lite" in os.path.basename(sys.argv[0]).lower()
APP = "NovaMC Lite" if LITE else "NovaMC"
APP_ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAABA0lEQVR42u3bwQ0CIRCFYfow3q3DeizBOmzAZqzAdjB7cKPZZVkGjPDmJ5kLp5kvgXDghWBY10uMvVZovXoe9qcoCoObIQ7HU1Qt18NnETwMn0SYzogngMWd4BrgfUt6A5gRAAAAAL8An09FAAAAwFz3W1zU+fn4qhYNt+oXgH8A1CDIAFgRAFACsCB0D7DWIAAbAKUIQwJM+60QABgVoBUCACMDtEAYHqAWAQAFgBoEGYAcgnuAFIIUgAUBADWAUgRJgBIEAFQB9iIAoAywB0EeIIcAgAeALQQAvACkEFwBrCEA0DsAX2QA4J8gAAAAAMCYAERmACA1Rm6Q5CjZYZ/p8Rca92+RYWIC6QAAAABJRU5ErkJggg=="
)
ABOUT_TEXT = """NovaMC 3.x系列
Product By mzhzyx
QQ群1131970789
QQ 2807043960
VX mzhzyx_p
Email zyx7263@qq.com"""
BILIBILI_URL = "https://space.bilibili.com/3493094416714362"


# ---------------------------------------------------------------------------
# 4.0.0：蓝奏云更新源（匿名读取分享文件夹，免登录浏览器直下）
# 分享页 HTML 内嵌 lx/k/t/fid，POST filemoreajax.php 分页拿文件列表；
# 无需账号、无需 API Key。链接在设置页配置，留空则跳过检查。
# ---------------------------------------------------------------------------
LANZOU_HOSTS = ("https://www.lanzout.com", "https://www.lanzouo.com",
                "https://www.lanzoux.com", "https://www.lanzoui.com",
                "https://lanzou.com")


def lz_hosts_from(url):
    """把用户配置的分享链接域名放到首位，其余做备用。"""
    out = []
    try:
        from urllib.parse import urlparse as _up
        p = _up(url if "://" in url else "https://" + url)
        if p.hostname:
            out.append("https://" + p.hostname)
    except Exception:
        pass
    for h in LANZOU_HOSTS:
        if h not in out:
            out.append(h)
    return out


def lz_parse_share(html, pwd=""):
    """从分享页 HTML 解析文件夹列表所需参数。"""
    def first(pats):
        for pat in pats:
            m = re.search(pat, html or "")
            if m:
                return m.group(1)
        return None
    lx = first([r"'lx'\s*:\s*'?(\d)'?"])
    k = first([r"var\s+\w{6}\s*=\s*'([0-9a-zA-Z]{15,})'"])
    t = first([r"var\s+\w{6}\s*=\s*'(\d{10})'"])
    fid = first([r"'fid'\s*:\s*'?(\d+)'?"])
    uid = first([r"'uid'\s*:\s*'(\d+)'"])
    puid = first([r"'puid'\s*:\s*'([^']+)'"])
    up = first([r"'up'\s*:\s*(\d+)"]) or "1"
    ls = first([r"'ls'\s*:\s*(\d+)"]) or "1"
    rep = first([r"'rep'\s*:\s*'(\d+)'"]) or "0"
    if not all((lx, k, t, fid)):
        return None
    return {"lx": lx, "k": k, "t": t, "fid": fid, "uid": uid or "",
            "puid": puid or "", "up": up, "ls": ls, "rep": rep,
            "pwd": pwd or ""}


def lz_list_folder(share_url, pwd="", timeout=12):
    """匿名读取蓝奏云分享文件夹，返回 [{name,time,size,url}, ...]；失败返回 (None, error)。"""
    if not share_url or not str(share_url).strip():
        return None, "未配置蓝奏云分享链接"
    share_url = str(share_url).strip()
    if "://" not in share_url:
        share_url = "https://" + share_url.lstrip("/")
    last_err = "无法读取分享页"
    for host in lz_hosts_from(share_url)[:3]:
        try:
            s = requests.Session()
            s.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
                "Referer": host + "/",
            })
            # 统一用当前 host 打开同一路径，适配域名切换
            from urllib.parse import urlparse as _up
            path = _up(share_url).path
            r = s.get(host + path, timeout=timeout)
            r.encoding = "utf-8"
            html = r.text
            # 反爬：acw_sc__v2 挑战时重试一次
            if "acw_sc__v2" in html or "arg2" in html:
                html = lz_pass_acw(html, s, host + path, timeout)
            info = lz_parse_share(html, pwd)
            if not info:
                last_err = "分享页解析失败（可能链接无效或需提取码）"
                continue
            files = []
            api = host.rstrip("/") + "/filemoreajax.php?file=" + str(info.get("fid") or "")
            for page in range(1, 30):
                data = dict(info)
                data["pg"] = page
                resp = s.post(api, data=data, timeout=timeout,
                              headers={"X-Requested-With": "XMLHttpRequest"})
                try:
                    j = resp.json()
                except Exception:
                    j = json.loads(resp.text)
                zt = j.get("zt")
                if zt == 3:
                    return None, "提取码错误"
                if zt == 4:
                    continue
                text = j.get("text") or []
                if isinstance(text, str):
                    try:
                        text = json.loads(text)
                    except Exception:
                        text = []
                for f in text:
                    if not isinstance(f, dict):
                        continue
                    name = f.get("name_all") or f.get("name") or ""
                    fid = f.get("id") or ""
                    files.append({
                        "name": name,
                        "time": f.get("time", ""),
                        "size": f.get("size", ""),
                        "url": (host.rstrip("/") + "/" + str(fid)) if fid else "",
                    })
                if zt == 2:
                    break
            if files:
                return files, None
            last_err = "分享文件夹内没有文件"
        except Exception as e:
            last_err = str(e)
            log_line("lanzou list: " + str(e))
    return None, last_err


def lz_pass_acw(html, sess, url, timeout):
    """处理蓝奏云 acw_sc__v2 反爬 cookie 挑战（标准公开算法）。
    兼容 arg1 / arg2 两种变量名，并对当前 host 设置 cookie。"""
    try:
        m = (re.search(r"var\s+arg[12]\s*=\s*'([0-9a-fA-F]+)'", html) or
             re.search(r"arg[12]\s*=\s*'([0-9a-fA-F]+)'", html))
        if not m:
            return html
        arg = m.group(1)
        pos = [15, 35, 29, 24, 33, 16, 1, 38, 10, 9, 19, 31, 40, 27, 22, 23,
               25, 13, 6, 11, 39, 18, 20, 8, 14, 21, 32, 26, 2, 30, 7, 4,
               17, 5, 3, 28, 34, 37, 12, 36]
        key = "3000176000856006061501533003690027800375"
        s = "".join(arg[p] if p < len(arg) else "" for p in pos)
        out = []
        for i in range(0, len(s), 2):
            out.append("%02x" % (int(s[i:i+2], 16) ^ int(key[i:i+2], 16)))
        from urllib.parse import urlparse as _up
        host = (_up(url).hostname or "www.lanzouo.com").lstrip("www.")
        sess.cookies.set("acw_sc__v2", "".join(out), domain="." + host if "." in host else ".lanzouo.com")
        sess.cookies.set("acw_sc__v2", "".join(out), domain=".lanzouo.com")
        r = sess.get(url, timeout=timeout)
        r.encoding = "utf-8"
        return r.text
    except Exception:
        return html


def lz_read_text(file_url, pwd="", timeout=12):
    """读取蓝奏云分享的 txt 正文。匿名：下载页 sign → ajaxm.php → dlink。失败返回 (None, error)。"""
    if not file_url:
        return None, "无文件链接"
    if "://" not in file_url:
        file_url = "https://" + file_url.lstrip("/")
    from urllib.parse import urlparse as _up
    host = "https://" + (_up(file_url).hostname or "www.lanzouo.com")
    try:
        s = requests.Session()
        s.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Referer": host + "/",
        })
        r = s.get(file_url, timeout=timeout)
        r.encoding = "utf-8"
        html = r.text
        if "acw_sc__v2" in html:
            html = lz_pass_acw(html, s, file_url, timeout)
        # 无密码文件：iframe src 里含 sign
        m = re.search(r"<iframe[^>]+src=\"(/[^\"]+)\"", html)
        if not m:
            m = re.search(r"var\s+\w+\s*=\s*'([^']*sign=[^']*)'", html)
        sign = ""
        if m:
            frag = m.group(1)
            sm = re.search(r"sign=([0-9a-zA-Z]+)", frag)
            if sm:
                sign = sm.group(1)
        if not sign:
            return None, "无法解析下载签名（可能需提取码）"
        ajax = s.post(host + "/ajaxm.php", data={
            "action": "downprocess", "sign": sign, "ves": 1, "p": pwd or "",
        }, timeout=timeout)
        j = ajax.json()
        if int(j.get("zt") or 0) != 1:
            return None, "获取下载链接失败(zt=%s)" % j.get("zt")
        durl = (j.get("dom") or "").rstrip("/") + "/file/" + (j.get("url") or "")
        if not j.get("dom") or not j.get("url"):
            return None, "下载链接不完整"
        rr = s.get(durl, timeout=timeout, headers={"Referer": host + "/"})
        rr.raise_for_status()
        for enc in ("utf-8", "gbk", "utf-8-sig"):
            try:
                return rr.content.decode(enc), None
            except UnicodeDecodeError:
                continue
        return rr.content.decode("utf-8", "ignore"), None
    except Exception as e:
        log_line("lanzou read: " + str(e))
        return None, str(e)


def lz_title_version(share_url, timeout=12):
    """密码分享页无法匿名列举文件时，从分享标题/文件夹名解析版本号。"""
    try:
        from urllib.parse import urlparse as _up
        path = _up(share_url if "://" in share_url else "https://" + share_url).path
        for host in lz_hosts_from(share_url)[:3]:
            try:
                s = requests.Session()
                s.headers.update({
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
                    "Referer": host + "/",
                })
                r = s.get(host + path, timeout=timeout)
                r.encoding = "utf-8"
                html = r.text
                m = re.search(r"<title>([^<]+)</title>", html, re.I)
                name = m.group(1) if m else ""
                if not name:
                    m = re.search(r"var\s+\w+\s*=\s*'([^']+)'", html)
                    name = m.group(1) if m else ""
                vm = re.search(r"(\d+\.\d+(?:\.\d+)?)", name)
                if vm:
                    return vm.group(1)
            except Exception:
                continue
    except Exception:
        pass
    return ""


def fetch_lanzou_update(share_url, pwd="", timeout=12):
    """4.0.0：完整更新检查。返回 dict{mtime,version,notes,url,error}。
    优先从分享文件夹文件名解析版本；密码分享无法列目录时回退到分享标题。"""
    files, err = lz_list_folder(share_url, pwd, timeout)
    if err:
        ver = lz_title_version(share_url, timeout)
        if ver:
            return {"mtime": 0, "version": ver, "notes": "", "url": share_url, "error": ""}
        return {"mtime": 0, "version": "", "notes": "", "url": "", "error": err}
    # mtime：用文件时间字符串做签名（蓝奏云不暴露统一 mtime）
    sig = "|".join("%s%s" % (f.get("name"), f.get("time")) for f in files)
    mtime = int(hashlib.md5(sig.encode("utf-8", "ignore")).hexdigest()[:12], 16)
    versions = []
    log_file = None
    for f in files:
        name = f.get("name") or ""
        m = re.match(r"^.*?(\d+\.\d+(?:\.\d+)?)\s*(?:BETA)?\s*\.exe$", name, re.I)
        if m:
            versions.append(m.group(1))
        if "更新日志" in name and name.lower().endswith((".txt", ".md")):
            log_file = f
    version = max(versions, key=parse_version) if versions else lz_title_version(share_url, timeout)
    notes = ""
    if log_file:
        text, terr = lz_read_text(log_file.get("url"), pwd, timeout)
        if text and not terr:
            notes = extract_version_notes(text, version) or "-修复已知问题"
        else:
            notes = "-修复已知问题"
            log_line("蓝奏云日志读取失败：%s" % terr)
    return {"mtime": mtime, "version": version, "notes": notes,
            "url": share_url, "error": ""}

# 4.0.0：更新源改为蓝奏云（免登录浏览器直下，匿名可读分享文件夹）。
# LANZOU_URL / LANZOU_PWD 由设置页配置；留空则不检查更新。
LANZOU_URL = "https://mzhzyx.lanzout.com/b01jtmfx3e"
LANZOU_PWD = "crsb"
LANZOU_FULL_URL = "https://mzhzyx.lanzout.com/ij9TW4jasnni"
LANZOU_LITE_URL = "https://mzhzyx.lanzout.com/iJ6cT4jasnrc"
SUPPORT_QR = "support_qr.jpg"
# 3.2.0：支持方式改为爱发电（原微信收款码截图无法被微信识别）
AIFADIAN_URL = "https://ifdian.net/a/mzhzyx"
# 3.0.0：主界面中英双语（仅翻译静态界面文字，动态新闻 / 版本 / 日志保持原样）
I18N = {
    "zh": {},
    "en": {
        "准备就绪": "Ready", "游戏主页": "Home", "版本下载": "Download", "私服直连": "Servers",
        "实用工具": "Tools", "设置": "Settings", "  游 戏 主 页": "  H  O  M  E",
        "  版 本 下 载": "  D  O  W  N  L  O  A  D", "  私 服 直 连": "  S  E  R  V  E  R  S",
        "  实 用 工 具": "  T  O  O  L  S", "  设 置": "  S  E  T  T  I  N  G  S",
        "让每一次启动都轻盈": "Make every launch lighter", "Minecraft 新闻": "Minecraft News",
        "正在加载新闻…": "Loading news…", "关于": "About", "千万不要点击": "DO NOT CLICK",
        "游戏目录": "Game directory", "Java 安装目录": "Java directory", "Java 路径": "Java path",
        "浏览": "Browse", "导入已有 MC 目录": "Import MC folder", "导入已有 Java": "Import Java",
        "微软 Client ID": "Microsoft Client ID", "窗口尺寸：": "Window size:",
        "全屏启动": "Fullscreen", "游戏退出后关闭启动器": "Close launcher after game exits",
        "版本隔离（默认开启）：存档/模组/配置保存在 versions\\<版本> 文件夹内":
            "Version isolation (on): saves/mods/config in versions\\<version>",
        "启动游戏后自动使用简体中文界面（写入该版本目录的 options.txt）":
            "Use Simplified Chinese in game (writes options.txt)",
        "迁移根目录存档到所选版本": "Migrate saves to selected version",
        "界面主题：": "Theme:", "颜色版": "Colors", "游戏进程优先级：": "Game priority:",
        "正常": "Normal", "高于正常": "Above normal", "高": "High",
        "恢复默认设置": "Reset settings", "启 动 游 戏": "LAUNCH GAME",
        "正在准备启动...": "Preparing to launch…", "支持一下": "Support", "语言：": "Language:",
        "中文": "Chinese", "英语": "English", "软件壁纸": "Wallpaper",
        "选择壁纸": "Choose", "恢复默认": "Clear", "启动游戏后自动缩小到托盘":
            "Minimize to tray after game starts", "启用系统托盘": "Enable system tray",
        "复制信息": "Copy info", "查看免责声明": "View disclaimer", "关闭": "Close",
        "BiliBili主页": "BiliBili", "蓝奏云下载": "Lanzou Download", "支持一下喵": "Support me~",
        "最小化到托盘": "Minimize to tray", "退出程序": "Exit program",
        "记住我的选择": "Remember my choice", "启动中": "Launching",
        "启动中......": "Launching......",
        "显示主窗口": "Show window", "退出 NovaMC": "Quit NovaMC",
        "游戏已启动": "Game launched", "游戏已退出": "Game exited", "启动失败": "Launch failed",
        # 3.0.2：设置页分组小标题
        "路径与环境": "Paths & environment", "账号与登录": "Account & login",
        "个性化": "Personalization", "游戏": "Game", "系统": "System",
        "主题与性能": "Theme & performance",
        # 3.2.0：补全此前未覆盖的界面文案
        "更新服务器：": "Update server:", "检查更新": "Check for updates",
        "去网盘查看更新": "Check updates on Netdisk", "界面字体：": "UI font:",
        "爱发电支持": "Support via Aifadian", "字体大小": "Font size",
        "已准备就绪": "Ready", "游戏主页": "Home", "无": "None",
        "关闭程序": "Exit", "最小化": "Minimize",
        "当前账号": "Current account", "启动设置": "Launch settings",
        "内存占用：": "Memory:", "版本隔离": "Version isolation",
        # 3.2.1：补全本次新增提示文案
        "请先登录账号": "Please sign in first", "未检测到 Java": "Java not detected",
        "游戏目录不存在": "Game directory does not exist", "已打开游戏目录": "Game directory opened",
        # 3.2.3：液态玻璃外观
        "液态玻璃颜色：": "Liquid glass color:", "玻璃浓度：": "Glass opacity:",
        "启用软件壁纸后自动生效": "Active when wallpaper is enabled",
        "液态玻璃": "Liquid glass", "自定义玻璃色": "Custom glass color",
        "液态玻璃颜色已更新": "Liquid glass color updated",
        "外观设置仅在完整版提供": "Appearance settings available in full edition only",
    }
}

DISCLAIMER_TEXT = """适用对象：NovaMC（以下简称"本启动器"）及其下载、更新功能。

一、项目性质
本启动器是由 mzhzyx 独立开发的第三方 Minecraft 启动工具，与 Mojang Studios、Microsoft Corporation、Minecraft 官方及任何关联方均无隶属、授权、赞助或背书关系。"Minecraft" 及相关商标、标识归其各自权利人所有。

二、版权与正版立场
本启动器不内置、不捆绑、不分发任何 Minecraft 游戏本体、官方客户端文件、资源包、音乐、贴图或其他受版权保护的官方素材。
本启动器不提供、不鼓励任何绕过官方账号验证、正版校验（DRM）或授权机制的功能，亦不支持盗版、破解或"离线绕过登录"等用途。
使用本启动器需要用户自行持有合法有效的 Microsoft / Minecraft 账号，并遵守《Minecraft 最终用户许可协议》（EULA）。

三、下载功能说明（核心条款）
本启动器的下载功能仅提供资源索引与链接引导，不在本启动器服务器或本地存储、托管、上传、镜像或改写所下载的文件；实际文件由第三方源站提供，并受该源站自身的服务条款与版权声明约束。
下载列表中可能出现的整合包、模组（Mod）、资源包、地图等内容，其著作权、许可范围与合法性由原作者及发布者自行负责。用户应在下载使用前阅读并遵守原作者的授权说明（如是否允许二次分发、是否禁止商用等）。
本启动器不通过第三方渠道分发 Minecraft 官方客户端本体。涉及官方客户端的获取时，仅引导至 Mojang / Microsoft 官方渠道或通过官方公开接口进行，并遵循其服务条款。
用户不得利用本启动器下载、传播侵犯他人知识产权的内容，或从事违反所在地区法律法规的行为。
因第三方源站关停、链接失效、内容下架、版权方投诉、网络或政策原因导致某项资源不可下载，属正常情况，本启动器不承担由此产生的任何责任。

四、用户责任
用户应自行判断所下载内容的安全性、完整性与合法性，自行承担使用风险；建议下载前进行病毒查杀，并提前备份存档与配置文件。
用户应遵守 Minecraft EULA、各资源作者许可协议及所在地法律法规。
因用户使用、修改或传播第三方内容而产生的任何纠纷、损失或法律责任，由用户自行承担。

五、责任限制
本启动器按"现状"提供，不作任何明示或默示的保证（包括但不限于适销性、特定用途适用性、不侵权保证）。在法律允许的最大范围内，作者不对因使用或无法使用本启动器及其下载功能而产生的任何直接、间接、偶然、特殊或后果性损失（包括但不限于数据丢失、设备损坏、账号被封禁等）承担责任。

六、侵权投诉与联系
若您认为本启动器索引或链接的第三方内容侵犯了您的合法权益，请通过zyx7263@qq.com提交包含以下信息的投诉：权属证明、涉嫌侵权内容的具体名称与链接、您的联系方式。我们在核实后将第一时间移除相关索引或链接。

七、其他
本免责声明可由作者适时更新，更新后在本启动器内或项目页面公布即生效。若您不同意本声明，请停止使用本启动器。"""

BASE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NovaMC")
# 2.3.1：游戏与 Java 全部放进入 AppData 的共享目录，新旧版本共用、避免重复下载
SHARED_DIR = os.path.join(BASE, "SharedData")
DEFAULT_GAME_DIR = os.path.join(SHARED_DIR, ".minecraft")
DEFAULT_JAVA_DIR = os.path.join(SHARED_DIR, "runtime")
AVATAR_PATH = os.path.join(BASE, "avatar.png")
MS_AVATAR_PATH = os.path.join(BASE, "ms_avatar.png")
WALLPAPER_DIR = os.path.join(BASE, "wallpapers")
LOG_DIR = os.path.join(BASE, "logs")
CFG_PATH = os.path.join(BASE, "config.json")
ACC_PATH = os.path.join(BASE, "accounts.json")
MANIFEST_PATH = os.path.join(BASE, "manifest.json")
OFFICIAL_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
MIRROR_MANIFEST = "https://bmclapi2.bangbang93.com/mc/game/version_manifest_v2.json"
# 默认使用公开的 Entra v2 客户端，走设备码登录（无需在浏览器复制 code）。
# 该 ID 来自公开项目 mcauth3，已实测可申请设备码；自建 Azure 应用可覆盖。
V2_CLIENT_ID = "4a07b708-b86d-4365-a55f-f4f23ecb85ab"
# 官方 Minecraft 启动器的 Live Connect v1 ID，仅用于兼容回退（浏览器授权码流程）。
LEGACY_CLIENT_ID = "00000000402b5328"
DEFAULT_CLIENT_ID = V2_CLIENT_ID
AUTH_SCOPE = "XboxLive.signin offline_access openid profile email"
LIVE_AUTH_URL = "https://login.live.com/oauth20_authorize.srf"
LIVE_TOKEN_URL = "https://login.live.com/oauth20_token.srf"
LIVE_REDIRECT = "https://login.live.com/oauth20_desktop.srf"
LIVE_SCOPE = "service::user.auth.xboxlive.com::MBI_SSL"
# 2.5.1：Minecraft 官方新闻 API 直接提供标题与头图，比解析文章列表页稳定
NEWS_API_URL = "https://net-secondary.web.minecraft-services.net/api/v1.0/zh-cn/search"
NEWS_API_PARAMS = {"pageSize": 8, "sortType": "Recent", "category": "News"}


def release_major(version_id):
    """只保留 26.4 / 26.3 / 1.21.5 这类主版本号，去掉 snapshot / rc 等后缀。"""
    m = re.match(r"^(\d+(?:\.\d+)*)", str(version_id or "").strip())
    return m.group(1) if m else str(version_id or "").strip()


def is_legacy_client(client_id):
    """只有官方 Live v1 ID 才走 login.live.com 授权码流程。"""
    return str(client_id or "").strip().lower() == LEGACY_CLIENT_ID
DARK = {
    "bg": "#12131a", "panel": "#1b1d28", "panel2": "#222535", "line": "#31354a",
    "text": "#eef0ff", "sub": "#9aa1bd", "accent": "#7c6cff", "accent2": "#42d6c8",
    "good": "#4ad991", "bad": "#ff6b81", "warn": "#ffc86b", "input": "#151722"
}
LIGHT = {
    "bg": "#f3f5fb", "panel": "#ffffff", "panel2": "#f0f2fa", "line": "#dfe3f0",
    "text": "#1d2136", "sub": "#737a94", "accent": "#6154e8", "accent2": "#0fa99c",
    "good": "#1aa96a", "bad": "#e14b63", "warn": "#cf8a13", "input": "#f7f8fd"
}
COLOR_KEYS = ("bg", "panel", "panel2", "line", "text", "sub", "accent", "accent2",
              "good", "bad", "warn", "input")
COLOR_LABELS = {
    "bg": "窗口背景", "panel": "卡片背景", "panel2": "次级背景", "line": "边框 / 分割线",
    "text": "主文字", "sub": "次要文字", "accent": "主色调", "accent2": "辅助色",
    "good": "成功色", "bad": "警告 / 危险色", "warn": "提醒色", "input": "输入框背景"
}
# 2.5.0 预设主题：每项给出一组完整配色，可再在颜色版中逐项微调
THEME_PRESETS = {
    "浅色 · 默认": dict(LIGHT),
    "深色 · 默认": dict(DARK),
    "紫罗兰": {"bg": "#f6f3ff", "panel": "#ffffff", "panel2": "#efe9ff", "line": "#dcd2f5",
             "text": "#241c3d", "sub": "#7a6f9c", "accent": "#7b52d8", "accent2": "#b06ad6",
             "good": "#2fa87a", "bad": "#d9506f", "warn": "#d18a1e", "input": "#faf8ff"},
    "海洋青": {"bg": "#eef8f7", "panel": "#ffffff", "panel2": "#e3f3f1", "line": "#cce6e3",
             "text": "#12332f", "sub": "#5c7f7a", "accent": "#12877f", "accent2": "#2aa7c4",
             "good": "#1a9e69", "bad": "#d15463", "warn": "#c88a15", "input": "#f6fcfb"},
    "樱花粉": {"bg": "#fff4f7", "panel": "#ffffff", "panel2": "#ffe8ef", "line": "#f3d3de",
             "text": "#3d1f2b", "sub": "#956d7d", "accent": "#d9557f", "accent2": "#ec8fa8",
             "good": "#26a06b", "bad": "#c23b5c", "warn": "#c98a2b", "input": "#fffafc"},
    "森林绿": {"bg": "#f1f8f1", "panel": "#ffffff", "panel2": "#e5f2e6", "line": "#cfe4d1",
             "text": "#1c3320", "sub": "#68806b", "accent": "#2e8b4f", "accent2": "#6aab3c",
             "good": "#1f9d5c", "bad": "#c1484c", "warn": "#bc8420", "input": "#f8fcf8"},
    "午夜蓝": {"bg": "#0e1220", "panel": "#161b2e", "panel2": "#1d2340", "line": "#2b3354",
             "text": "#e7ecff", "sub": "#8f9ac2", "accent": "#6d8cff", "accent2": "#3fc8c0",
             "good": "#43c98b", "bad": "#ff6f87", "warn": "#f0bd61", "input": "#10152a"},
    "暖阳橙": {"bg": "#fff8ef", "panel": "#ffffff", "panel2": "#ffeeda", "line": "#f2ddc2",
             "text": "#3a2a19", "sub": "#8c7459", "accent": "#e07b28", "accent2": "#eaa93c",
             "good": "#2a9d68", "bad": "#cf4f52", "warn": "#c47c12", "input": "#fffcf7"},
}
THEME = dict(DARK)


def palette_from_cfg(cfg):
    """根据配置解析当前配色：主题为 custom 时用 custom_colors，否则用预设/内置主题。"""
    name = cfg.get("theme", "light")
    if name == "custom":
        base = dict(LIGHT if not cfg.get("custom_dark") else DARK)
        base.update({k: v for k, v in (cfg.get("custom_colors") or {}).items() if k in COLOR_KEYS})
        return base
    if name in THEME_PRESETS:
        return dict(THEME_PRESETS[name])
    return dict(LIGHT if name == "light" else DARK)


# 3.2.3：液态玻璃全局状态（仅壁纸模式启用），自定义绘制的按钮也走这套配色
GLASS_ACTIVE = False
GLASS_TINT = QColor("#ffffff")


def hex_rgb(value, default=(255, 255, 255)):
    """把 #RRGGBB 解析成 (r,g,b)，失败时返回默认值。"""
    try:
        c = QColor(str(value))
        if c.isValid():
            return c.red(), c.green(), c.blue()
    except Exception:
        pass
    return default


def glass_alpha(cfg=None):
    """玻璃浓度：8~60，默认 24；数值越大越不透明。"""
    try:
        return int(round(max(8, min(60, float((cfg or {}).get("glass_alpha", 24))))))
    except Exception:
        return 24


def glass_qss(cfg=None):
    """3.2.3：壁纸模式下覆盖壁纸的 UI 统一液态玻璃化。

    Qt 的 QSS 不支持 backdrop-filter，这里用「染色半透明底 + 高光描边 + 斜向渐变反光」
    模拟液态玻璃；shell 本身保留壁纸 border-image，只玻璃化它上面的所有面板与控件。
    """
    cfg = cfg or {}
    r, g, b = hex_rgb(cfg.get("glass_color", "#ffffff"))
    a = glass_alpha(cfg)
    a_hi = min(255, a + 44)
    a_lo = max(8, a - 8)
    a_field = min(255, a + 12)
    a_sel = min(255, a + 76)
    tint = "rgba(%d,%d,%d,%d)" % (r, g, b, a)
    tint_hi = "rgba(%d,%d,%d,%d)" % (r, g, b, a_hi)
    tint_lo = "rgba(%d,%d,%d,%d)" % (r, g, b, a_lo)
    field = "rgba(%d,%d,%d,%d)" % (r, g, b, a_field)
    select = "rgba(%d,%d,%d,%d)" % (r, g, b, a_sel)
    sheen = ("qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 %s,stop:0.5 %s,stop:1 %s)"
             % (tint_hi, tint, tint_lo))
    edge = "rgba(255,255,255,145)"
    edge_soft = "rgba(255,255,255,105)"
    return f"""
    /* 3.2.3 液态玻璃：shell 保留壁纸，只给覆盖层上玻璃 */
    QFrame#shell {{ border: 1px solid {edge}; border-radius: 18px;
        border-top: 2px solid rgba(255,255,255,185); }}
    QFrame#card, QFrame#card2, QFrame#loaderBox, QFrame#newsBar, QFrame#heroWall {{
        background: {sheen}; border: 1px solid {edge_soft}; border-radius: 14px;
        border-top: 2px solid rgba(255,255,255,165); }}
    QFrame#sidebar {{ background: {sheen}; border-right: 1px solid {edge}; }}
    QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{
        background: {field}; border: 1px solid {edge_soft}; }}
    QComboBox QAbstractItemView {{ background: {field}; border: 1px solid {edge}; }}
    QListWidget {{ background: {field}; border: 1px solid {edge_soft}; }}
    QListWidget::item:hover {{ background: rgba(255,255,255,58); }}
    QListWidget::item:selected {{ background: {select}; }}
    QSlider::groove:horizontal {{ background: {field}; }}
    QSlider::handle:horizontal {{ background: rgba(255,255,255,235); border: 3px solid {tint_hi}; }}
    QProgressBar {{ background: {field}; border: 1px solid {edge_soft}; }}
    QScrollBar::handle:vertical {{ background: rgba(255,255,255,120); }}
    QToolTip {{ background: {field}; border: 1px solid {edge}; }}
    QMenu {{ background: {field}; border: 1px solid {edge_soft}; }}
    QPushButton {{ background: {field}; border: 1px solid {edge_soft}; border-radius: 9px; }}
    QPushButton:hover {{ background: {tint_hi}; }}
    """


class KineticScroll(QObject):
    """3.3.0：全局惯性滚动（弹簧阻尼模型）。

    3.2.3 的写法有三个真实缺陷：滚轮事件实际落在 viewport 上而不是
    QAbstractScrollArea 本体，事件过滤器几乎没接管；Qt 的 angleDelta 正向是向上，
    旧代码却让滚动条值增加，滚动方向反了；每次滚轮都 stop 再 start 一个
    QPropertyAnimation，快速滚动时反复重置起点，表现为卡顿与回弹。

    现在改为单一 16ms 定时器推进弹簧：速度从 0 逐渐增大（加速），接近目标时衰减
    （减速），并且显式禁止越过目标，所以不会有任何回弹。连续滚轮只累加目标位置。
    """

    # 3.3.1：帧率优化。8ms 定时器 + 更柔和的弹簧，约 22 帧/176ms 到位，
    # 每帧位移更小、不会出现 3.3.0 那种 8 帧大跳跃的低帧率观感；仍然单调不过冲。
    SPRING_K = 0.006
    SPRING_DAMP = 0.985

    def __init__(self, app):
        super().__init__(app)
        self._states = {}
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._tick)
        app.installEventFilter(self)

    @staticmethod
    def _scroll_owner(obj):
        """滚轮实际落在 viewport(QWidget) 上，向上找到真正的滚动区域。"""
        if isinstance(obj, QAbstractScrollArea):
            return obj
        parent = obj.parent() if obj is not None else None
        for _ in range(5):
            if parent is None:
                break
            if isinstance(parent, QAbstractScrollArea):
                try:
                    if parent.viewport() is obj:
                        return parent
                except Exception:
                    return parent
            parent = parent.parent()
        return None

    @staticmethod
    def _step_px(bar):
        try:
            return max(90.0, min(200.0, float(bar.singleStep()) * 3.0))
        except Exception:
            return 120.0

    def eventFilter(self, obj, ev):
        etype = ev.type()
        # 用户直接拖动滚动条时立即放弃动画，避免弹簧和拖动互相拉扯。
        if isinstance(obj, QScrollBar) and etype in (
                QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease):
            if obj in self._states:
                self._states.pop(obj, None)
                if not self._states:
                    self._timer.stop()
            return False
        if etype != QEvent.Wheel:
            return False
        area = self._scroll_owner(obj)
        if area is None or ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return False
        d = ev.angleDelta()
        px = ev.pixelDelta()
        horizontal = bool(d.x() and not d.y()) and not (not px.isNull() and px.y())
        bar = area.horizontalScrollBar() if horizontal else area.verticalScrollBar()
        if bar is None or bar.maximum() <= bar.minimum():
            return False
        raw_px = px.x() if horizontal else px.y()
        raw_ang = d.x() if horizontal else d.y()
        if not px.isNull() and raw_px:
            step = -float(raw_px)          # 触控板像素增量已经是像素，直接取负
        elif raw_ang:
            step = -raw_ang / 120.0 * self._step_px(bar)
        else:
            return False
        if not step:
            return False
        st = self._states.get(bar)
        if st is None:
            st = {"target": float(bar.value()), "vel": 0.0}
            self._states[bar] = st
        lo, hi = float(bar.minimum()), float(bar.maximum())
        st["target"] = max(lo, min(hi, st["target"] + step))
        if not self._timer.isActive():
            self._timer.start()
        ev.accept()
        return True

    def _tick(self):
        if not self._states:
            self._timer.stop()
            return
        finished = []
        for bar, st in list(self._states.items()):
            try:
                lo, hi = float(bar.minimum()), float(bar.maximum())
                cur = float(bar.value())
            except RuntimeError:            # 控件已被销毁
                finished.append(bar)
                continue
            if hi <= lo:
                finished.append(bar)
                continue
            target = max(lo, min(hi, st["target"]))
            vel = (st["vel"] + (target - cur) * self.SPRING_K) * self.SPRING_DAMP
            nxt = cur + vel
            # 关键：不允许越过目标，否则就是用户看到的「异常反弹」。
            if (vel > 0 and nxt > target) or (vel < 0 and nxt < target):
                nxt, vel = target, 0.0
            if nxt <= lo:
                nxt, vel, target = lo, 0.0, lo
            elif nxt >= hi:
                nxt, vel, target = hi, 0.0, hi
            st["vel"] = vel
            st["target"] = target
            bar.setValue(int(round(nxt)))
            if abs(target - bar.value()) < 0.6 and abs(vel) < 0.6:
                bar.setValue(int(round(target)))
                finished.append(bar)
        for bar in finished:
            self._states.pop(bar, None)
        if not self._states:
            self._timer.stop()


# --------------------------------------------------------------------------- 基础工具
def log_line(text):
    """3.0.0：统一精简格式为 [时.分.秒]操作。"""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "launcher.log"), "a", encoding="utf-8") as f:
            f.write("[%s]%s\n" % (now_hm(), text))
    except Exception:
        pass


def app_icon():
    try:
        data = __import__("base64").b64decode(APP_ICON_B64)
        img = QImage.fromData(data)
        return QIcon(QPixmap.fromImage(img))
    except Exception:
        return QIcon()


def resource_path(name):
    """兼容源码运行与 PyInstaller onefile 的资源定位。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, name)
    return p if os.path.isfile(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def ui_log(text):
    """3.0.0：界面日志与文件日志统一为 [时.分.秒]操作。"""
    s = str(text or "").strip()
    line = "[%s]%s" % (now_hm(), s)
    log_line(s)
    return line


def tr_text(key, lang=None):
    """静态界面文案翻译；未收录的原文原样返回。"""
    if lang is None:
        try:
            lang = load_cfg().get("language", "zh")
        except Exception:
            lang = "zh"
    return I18N.get(lang, {}).get(key, key)


def show_event_name():
    return "NovaMC.ShowWindow." + VER


def create_show_event():
    """3.0.0：托盘运行时，再次打开 exe 通过命名事件唤醒已有进程。"""
    if os.name != "nt":
        return None
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateEventW.restype = ctypes.c_void_p
        return k32.CreateEventW(None, True, False, show_event_name())
    except Exception:
        return None


def signal_show_event():
    if os.name != "nt":
        return False
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        EVENT_MODIFY_STATE = 0x0002
        h = k32.OpenEventW(EVENT_MODIFY_STATE, False, show_event_name())
        if not h:
            return False
        k32.SetEvent(h)
        k32.CloseHandle(h)
        return True
    except Exception:
        return False


def effective_avatar_path(cfg):
    """用户自定义头像优先；否则使用每次启动从微软账号同步的头像。"""
    custom = cfg.get("avatar_path", "")
    if custom and os.path.isfile(custom):
        return custom
    if os.path.isfile(MS_AVATAR_PATH):
        return MS_AVATAR_PATH
    return ""


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % int(n)
        n /= 1024
    return "%.1f TB" % n


def sha1_file(path, block=1024 * 1024):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


def same_path(a, b):
    try:
        return os.path.normcase(os.path.normpath(os.path.abspath(a))) == \
               os.path.normcase(os.path.normpath(os.path.abspath(b)))
    except Exception:
        return False


def merge_move(src, dst):
    """迁移旧目录内容到共享目录：已存在的同名文件跳过，失败项记录日志。返回移动项数。"""
    if not os.path.isdir(src) or same_path(src, dst):
        return 0
    ensure_dir(dst)
    moved = 0
    for name in os.listdir(src):
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.exists(d):
            if os.path.isdir(s) and os.path.isdir(d):
                moved += merge_move(s, d)
            continue
        try:
            shutil.move(s, d)
            moved += 1
        except Exception as e:
            log_line("merge_move %s -> %s: %s" % (s, d, e))
    return moved


def merge_copy(src, dst):
    """把用户已有目录导入共享目录：已存在文件跳过，优先硬链接以节省空间与时间。"""
    if not os.path.isdir(src) or same_path(src, dst):
        return 0
    copied = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_dir = dst if rel == "." else os.path.join(dst, rel)
        ensure_dir(target_dir)
        for name in files:
            s, d = os.path.join(root, name), os.path.join(target_dir, name)
            if os.path.exists(d):
                continue
            try:
                os.link(s, d)
            except Exception:
                try:
                    shutil.copy2(s, d)
                except Exception as e:
                    log_line("merge_copy %s -> %s: %s" % (s, d, e))
                    continue
            copied += 1
    return copied


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(s)).strip().rstrip(".")


def lang_code_for(vid):
    """按版本 ID 返回 Minecraft 简体中文语言代码；过老的版本不支持语言选项。"""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(vid))
    if not m:
        return None
    major, minor = int(m.group(1)), int(m.group(2))
    if major > 1 or (major == 1 and minor >= 13):
        return "zh_cn"       # 1.13+ / 26.x 使用小写语言 ID
    if major == 1 and minor >= 6:
        return "zh_CN"       # 1.6 ~ 1.12 使用旧式语言 ID
    return None


def apply_chinese_options(game_dir, vid):
    """在版本游戏目录写入 lang 设置，使游戏启动后自动使用简体中文。"""
    code = lang_code_for(vid)
    if not code:
        return False
    try:
        ensure_dir(game_dir)
        path = os.path.join(game_dir, "options.txt")
        lines = []
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
        out, done = [], False
        for line in lines:
            if line.startswith("lang:"):
                if not done:
                    out.append("lang:" + code)
                    done = True
                continue
            out.append(line)
        if not done:
            out.insert(0, "lang:" + code)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(out) + "\n")
        log_line("language set to %s in %s" % (code, path))
        return True
    except Exception as e:
        log_line("apply language failed: " + str(e))
        return False


def is_arm():
    return platform.machine().lower() in ("arm64", "aarch64")


def os_arch():
    return "arm64" if is_arm() else "x86_64"


def now_hm():
    return datetime.datetime.now().strftime("%H.%M.%S")


def parse_server(text):
    """解析 MC 地址，返回 (host, port) 或 (None, None)"""
    text = (text or "").strip()
    if not text:
        return None, None
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/")[0].strip()
    if ":" in text:
        host, _, port = text.rpartition(":")
        if not re.fullmatch(r"\d{1,5}", port or ""):
            return None, None
        port = int(port)
        if not 1 <= port <= 65535:
            return None, None
    else:
        host, port = text, 25565
    if not host or len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9.\-_:\[\]]+", host):
        return None, None
    return host, port


def dpapi_protect(data):
    """Windows DPAPI 加密，失败则退化为简单编码"""
    try:
        class Blob(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]
        crypt32 = ctypes.windll.crypt32
        plain = Blob(len(data), ctypes.cast(ctypes.c_char_p(data), ctypes.POINTER(ctypes.c_char)))
        out = Blob()
        crypt32.CryptProtectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_wchar_p,
                                             ctypes.POINTER(Blob), ctypes.c_void_p,
                                             ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Blob)]
        crypt32.CryptProtectData.restype = ctypes.c_int
        if crypt32.CryptProtectData(ctypes.byref(plain), "NovaMC", None, None, None, 0, ctypes.byref(out)):
            raw = ctypes.string_at(out.pbData, out.cbData)
            ctypes.windll.kernel32.LocalFree(out.pbData)
            return "dpapi:" + __import__("base64").b64encode(raw).decode()
    except Exception:
        pass
    return "plain:" + __import__("base64").b64encode(data).decode()


def dpapi_unprotect(s):
    try:
        kind, val = s.split(":", 1)
        raw = __import__("base64").b64decode(val)
        if kind == "plain":
            return raw
        class Blob(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]
        crypt32 = ctypes.windll.crypt32
        inp = Blob(len(raw), ctypes.cast(ctypes.c_char_p(raw), ctypes.POINTER(ctypes.c_char)))
        out = Blob()
        crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_wchar_p,
                                               ctypes.POINTER(Blob), ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Blob)]
        crypt32.CryptUnprotectData.restype = ctypes.c_int
        if crypt32.CryptUnprotectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
            res = ctypes.string_at(out.pbData, out.cbData)
            ctypes.windll.kernel32.LocalFree(out.pbData)
            return res
    except Exception:
        pass
    return b""


DEFAULT_CFG = {
    "game_dir": DEFAULT_GAME_DIR,
    "java_dir": DEFAULT_JAVA_DIR,
    "avatar_path": "",
    "java_path": "",
    "memory": 4, "min_memory": 2, "gc": "auto", "optimize": True,
    "download_source": "official", "client_id": DEFAULT_CLIENT_ID,
    "fullscreen": False, "width": 1280, "height": 720,
    "auto_close": False, "theme": "light", "priority": "normal",
    # 2.1.0 起默认开启版本隔离与自动简体中文
    "version_isolation": True, "force_chinese": True,
    # 3.0.0：语言 / 壁纸 / 托盘 / 支持页计数 / 关闭行为
    "language": "zh", "wallpaper_path": "", "minimize_on_game_start": False,
    "tray_enabled": True, "launch_count": 0, "close_action": "",
    "close_action_remembered": False,
    # 4.0.0：蓝奏云更新源（免登录直下），留空则不检查更新
    "lanzou_url": "", "lanzou_pwd": "", "lanzou_notified": "",
    "font_scale": 1.59,  # 3.2.2：用户可调界面字体倍率（较 3.2.0 放大 50%）
    "font_scale_v2": True,  # 3.2.2：旧配置一次性放大迁移标记
    # 3.2.3：壁纸模式液态玻璃外观（覆盖壁纸的 UI 自动应用，颜色/浓度可调）
    "glass_color": "#ffffff", "glass_alpha": 24,
    "last_account": "", "last_version": "",
    "servers": [
        {"name": "Hypixel", "address": "mc.hypixel.net:25565"},
        {"name": "2b2t", "address": "2b2t.org:25565"}
    ]
}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(default, dict):
            d = dict(default)
            d.update(data)
            return d
        return data
    except Exception:
        return default


def save_json(path, data):
    try:
        ensure_dir(os.path.dirname(path))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as e:
        log_line("save_json error %s: %s" % (path, e))


def load_cfg():
    global THEME
    os.makedirs(BASE, exist_ok=True)
    raw = load_json(CFG_PATH, {})
    cfg = dict(DEFAULT_CFG)
    cfg.update(raw)
    # 首次运行时立即生成配置文件，确保用户可找到并编辑（问题 2.6）
    if not os.path.isfile(CFG_PATH):
        save_json(CFG_PATH, cfg)
    # 1.0.2 起默认浅色；仅对旧版本生成的配置做一次迁移，之后尊重用户选择
    if not raw.get("theme_v2"):
        cfg["theme"] = "light"
        cfg["theme_v2"] = True
        save_json(CFG_PATH, cfg)
    # 1.0.6 起默认改用可用的 v2 设备码客户端，自动迁移旧版遗留的 v1 ID。
    if str(cfg.get("client_id", "")).strip().lower() == LEGACY_CLIENT_ID and not raw.get("client_v2"):
        cfg["client_id"] = V2_CLIENT_ID
        cfg["client_v2"] = True
        save_json(CFG_PATH, cfg)
    # 2.1.0 起默认开启版本隔离、自动简体中文（一次性迁移旧配置）
    if not raw.get("isolation_v2"):
        cfg["version_isolation"] = True
        cfg["isolation_v2"] = True
        save_json(CFG_PATH, cfg)
    if not raw.get("chinese_v2"):
        cfg["force_chinese"] = True
        cfg["chinese_v2"] = True
        save_json(CFG_PATH, cfg)
    # 2.3.1：统一迁移到 AppData/SharedData，旧版本已下载内容直接复用，不重复下载
    if not raw.get("storage_v2"):
        legacy_game = os.path.join(BASE, ".minecraft")
        if same_path(cfg.get("game_dir", ""), legacy_game) or not cfg.get("game_dir"):
            if os.path.isdir(legacy_game):
                n = merge_move(legacy_game, DEFAULT_GAME_DIR)
                log_line("storage_v2: moved %d game items into %s" % (n, DEFAULT_GAME_DIR))
            cfg["game_dir"] = DEFAULT_GAME_DIR
        legacy_runtime = os.path.join(BASE, "runtime")
        if os.path.isdir(legacy_runtime):
            n = merge_move(legacy_runtime, DEFAULT_JAVA_DIR)
            log_line("storage_v2: moved %d java items into %s" % (n, DEFAULT_JAVA_DIR))
        jp = str(cfg.get("java_path") or "")
        if jp and os.path.normcase(jp).startswith(os.path.normcase(legacy_runtime)):
            cfg["java_path"] = DEFAULT_JAVA_DIR + jp[len(legacy_runtime):]
        cfg["java_dir"] = raw.get("java_dir") or DEFAULT_JAVA_DIR
        cfg["storage_v2"] = True
        save_json(CFG_PATH, cfg)
    # 2.3.1：即使之前已完成目录迁移，也把旧的 runtime JDK 路径指向共享目录
    if not raw.get("java_path_v231"):
        legacy_runtime = os.path.join(BASE, "runtime")
        jp = str(cfg.get("java_path") or "")
        if jp and os.path.normcase(jp).startswith(os.path.normcase(legacy_runtime)):
            cfg["java_path"] = DEFAULT_JAVA_DIR + jp[len(legacy_runtime):]
        cfg["java_path_v231"] = True
        save_json(CFG_PATH, cfg)
    # 2.5.0：默认主题改为“浅色 · 默认”预设名；旧值 light/dark 仍兼容
    if not raw.get("theme_v250"):
        if cfg.get("theme") == "light":
            cfg["theme"] = "浅色 · 默认"
        elif cfg.get("theme") == "dark":
            cfg["theme"] = "深色 · 默认"
        cfg.setdefault("custom_colors", {})
        cfg["theme_v250"] = True
        save_json(CFG_PATH, cfg)
    # 3.2.2：默认字体整体放大 50%（1.06 -> 1.59）；旧配置按比例一次性迁移，
    # 保留用户相对选择，上限放宽到 2.00。只迁移一次，之后完全尊重用户设置。
    if not raw.get("font_scale_v2"):
        try:
            old_scale = float(cfg.get("font_scale", 1.06))
        except Exception:
            old_scale = 1.06
        cfg["font_scale"] = round(max(FONT_MIN, min(FONT_MAX, old_scale * 1.5)), 2)
        cfg["font_scale_v2"] = True
        save_json(CFG_PATH, cfg)
    THEME.clear()
    THEME.update(palette_from_cfg(cfg))
    return cfg


def save_cfg(cfg):
    save_json(CFG_PATH, cfg)


def load_accounts():
    a = load_json(ACC_PATH, [])
    return a if isinstance(a, list) else []


def save_accounts(accs):
    save_json(ACC_PATH, accs)


def offline_uuid(name):
    digest = hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest()
    return str(uuid.UUID(bytes=digest, version=3))


# --------------------------------------------------------------------------- 微软认证
def ms_request(method, url, **kwargs):
    kwargs.setdefault("timeout", 25)
    r = requests.request(method, url, **kwargs)
    return r


def xbox_chain(ms_token, client_id="", legacy=None):
    """MS access token -> XBL -> XSTS -> Minecraft access token"""
    if legacy is None:
        legacy = is_legacy_client(client_id)
    # Live v1 的 MBI_SSL 令牌本身就是 RPS ticket，不能加 "d=" 前缀；
    # Entra v2 的访问令牌才需要 "d=" 前缀。
    rps_ticket = ms_token if legacy else "d=" + ms_token
    h = {"x-xbl-contract-version": "1", "Accept": "application/json", "Content-Type": "application/json"}
    r = ms_request("POST", "https://user.auth.xboxlive.com/user/authenticate", headers=h, json={
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                       "RpsTicket": rps_ticket},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    if r.status_code != 200:
        raise RuntimeError("Xbox Live 认证失败 (%s): %s" % (r.status_code, r.text[:180]))
    xbl = r.json()["Token"]
    r = ms_request("POST", "https://xsts.auth.xboxlive.com/xsts/authorize", headers=h, json={
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    if r.status_code != 200:
        code = r.json().get("XErr")
        if code == 2148916233:
            raise RuntimeError("该微软账号尚未注册 Xbox 账号，请先在 xbox.com 完成注册")
        if code == 2148916238:
            raise RuntimeError("该账号属于未成年人，需要成人家庭组批准")
        raise RuntimeError("XSTS 授权失败 (%s): %s" % (r.status_code, r.text[:180]))
    data = r.json()
    uhs = data["DisplayClaims"]["xui"][0]["uhs"]
    xuid = data["DisplayClaims"]["xui"][0].get("xid", "")
    r = ms_request("POST", "https://api.minecraftservices.com/authentication/login_with_xbox", json={
        "identityToken": "XBL3.0 x=%s;%s" % (uhs, data["Token"])})
    if r.status_code != 200:
        txt = r.text[:200]
        if "Invalid app registration" in txt or r.status_code == 403:
            raise RuntimeError("微软 Client ID 未被 Minecraft 服务端白名单批准 (403)。请在设置中填写已通过 Mojang AppID 审核的 Azure 应用 Client ID")
        raise RuntimeError("获取 Minecraft 令牌失败 (%s): %s" % (r.status_code, txt))
    mc_token = r.json()["access_token"]
    r = ms_request("GET", "https://api.minecraftservices.com/minecraft/profile",
                   headers={"Authorization": "Bearer " + mc_token})
    if r.status_code == 404:
        raise RuntimeError("该微软账号未拥有 Minecraft Java 版")
    if r.status_code != 200:
        raise RuntimeError("读取游戏档案失败 (%s): %s" % (r.status_code, r.text[:180]))
    p = r.json()
    # 3.0.0：保留 XBL 令牌用于启动时同步微软头像（不写入磁盘）
    return {"name": p["name"], "uuid": p["id"], "token": mc_token,
            "xuid": xuid, "xbl": xbl, "refresh": ""}


def live_token_error(r):
    try:
        d = r.json()
    except Exception:
        return "HTTP %s" % r.status_code
    err = d.get("error_description") or d.get("error") or ""
    return err[:180] or ("HTTP %s" % r.status_code)


def live_exchange(code):
    """Live Connect v1 授权码 -> MBI_SSL 访问令牌 + 刷新令牌。"""
    r = ms_request("POST", LIVE_TOKEN_URL, data={
        "client_id": DEFAULT_CLIENT_ID, "grant_type": "authorization_code",
        "code": code, "redirect_uri": LIVE_REDIRECT, "scope": LIVE_SCOPE})
    if r.status_code != 200:
        raise RuntimeError("微软授权码验证失败：%s" % live_token_error(r))
    d = r.json()
    if not d.get("access_token"):
        raise RuntimeError("微软未返回访问令牌：%s" % live_token_error(r))
    return d["access_token"], d.get("refresh_token", "")


def parse_live_code(text):
    """从用户粘贴的完整回调网址或纯授权码中提取 code。"""
    s = (text or "").strip()
    if not s:
        return ""
    m = re.search(r"[?&]code=([^&\s#]+)", s)
    if m:
        return unquote(m.group(1))
    return s.strip("\"'<> ")


def live_refresh(refresh_token):
    r = ms_request("POST", LIVE_TOKEN_URL, data={
        "client_id": DEFAULT_CLIENT_ID, "grant_type": "refresh_token",
        "refresh_token": refresh_token, "scope": LIVE_SCOPE})
    if r.status_code != 200:
        raise RuntimeError("刷新微软登录状态失败，请重新登录：%s" % live_token_error(r))
    d = r.json()
    if not d.get("access_token"):
        raise RuntimeError("刷新微软登录状态失败：%s" % live_token_error(r))
    return d


def ms_refresh(refresh_token, client_id):
    if is_legacy_client(client_id):
        d = live_refresh(refresh_token)
        legacy = True
    else:
        r = ms_request("POST", "https://login.microsoftonline.com/consumers/oauth2/v2.0/token", data={
            "client_id": client_id, "grant_type": "refresh_token",
            "refresh_token": refresh_token, "scope": AUTH_SCOPE})
        if r.status_code != 200:
            raise RuntimeError("刷新微软登录状态失败，请重新登录 (%s)" % r.status_code)
        d = r.json()
        legacy = False
    result = xbox_chain(d["access_token"], client_id, legacy=legacy)
    result["refresh"] = d.get("refresh_token", refresh_token)
    return result


class AuthWorker(QThread):
    status = Signal(str)
    device = Signal(dict)
    live_url = Signal(str)
    ok = Signal(dict)
    fail = Signal(str)

    def __init__(self, mode, name="", client_id=DEFAULT_CLIENT_ID, refresh=""):
        super().__init__()
        self.mode, self.name, self.client_id, self.refresh = mode, name, client_id, refresh
        self._stop = threading.Event()
        self.code_event = threading.Event()
        self.live_code = ""

    def stop(self):
        self._stop.set()
        self.code_event.set()

    def submit_code(self, text):
        self.live_code = parse_live_code(text)
        self.code_event.set()

    def run_legacy(self):
        """Live v1 浏览器授权码回退流程（仅在设备码不可用时自动启用）。"""
        url = LIVE_AUTH_URL + "?" + urlencode({
            "client_id": LEGACY_CLIENT_ID,
            "response_type": "code",
            "scope": LIVE_SCOPE,
            "redirect_uri": LIVE_REDIRECT})
        self.status.emit("正在打开微软登录页面...")
        self.live_url.emit(url)
        if not self.code_event.wait(300):
            raise RuntimeError("登录等待超时，请重新发起登录")
        if self._stop.is_set():
            return
        code = self.live_code.strip()
        if not code:
            raise RuntimeError("未获取到授权码，请重新发起登录")
        self.status.emit("正在换取微软令牌...")
        ms_token, refresh = live_exchange(code)
        self.status.emit("正在验证 Xbox 与 Minecraft 账号...")
        res = xbox_chain(ms_token, self.client_id, legacy=True)
        res.update({"type": "microsoft", "refresh": refresh})
        self.ok.emit(res)

    def run(self):
        try:
            if self.mode == "offline":
                name = self.name.strip()
                if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
                    raise RuntimeError("离线用户名需为 3-16 位字母、数字或下划线")
                self.ok.emit({"type": "offline", "name": name, "uuid": offline_uuid(name),
                              "token": "0", "xuid": "", "refresh": ""})
                return
            if self.mode == "refresh":
                self.status.emit("正在刷新微软登录状态...")
                res = ms_refresh(self.refresh, self.client_id)
                res["type"] = "microsoft"
                self.ok.emit(res)
                return
            if is_legacy_client(self.client_id):
                self.run_legacy()
                return
            self.status.emit("正在向微软请求设备码...")
            r = ms_request("POST", "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode", data={
                "client_id": self.client_id, "scope": AUTH_SCOPE})
            if r.status_code != 200:
                log_line("device code unavailable, fallback to live v1: " + r.text[:180])
                self.status.emit("设备码暂不可用，已切换到兼容登录方式")
                self.client_id = LEGACY_CLIENT_ID
                self.run_legacy()
                return
            dev = r.json()
            self.device.emit({"user_code": dev["user_code"], "verification_uri": dev["verification_uri"],
                              "expires_in": dev.get("expires_in", 900)})
            interval = max(3, int(dev.get("interval", 5)))
            deadline = time.time() + int(dev.get("expires_in", 900))
            while time.time() < deadline:
                if self._stop.is_set():
                    return
                time.sleep(interval)
                if self._stop.is_set():
                    return
                self.status.emit("等待浏览器授权完成...")
                r = ms_request("POST", "https://login.microsoftonline.com/consumers/oauth2/v2.0/token", data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    "device_code": dev["device_code"], "client_id": self.client_id}, timeout=30)
                if r.status_code == 200:
                    t = r.json()
                    self.status.emit("正在验证 Xbox 与 Minecraft 账号...")
                    try:
                        res = xbox_chain(t["access_token"], self.client_id)
                    except RuntimeError as e:
                        if "403" in str(e) or "Invalid app registration" in str(e):
                            self.status.emit("此客户端未被 Minecraft 批准，已切换到兼容登录方式，请重新授权")
                            self.client_id = LEGACY_CLIENT_ID
                            self.run_legacy()
                            return
                        raise
                    res.update({"type": "microsoft", "refresh": t.get("refresh_token", "")})
                    self.ok.emit(res)
                    return
                err = r.json().get("error", "")
                if err in ("authorization_pending", "slow_down"):
                    if err == "slow_down":
                        interval += 2
                    continue
                if err in ("expired_token", "authorization_declined"):
                    raise RuntimeError("设备码已过期或您拒绝了授权")
                raise RuntimeError("微软登录失败: %s %s" % (err, r.text[:160]))
            raise RuntimeError("设备码已过期，请重新登录")
        except Exception as e:
            log_line("auth error: " + traceback.format_exc())
            self.fail.emit(str(e))


# --------------------------------------------------------------------------- 版本 / 下载
def win_version():
    try:
        return tuple(int(x) for x in platform.version().split(".")[:3])
    except Exception:
        return (10, 0, 0)


def parse_version(text):
    try:
        return tuple(int(x) for x in str(text).split("."))
    except Exception:
        return (0,)


def rule_ok(rules, features=None):
    if not rules:
        return True
    features = features or {}
    allowed = False
    cv = win_version()
    for r in rules:
        ok = True
        cond = r.get("os")
        if cond:
            if cond.get("name") and cond["name"] != "windows":
                ok = False
            if cond.get("arch") and cond["arch"] not in (os_arch(), "${arch}"):
                ok = False
            vr = cond.get("versionRange")
            if vr:
                if "min" in vr:
                    mn = parse_version(vr["min"])
                    if cv < mn or (cv == mn and vr.get("minInclusive", True) is False):
                        ok = False
                if "max" in vr:
                    mx = parse_version(vr["max"])
                    if cv > mx or (cv == mx and not vr.get("maxInclusive", False)):
                        ok = False
        for k, v in (r.get("features") or {}).items():
            if bool(features.get(k, False)) != bool(v):
                ok = False
        if ok:
            allowed = r.get("action", "allow") == "allow"
    return allowed


def flatten_args(entries, ctx, features=None):
    out = []
    if not entries:
        return out
    for e in entries:
        if isinstance(e, str):
            out.append(substitute(e, ctx))
        elif isinstance(e, list):
            out.extend(flatten_args(e, ctx, features))
        elif isinstance(e, dict):
            if e.get("rules") and not rule_ok(e["rules"], features):
                continue
            v = e.get("value")
            if isinstance(v, list):
                out.extend(flatten_args(v, ctx, features))
            elif v is not None:
                out.append(substitute(str(v), ctx))
    return out


def substitute(s, ctx):
    s = str(s)
    for k, v in ctx.items():
        s = s.replace("${" + k + "}", str(v))
    return s


def dedupe_libs(libs):
    seen = set()
    out = []
    for lib in libs:
        key = lib.get("name", id(lib))
        if key in seen:
            continue
        seen.add(key)
        out.append(lib)
    return out


def load_version_json(mc_dir, vid, _depth=0):
    path = os.path.join(mc_dir, "versions", safe_name(vid), safe_name(vid) + ".json")
    if not os.path.isfile(path):
        raise RuntimeError("版本 %s 尚未下载" % vid)
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    parent = d.get("inheritsFrom")
    if parent and _depth < 8:
        p = load_version_json(mc_dir, parent, _depth + 1)
        merged = dict(p)
        merged.update(d)
        merged["libraries"] = dedupe_libs(p.get("libraries", []) + d.get("libraries", []))
        pa, ca = p.get("arguments", {}), d.get("arguments", {})
        merged["arguments"] = {k: pa.get(k, []) + ca.get(k, []) for k in ("jvm", "game", "default-user-jvm")}
        dl = dict(p.get("downloads", {}))
        dl.update(d.get("downloads", {}))
        if "client" not in dl and "client" in p.get("downloads", {}):
            dl["client"] = p["downloads"]["client"]
        merged["downloads"] = dl
        merged["mainClass"] = d.get("mainClass", p.get("mainClass"))
        merged["assetIndex"] = d.get("assetIndex", p.get("assetIndex"))
        merged["logging"] = d.get("logging", p.get("logging", {}))
        merged["javaVersion"] = d.get("javaVersion", p.get("javaVersion", {}))
        merged["id"] = vid
        return merged
    return d


def lib_artifacts(lib):
    """返回 [(kind, artifact_dict)]，kind = lib / native"""
    ds = lib.get("downloads", {}) or {}
    art = ds.get("artifact")
    cls = ds.get("classifiers", {}) or {}
    name = lib.get("name", "")
    if "arm64" in name and not is_arm():
        return []
    if "natives-windows" in name and is_arm() and "arm64" not in name:
        pass  # 两者都保留，交给系统选择
    out = []
    if art and ":natives-" in name:
        out.append(("native", art))
    elif art:
        out.append(("lib", art))
    for key, a in cls.items():
        if not key.startswith("natives-windows"):
            continue
        if is_arm() and "arm64" not in key:
            continue
        if not is_arm() and "arm64" in key:
            continue
        out.append(("native", a))
    natives = lib.get("natives", {}) or {}
    nkey = natives.get("windows") or natives.get("windows-${arch}")
    if nkey and nkey in cls:
        out.append(("native", cls[nkey]))
    return out


def build_task_list(mc_dir, d):
    """根据版本 JSON 生成下载任务 (kind,url,path,sha1,size,alt_url)"""
    tasks = []
    vid = d["id"]
    vdir = os.path.join(mc_dir, "versions", safe_name(vid))
    client = (d.get("downloads", {}) or {}).get("client")
    if client:
        tasks.append(("jar", client["url"], os.path.join(vdir, safe_name(vid) + ".jar"),
                      client.get("sha1"), client.get("size", 0), ""))
    for lib in d.get("libraries", []):
        if not rule_ok(lib.get("rules")):
            continue
        for kind, art in lib_artifacts(lib):
            p = substitute(art["path"], {"arch": "64" if not is_arm() else "arm64"})
            tasks.append((kind, art["url"], os.path.join(mc_dir, "libraries", *p.split("/")),
                          art.get("sha1"), art.get("size", 0), ""))
    ai = d.get("assetIndex")
    if ai:
        idx_path = os.path.join(mc_dir, "assets", "indexes", ai["id"] + ".json")
        tasks.append(("json", ai["url"], idx_path, ai.get("sha1"), ai.get("size", 0), ""))
        if os.path.isfile(idx_path):
            try:
                with open(idx_path, "r", encoding="utf-8") as f:
                    idx = json.load(f)
                add_asset_tasks(tasks, mc_dir, ai, idx)
            except Exception:
                pass
    logging_conf = (d.get("logging", {}) or {}).get("client", {})
    lf = logging_conf.get("file", {})
    if lf.get("url"):
        tasks.append(("logging", lf["url"], os.path.join(mc_dir, "assets", "logging",
                     (lf.get("sha1") or "client") + ".xml"), lf.get("sha1"), lf.get("size", 0), ""))
    return tasks


def add_asset_tasks(tasks, mc_dir, ai, idx):
    for name, obj in (idx.get("objects", {}) or {}).items():
        h = obj.get("hash")
        if not h:
            continue
        obj_path = os.path.join(mc_dir, "assets", "objects", h[:2], h)
        tasks.append(("asset", "https://resources.download.minecraft.net/%s/%s" % (h[:2], h),
                      obj_path, h, obj.get("size", 0), ""))
        if idx.get("virtual") or idx.get("map_to_resources"):
            virt = os.path.join(mc_dir, "assets", "virtual", ai["id"], *name.replace("\\", "/").split("/"))
            tasks.append(("virtual", "", virt, "", 0, obj_path))


def mirror_version_json(url, src, vid):
    if src == "mirror":
        return "https://bmclapi2.bangbang93.com/version/%s/json" % vid
    return url


def mirror_passthrough(url):
    p = urlparse(url)
    if p.netloc in ("piston-meta.mojang.com", "piston-data.mojang.com",
                    "launchermeta.mojang.com", "launcher.mojang.com"):
        return "https://bmclapi2.bangbang93.com" + p.path
    return url


def mirror_asset_index(url, src, ai_id):
    return mirror_passthrough(url) if src == "mirror" else url


def mirror_url(url, src, vid=""):
    if src != "mirror":
        return url
    try:
        if "resources.download.minecraft.net" in url:
            return "https://bmclapi2.bangbang93.com/assets/" + url.split("resources.download.minecraft.net/", 1)[-1]
        if "libraries.minecraft.net" in url:
            return "https://bmclapi2.bangbang93.com/maven/" + url.split("libraries.minecraft.net/", 1)[-1]
        passthrough = mirror_passthrough(url)
        if passthrough != url:
            return passthrough
    except Exception:
        pass
    return url


def file_valid(path, sha1, size=0):
    if not os.path.isfile(path):
        return False
    if size and os.path.getsize(path) != size:
        return False
    if sha1:
        try:
            return sha1_file(path) == sha1
        except Exception:
            return False
    return True


# ------------------------------------------------------------------ 卡顿换源 + 断点续传
STALL_SECONDS = 30  # 0 B/s 持续多久后切换镜像站


def download_candidates(url, src, vid=""):
    """构造某文件的候选下载地址：当前源 → 镜像 → 原始直链，去重保序。"""
    out = []

    def add(u):
        if u and u not in out:
            out.append(u)

    add(mirror_url(url, src, vid))
    # 模组加载器 / 第三方 maven 依赖：BMCLAPI 提供 maven 反代
    m = re.match(r"https?://(?:maven\.minecraftforge\.net|maven\.fabricmc\.net|"
                 r"maven\.neoforged\.net(?:/releases)?)/(.+)", url)
    if m:
        add("https://bmclapi2.bangbang93.com/maven/" + m.group(1))
    add(mirror_url(url, "mirror", vid))
    add(url)
    return out


def download_resilient(session, url, path, src, vid, sha="", size=0, stop=None,
                       status_cb=None, progress_cb=None, stall_sec=STALL_SECONDS,
                       max_rounds=8):
    """带 0 B/s 检测、自动换镜像站与断点续传的单文件下载。

    - 任一连接连续 stall_sec 秒没有收到字节 → 判定卡顿，切换下一个候选地址
    - 已接收字节保存在 <path>.part；换源后用 HTTP Range 从断点继续（206 续传）
    - 仅在 SHA1 / 大小校验通过后原子落盘为正式文件
    返回 True 成功 / False 取消；异常代表最终失败。
    """
    ensure_dir(os.path.dirname(path))
    candidates = download_candidates(url, src, vid) or [url]
    tmp = path + ".part"
    last_err = None
    idx = 0
    for _ in range(max_rounds):
        if stop is not None and stop.is_set():
            return False
        u = candidates[idx % len(candidates)]
        resume = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
        if size and resume >= size and size > 0:
            resume = 0
            try:
                os.remove(tmp)
            except Exception:
                pass
        headers = {"Range": "bytes=%d-" % resume} if resume > 0 else {}
        switched = False
        try:
            with session.get(u, stream=True, timeout=(12, stall_sec), headers=headers) as r:
                if r.status_code not in (200, 206):
                    raise RuntimeError("HTTP %s" % r.status_code)
                append = r.status_code == 206 and resume > 0
                mode = "ab" if append else "wb"
                if not append:
                    resume = 0
                last = time.time()
                with open(tmp, mode) as f:
                    for chunk in r.iter_content(64 * 1024):
                        if stop is not None and stop.is_set():
                            return False
                        now = time.time()
                        if chunk:
                            f.write(chunk)
                            resume += len(chunk)
                            last = now
                            if progress_cb:
                                progress_cb(len(chunk))
                        elif now - last >= stall_sec:
                            msg = "下载 0 B/s 持续 %d 秒，切换镜像续传" % stall_sec
                            if status_cb:
                                status_cb("%s：%s" % (msg, os.path.basename(path)))
                            switched = True
                            break
            if switched:
                idx += 1
                continue
            if sha and sha1_file(tmp) != sha:
                raise RuntimeError("SHA1 校验失败")
            if size and os.path.getsize(tmp) != size:
                raise RuntimeError("文件大小不符")
            os.replace(tmp, path)
            return True
        except Exception as e:
            last_err = str(e)
            # 读超时等价于 0 B/s 卡顿：保留 .part 断点，换源续传
            is_stall = isinstance(e, requests.exceptions.ReadTimeout) or "timeout" in str(e).lower()
            if is_stall and status_cb:
                status_cb("下载 0 B/s 持续 %d 秒，切换镜像续传：%s" %
                          (stall_sec, os.path.basename(path)))
            # 校验/HTTP 类错误说明 .part 可能损坏，换源从头重下；卡顿则保留断点
            try:
                if os.path.isfile(tmp) and not (switched or is_stall):
                    os.remove(tmp)
            except Exception:
                pass
        idx += 1
    raise RuntimeError("%s 下载失败：%s" % (os.path.basename(path), last_err))


def extract_natives(mc_dir, vid, d):
    dest = os.path.join(mc_dir, "versions", safe_name(vid), "natives")
    shutil.rmtree(dest, ignore_errors=True)
    ensure_dir(dest)
    for sub in ("java", "jna", "lwjgl", "netty"):
        ensure_dir(os.path.join(dest, sub))
    count = 0
    for lib in d.get("libraries", []):
        if not rule_ok(lib.get("rules")):
            continue
        for kind, art in lib_artifacts(lib):
            if kind != "native":
                continue
            p = substitute(art["path"], {"arch": "64" if not is_arm() else "arm64"})
            jar = os.path.join(mc_dir, "libraries", *p.split("/"))
            if not os.path.isfile(jar):
                continue
            try:
                with zipfile.ZipFile(jar) as z:
                    for info in z.infolist():
                        name = info.filename.replace("\\", "/")
                        if name.endswith("/") or "META-INF" in name:
                            continue
                        base = os.path.basename(name)
                        if not base.lower().endswith((".dll", ".so", ".dylib")):
                            continue
                        if is_arm() and "x64" in name.lower() and "arm64" not in name.lower():
                            continue
                        try:
                            data = z.read(info)
                        except Exception:
                            continue
                        # 26.x 的 JVM 参数把 java.library.path 指向 natives/java，
                        # LWJGL 会按库名（lwjgl.dll）在该目录查找，因此必须放一份平铺副本。
                        writes = [(os.path.join(dest, base), data),
                                  (os.path.join(dest, "java", base), data),
                                  (os.path.join(dest, "lwjgl", base), data)]
                        rel = name
                        low = name.lower()
                        if low.startswith("windows/x64/"):
                            rel = name[len("windows/x64/"):]
                        elif low.startswith("windows/"):
                            rel = name.split("/", 1)[1]
                        cat = "lwjgl" if "lwjgl" in low else "jna" if "jna" in low else \
                              "netty" if "netty" in low else "java"
                        writes.append((os.path.join(dest, cat, *rel.split("/")), data))
                        writes.append((os.path.join(dest, *rel.split("/")), data))
                        for wp, wd in writes:
                            try:
                                ensure_dir(os.path.dirname(wp))
                                with open(wp, "wb") as f:
                                    f.write(wd)
                            except Exception:
                                pass
                        count += 1
            except Exception as e:
                log_line("native extract %s: %s" % (jar, e))
    return count


class DownloadWorker(QThread):
    progress = Signal(int, int, float)   # done, total, speed
    status = Signal(str)
    ok = Signal(str)
    already = Signal(str)                # 版本已安装，跳过下载
    fail = Signal(str)

    def __init__(self, cfg, vid, mode="install"):
        super().__init__()
        self.cfg, self.vid, self.mode = cfg, vid, mode
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.done = 0
        self.total = 1
        self._cancel_cleanup = None

    def stop(self):
        self._stop.set()

    def _cleanup_cancel(self):
        """取消下载时删除本次新建的未完成版本目录，避免残留（问题 2.9）。"""
        vdir = self._cancel_cleanup
        if not vdir:
            return
        try:
            # 仅当没有完成标记时才删除，绝不误删已安装版本
            if os.path.isdir(vdir) and not os.path.isfile(os.path.join(vdir, ".novamc-ok")):
                shutil.rmtree(vdir, ignore_errors=True)
                log_line("cancel cleanup removed: " + vdir)
        except Exception as e:
            log_line("cancel cleanup error: " + str(e))

    def fetch(self, url, timeout=30):
        s = requests.Session()
        r = s.get(url, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def run(self):
        try:
            mc_dir = self.cfg["game_dir"]
            # 已安装版本绝不重复下载（修复模式除外）
            if self.mode != "repair" and os.path.isfile(os.path.join(
                    mc_dir, "versions", safe_name(self.vid), ".novamc-ok")):
                self.status.emit("版本 %s 已安装，无需重复下载" % self.vid)
                self.already.emit(self.vid)
                return
            src = self.cfg.get("download_source", "official")
            self.status.emit("正在读取版本清单...")
            mf_url = MIRROR_MANIFEST if src == "mirror" else OFFICIAL_MANIFEST
            try:
                mf = self.fetch(mf_url)
            except Exception:
                if src == "mirror":
                    self.status.emit("镜像不可用，切换到官方源")
                    mf = self.fetch(OFFICIAL_MANIFEST)
                else:
                    raise
            found = next((v for v in mf["versions"] if v["id"] == self.vid), None)
            if not found:
                raise RuntimeError("清单中找不到版本 " + self.vid)
            vdir = ensure_dir(os.path.join(mc_dir, "versions", safe_name(self.vid)))
            # 记录可清理目录：仅当该版本原本未安装完成时，取消才删除
            if not os.path.isfile(os.path.join(vdir, ".novamc-ok")):
                self._cancel_cleanup = vdir
            vjson_path = os.path.join(vdir, safe_name(self.vid) + ".json")
            if not os.path.isfile(vjson_path) or self.mode == "repair":
                self.status.emit("正在下载版本配置...")
                urls = [mirror_version_json(found["url"], src, self.vid)]
                if urls[0] != found["url"]:
                    urls.append(found["url"])
                data = None
                for u in urls:
                    try:
                        data = self.fetch(u)
                        break
                    except Exception as e:
                        log_line("version json from %s failed: %s" % (u, e))
                if data is None:
                    raise RuntimeError("版本配置下载失败")
                with open(vjson_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            else:
                with open(vjson_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            d = load_version_json(mc_dir, self.vid)
            tasks = build_task_list(mc_dir, d)
            # 读取 asset index 后再列出资源
            for ai in ([d["assetIndex"]] if d.get("assetIndex") else []):
                idx_path = os.path.join(mc_dir, "assets", "indexes", ai["id"] + ".json")
                if not os.path.isfile(idx_path):
                    self.status.emit("正在下载资源索引 %s ..." % ai["id"])
                    urls = [mirror_asset_index(ai["url"], src, ai["id"])]
                    if urls[0] != ai["url"]:
                        urls.append(ai["url"])
                    ok = False
                    for u in urls:
                        try:
                            r = requests.get(u, timeout=40)
                            r.raise_for_status()
                            if ai.get("sha1") and hashlib.sha1(r.content).hexdigest() != ai["sha1"]:
                                raise RuntimeError("资源索引 SHA1 校验失败")
                            ensure_dir(os.path.dirname(idx_path))
                            with open(idx_path, "wb") as f:
                                f.write(r.content)
                            ok = True
                            break
                        except Exception as e:
                            log_line("asset index from %s failed: %s" % (u, e))
                    if not ok:
                        raise RuntimeError("资源索引下载失败")
                with open(idx_path, "r", encoding="utf-8") as f:
                    idx = json.load(f)
                before = len(tasks)
                add_asset_tasks(tasks, mc_dir, ai, idx)
            # 去重路径
            uniq = {}
            for t in tasks:
                uniq[t[2]] = t
            tasks = [t for t in uniq.values() if t[0] != "virtual" or not os.path.isfile(t[2])]
            pending = []
            virtual_tasks = []
            for t in tasks:
                if t[0] == "virtual":
                    if not os.path.isfile(t[2]):
                        virtual_tasks.append(t)
                    continue
                if file_valid(t[2], t[3], t[4]):
                    continue
                pending.append(t)
            self.total = max(1, sum(int(t[4] or 0) for t in pending) + len(pending) * 4096)
            self.done = 0
            self.status.emit("共 %d 个文件待下载，总大小约 %s" % (len(pending), human_size(self.total)))
            if not pending and not virtual_tasks:
                extract_natives(mc_dir, self.vid, d)
                self.finish_marker(vdir, len(tasks))
                self.ok.emit(self.vid)
                return
            last_emit = [0.0]
            local = threading.local()

            def get_session():
                if not hasattr(local, "s"):
                    s = requests.Session()
                    adapter = requests.adapters.HTTPAdapter(max_retries=2, pool_connections=4, pool_maxsize=4)
                    s.mount("http://", adapter)
                    s.mount("https://", adapter)
                    local.s = s
                return local.s

            def one(task):
                kind, url, path, sha, size, alt = task
                # 2.5.0：卡顿 0 B/s 30 秒自动换镜像 + 断点续传
                def on_bytes(n):
                    with self._lock:
                        self.done += n
                        if time.time() - last_emit[0] > 0.12:
                            last_emit[0] = time.time()
                            self.progress.emit(self.done, self.total, 0)

                return download_resilient(
                    get_session(), url, path, src, self.vid, sha=sha, size=size,
                    stop=self._stop, status_cb=self.status.emit, progress_cb=on_bytes)

            with ThreadPoolExecutor(max_workers=8) as ex:
                futures = [ex.submit(one, t) for t in pending]
                for i, fu in enumerate(as_completed(futures)):
                    if self._stop.is_set():
                        self.status.emit("已取消")
                        self._cleanup_cancel()
                        return
                    fu.result()
            if virtual_tasks:
                self.status.emit("正在生成虚拟资源目录...")
                for t in virtual_tasks:
                    try:
                        if os.path.isfile(t[5]):
                            ensure_dir(os.path.dirname(t[2]))
                            shutil.copyfile(t[5], t[2])
                    except Exception as e:
                        log_line("virtual asset: %s" % e)
                    with self._lock:
                        self.done += 4096
            self.progress.emit(self.total, self.total, 0)
            self.status.emit("正在整理原生库...")
            extract_natives(mc_dir, self.vid, d)
            self.finish_marker(vdir, len(tasks))
            self.ok.emit(self.vid)
        except Exception as e:
            log_line("download error: " + traceback.format_exc())
            if self._stop.is_set():
                self.status.emit("已取消")
                self._cleanup_cancel()
            else:
                self.fail.emit(str(e))

    def finish_marker(self, vdir, count):
        save_json(os.path.join(vdir, ".novamc-ok"),
                  {"version": self.vid, "time": time.time(), "files": count})


# ------------------------------------------------------------------ 模组加载器
LOADER_FABRIC_META = "https://meta.fabricmc.net/v2/versions/loader"
LOADER_FABRIC_META_MIRROR = "https://bmclapi2.bangbang93.com/fabric-meta/v2/versions/loader"
LOADER_FORGE_PROMO = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
LOADER_FORGE_METADATA = "https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml"
LOADER_FORGE_METADATA_MIRROR = "https://bmclapi2.bangbang93.com/maven/net/minecraftforge/forge/maven-metadata.xml"
LOADER_NEOFORGE_METADATA = "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml"
LOADER_NEOFORGE_METADATA_MIRROR = "https://bmclapi2.bangbang93.com/maven/net/neoforged/neoforge/maven-metadata.xml"
_LOADER_VERSION_CACHE = {}


def loader_get(url, timeout=12, stream=False, cancel=None):
    """带短重试的网络请求；失败快速切换下一个源，避免整页卡住。

    3.2.2：cancel 回调在每个请求间隙检查，快速切换加载器/游戏版本时可立即中止旧请求。
    """
    last = None
    for i in range(2):
        if cancel and cancel():
            raise RuntimeError("loader query cancelled")
        try:
            r = requests.get(url, timeout=timeout, stream=stream,
                             headers={"User-Agent": "NovaMC/%s" % VER})
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            if i == 0 and not (cancel and cancel()):
                time.sleep(0.2)
    if cancel and cancel():
        raise RuntimeError("loader query cancelled")
    raise last


def loader_get_first(urls, timeout=12, stream=False, cancel=None):
    """3.2.1：依次尝试多个官方 / 镜像地址，任一成功即返回；3.2.2 支持取消。"""
    last = None
    for url in urls:
        if cancel and cancel():
            raise RuntimeError("loader query cancelled")
        try:
            return loader_get(url, timeout=timeout, stream=stream, cancel=cancel)
        except Exception as e:
            last = e
            log_line("loader source failed %s: %s" % (url, e))
    if cancel and cancel():
        raise RuntimeError("loader query cancelled")
    raise last


def loader_versions(loader, game_version, source="official", cancel=None):
    """返回某游戏版本可用的加载器版本列表（字符串）。

    3.2.1：旧实现只访问固定官方域名，且忽略下载源选择；用户网络屏蔽这些域名时
    Fabric / Forge / NeoForge 会全部拿不到列表。这里按所选源优先，并保留另一源兜底。
    3.2.2：列表查询超时缩短并支持 cancel；被取消时不再解析/缓存旧结果。
    """
    key = (loader, game_version, source)
    if key in _LOADER_VERSION_CACHE:
        return list(_LOADER_VERSION_CACHE[key])
    mirror_first = source == "mirror"
    out = []
    if loader == "fabric":
        urls = ([LOADER_FABRIC_META_MIRROR, LOADER_FABRIC_META] if mirror_first
                else [LOADER_FABRIC_META, LOADER_FABRIC_META_MIRROR])
        data = loader_get_first(urls, timeout=6, cancel=cancel).json()
        for v in data:
            ver = v.get("version")
            if ver and (v.get("stable") or len(out) < 12):
                out.append(ver)
    elif loader == "forge":
        # promotions 是官方 JSON，先取推荐版；失败再用 maven metadata（镜像优先）。
        try:
            data = loader_get_first([LOADER_FORGE_PROMO], timeout=5, cancel=cancel).json()
            for k, v in (data.get("promos") or {}).items():
                if k.startswith(game_version + "-") and v:
                    out.append(v)
        except Exception:
            if cancel and cancel():
                raise
        if not out:
            urls = ([LOADER_FORGE_METADATA_MIRROR, LOADER_FORGE_METADATA] if mirror_first
                    else [LOADER_FORGE_METADATA, LOADER_FORGE_METADATA_MIRROR])
            xml = loader_get_first(urls, timeout=6, cancel=cancel).text
            for m in re.findall(r"<version>([^<]+)</version>", xml):
                if m.startswith(game_version + "-") and "-" in m[len(game_version) + 1:]:
                    out.append(m)
    elif loader == "neoforge":
        urls = ([LOADER_NEOFORGE_METADATA_MIRROR, LOADER_NEOFORGE_METADATA] if mirror_first
                else [LOADER_NEOFORGE_METADATA, LOADER_NEOFORGE_METADATA_MIRROR])
        xml = loader_get_first(urls, timeout=5, cancel=cancel).text
        out = re.findall(r"<version>([^<]+)</version>", xml)
    if cancel and cancel():
        raise RuntimeError("loader query cancelled")
    out = list(dict.fromkeys(out))[:24]
    if out:
        _LOADER_VERSION_CACHE[key] = list(out)
    return out


def loader_profile(loader, game_version, loader_version):
    """加载器的继承式版本 JSON（inheritsFrom=game_version）。返回 (vid, profile_dict, extra_libs)。"""
    if loader == "fabric":
        url = "https://meta.fabricmc.net/v2/versions/loader/%s/%s/profile/json" % (game_version, loader_version)
        d = loader_get(url, timeout=30).json()
        return ("%s-fabric-%s" % (game_version, loader_version)), d, []
    if loader in ("forge", "neoforge"):
        group = "net.minecraftforge" if loader == "forge" else "net.neoforged.neoforge"
        artifact = "forge" if loader == "forge" else "neoforge"
        base = "https://bmclapi2.bangbang93.com/maven/%s/%s/%s" % (
            group.replace(".", "/"), artifact, loader_version)
        installer = "%s/%s-%s-installer.jar" % (base, artifact, loader_version)
        r = loader_get(installer, timeout=60)
        r.raise_for_status()
        import io as _io
        z = zipfile.ZipFile(_io.BytesIO(r.content))
        names = z.namelist()
        vjson_name = next((n for n in names if n.endswith("/version.json") or n == "version.json"), None)
        if not vjson_name:
            raise RuntimeError("安装器内未找到 version.json")
        d = json.loads(z.read(vjson_name).decode("utf-8"))
        # Forge/NeoForge 的 version.json 就是继承式描述
        d.setdefault("inheritsFrom", game_version)
        d.setdefault("id", "%s-%s-%s" % (game_version, loader, loader_version))
        return d["id"], d, []
    raise RuntimeError("未知加载器")


class LoaderWorker(QThread):
    """下载并安装模组加载器版本（生成继承式版本 JSON + 补齐依赖库）。"""
    status = Signal(str)
    ok = Signal(str)
    already = Signal(str)
    fail = Signal(str)

    def __init__(self, cfg, game_version, loader, loader_version):
        super().__init__()
        self.cfg, self.game_version = cfg, game_version
        self.loader, self.loader_version = loader, loader_version

    def run(self):
        try:
            self.status.emit("正在获取 %s 版本信息..." % self.loader)
            vid, profile, _ = loader_profile(self.loader, self.game_version, self.loader_version)
            # 确认基础版本已安装
            base_dir = os.path.join(self.cfg["game_dir"], "versions", safe_name(self.game_version))
            if not os.path.isfile(os.path.join(base_dir, safe_name(self.game_version) + ".json")):
                raise RuntimeError("请先安装原版 %s，再安装模组加载器" % self.game_version)
            vdir = ensure_dir(os.path.join(self.cfg["game_dir"], "versions", safe_name(vid)))
            if os.path.isfile(os.path.join(vdir, ".novamc-ok")):
                self.status.emit("版本 %s 已安装，无需重复安装" % vid)
                self.already.emit(vid)
                return
            save_json(os.path.join(vdir, safe_name(vid) + ".json"), profile)
            self.status.emit("正在下载加载器依赖库...")
            tasks = build_task_list(self.cfg["game_dir"], profile)
            lib_tasks = [t for t in tasks if t[0] in ("jar", "lib", "native")]
            done = 0
            _lsess = requests.Session()
            for t in lib_tasks:
                _kind, url, path, sha, size, _alt = t
                if file_valid(path, sha, size):
                    continue
                # 2.5.0：模组依赖同样支持 0 B/s 卡顿换镜像 + 断点续传
                ok = download_resilient(
                    _lsess, url, path, "mirror" if url.startswith("https://bmclapi2") else "official",
                    self.game_version, sha=sha, size=size, status_cb=self.status.emit)
                if not ok:
                    return
                done += 1
            extract_natives(self.cfg["game_dir"], vid, load_version_json(self.cfg["game_dir"], vid))
            save_json(os.path.join(vdir, ".novamc-ok"),
                      {"version": vid, "time": time.time(), "loader": self.loader})
            self.ok.emit(vid)
        except Exception as e:
            log_line("loader error: " + traceback.format_exc())
            self.fail.emit(str(e))


class ManifestWorker(QThread):
    result = Signal(object)

    def __init__(self, cfg, force=False):
        super().__init__()
        self.cfg, self.force = cfg, force

    def run(self):
        try:
            if not self.force and os.path.isfile(MANIFEST_PATH) and \
                    time.time() - os.path.getmtime(MANIFEST_PATH) < 3600:
                with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                    self.result.emit(json.load(f))
                    return
            url = MIRROR_MANIFEST if self.cfg.get("download_source") == "mirror" else OFFICIAL_MANIFEST
            try:
                r = requests.get(url, timeout=25)
                r.raise_for_status()
                data = r.json()
            except Exception:
                r = requests.get(OFFICIAL_MANIFEST, timeout=25)
                r.raise_for_status()
                data = r.json()
            save_json(MANIFEST_PATH, data)
            self.result.emit(data)
        except Exception as e:
            log_line("manifest: " + traceback.format_exc())
            self.result.emit(None)






def extract_version_notes(text, version=None):
    """3.3.3：网盘更新日志 txt 与 CHANGELOG 内容相同，按时间正序、每版一节。
    只返回指定版本那一节的正文；version=None 取最新一节（末尾）。找不到返回 None。
    兼容两种标题：纯文本「3.3.3（2026-12-05）」与 Markdown「## 3.3.3（...）」。
    """
    if not text:
        return None
    lines = str(text).replace("\r\n", "\n").split("\n")
    # 版本标题：行首允许可选的 ## 前缀，形如 3.3.3（2026-12-05）
    head_re = re.compile(r'^(?:##\s*)?(\d+\.\d+(?:\.\d+)?)\s*[（(]\s*\d{4}-\d{2}-\d{2}')
    heads = []
    for i, ln in enumerate(lines):
        m = head_re.match(ln.strip())
        if m:
            heads.append((i, m.group(1)))
    if not heads:
        return None
    if version:
        target = str(version).strip()
        idx = next((k for k, (_, v) in enumerate(heads) if v == target), None)
        if idx is None:
            # 精确没命中再按前两段主版本模糊匹配（如 3.3.3Ver.2）
            prefix = target.split("Ver")[0]
            idx = next((k for k, (_, v) in enumerate(heads) if v == prefix), None)
        if idx is None:
            return None
    else:
        idx = len(heads) - 1  # txt 按时间正序，最后一节即最新
    start = heads[idx][0] + 1
    end = heads[idx + 1][0] if idx + 1 < len(heads) else len(lines)
    body_lines = [ln.rstrip() for ln in lines[start:end]]
    # 去掉章节间的 --- 分隔线与首尾空行，保留「新增/修复/...」小标题与 - 列表
    body_lines = [ln for ln in body_lines if ln.strip() != "---"]
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)
    while body_lines and not body_lines[-1].strip():
        body_lines.pop()
    return "\n".join(body_lines).strip() or None


def peek_latest_version(text):
    """3.3.3：返回网盘更新日志 txt 中最新的版本号（末尾一节），无则 None。"""
    if not text:
        return None
    head_re = re.compile(r'^(?:##\s*)?(\d+\.\d+(?:\.\d+)?)\s*[（(]\s*\d{4}-\d{2}-\d{2}')
    found = None
    for ln in str(text).replace("\r\n", "\n").split("\n"):
        m = head_re.match(ln.strip())
        if m:
            found = m.group(1)
    return found








class LanzouCheckWorker(QThread):
    """4.0.0：后台匿名检查蓝奏云分享文件夹更新。"""
    result = Signal(object)

    def __init__(self, url="", pwd="", timeout=12):
        super().__init__()
        self.url = url or ""
        self.pwd = pwd or ""
        self.timeout = timeout

    def run(self):
        try:
            self.result.emit(fetch_lanzou_update(self.url, self.pwd, self.timeout))
        except Exception as e:
            log_line("lanzou check: " + str(e))
            self.result.emit({"mtime": 0, "version": "", "notes": "", "url": "", "error": str(e)})


# ------------------------------------------------------------------ Minecraft 新闻（主页 3 秒轮播）
NEWS_CACHE = os.path.join(BASE, "news.json")
NEWS_URL = "https://www.minecraft.net/en-us/articles"
def news_fallback():
    """新闻失败时的内置条目，版本文案随启动时刷新后的最新正式版变化。"""
    return [
        {"title": "欢迎使用 NovaMC · 支持正版与离线双模式启动",
         "url": "https://www.minecraft.net/", "image": "", "image_path": ""},
        {"title": "已支持最新 Java 版 %s，内置官方 / 镜像双源下载" % LATEST_RELEASE,
         "url": "https://www.minecraft.net/", "image": "", "image_path": ""},
        {"title": "提示：在设置中可自定义主题配色与 Lite 精简版",
         "url": "https://www.minecraft.net/", "image": "", "image_path": ""},
    ]


def cache_news_images(items):
    """把新闻头图缓存到 AppData；4.0.0：下载后立即压到 280×118 缩略图，
    避免原图（数 MB/张）常驻内存与反复解码，降低内存占用。"""
    folder = os.path.join(BASE, "news")
    os.makedirs(folder, exist_ok=True)
    for i, item in enumerate(items[:12]):
        url = item.get("image") or ""
        path = os.path.join(folder, "news_%02d.jpg" % i)
        if url and not os.path.isfile(path):
            try:
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0 NovaMC"})
                r.raise_for_status()
                img = QImage.fromData(r.content)
                if not img.isNull():
                    thumb = img.scaled(560, 236, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    thumb.save(path, "JPEG", 82)
                else:
                    path = ""
            except Exception as e:
                log_line("news image: " + str(e))
                path = ""
        item["image_path"] = path if os.path.isfile(path) else ""


def parse_news(html_text):
    """从 minecraft.net 文章列表页解析新闻条目 [{title,url}]。"""
    out = []
    try:
        pat = re.compile(r'href="(/en-us/article/[A-Za-z0-9\-_]+)"[^>]*aria-label="Read more about ([^"]+)"', re.I)
        for href, title in pat.findall(html_text or ""):
            title = html_mod.unescape(title).strip()
            if title and href not in [x["url"] for x in out]:
                out.append({"title": title, "url": "https://www.minecraft.net" + href,
                            "image": "", "image_path": ""})
        if not out:
            # 备用解析：直接抓文章链接，用 slug 生成标题
            for href in dict.fromkeys(re.findall(r'href="(/en-us/article/[A-Za-z0-9\-_]+)"', html_text or "")):
                slug = href.rsplit("/", 1)[-1].replace("-", " ").title()
                out.append({"title": slug, "url": "https://www.minecraft.net" + href,
                            "image": "", "image_path": ""})
    except Exception as e:
        log_line("parse news: " + str(e))
    return out[:12]


def load_cached_news():
    data = load_json(NEWS_CACHE, [])
    return [x for x in data if isinstance(x, dict) and x.get("title")] if data else []


class LoaderVersionsWorker(QThread):
    """3.0.1：后台查询加载器版本列表，用信号回传，避免在子线程调用 QTimer 造成卡死。

    3.2.2：可取消 + 请求令牌。快速切换加载器/游戏版本时旧线程立即停止，
    即使尚未退出也不再把过期结果写回界面，避免多线程并发拉高 CPU。
    """
    result = Signal(list, str, int)

    def __init__(self, loader, game_version, source="official", token=0):
        super().__init__()
        self.loader = loader
        self.game_version = game_version
        self.source = source
        self.token = token
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        self.requestInterruption()

    def run(self):
        try:
            vers = loader_versions(self.loader, self.game_version, self.source,
                                   cancel=lambda: self._cancelled or self.isInterruptionRequested())
            if not self._cancelled:
                self.result.emit(vers, "", self.token)
        except Exception as e:
            if not self._cancelled:
                self.result.emit([], str(e), self.token)


class NewsWorker(QThread):
    """后台拉取 Minecraft 官方新闻，失败时用缓存或内置条目。"""
    result = Signal(list)

    def run(self):
        items = []
        # 1) 官方搜索 API：直接给出标题、原文链接与头图，结构稳定
        try:
            r = requests.get(NEWS_API_URL, params=NEWS_API_PARAMS, timeout=18,
                             headers={"User-Agent": "Mozilla/5.0 NovaMC"})
            r.raise_for_status()
            raw = ((r.json() or {}).get("result") or {}).get("results") or []
            for x in raw[:12]:
                title = html_mod.unescape(str(x.get("title") or "")).strip()
                url = str(x.get("url") or "").strip()
                if title and url:
                    items.append({"title": title, "url": url,
                                  "image": str(x.get("image") or ""), "image_path": ""})
        except Exception as e:
            log_line("news api: " + str(e))
        # 2) 旧版页面解析兜底
        if not items:
            try:
                r = requests.get(NEWS_URL, timeout=18,
                                 headers={"User-Agent": "Mozilla/5.0 NovaMC"})
                r.raise_for_status()
                items = parse_news(r.text)
            except Exception as e:
                log_line("news fetch: " + str(e))
        if items:
            save_json(NEWS_CACHE, items)
        else:
            items = load_cached_news() or news_fallback()
        cache_news_images(items)
        self.result.emit(items)


class AvatarWorker(QThread):
    """3.0.0：每次启动刷新微软账号头像；用户自定义头像时由调用方跳过。"""
    ok = Signal(str)
    fail = Signal(str)

    def __init__(self, account):
        super().__init__()
        self.account = dict(account or {})

    def run(self):
        try:
            acc = self.account
            if acc.get("type") != "microsoft":
                self.fail.emit("非微软账号")
                return
            refresh = ""
            try:
                if acc.get("refresh"):
                    refresh = dpapi_unprotect(acc["refresh"]).decode("utf-8", "ignore")
            except Exception:
                refresh = ""
            if not refresh:
                self.fail.emit("无可用刷新令牌")
                return
            # 刷新后拿到新的 XBL 令牌，再换取 Xbox Live 头像地址
            res = ms_refresh(refresh, str(acc.get("client_id") or DEFAULT_CLIENT_ID))
            xbl = res.get("xbl") or ""
            xuid = str(acc.get("xuid") or res.get("xuid") or "")
            uhs = str(acc.get("uuid") or "")
            if not xbl or not xuid:
                self.fail.emit("缺少 Xbox 头像凭据")
                return
            h = {"x-xbl-contract-version": "1"}
            sts = requests.post("https://xsts.auth.xboxlive.com/xsts/authorize", headers=h, json={
                "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl]},
                "RelyingParty": "http://xboxlive.com", "TokenType": "JWT"}, timeout=20)
            sts.raise_for_status()
            sj = sts.json()
            uhs = sj.get("DisplayClaims", {}).get("xui", [{}])[0].get("uhs", uhs)
            ph = requests.get(
                "https://profile.xboxlive.com/users/uid/%s/profile/settings" % xuid,
                params={"settings": "GameDisplayPicRaw"},
                headers={"x-xbl-contract-version": "3",
                         "Authorization": "XBL3.0 x=%s;%s" % (uhs, sj["Token"])},
                timeout=20)
            ph.raise_for_status()
            settings = (ph.json() or {}).get("profileUsers", [{}])[0].get("settings", [])
            url = next((x.get("value", "") for x in settings
                        if x.get("id") == "GameDisplayPicRaw"), "")
            if not url:
                self.fail.emit("账号未设置头像")
                return
            img = requests.get(url, timeout=20, headers={"User-Agent": "NovaMC"})
            img.raise_for_status()
            if not img.content or len(img.content) > 8 * 1024 * 1024:
                self.fail.emit("头像文件异常")
                return
            tmp = MS_AVATAR_PATH + ".tmp"
            with open(tmp, "wb") as f:
                f.write(img.content)
            os.replace(tmp, MS_AVATAR_PATH)
            self.ok.emit(MS_AVATAR_PATH)
        except Exception as e:
            log_line("sync avatar: " + str(e))
            self.fail.emit(str(e))


def installed_versions(cfg):
    root = os.path.join(cfg["game_dir"], "versions")
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        vdir = os.path.join(root, name)
        if os.path.isfile(os.path.join(vdir, name + ".json")):
            out.append({"id": name, "complete": os.path.isfile(os.path.join(vdir, ".novamc-ok"))})
    return out


def detect_javas():
    found = {}
    candidates = []
    # 2.3.1：优先识别共享目录里由启动器下载/导入的 Java，跨版本复用
    import glob
    shared_java = load_json(CFG_PATH, {}).get("java_dir") or DEFAULT_JAVA_DIR
    candidates.extend(glob.glob(os.path.join(shared_java, "*", "bin", "java.exe")))
    candidates.append(os.path.join(shared_java, "bin", "java.exe"))
    if os.environ.get("JAVA_HOME"):
        candidates.append(os.path.join(os.environ["JAVA_HOME"], "bin", "java.exe"))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf32 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    for base in (pf, pf32):
        for pat in ("Java\\jdk*", "Java\\jre*", "Eclipse Adoptium\\jdk*",
                    "Microsoft\\jdk*", "Microsoft\\jdk-*", "Zulu\\jdk*", "BellSoft\\jdk*"):
            import glob
            candidates.extend(os.path.join(p, "bin", "java.exe")
                              for p in glob.glob(os.path.join(base, pat)))
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        import glob
        candidates.extend(os.path.join(p, "bin", "java.exe") for p in
                          glob.glob(os.path.join(local, "Programs", "Eclipse Adoptium", "jdk*")))
    w = shutil.which("java.exe") or shutil.which("java")
    if w:
        candidates.append(w)
    for p in candidates:
        p = os.path.normpath(p)
        if not os.path.isfile(p) or p.lower() in found:
            continue
        try:
            r = subprocess.run([p, "-version"], capture_output=True, text=True, timeout=6,
                               creationflags=0x08000000)
            m = re.search(r'version\s+"?(\d+)', (r.stderr or r.stdout or ""))
            major = int(m.group(1)) if m else 0
            found[p.lower()] = (p, major)
        except Exception:
            pass
    return sorted(found.values(), key=lambda x: -x[1])


def memory_status():
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullTotalPhys / 1048576, m.ullAvailPhys / 1048576, m.dwMemoryLoad
    except Exception:
        return 0, 0, 0


class CleanWorker(QThread):
    status = Signal(str)
    ok = Signal(float, float)
    fail = Signal(str)

    def run(self):
        try:
            before = memory_status()[1]
            self.status.emit("正在回收进程工作集...")
            k32 = ctypes.windll.kernel32
            PROCESS_QUERY = 0x1000
            PROCESS_SET_QUOTA = 0x0100
            h_snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
            if h_snap != -1:
                class PROCENTRY(ctypes.Structure):
                    _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                                ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_void_p),
                                ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                                ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                                ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_char * 260)]
                e = PROCENTRY()
                e.dwSize = ctypes.sizeof(e)
                if k32.Process32First(h_snap, ctypes.byref(e)):
                    while True:
                        if e.th32ProcessID and e.th32ProcessID != os.getpid():
                            h = k32.OpenProcess(PROCESS_QUERY | PROCESS_SET_QUOTA, False, e.th32ProcessID)
                            if h:
                                k32.SetProcessWorkingSetSize(h, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
                                k32.CloseHandle(h)
                        if not k32.Process32Next(h_snap, ctypes.byref(e)):
                            break
                k32.CloseHandle(h_snap)
            self.status.emit("正在统计内存状态...")
            time.sleep(0.4)
            after = memory_status()[1]
            self.ok.emit(before, after)
        except Exception as e:
            self.fail.emit(str(e))


class JavaDownloadWorker(QThread):
    """下载并解压微软官方 OpenJDK 25（约 220MB）"""
    JDK_URL = "https://aka.ms/download-jdk/microsoft-jdk-25-windows-x64.zip"
    progress = Signal(int, int)
    status = Signal(str)
    ok = Signal(str)
    fail = Signal(str)

    def __init__(self, root=None):
        super().__init__()
        self.root = root or DEFAULT_JAVA_DIR
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run(self):
        try:
            root = ensure_dir(self.root)
            zpath = os.path.join(root, "microsoft-jdk-25-windows-x64.zip")
            expected = 0
            if not os.path.isfile(zpath) or os.path.getsize(zpath) < 150 * 1024 * 1024:
                self.status.emit("正在下载 Java 25（约 220 MB）...")
                r = requests.get(self.JDK_URL, stream=True, timeout=(15, 90))
                r.raise_for_status()
                expected = int(r.headers.get("Content-Length", 0))
                done = 0
                with open(zpath + ".part", "wb") as f:
                    for chunk in r.iter_content(256 * 1024):
                        if self._stop.is_set():
                            return
                        if chunk:
                            f.write(chunk)
                            done += len(chunk)
                            self.progress.emit(done, expected)
                if expected and done < expected * 0.98:
                    raise RuntimeError("下载不完整")
                os.replace(zpath + ".part", zpath)
            else:
                self.status.emit("已找到本地 Java 安装包，直接解压...")
            if os.path.getsize(zpath) < 150 * 1024 * 1024:
                raise RuntimeError("Java 压缩包损坏")
            dest = os.path.join(root, "jdk-25")
            if os.path.isdir(dest):
                shutil.rmtree(dest, ignore_errors=True)
            self.status.emit("正在解压 Java 25...")
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
                prefix = names[0].split("/")[0] if names else ""
                z.extractall(root)
            src = os.path.join(root, prefix) if prefix else dest
            if not os.path.isdir(src):
                raise RuntimeError("解压结果异常")
            if src != dest:
                os.rename(src, dest)
            java = None
            for p in os.listdir(os.path.join(dest, "bin")):
                if p.lower() == "java.exe":
                    java = os.path.join(dest, "bin", p)
                    break
            if not java:
                raise RuntimeError("解压包中找不到 java.exe")
            self.ok.emit(java)
        except Exception as e:
            log_line("java download: " + traceback.format_exc())
            self.fail.emit(str(e))


class PingWorker(QThread):
    result = Signal(str, object)

    def __init__(self, host, port, label=""):
        super().__init__()
        self.host, self.port, self.label = host, port, label

    def run(self):
        t0 = time.time()
        try:
            s = socket.create_connection((self.host, self.port), timeout=4)
            s.close()
            self.result.emit(self.label, int((time.time() - t0) * 1000))
        except Exception as e:
            self.result.emit(self.label, str(e))


# --------------------------------------------------------------------------- 启动命令生成
GC_PRESETS = {
    "auto": [],
    "g1": ["-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC", "-XX:G1NewSizePercent=20",
           "-XX:G1ReservePercent=20", "-XX:MaxGCPauseMillis=50", "-XX:-OmitStackTraceInFastThrow"],
    "zgc": ["-XX:+UseZGC", "-XX:+UnlockExperimentalVMOptions"],
    "parallel": ["-XX:+UseParallelGC"],
    "serial": ["-XX:+UseSerialGC"]
}

# 3.1.4：MCSR Ranked 是 Minecraft 1.16.1 专属的 Fabric 竞技 mod，对启动环境敏感。
# 社区/MCSR 官方一致确认：初始堆 (-Xms) 分配过高会直接导致启动崩溃，应固定 512M；
# 官方推荐 G1 参数中额外包含 gcInterval 与 G1HeapRegionSize=32M；同时要求英文环境，
# 避免注入 -Duser.language=zh 与强制改写 options.txt 语言后触发 mod 校验失败。
MCSR_GC_ARGS = ["-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC",
                "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20",
                "-XX:MaxGCPauseMillis=50", "-XX:G1HeapRegionSize=32M",
                "-Dsun.rmi.dgc.server.gcInterval=2147483646"]


def has_mcsr_ranked(mc_dir, vid, game_dir=None):
    """检测该版本是否安装了 MCSR Ranked mod（含版本隔离目录与共享 mods 目录）。"""
    dirs = []
    if game_dir:
        dirs.append(os.path.join(game_dir, "mods"))
    dirs.append(os.path.join(mc_dir, "versions", safe_name(vid), "mods"))
    dirs.append(os.path.join(mc_dir, "mods"))
    seen = set()
    for mdir in dirs:
        norm = os.path.normcase(os.path.abspath(mdir))
        if norm in seen or not os.path.isdir(mdir):
            continue
        seen.add(norm)
        try:
            for name in os.listdir(mdir):
                low = name.lower()
                if low.endswith(".jar") and ("mcsr" in low or "ranked" in low):
                    return True
        except OSError:
            pass
    return False


def build_command(cfg, acc, vid, server_text=""):
    mc_dir = cfg["game_dir"]
    d = load_version_json(mc_dir, vid)
    vdir = os.path.join(mc_dir, "versions", safe_name(vid))
    nat_dir = os.path.join(vdir, "natives")
    ensure_dir(nat_dir)
    cp = []
    for lib in d.get("libraries", []):
        if not rule_ok(lib.get("rules")):
            continue
        for kind, art in lib_artifacts(lib):
            if kind == "native":
                continue
            p = substitute(art["path"], {"arch": "64" if not is_arm() else "arm64"})
            cp.append(os.path.join(mc_dir, "libraries", *p.split("/")))
    client_jar = os.path.join(vdir, safe_name(vid) + ".jar")
    if not os.path.isfile(client_jar):
        raise RuntimeError("版本 %s 的游戏主文件缺失，请到「版本下载」页修复该版本" % vid)
    cp.append(client_jar)
    cp = [p for p in cp if os.path.isfile(p)]
    ai = d.get("assetIndex") or {}
    # 版本隔离：存档/模组/配置直接保存在 versions/<版本>/ 文件夹内
    game_dir = mc_dir
    if cfg.get("version_isolation", True):
        game_dir = ensure_dir(vdir)
    # 3.1.4：检测 MCSR Ranked，启用兼容启动参数，避免初始堆过高导致的启动崩溃
    mcsr = has_mcsr_ranked(mc_dir, vid, game_dir)
    # 自动简体中文：写入该版本游戏目录的 options.txt（MCSR Ranked 要求英文环境，跳过）
    if cfg.get("force_chinese", True) and not mcsr:
        apply_chinese_options(game_dir, vid)
    ctx = {
        "auth_player_name": acc["name"], "version_name": vid, "game_directory": game_dir,
        "assets_root": os.path.join(mc_dir, "assets"), "assets_index_name": ai.get("id", "1.6"),
        "auth_uuid": acc.get("uuid", "").replace("-", ""), "auth_access_token": acc.get("token", "0"),
        "clientid": "", "auth_xuid": acc.get("xuid", ""),
        "user_type": "msa" if acc.get("type") == "microsoft" else "legacy",
        "version_type": d.get("type", "release"), "natives_directory": nat_dir,
        "launcher_name": APP, "launcher_version": VER, "classpath": ";".join(cp),
        "library_directory": os.path.join(mc_dir, "libraries"), "classpath_separator": ";",
        "resolution_width": cfg.get("width", 1280), "resolution_height": cfg.get("height", 720),
        "quickPlayPath": "", "quickPlaySingleplayer": "", "quickPlayMultiplayer": "",
        "quickPlayRealms": "", "primary_jar": os.path.join(vdir, safe_name(vid) + ".jar"),
        "game_directory_path": game_dir, "java_executable": cfg.get("java_path", "java.exe")
    }
    # 3.1.4：MCSR Ranked 初始堆固定 512M（社区确认过高 Xms 会直接崩溃）
    start_heap = 512 if mcsr else int(cfg.get("min_memory", 2)) * 1024
    jvm = ["-Xms%dM" % start_heap,
           "-Xmx%dM" % (int(cfg["memory"]) * 1024)]
    gc = cfg.get("gc", "auto")
    if mcsr:
        # MCSR 官方推荐 G1 参数集，覆盖用户 GC 选择以确保兼容
        jvm += MCSR_GC_ARGS
    elif gc == "auto":
        du = d.get("arguments", {}).get("default-user-jvm", [])
        auto = flatten_args(du, ctx)
        auto = [a for a in auto if not a.startswith("-Xms") and not a.startswith("-Xmx")]
        jvm += auto
        if not any("GC" in a for a in auto):
            jvm += GC_PRESETS["g1"]
    else:
        jvm += GC_PRESETS.get(gc, GC_PRESETS["g1"])
    if cfg.get("optimize", True):
        for flag in ("-Dfile.encoding=UTF-8", "-Dsun.stdout.encoding=UTF-8",
                     "-Dsun.stderr.encoding=UTF-8", "-XX:-OmitStackTraceInFastThrow"):
            if flag not in jvm:
                jvm.append(flag)
    # MCSR Ranked 要求英文运行环境，不注入中文区域参数
    if cfg.get("force_chinese", True) and not mcsr:
        jvm += ["-Duser.language=zh", "-Duser.country=CN"]
    jvm += flatten_args(d.get("arguments", {}).get("jvm", []), ctx)
    logging_conf = (d.get("logging", {}) or {}).get("client", {})
    if logging_conf.get("argument") and not any("log4j.configurationFile" in a for a in jvm):
        lf = logging_conf.get("file", {})
        path = os.path.join(mc_dir, "assets", "logging", (lf.get("sha1") or "client") + ".xml")
        jvm.append(substitute(logging_conf["argument"], {"path": path}))
    elif not d.get("arguments", {}).get("jvm"):
        jvm.append("-Djava.library.path=" + nat_dir)
    features = {"has_custom_resolution": True}
    game = flatten_args(d.get("arguments", {}).get("game", []), ctx, features)
    if not d.get("arguments", {}).get("game"):
        legacy = d.get("minecraftArguments", "")
        game = [substitute(x, ctx) for x in legacy.split()]
        game += ["--width", str(cfg.get("width", 1280)), "--height", str(cfg.get("height", 720))]
    if cfg.get("fullscreen") and "--fullscreen" not in game:
        game.append("--fullscreen")
    host, port = parse_server(server_text)
    if host:
        game += ["--server", host, "--port", str(port)]
    java = cfg.get("java_path") or "java.exe"
    cmd = [java] + jvm + [d.get("mainClass", "net.minecraft.client.main.Main")] + game
    unresolved = sorted({m.group(0) for a in cmd for m in re.finditer(r"\$\{[^}]+\}", a)})
    if unresolved:
        log_line("unresolved launch placeholders: " + ", ".join(unresolved))
    if mcsr:
        log_line("MCSR Ranked 兼容启动：Xms=512M、官方 G1 参数、英文环境")
    return cmd, d


# --------------------------------------------------------------------------- UI 组件
def qss():
    t = THEME
    return f"""
    QWidget#root {{ background: transparent; }}
    QWidget {{ font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; font-size: {fs(10)}px; font-weight: 400; }}
    QFrame#shell {{ background: {t['bg']}; border-radius: 14px; border: 1px solid {t['line']}; }}
    QFrame#card {{ background: {t['panel']}; border-radius: 12px; border: 1px solid {t['line']}; }}
    QFrame#card2 {{ background: {t['panel2']}; border-radius: 10px; }}
    QFrame#loaderBox {{ background: {t['panel2']}; border-radius: 10px; border: 1px solid {t['line']}; }}
    QFrame#newsBar {{ background: {t['panel']}; border-radius: 12px; border: 1px solid {t['line']}; }}
    QLabel {{ color: {t['text']}; font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; }}
    QLabel#sub {{ color: {t['sub']}; }}
    QLabel#accentText {{ color: {t['accent']}; }}
    QLabel#accentBig {{ color: {t['accent']}; }}
    QLabel#settingGroup {{ color: {t['accent']}; font-size: 11px; font-weight: bold;
        padding: 6px 0 3px 0; border-bottom: 1px solid {t['line']}; }}
    QFrame#sidebar {{ background: {t['panel']}; border-right: 1px solid {t['line']}; }}
    QFrame#titlebar {{ background: {t['panel']}; border-bottom: 1px solid {t['line']}; }}
    QFrame#statusBar {{ background: {t['panel']}; border-top: 1px solid {t['line']}; }}
    QLineEdit#globalSearch {{ background: {t['input']}; color: {t['text']}; border: 1px solid {t['line']};
        border-radius: 14px; padding: 6px 14px; font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; }}
    QLineEdit#globalSearch:focus {{ border: 1px solid {t['accent']}; }}
    QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{
        background: {t['input']}; color: {t['text']}; border: 1px solid {t['line']};
        border-radius: 8px; padding: 7px 10px; selection-background-color: {t['accent']};
        font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; font-weight: 400; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {t['panel']}; color: {t['text']};
        border: 1px solid {t['line']}; selection-background-color: {t['accent']}; }}
    QSlider::groove:horizontal {{ height: 6px; background: {t['line']}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -6px 0;
        background: #ffffff; border: 3px solid {t['accent']}; border-radius: 9px; }}
    QProgressBar {{ background: {t['input']}; border: 1px solid {t['line']};
        border-radius: 8px; height: 18px; text-align: center; color: {t['text']}; }}
    QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
        stop:0 {t['accent']}, stop:1 {t['accent2']}); border-radius: 7px; }}
    QListWidget {{ background: {t['panel']}; color: {t['text']}; border: 1px solid {t['line']};
        border-radius: 10px; padding: 4px; outline: none; }}
    QListWidget::item {{ border-radius: 8px; padding: 6px; }}
    QListWidget::item:hover {{ background: {t['panel2']}; }}
    QListWidget::item:selected {{ background: {t['accent']}; color: #ffffff; }}
    QCheckBox {{ color: {t['text']}; }}
    QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px;
        border: 1px solid {t['line']}; background: {t['input']}; }}
    QCheckBox::indicator:checked {{ background: {t['accent']}; border: 1px solid {t['accent']}; }}
    QCheckBox::indicator:checked:hover {{ background: {t['accent']}; border: 1px solid {t['accent']}; }}
    QScrollBar:vertical {{ background: transparent; width: 9px; }}
    QScrollBar::handle:vertical {{ background: {t['line']}; border-radius: 4px; min-height: 24px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
    QToolTip {{ background: {t['panel']}; color: {t['text']}; border: 1px solid {t['line']};
        border-radius: 6px; padding: 5px; }}
    /* 3.2.1：QMessageBox 使用系统原生浅色背景，必须覆盖主窗口继承来的
       深色 QLabel 文字色，否则弹窗正文（导出脚本提示、登录说明等）会变成白底白字。 */
    QMessageBox {{ background: #ffffff; }}
    QMessageBox QLabel {{ color: #202430; background: transparent; font-size: {fs(10)}px; }}
    QMessageBox QPushButton {{ color: #202430; background: #f7f8fb; border: 1px solid #c9cfdb;
        border-radius: 6px; min-width: 74px; padding: 5px 12px; }}
    QMessageBox QPushButton:hover {{ background: #eaeef6; }}
    /* ---- 4.0.1 MC 风格组件 ---- */
    QFrame#mcTopbar {{ background: {t['panel']}; border-bottom: 1px solid {t['line']}; }}
    QFrame#mcSidebar {{ background: {t['panel']}; border-right: 1px solid {t['line']}; }}
    QFrame#mcLaunchbar {{ background: {t['panel']}; border-top: 1px solid {t['line']}; }}
    QFrame#mcHero {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 {t['panel']}, stop:1 {t['panel2']});
        border: 1px solid {t['line']};
        border-radius: 10px;
    }}
    QFrame#newsCard {{ background: {t['panel']}; border: 1px solid {t['line']}; border-radius: 10px; }}
    QFrame#newsCard:hover {{ border: 1px solid {t['accent']}; }}
    """


def messagebox_qss():
    """3.2.1：显式给 QMessageBox 设置浅色文字，避免继承主窗口深色 QLabel 色。"""
    return """
    QMessageBox { background: #ffffff; }
    QMessageBox QLabel { color: #202430; background: transparent; font-size: %dpx; }
    QMessageBox QPushButton { color: #202430; background: #f7f8fb;
        border: 1px solid #c9cfdb; border-radius: 6px; min-width: 74px; padding: 5px 12px; }
    QMessageBox QPushButton:hover { background: #eaeef6; }
    """ % fs(10)


class TickCheckBox(QCheckBox):
    """勾选后在方框内绘制白色对号，替代原来只有色块的样式。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        # 3.0.1 修复：Qt6 中已移除 QStyle.CC_CheckBox / SC_CheckBoxIndicator，
        # 旧写法每次重绘都抛异常，造成日志刷屏与界面卡顿。直接用 QSS 中
        # indicator 的固定尺寸（17×17）绘制白色对号。
        size = 17
        y = max(0, (self.height() - size) // 2)
        rect = QRect(2, y, size, size)
        if rect.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Segoe UI", 11, QFont.Bold))
        p.setPen(QPen(QColor("#ffffff"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawText(rect, Qt.AlignCenter, "✓")
        p.end()


# 2.5.1：全局替换为带对号的复选框，所有设置项自动生效
QCheckBox = TickCheckBox


class AnimatedButton(QPushButton):
    """带悬停渐变、按下缩放与光泽扫过的按钮"""

    def __init__(self, text="", parent=None, kind="primary", radius=10, height=38):
        super().__init__(text, parent)
        self.kind = kind
        self.radius = radius
        self.setFixedHeight(height)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self._hover = 0.0
        self._press = 0.0
        self._shine = 0.0
        self.setFont(QFont("Microsoft YaHei UI", fpt(10), QFont.Medium))
        self._ha = QPropertyAnimation(self, b"hover")
        # 3.0.2：渐变倒转用稍长、先快后慢的曲线，视觉上更顺滑
        self._ha.setDuration(280)
        self._ha.setEasingCurve(QEasingCurve.InOutCubic)
        self._pa = QPropertyAnimation(self, b"press")
        self._pa.setDuration(90)
        self._sa = QPropertyAnimation(self, b"shine")
        self._sa.setDuration(520)
        self._sa.setStartValue(0.0)
        self._sa.setEndValue(1.0)

    def get_hover(self):
        return self._hover

    def set_hover(self, v):
        self._hover = float(v)
        self.update()

    hover = Property(float, get_hover, set_hover)

    def get_press(self):
        return self._press

    def set_press(self, v):
        self._press = float(v)
        self.update()

    press = Property(float, get_press, set_press)

    def get_shine(self):
        return self._shine

    def set_shine(self, v):
        self._shine = float(v)
        self.update()

    shine = Property(float, get_shine, set_shine)

    def _animate(self, anim, start, end):
        anim.stop()
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def enterEvent(self, e):
        self._animate(self._ha, self._hover, 1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._animate(self._ha, self._hover, 0.0)
        self._animate(self._pa, self._press, 0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._animate(self._pa, self._press, 1.0)
        self._animate(self._sa, 0.0, 1.0)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._animate(self._pa, self._press, 0.0)
        super().mouseReleaseEvent(e)

    def colors(self):
        # 3.2.3：壁纸模式下按钮也化为液态玻璃，保留原有悬停渐变倒转逻辑
        if GLASS_ACTIVE:
            r, g, b = hex_rgb(GLASS_TINT.name())
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            ink = QColor("#1b1f30") if lum >= 155 else QColor("#ffffff")
            a = glass_alpha()
            glass1 = QColor(r, g, b, min(255, a + 150))
            glass2 = QColor(r, g, b, min(255, a + 105))
            if self.kind == "ghost":
                return glass2, QColor(255, 255, 255, 150), ink
            if self.kind == "danger":
                return QColor(THEME["bad"]), QColor("#ff9aa8"), ink
            if self.kind == "success":
                return QColor(THEME["good"]), glass2, ink
            return glass1, glass2, ink
        t = THEME
        if self.kind == "primary":
            return QColor(t["accent"]), QColor(t["accent2"]), QColor("#ffffff")
        if self.kind == "ghost":
            return QColor(t["panel2"]), QColor(t["line"]), QColor(t["text"])
        if self.kind == "danger":
            return QColor(t["bad"]), QColor("#ff9aa8"), QColor("#ffffff")
        if self.kind == "success":
            return QColor(t["good"]), QColor(t["accent2"]), QColor("#ffffff")
        if self.kind == "support":
            # 3.0.2：静止时保持纯色紫，悬停时由渐变色倒转产生 accent2 → accent 的渐变
            return QColor(t["accent"]), QColor(t["accent2"]), QColor("#ffffff")
        return QColor(t["accent"]), QColor(t["accent2"]), QColor("#ffffff")

    @staticmethod
    def _mix(c1, c2, t):
        """按 t 在两个颜色间插值；3.0.2 用于渐变色倒转动画。"""
        t = max(0.0, min(1.0, float(t)))
        return QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                      int(c1.green() + (c2.green() - c1.green()) * t),
                      int(c1.blue() + (c2.blue() - c1.blue()) * t))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c1, c2, fg = self.colors()
        inset = int(2 * self._press)
        r = QRect(1 + inset, 1 + inset, self.width() - 2 - inset * 2, self.height() - 2 - inset * 2)
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        h = self._hover
        if self.kind == "ghost":
            base = QColor(c1) if GLASS_ACTIVE else QColor(THEME["panel2"])
            base = QColor(int(base.red() + (c2.red() - base.red()) * h * .5),
                          int(base.green() + (c2.green() - base.green()) * h * .5),
                          int(base.blue() + (c2.blue() - base.blue()) * h * .5))
            p.fillPath(path, base)
            edge = QColor(255, 255, 255, 150) if GLASS_ACTIVE else QColor(THEME["line"])
            p.setPen(QPen(edge, 1))
            p.drawPath(path)
        else:
            # 3.0.2：默认紫色按钮鼠标悬停时，渐变两端颜色反转（c1→c2 变为 c2→c1）
            if self.kind == "support":
                start = self._mix(c1, c2, h)
                end = self._mix(c1, c1, h)
            else:
                start = self._mix(c1, c2, h)
                end = self._mix(c2, c1, h)
            g = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
            g.setColorAt(0, start)
            g.setColorAt(1, end)
            p.fillPath(path, g)
            p.setPen(Qt.NoPen)
        if self._shine > 0 and self._shine < 1 and h > 0.05:
            p.save()
            p.setClipPath(path)
            x = int(-r.width() + self._shine * r.width() * 2)
            sg = QLinearGradient(x, 0, x + 90, 0)
            sg.setColorAt(0, QColor(255, 255, 255, 0))
            sg.setColorAt(.5, QColor(255, 255, 255, int(34 * h)))
            sg.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(r, sg)
            p.restore()
        if not self.isEnabled():
            p.fillPath(path, QColor(0, 0, 0, 90))
        p.setPen(QColor(fg))
        p.setFont(self.font())
        p.drawText(r, Qt.AlignCenter, self.text())

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.setCursor(QCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor))
        self.update()


class AnimatedComboBox(QComboBox):
    """3.0.2：下拉框弹出时做透明度 + 位移的先快后慢顺滑动画。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._popup_anim = None

    def showPopup(self):
        super().showPopup()
        popup = None
        end_pos = None
        try:
            view = self.view()
            popup = view.window() if view is not None else None
            if popup is None or popup is self.window() or not popup.isWindow():
                return
            end_pos = QPoint(popup.pos())
            start_pos = QPoint(end_pos.x(), end_pos.y() - 12)
            popup.setWindowOpacity(0.0)
            popup.move(start_pos)
            anim = QParallelAnimationGroup(self)
            a_op = QPropertyAnimation(popup, b"windowOpacity", self)
            a_op.setDuration(230)
            a_op.setStartValue(0.0)
            a_op.setEndValue(1.0)
            a_op.setEasingCurve(QEasingCurve.InOutCubic)
            a_pos = QPropertyAnimation(popup, b"pos", self)
            a_pos.setDuration(230)
            a_pos.setStartValue(start_pos)
            a_pos.setEndValue(end_pos)
            a_pos.setEasingCurve(QEasingCurve.InOutCubic)
            anim.addAnimation(a_op)
            anim.addAnimation(a_pos)
            if self._popup_anim is not None:
                self._popup_anim.stop()
            self._popup_anim = anim
            anim.finished.connect(lambda: setattr(self, "_popup_anim", None))
            anim.start()
        except Exception:
            try:
                if popup is not None:
                    popup.setWindowOpacity(1.0)
                if end_pos is not None:
                    popup.move(end_pos)
            except Exception:
                pass

    def hidePopup(self):
        try:
            view = self.view()
            popup = view.window() if view is not None else None
            if popup is not None and popup.isWindow():
                if self._popup_anim is not None:
                    self._popup_anim.stop()
                    self._popup_anim = None
                popup.setWindowOpacity(1.0)
        except Exception:
            pass
        super().hidePopup()


class NavButton(AnimatedButton):
    def __init__(self, text, key, parent=None):
        super().__init__(text, parent, "ghost", 9, 44)
        self.key = key
        self.setFont(QFont("Microsoft YaHei UI", fpt(10), QFont.Medium))
        self.active = False

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.active:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.fillRect(QRect(0, 8, 3, self.height() - 16), QColor(THEME["accent"]))


class SectionTitle(QLabel):
    def __init__(self, text, sub=""):
        super().__init__(text)
        self.setFont(QFont("Microsoft YaHei UI", fpt(17), QFont.Bold))
        if sub:
            self.setToolTip(sub)


class ModernSpinBox(QWidget):
    """3.0.4：用新版 AnimatedButton 代替老式 QSpinBox 上下箭头。"""

    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lo, self._hi, self._value = 0, 99, 0
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.minus = AnimatedButton("−", self, "ghost", 7, 32)
        self.plus = AnimatedButton("＋", self, "ghost", 7, 32)
        self.minus.setFixedSize(32, 32)
        self.plus.setFixedSize(32, 32)
        self.edit = QLineEdit()
        self.edit.setFixedHeight(32)
        self.edit.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.minus)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.plus)
        self.minus.clicked.connect(lambda: self.setValue(self._value - 1))
        self.plus.clicked.connect(lambda: self.setValue(self._value + 1))
        self.edit.editingFinished.connect(self._commit)
        self.apply_style()

    def apply_style(self):
        if GLASS_ACTIVE:
            r, g, b = hex_rgb(GLASS_TINT.name())
            a = min(255, glass_alpha() + 12)
            bg = "rgba(%d,%d,%d,%d)" % (r, g, b, a)
            fg = "#1b1f30" if 0.299 * r + 0.587 * g + 0.114 * b >= 155 else "#f3f6ff"
            edge = "rgba(255,255,255,140)"
        else:
            bg, fg, edge = THEME["input"], THEME["text"], THEME["line"]
        self.edit.setStyleSheet(
            "QLineEdit { background:%s; color:%s; border:1px solid %s; border-radius:8px; "
            "padding:0 4px; font-family:'Microsoft YaHei UI'; font-size:11px; }" %
            (bg, fg, edge))

    def setRange(self, lo, hi):
        self._lo, self._hi = lo, hi
        self.setValue(self._value)

    def setValue(self, value):
        try:
            v = max(self._lo, min(self._hi, int(value)))
        except Exception:
            v = self._lo
        changed = v != self._value
        self._value = v
        self.edit.setText(str(v))
        if changed:
            self.valueChanged.emit(v)

    def value(self):
        return self._value

    def _commit(self):
        self.setValue(self.edit.text())


def setting_group(text):
    """3.0.2：设置页分组小标题（跟随主题主色）。

    3.2.1：不再在构造时用 tr_text 直接翻译——以英文启动时会丢失原始中文，
    切回中文后小标题仍是英文。改为保存原文，交给 apply_language 统一双向翻译。
    """
    lab = QLabel(text)
    lab.setProperty("_i18n_orig", text)
    lab.setObjectName("settingGroup")
    lab.setFont(QFont("Microsoft YaHei UI", fpt(11), QFont.Bold))
    return lab


def card(parent=None):
    f = QFrame(parent)
    f.setObjectName("card")
    return f


def dialog_qss():
    """独立对话框不继承主窗口样式，需单独指定字体与配色。"""
    t = THEME
    return (
        "QDialog { background: %s; border-radius: 14px; color: %s; "
        "font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; } "
        "QLabel { color: %s; background: transparent; "
        "font-family: 'Microsoft YaHei UI','Microsoft YaHei',sans-serif; } "
        "QLabel#sub { color: %s; } "
        "QLineEdit { background: %s; color: %s; border: 1px solid %s; "
        "border-radius: 8px; padding: 7px 10px; }"
        % (t["panel"], t["text"], t["text"], t["sub"], t["input"], t["text"], t["line"]))


# --------------------------------------------------------------------------- 对话框
class DeviceDialog(QDialog):
    def __init__(self, parent, info, worker):
        super().__init__(parent)
        self.worker = worker
        self.setWindowTitle("微软正版登录")
        self.setFixedSize(430, 300)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 24)
        lay.setSpacing(12)
        t = QLabel("请在浏览器中完成登录")
        t.setFont(QFont("Microsoft YaHei UI", fpt(15), QFont.Bold))
        lay.addWidget(t)
        tip = QLabel("打开下方网址，输入设备码并同意授权。启动器会自动继续。")
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        code = QLabel(info["user_code"])
        code.setFont(QFont("Consolas", 22, QFont.Bold))
        code.setStyleSheet("color:%s; background:%s; border-radius:10px; padding:12px;" %
                           (THEME["accent"], THEME["input"]))
        code.setAlignment(Qt.AlignCenter)
        lay.addWidget(code)
        row = QHBoxLayout()
        url = QLabel(info["verification_uri"])
        url.setObjectName("sub")
        url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(url, 1)
        b1 = AnimatedButton("复制网址", self, "ghost", 8, 32)
        b1.clicked.connect(lambda: QApplication.clipboard().setText(info["verification_uri"]))
        b2 = AnimatedButton("复制设备码", self, "ghost", 8, 32)
        b2.clicked.connect(lambda: QApplication.clipboard().setText(info["user_code"]))
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)
        self.timer_lbl = QLabel()
        self.timer_lbl.setObjectName("sub")
        lay.addWidget(self.timer_lbl)
        lay.addStretch(1)
        cancel = AnimatedButton("取消登录", self, "ghost", 9, 38)
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)
        self.deadline = time.time() + info["expires_in"]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.tick()
        self.finished.connect(self.on_close)

    def tick(self):
        left = max(0, int(self.deadline - time.time()))
        self.timer_lbl.setText("设备码有效期剩余 %d:%02d" % (left // 60, left % 60))
        if left <= 0:
            self.reject()

    def on_close(self, *_):
        self.timer.stop()
        if self.worker and self.worker.isRunning():
            self.worker.stop()


class LiveLoginDialog(QDialog):
    """官方 Minecraft Live v1 授权码登录：浏览器授权后回填 code。"""

    def __init__(self, parent, url, worker):
        super().__init__(parent)
        self.url = url
        self.worker = worker
        self.submitted = False
        self.setWindowTitle("微软正版登录")
        self.setFixedSize(540, 330)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(10)
        t = QLabel("请在浏览器中完成微软登录")
        t.setFont(QFont("Microsoft YaHei UI", fpt(15), QFont.Bold))
        lay.addWidget(t)
        tip = QLabel("已打开微软登录页面。登录并同意授权后，浏览器地址栏会显示包含 code= 的网址；"
                     "将完整网址（或 code 后面的代码）粘贴到下方并点击“完成登录”。")
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        row = QHBoxLayout()
        ul = QLabel("login.live.com/oauth20_authorize.srf")
        ul.setObjectName("sub")
        ul.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(ul, 1)
        b1 = AnimatedButton("复制登录网址", self, "ghost", 8, 30)
        b1.clicked.connect(lambda: QApplication.clipboard().setText(self.url))
        b2 = AnimatedButton("重新打开", self, "ghost", 8, 30)
        b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.url)))
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("粘贴 https://login.live.com/oauth20_desktop.srf?code=... 或纯代码")
        lay.addWidget(self.edit)
        self.edit.returnPressed.connect(self.submit)
        self.status_lbl = QLabel("正在等待浏览器授权…（最长 5 分钟）")
        self.status_lbl.setObjectName("sub")
        lay.addWidget(self.status_lbl)
        lay.addStretch(1)
        brow = QHBoxLayout()
        brow.addStretch(1)
        cancel = AnimatedButton("取消登录", self, "ghost", 9, 36)
        cancel.clicked.connect(self.reject)
        ok = AnimatedButton("完成登录", self, "primary", 9, 36)
        ok.clicked.connect(self.submit)
        brow.addWidget(cancel)
        brow.addWidget(ok)
        lay.addLayout(brow)
        self.finished.connect(self.on_close)
        self.clip_timer = QTimer(self)
        self.clip_timer.timeout.connect(self.check_clipboard)
        self.clip_timer.start(1200)

    def check_clipboard(self):
        """用户复制回调网址后自动填入，省去手动粘贴。"""
        text = QApplication.clipboard().text().strip()
        if text and "code=" in text and text != self.url:
            self.edit.setText(text)
            self.clip_timer.stop()
            self.submit()

    def submit(self):
        self.clip_timer.stop()
        text = self.edit.text().strip()
        if not text:
            return
        self.submitted = True
        if self.worker:
            self.worker.submit_code(text)
        self.status_lbl.setText("已提交授权码，正在验证账号…")
        self.accept()

    def on_close(self, *_):
        self.clip_timer.stop()
        if not self.submitted and self.worker and self.worker.isRunning():
            self.worker.stop()


class InputDialog(QDialog):
    def __init__(self, parent, title, label, default="", placeholder=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedSize(400, 165)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        lab = QLabel(label)
        lay.addWidget(lab)
        self.edit = QLineEdit(default)
        self.edit.setPlaceholderText(placeholder)
        lay.addWidget(self.edit)
        lay.addStretch(1)
        row = QHBoxLayout()
        ok = AnimatedButton("确定", self, "primary", 8, 36)
        no = AnimatedButton("取消", self, "ghost", 8, 36)
        ok.clicked.connect(self.accept)
        no.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(no)
        row.addWidget(ok)
        lay.addLayout(row)
        self.edit.returnPressed.connect(self.accept)

    def value(self):
        return self.edit.text().strip()


class DownloadResultDialog(QDialog):
    """简洁友好的下载结果弹窗：默认只显示概要，详情可展开。"""

    def __init__(self, parent, title, summary, detail="", retry=False, switch=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(400)
        self.setMaximumWidth(560)
        self.setStyleSheet(dialog_qss())
        self.result = "close"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        head = QHBoxLayout()
        icon = QLabel("!")
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignCenter)
        icon.setFont(QFont("Segoe UI", 18, QFont.Bold))
        icon.setStyleSheet("color:#ffffff;background:%s;border-radius:17px;" % THEME["bad"])
        head.addWidget(icon)
        t = QLabel(title)
        t.setFont(QFont("Microsoft YaHei UI", fpt(12), QFont.Bold))
        head.addWidget(t, 1)
        lay.addLayout(head)

        s = QLabel(summary)
        s.setWordWrap(True)
        lay.addWidget(s)

        if detail:
            toggle = QLabel('<a href="#" style="text-decoration:none;color:%s;">查看详情 ▾</a>'
                            % THEME["accent"])
            toggle.setCursor(QCursor(Qt.PointingHandCursor))
            lay.addWidget(toggle)
            self.detail_edit = QPlainTextEdit(detail)
            self.detail_edit.setReadOnly(True)
            self.detail_edit.setMaximumHeight(180)
            self.detail_edit.setVisible(False)
            lay.addWidget(self.detail_edit)

            def on_toggle(_=None):
                show = not self.detail_edit.isVisible()
                self.detail_edit.setVisible(show)
                toggle.setText('<a href="#" style="text-decoration:none;color:%s;">%s</a>' %
                               (THEME["accent"], "收起详情 ▴" if show else "查看详情 ▾"))
                self.adjustSize()
            toggle.linkActivated.connect(on_toggle)

        row = QHBoxLayout()
        row.addStretch(1)
        if switch:
            b_switch = AnimatedButton("切换下载源", self, "ghost", 8, 36)
            b_switch.clicked.connect(lambda: (setattr(self, "result", "switch"), self.accept()))
            row.addWidget(b_switch)
        if retry:
            b_retry = AnimatedButton("重试", self, "ghost", 8, 36)
            b_retry.clicked.connect(lambda: (setattr(self, "result", "retry"), self.accept()))
            row.addWidget(b_retry)
        b_close = AnimatedButton("好的", self, "primary", 8, 36)
        b_close.clicked.connect(self.accept)
        row.addWidget(b_close)
        lay.addLayout(row)


class ThemeEditorDialog(QDialog):
    """2.5.0 自定义主题：预设 + 颜色版逐项取色，实时预览。"""

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.parent_win = parent
        self.cfg = cfg
        self.setWindowTitle("自定义主题配色 · NovaMC")
        self.setMinimumWidth(560)
        self.setStyleSheet(dialog_qss())
        # 以当前生效配色为基础
        self.colors = dict(THEME)
        self.dark = cfg.get("theme") == "custom" and bool(cfg.get("custom_dark"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)
        title = QLabel("自定义主题配色")
        title.setFont(QFont("Microsoft YaHei UI", fpt(15), QFont.Bold))
        lay.addWidget(title)
        tip = QLabel("选择预设后可在下方颜色版中逐项微调，改动会实时预览。")
        tip.setObjectName("sub")
        lay.addWidget(tip)

        prow = QHBoxLayout()
        prow.addWidget(QLabel("预设主题："))
        self.preset_combo = AnimatedComboBox()
        for name in THEME_PRESETS:
            self.preset_combo.addItem(name, name)
        current = cfg.get("theme", "浅色 · 默认")
        if current in THEME_PRESETS:
            self.preset_combo.setCurrentIndex(self.preset_combo.findData(current))
        self.preset_combo.currentIndexChanged.connect(self.on_preset_changed)
        prow.addWidget(self.preset_combo, 1)
        lay.addLayout(prow)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.swatch_buttons = {}
        for i, key in enumerate(COLOR_KEYS):
            row, col = divmod(i, 2)
            cell = QHBoxLayout()
            lab = QLabel("%s  ·  %s" % (COLOR_LABELS[key], key))
            lab.setMinimumWidth(150)
            cell.addWidget(lab)
            btn = QToolButton()
            btn.setObjectName("colorSwatch")
            btn.setFixedSize(96, 30)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.clicked.connect(lambda _, k=key: self.pick_color(k))
            self.swatch_buttons[key] = btn
            cell.addWidget(btn)
            cell.addStretch(1)
            grid.addLayout(cell, row, col)
        lay.addLayout(grid)
        self.refresh_swatches()

        row = QHBoxLayout()
        reset = AnimatedButton("恢复当前预设", self, "ghost", 8, 34)
        reset.clicked.connect(self.reset_to_preset)
        cancel = AnimatedButton("取消", self, "ghost", 8, 34)
        cancel.clicked.connect(self.reject)
        save = AnimatedButton("保存并应用", self, "primary", 8, 34)
        save.clicked.connect(self.save_theme)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

    def refresh_swatches(self):
        for key, btn in self.swatch_buttons.items():
            color = self.colors.get(key, "#ffffff")
            btn.setStyleSheet("QToolButton#colorSwatch { background:%s; border:1px solid #888; "
                              "border-radius:6px; }" % color)
            btn.setToolTip("%s：%s（点击修改）" % (COLOR_LABELS[key], color))

    def pick_color(self, key):
        init = QColor(self.colors.get(key, "#ffffff"))
        c = QColorDialog.getColor(init, self, "选择「%s」颜色" % COLOR_LABELS[key])
        if c.isValid():
            self.colors[key] = c.name()
            self.refresh_swatches()
            if self.parent_win:
                self.parent_win.apply_live_theme(self.colors, self.dark)

    def reset_to_preset(self):
        name = self.preset_combo.currentData()
        self.colors = dict(THEME_PRESETS.get(name, LIGHT))
        self.dark = "深色" in name or "午夜" in name
        self.refresh_swatches()
        if self.parent_win:
            self.parent_win.apply_live_theme(self.colors, self.dark)

    def on_preset_changed(self, _idx=None):
        self.reset_to_preset()

    def save_theme(self):
        self.cfg["theme"] = "custom"
        self.cfg["custom_colors"] = dict(self.colors)
        self.cfg["custom_dark"] = self.dark
        save_cfg(self.cfg)
        self.accept()


class AboutDialog(QDialog):
    """设置页「关于」：展示 NovaMC 3.x 系列作者与联系方式。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于 NovaMC")
        self.setMinimumWidth(460)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        head = QHBoxLayout()
        icon = QLabel("N")
        icon.setFixedSize(42, 42)
        icon.setAlignment(Qt.AlignCenter)
        icon.setFont(QFont("Segoe UI", 20, QFont.Bold))
        icon.setStyleSheet("color:#ffffff;background:%s;border-radius:12px;" % THEME["accent"])
        head.addWidget(icon)
        title = QLabel("NovaMC 3.x系列")
        title.setFont(QFont("Microsoft YaHei UI", fpt(13), QFont.Bold))
        head.addWidget(title, 1)
        lay.addLayout(head)
        info = QLabel(ABOUT_TEXT)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        info.setFont(QFont("Microsoft YaHei UI", fpt(10)))
        info.setStyleSheet("background:%s;border:1px solid %s;border-radius:10px;padding:12px;" %
                           (THEME["panel2"], THEME["line"]))
        lay.addWidget(info)
        row = QHBoxLayout()
        copy = AnimatedButton("复制信息", self, "ghost", 8, 34)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(ABOUT_TEXT))
        # 2.5.1：设置「关于」内可直接查看完整免责声明
        disclaimer = AnimatedButton("查看免责声明", self, "ghost", 8, 34)
        disclaimer.clicked.connect(self.show_disclaimer)
        bili = AnimatedButton("BiliBili主页", self, "ghost", 8, 34)
        bili.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(BILIBILI_URL)))
        netdisk = AnimatedButton("蓝奏云下载", self, "ghost", 8, 34)
        netdisk.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(LANZOU_FULL_URL)))
        close = AnimatedButton("关闭", self, "primary", 8, 34)
        close.clicked.connect(self.accept)
        row.addStretch(1)
        row.addWidget(copy)
        row.addWidget(disclaimer)
        row.addWidget(bili)
        row.addWidget(netdisk)
        row.addWidget(close)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        support = AnimatedButton("支持一下", self, "support", 8, 34)
        support.clicked.connect(lambda: SupportDialog(self).exec())
        row2.addStretch(1)
        row2.addWidget(support)
        lay.addLayout(row2)

    def show_disclaimer(self):
        DisclaimerDialog(self, view_only=True).exec()


class DisclaimerDialog(QDialog):
    """首次启动展示的免责声明；view_only=True 时仅用于「关于」里查看。"""

    def __init__(self, parent=None, view_only=False):
        super().__init__(parent)
        self.setWindowTitle("免责声明 · NovaMC")
        self.resize(920, 700)
        self.setMinimumSize(620, 460)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        title = QLabel("NovaMC 免责声明")
        title.setFont(QFont("Microsoft YaHei UI", fpt(18), QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        tip = QLabel("以下是 NovaMC 的完整免责声明。" if view_only
                     else "请完整阅读以下声明，阅读完毕后选择是否同意。")
        tip.setObjectName("sub")
        tip.setFont(QFont("Microsoft YaHei UI", fpt(12)))
        tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(tip)
        text = QPlainTextEdit(DISCLAIMER_TEXT)
        text.setReadOnly(True)
        text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        text.setStyleSheet(
            "QPlainTextEdit { background:%s; color:%s; border:1px solid %s; border-radius:10px; "
            "padding:10px; font-family:'Microsoft YaHei UI'; font-size:13px; line-height:160%%; }" %
            (THEME["input"], THEME["text"], THEME["line"]))
        lay.addWidget(text, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        if not view_only:
            disagree = AnimatedButton("不同意并退出", self, "danger", 8, 38)
            disagree.clicked.connect(self.reject)
            row.addWidget(disagree)
            agree_text = "我已阅读并同意"
        else:
            agree_text = "关闭"
        agree = AnimatedButton(agree_text, self, "primary", 8, 38)
        agree.clicked.connect(self.accept)
        row.addWidget(agree)
        lay.addLayout(row)


def circular_pixmap(src, size=128):
    """把图片裁成圆形，用于账户头像。"""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    p.setClipPath(path)
    scaled = src.scaled(QSize(size, size), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    p.drawPixmap((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
    p.end()
    return QPixmap.fromImage(img)


def default_avatar(name, size=128):
    """无自定义头像时，用玩家名首字生成圆形头像。"""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor(THEME["accent"]))
    grad.setColorAt(1, QColor(THEME["accent2"]))
    p.setBrush(QBrush(grad))
    p.setPen(Qt.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    ch = (name or "?").strip()[:1].upper()
    f = QFont("Microsoft YaHei UI", size // 2, QFont.Bold)
    p.setFont(f)
    p.setPen(QPen(QColor("#ffffff")))
    p.drawText(QRect(0, 0, size, size), Qt.AlignCenter, ch)
    p.end()
    return QPixmap.fromImage(img)


class AccountCard(QFrame):
    """左下角账户卡片：上方圆形头像、下方用户名；点头像可更换头像。"""

    avatarClicked = Signal()
    cardClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("accountCard")
        self.setFixedSize(182, 114)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setToolTip("点击卡片切换 / 登录账号 · 点击圆形头像更换头像")
        self.apply_style()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(2)
        self.avatar_lbl = QLabel()
        self.avatar_lbl.setObjectName("accountAvatar")
        self.avatar_lbl.setFixedSize(54, 54)
        self.avatar_lbl.setAlignment(Qt.AlignCenter)
        self.avatar_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.avatar_lbl, 0, Qt.AlignCenter)
        self.name_lbl = QLabel("未登录")
        self.name_lbl.setObjectName("accountName")
        self.name_lbl.setAlignment(Qt.AlignCenter)
        self.name_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.name_lbl)
        hint = QLabel("点击头像更换头像")
        hint.setObjectName("accountHint")
        hint.setAlignment(Qt.AlignCenter)
        hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(hint)
        self.set_user("未登录", "")

    def apply_style(self):
        self.setStyleSheet(
            "QFrame#accountCard { background:%s; border:1px solid %s; border-radius:14px; } "
            "QLabel#accountAvatar { background:transparent; border:0; } "
            "QLabel#accountName { color:%s; background:transparent; border:0; "
            "font-family:'Microsoft YaHei UI'; font-size:10px; font-weight:bold; } "
            "QLabel#accountHint { color:%s; background:transparent; border:0; "
            "font-family:'Microsoft YaHei UI'; font-size:8px; }" %
            (THEME["panel2"], THEME["line"], THEME["text"], THEME["sub"])
        )

    def set_user(self, name, avatar_path=""):
        self._name = name or "未登录"
        text = QFontMetrics(self.name_lbl.font()).elidedText(self._name, Qt.ElideRight, 158)
        self.name_lbl.setText(text)
        pix = None
        if avatar_path and os.path.isfile(avatar_path):
            try:
                src = QImage(avatar_path)
                if not src.isNull():
                    pix = circular_pixmap(QPixmap.fromImage(src), 128)
            except Exception:
                pix = None
        self.avatar_lbl.setPixmap(pix if pix else circular_pixmap(default_avatar(self._name), 54))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            pos = e.position().toPoint()
            if self.avatar_lbl.geometry().contains(pos):
                self.avatarClicked.emit()
            else:
                self.cardClicked.emit()
        super().mousePressEvent(e)


class ToastPopup(QFrame):
    """窗口上方居中的圆角通知：淡入 → 停留 → 淡出，不拦截鼠标。"""

    def __init__(self, parent, text, ok=True):
        super().__init__(parent)
        self.setObjectName("toastPopup")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            "QFrame#toastPopup { background:%s; border:1px solid %s; border-radius:12px; }" %
            (THEME["panel"], THEME["line"]))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        icon = QLabel("✓" if ok else "!")
        icon.setFixedSize(24, 24)
        icon.setAlignment(Qt.AlignCenter)
        icon.setFont(QFont("Segoe UI", 13, QFont.Bold))
        icon.setStyleSheet("color:#ffffff;background:%s;border-radius:12px;" %
                           (THEME["good"] if ok else THEME["bad"]))
        lay.addWidget(icon)
        label = QLabel(str(text))
        label.setWordWrap(True)
        label.setFont(QFont("Microsoft YaHei UI", fpt(10)))
        label.setStyleSheet("color:%s;background:transparent;" % THEME["text"])
        lay.addWidget(label, 1)
        self.setFixedWidth(380)
        self.adjustSize()
        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)
        self._in = QPropertyAnimation(self._opacity, b"opacity", self)
        self._in.setDuration(220)
        self._in.setStartValue(0.0)
        self._in.setEndValue(1.0)
        self._in.setEasingCurve(QEasingCurve.InOutCubic)
        self._in.finished.connect(self._hold)
        self._out = QPropertyAnimation(self._opacity, b"opacity", self)
        self._out.setDuration(360)
        self._out.setStartValue(1.0)
        self._out.setEndValue(0.0)
        self._out.setEasingCurve(QEasingCurve.InOutCubic)
        self._out.finished.connect(self._close)
        self._closing = False
        self._in.start()

    def _hold(self):
        QTimer.singleShot(2400, self.fade_out)

    def fade_out(self):
        if self._closing:
            return
        self._closing = True
        self._in.stop()
        self._out.start()

    def _close(self):
        self._detach()
        self.hide()
        self.deleteLater()

    def close_now(self):
        try:
            self._in.stop()
            self._out.stop()
        except Exception:
            pass
        self._detach()
        self.hide()
        self.deleteLater()

    def _detach(self):
        p = self.parentWidget()
        if p is not None and getattr(p, "_toast_popup", None) is self:
            p._toast_popup = None


# --------------------------------------------------------------------------- 3.0.0 新增弹窗与动效组件
# 3.0.7：按用户要求彻底移除转圈控件与资源播放，等待提示只用纯文字“启动中......”。


class StartupOverlay(QFrame):
    """3.0.3：不透明启动覆盖层；背景立即遮住主界面，只淡入淡出中间内容。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("startupOverlay")
        # 3.0.1 修复：启动覆盖层构造后立即隐藏，未播放动画时不得拦截页面点击
        self.hide()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        # 3.0.3：只对内容做透明度动画，覆盖层本身始终是不透明实底，
        # 避免半透明窗口（无边框圆角）在渐变过程中透出主界面或桌面。
        self.inner = QWidget(self)
        self.inner.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._opacity = QGraphicsOpacityEffect(self.inner)
        self.inner.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)
        root.addWidget(self.inner)
        lay = QVBoxLayout(self.inner)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(10)
        logo = QLabel("◆")
        logo.setFont(QFont("Segoe UI", 46, QFont.Bold))
        logo.setAlignment(Qt.AlignCenter)
        logo.setObjectName("accentText")
        lay.addStretch(1)
        lay.addWidget(logo)
        title = QLabel(APP)
        title.setFont(QFont("Segoe UI", 25, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        tip = QLabel(tr_text("启动中......"))
        tip.setFont(QFont("Segoe UI", 15, QFont.Medium))
        tip.setAlignment(Qt.AlignCenter)
        tip.setObjectName("sub")
        lay.addWidget(tip, 0, Qt.AlignCenter)
        lay.addStretch(1)
        self._done_cb = None

    def apply_style(self):
        # 3.0.3：实底 + 与外壳一致的圆角，绝不使用半透明背景
        self.setStyleSheet(
            "QFrame#startupOverlay { background:%s; border-radius:14px; "
            "border:1px solid %s; }" % (THEME["bg"], THEME["line"]))

    def play(self, done_cb=None):
        self._done_cb = done_cb
        self._start = time.monotonic()
        self.apply_style()
        # 3.0.7：等待提示只有纯文字，不再有任何转圈动画。
        self._opacity.setOpacity(0.0)
        # 3.1.2：显示前先锁定最终几何，避免首帧用旧 rect、随后窗口布局完成再跳位。
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.layout().activate()
        QApplication.processEvents()
        self._anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._anim.setDuration(420)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._anim.start()
        # 3.0.2：「启动中......」至少停留 3 秒后再淡出
        QTimer.singleShot(STARTUP_MIN_MS, self.finish)

    def finish(self):
        try:
            self._out = QPropertyAnimation(self._opacity, b"opacity", self)
            self._out.setDuration(260)
            self._out.setStartValue(1.0)
            self._out.setEndValue(0.0)
            self._out.finished.connect(self._complete)
            self._out.start()
        except Exception:
            self._complete()

    def _complete(self):
        self.hide()
        cb, self._done_cb = self._done_cb, None
        if cb:
            cb()


class LaunchOverlay(QFrame):
    """3.0.7：启动游戏时在程序内部弹出的小窗口，上方纯文字等待提示 + 下方启动日志。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("launchOverlay")
        self.setStyleSheet(
            "QFrame#launchOverlay { background:rgba(18,19,26,175); } "
            "QFrame#launchCard { background:%s; border:1px solid %s; border-radius:16px; } "
            "QLabel#launchTitle { color:%s; font-size:15px; font-weight:bold; } "
            "QPlainTextEdit#launchLog { background:%s; color:%s; border:1px solid %s; "
            "border-radius:10px; padding:8px; font-family:Consolas,'Microsoft YaHei UI'; font-size:10px; }" %
            (THEME["panel"], THEME["line"], THEME["accent"],
             THEME["input"], THEME["text"], THEME["line"]))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch(1)
        center = QHBoxLayout()
        center.addStretch(1)
        self.card = QFrame()
        self.card.setObjectName("launchCard")
        self.card.setFixedSize(620, 390)
        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(20, 18, 20, 18)
        card_lay.setSpacing(10)
        head = QHBoxLayout()
        label = QLabel(tr_text("启动中......"))
        label.setObjectName("launchTitle")
        head.addWidget(label)
        head.addStretch(1)
        hide = AnimatedButton("隐藏窗口", self.card, "ghost", 8, 30)
        hide.clicked.connect(self.hide_overlay)
        head.addWidget(hide)
        card_lay.addLayout(head)
        self.log = QPlainTextEdit()
        self.log.setObjectName("launchLog")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        card_lay.addWidget(self.log, 1)
        center.addWidget(self.card)
        center.addStretch(1)
        outer.addLayout(center)
        outer.addStretch(1)
        self.hide()

    def show_overlay(self):
        self.card.setStyleSheet(
            "QFrame#launchCard { background:%s; border:1px solid %s; border-radius:16px; } "
            "QLabel#launchTitle { color:%s; font-size:15px; font-weight:bold; } "
            "QPlainTextEdit#launchLog { background:%s; color:%s; border:1px solid %s; "
            "border-radius:10px; padding:8px; font-family:Consolas,'Microsoft YaHei UI'; font-size:10px; }" %
            (THEME["panel"], THEME["line"], THEME["accent"],
             THEME["input"], THEME["text"], THEME["line"]))
        self.raise_()
        self.show()

    def hide_overlay(self):
        self.hide()
        # 3.1.5：用户主动点「隐藏窗口」时，同步恢复内容层并清除虚化快照，
        # 避免只剩静态虚化挡在前面造成「看得见、点不到」。
        mw = self.window()
        if mw is not None and hasattr(mw, "_restore_launch_content"):
            mw._restore_launch_content()

    # 3.1.5：覆盖层吞掉自身区域内所有鼠标事件，杜绝点击穿透到下方主界面按钮。
    # 子控件（如「隐藏窗口」按钮）自己处理掉的事件不会传播到父类，不受影响。
    def mousePressEvent(self, e):
        e.accept()

    def mouseMoveEvent(self, e):
        e.accept()

    def mouseReleaseEvent(self, e):
        e.accept()

    def mouseDoubleClickEvent(self, e):
        e.accept()

    def wheelEvent(self, e):
        e.accept()

    def append(self, text):
        if not text:
            return
        try:
            self.log.appendPlainText(ui_log(text))
        except Exception:
            pass


class SupportDialog(QDialog):
    """3.0.0：支持一下页面；3.2.0 收款码改为爱发电（微信不支持识别截图收款码）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("支持一下")
        self.setFixedSize(460, 400)
        self.setStyleSheet(dialog_qss())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        title = QLabel("支持一下喵")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont("Microsoft YaHei UI", fpt(17), QFont.Bold))
        title.setObjectName("accentText")
        lay.addWidget(title)

        # 3.2.0：不再用微信收款码截图（微信提示「不支持截图使用，请提供保存的收款码图片」），
        # 改为爱发电赞助页，点击按钮直接在浏览器打开。
        tip = QLabel("如果 NovaMC 帮到了你，欢迎在爱发电支持一下～\n\n"
                     "爱发电：https://ifdian.net/a/mzhzyx")
        tip.setAlignment(Qt.AlignCenter)
        tip.setWordWrap(True)
        tip.setFont(QFont("Microsoft YaHei UI", fs(12)))
        lay.addWidget(tip, 1)
        afd = AnimatedButton("爱发电支持", self, "primary", 8, 38)
        afd.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(AIFADIAN_URL)))
        lay.addWidget(afd)
        row = QHBoxLayout()
        b1 = AnimatedButton("BiliBili主页", self, "ghost", 8, 34)
        b1.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(BILIBILI_URL)))
        b2 = AnimatedButton("蓝奏云下载", self, "ghost", 8, 34)
        b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(LANZOU_FULL_URL)))
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)
        close = AnimatedButton("关闭", self, "primary", 8, 36)
        close.clicked.connect(self.accept)
        lay.addWidget(close)


class CloseChoiceDialog(QDialog):
    """3.0.0：首次关闭窗口时选择最小化到托盘或退出，并可记住选择。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关闭 NovaMC")
        self.setFixedSize(420, 260)
        self.setStyleSheet(dialog_qss())
        self.action = "tray"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        t = QLabel("关闭主窗口时要如何操作？")
        t.setFont(QFont("Microsoft YaHei UI", fpt(13), QFont.Bold))
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(t)
        tip = QLabel("最小化到托盘后，再次打开 exe 会直接唤醒正在运行的程序。")
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(tip)
        row = QHBoxLayout()
        self.tray_btn = AnimatedButton("最小化到托盘", self, "primary", 8, 38)
        self.quit_btn = AnimatedButton("退出程序", self, "danger", 8, 38)
        self.tray_btn.clicked.connect(lambda: self._choose("tray"))
        self.quit_btn.clicked.connect(lambda: self._choose("quit"))
        row.addWidget(self.tray_btn)
        row.addWidget(self.quit_btn)
        lay.addLayout(row)
        self.remember = QCheckBox("记住我的选择")
        lay.addWidget(self.remember, 0, Qt.AlignCenter)

    def _choose(self, action):
        self.action = action
        self.accept()


# --------------------------------------------------------------------------- 主窗口




# --------------------------------------------------------------------------- 4.0.0 BETA2：Argus 风格 UI 组件
def draw_nav_icon(p, key, cx, cy, color, s=11):
    """仿 Argus 的细线线性图标，纯 QPainter 绘制，无外部资源。"""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.7)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if key == "home":
        path = QPainterPath()
        path.moveTo(cx - s, cy - 1)
        path.lineTo(cx, cy - s)
        path.lineTo(cx + s, cy - 1)
        p.drawPath(path)
        p.drawRect(QRect(int(cx - s + 2), int(cy - 1), int(s * 2 - 4), int(s - 1)))
    elif key == "download":
        p.drawLine(int(cx), int(cy - s), int(cx), int(cy + s - 3))
        path = QPainterPath()
        path.moveTo(cx - 4, cy + s - 7)
        path.lineTo(cx, cy + s - 3)
        path.lineTo(cx + 4, cy + s - 7)
        p.drawPath(path)
        p.drawLine(int(cx - s), int(cy + s), int(cx + s), int(cy + s))
    elif key == "server":
        p.drawRect(QRect(int(cx - s), int(cy - s), int(s * 2), int(s + 2)))
        p.drawRect(QRect(int(cx - s), int(cy + 2), int(s * 2), int(s + 2)))
        p.drawLine(int(cx - s + 3), int(cy - s + 3), int(cx - s + 6), int(cy - s + 3))
        p.drawLine(int(cx - s + 3), int(cy + 5), int(cx - s + 6), int(cy + 5))
    elif key == "tools":
        import math
        p.drawEllipse(QRect(int(cx - 7), int(cy - 7), 14, 14))
        for i in range(6):
            a = i * 3.14159265 / 3
            p.drawLine(int(cx + math.cos(a) * 7), int(cy + math.sin(a) * 7),
                       int(cx + math.cos(a) * 11), int(cy + math.sin(a) * 11))
        p.drawEllipse(QRect(int(cx - 3), int(cy - 3), 6, 6))
    elif key == "settings":
        import math
        p.drawEllipse(QRect(int(cx - 2), int(cy - 2), 4, 4))
        for i in range(8):
            a = i * 3.14159265 / 4
            p.drawLine(int(cx + math.cos(a) * 3), int(cy + math.sin(a) * 3),
                       int(cx + math.cos(a) * 10), int(cy + math.sin(a) * 10))
    p.restore()


class RailIconButton(QFrame):
    """左侧竖排图标导航项：平时只显示图标，鼠标移入后向右弹出中文名。"""

    clicked = Signal()

    def __init__(self, key, name, parent=None):
        super().__init__(parent)
        self.key = key
        self.name = name
        self.active = False
        self._hover = False
        self.setFixedSize(60, 52)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setAttribute(Qt.WA_StyledBackground, True)

    def enterEvent(self, e):
        self._hover = True
        self.update()
        self._show_flyout()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        self._hide_flyout()
        super().leaveEvent(e)

    def _show_flyout(self):
        win = self.window()
        if win is None:
            return
        lab = getattr(win, "_nav_flyout", None)
        if lab is None:
            lab = QLabel(win)
            lab.setObjectName("navFlyout")
            lab.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            win._nav_flyout = lab
        lab.setText(self.name)
        lab.setFont(QFont("Microsoft YaHei UI", fpt(10), QFont.Medium))
        lab.adjustSize()
        lab.setStyleSheet(
            "QLabel#navFlyout { background:%s; color:%s; border:1px solid %s; "
            "border-radius:8px; padding:6px 12px; }" %
            (THEME["panel"], THEME["text"], THEME["line"]))
        pos = self.mapTo(win, QPoint(self.width(), 0))
        lab.move(pos.x() + 6, pos.y() + (self.height() - lab.height()) // 2)
        lab.raise_()
        lab.show()

    def _hide_flyout(self):
        win = self.window()
        lab = getattr(win, "_nav_flyout", None) if win else None
        if lab is not None:
            lab.hide()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = THEME
        if self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["accent"]))
            p.drawRoundedRect(QRect(6, 6, self.width() - 12, self.height() - 12), 12, 12)
            col = "#ffffff"
        elif self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["panel2"]))
            p.drawRoundedRect(QRect(6, 6, self.width() - 12, self.height() - 12), 12, 12)
            col = t["accent"]
        else:
            col = t["sub"]
        draw_nav_icon(p, self.key, self.width() // 2, self.height() // 2, col)


class RailAvatar(QFrame):
    """竖排栏底部的圆形头像入口，保持与旧 AccountCard 相同的对外接口。"""

    avatarClicked = Signal()
    cardClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(52, 52)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setToolTip("点击管理账号 · 更换头像")
        self.avatar_lbl = QLabel(self)
        self.avatar_lbl.setFixedSize(44, 44)
        self.avatar_lbl.setAlignment(Qt.AlignCenter)
        self.avatar_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.avatar_lbl.move(4, 4)
        self.set_user("未登录", "")

    def apply_style(self):
        self.setStyleSheet("QFrame { background:transparent; border:0; }")

    def set_user(self, name, avatar_path=""):
        self._name = name or "未登录"
        pix = None
        if avatar_path and os.path.isfile(avatar_path):
            try:
                src = QImage(avatar_path)
                if not src.isNull():
                    pix = circular_pixmap(QPixmap.fromImage(src), 88)
            except Exception:
                pix = None
        self.avatar_lbl.setPixmap(pix if pix else circular_pixmap(default_avatar(self._name), 44))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.cardClicked.emit()
        super().mousePressEvent(e)


class Sparkline(QWidget):
    """Argus 风格的迷你实时曲线，随数据点流动。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values = [0.0] * 42

    def push(self, v):
        self.values = self.values[1:] + [float(v)]
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = THEME
        vals = self.values
        w, h = self.width(), self.height()
        hi = max(max(vals), 1.0)
        step = w / max(1, len(vals) - 1)
        pts = [(i * step, h - 3 - (v / hi) * (h - 8)) for i, v in enumerate(vals)]
        area = QPainterPath()
        area.moveTo(0, h)
        for x, y in pts:
            area.lineTo(x, y)
        area.lineTo(w, h)
        area.closeSubpath()
        c = QColor(t["accent"])
        c2 = QColor(c)
        c2.setAlpha(46)
        p.setPen(Qt.NoPen)
        p.setBrush(c2)
        p.drawPath(area)
        pen = QPen(c)
        pen.setWidthF(1.8)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        poly = QPainterPath()
        poly.moveTo(pts[0][0], pts[0][1])
        for x, y in pts[1:]:
            poly.lineTo(x, y)
        p.drawPath(poly)


class StatCard(QFrame):
    """Argus 顶部资源卡：标题 + 大数值 + 副信息 + 流动曲线。"""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setFixedHeight(104)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 9, 13, 7)
        lay.setSpacing(1)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("sub")
        self.title_lbl.setFont(QFont("Microsoft YaHei UI", fpt(9)))
        lay.addWidget(self.title_lbl)
        self.value_lbl = QLabel("—")
        self.value_lbl.setObjectName("accentText")
        self.value_lbl.setFont(QFont("Segoe UI", fpt(18), QFont.Bold))
        lay.addWidget(self.value_lbl)
        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("sub")
        self.sub_lbl.setFont(QFont("Microsoft YaHei UI", fpt(8)))
        lay.addWidget(self.sub_lbl)
        self.spark = Sparkline(self)
        self.spark.setFixedHeight(26)
        lay.addWidget(self.spark)

    def apply_style(self):
        self.setStyleSheet(
            "QFrame#statCard { background:%s; border:1px solid %s; border-radius:11px; }" %
            (THEME["panel"], THEME["line"]))

    def set_data(self, value, sub, level):
        self.value_lbl.setText(str(value))
        self.sub_lbl.setText(str(sub))
        self.spark.push(level)


# --------------------------------------------------------------------------- 主窗口
class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_cfg()
        self.accounts = load_accounts()
        self.manifest = None
        self.download_worker = None
        self.auth_worker = None
        self.ping_workers = []
        self.device_dialog = None
        self.live_dialog = None
        self.proc = None
        self.start_time = 0
        self.setWindowTitle("%s %s" % (APP, VER + " BETA"))
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        w, h = self._suggest_size()
        self.resize(w, h)
        self.setMinimumSize(900, 620)
        self.setMouseTracking(True)
        self._drag = None
        self._resizing = False
        self._edge = None
        self._maximized = False
        self._normal_geometry = None
        self._toast_popup = None
        self._force_quit = False
        self._support_buttons = []
        self._animating_page = False
        self._start_ts = time.time()
        self._show_event = create_show_event()
        self.build_ui()
        self.apply_theme()
        self._init_tray()
        self._position_overlays()
        self._show_event_timer = QTimer(self)
        self._show_event_timer.setInterval(350)
        self._show_event_timer.timeout.connect(self._check_show_event)
        self._show_event_timer.start()
        self.center()
        # 默认延后初始化；由 main() 在关闭启动画面后显式触发，避免弹窗盖住启动图
        self._defer_init = True
        QTimer.singleShot(700, self._auto_late_init)

    # ---------- 构建 ----------
    def build_ui(self):
        """4.0.1：MC 风格 UI —— 左侧竖排导航 + 三段式内容 + 底部启动栏。"""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        self.shell = QFrame()
        self.shell.setObjectName("shell")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(12)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 100 if self.cfg.get("theme") != "light" else 30))
        self.shell.setGraphicsEffect(shadow)
        outer.addWidget(self.shell)
        sl = QVBoxLayout(self.shell)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.content = QWidget(self.shell)
        self.content.setObjectName("contentLayer")
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        sl.addWidget(self.content, 1)
        self.build_mc_topbar(cl)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.build_sidebar())
        body.addWidget(self.build_pages())
        cl.addLayout(body, 1)
        cl.addWidget(self.build_launchbar())
        self.startup_overlay = StartupOverlay(self)
        self.launch_overlay = LaunchOverlay(self.shell)
        self.blur_bg = QLabel(self.shell)
        self.blur_bg.setObjectName("blurBackground")
        self.blur_bg.hide()
        self._online_buttons = {}
        self._online_tasks = {}


    def build_mc_topbar(self, parent):
        """4.0.1：MC 风格顶栏。"""
        bar = QFrame()
        bar.setFixedHeight(48)
        bar.setObjectName("mcTopbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 0, 10, 0)
        lay.setSpacing(10)
        logo = QLabel(chr(0x25a0))
        logo.setFont(QFont("Consolas", 16, QFont.Bold))
        lay.addWidget(logo)
        lbl = QLabel(f"{APP}  {VER_LABEL}")
        lbl.setFont(QFont("Microsoft YaHei UI", fs(9)))
        lay.addWidget(lbl)
        lay.addStretch(1)
        self.search_box = QLineEdit()
        self.search_box.setObjectName("globalSearch")
        self.search_box.setPlaceholderText("搜索版本...")
        self.search_box.setFixedWidth(150)
        self.search_box.returnPressed.connect(self.on_global_search)
        lay.addWidget(self.search_box)
        for text, fn in (("-", self.showMinimized), ("□", self.toggle_max), ("✕", self.close)):
            b = AnimatedButton(text, bar, "ghost", 6, 26)
            if text == "□":
                self.max_btn = b
            b.clicked.connect(fn)
            lay.addWidget(b)
        parent.addWidget(bar)

    def on_global_search(self):
        q = self.search_box.text().strip()
        if q:
            self.goto("download")

    def build_launchbar(self):
        """4.0.1：MC 风格底部启动栏。"""
        bar = QFrame()
        bar.setFixedHeight(56)
        bar.setObjectName("mcLaunchbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 6, 16, 6)
        self.launch_status = QLabel("● 准备就绪")
        self.launch_status.setFont(QFont("Microsoft YaHei UI", fpt(9)))
        self.launch_status.setObjectName("sub")
        lay.addWidget(self.launch_status)
        lay.addStretch(1)
        self.launch_mem = QLabel("")
        self.launch_mem.setFont(QFont("Consolas", fpt(8)))
        self.launch_mem.setObjectName("sub")
        lay.addWidget(self.launch_mem)
        lay.addSpacing(12)
        self.launch_bar_btn = AnimatedButton("▶ 启 动 游 戏", bar, "primary", 14, 44)
        self.launch_bar_btn.setFont(QFont("Microsoft YaHei UI", fpt(12), QFont.Bold))
        self.launch_bar_btn.setFixedWidth(200)
        self.launch_bar_btn.clicked.connect(self.launch_game)
        lay.addWidget(self.launch_bar_btn)
        self._refresh_launchbar()
        self._launchbar_timer = QTimer(self)
        self._launchbar_timer.setInterval(2000)
        self._launchbar_timer.timeout.connect(self._refresh_launchbar)
        return bar

    def _refresh_launchbar(self):
        try:
            total, avail, load = memory_status()
            self.launch_mem.setText("内存 %d%%  ·  %s" % (load, self._uptime_text()))
        except Exception:
            pass

    def _uptime_text(self):
        try:
            s = int(time.time() - self._start_ts)
            h, m = s // 3600, (s % 3600) // 60
            return "%dh %dm" % (h, m)
        except Exception:
            return ""

    def refresh_statusbar(self):
        """兼容旧调用。"""
        self._refresh_launchbar()

    def build_sidebar(self):
        """4.0.1：MC 风格左侧导航 —— 对标 HTML nav。"""
        side = QFrame()
        side.setFixedWidth(168)
        side.setObjectName("mcSidebar")
        lay = QVBoxLayout(side)
        lay.setContentsMargins(8, 12, 8, 12)
        lay.setSpacing(4)

        brand = QLabel("NovaMC")
        brand.setFont(QFont("Microsoft YaHei UI", fs(11), QFont.Bold))
        brand.setStyleSheet("background: transparent; color: #51cf66;")
        lay.addWidget(brand)

        line = QFrame(); line.setFrameShape(QFrame.HLine)
        line.setFixedHeight(1)
        lay.addWidget(line)
        lay.addSpacing(6)

        self.nav_buttons = {}
        items = [
            ("home",     "🎮 主页"),
            ("download", "📥 下载管理"),
        ]
        if not LITE:
            items += [("server", "🔗 私服"), ("tools", "🔧 工具")]
        items += [("news", "📋 新闻"), ("settings", "⚙ 设置")]

        for key, label in items:
            b = QPushButton(label)
            b.setFlat(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(30)
            b.setStyleSheet(f"""QPushButton {{
                background: transparent; border: none; border-radius: 8px;
                text-align: left; padding: 6px 12px; font-size: {fs(10)}px;
                font-family: 'Microsoft YaHei UI'; color: {THEME['sub']};
            }}
            QPushButton:hover {{ background: rgba(128,128,128,0.15); }}
            QPushButton[active="true"] {{
                background: rgba(128,128,128,0.25);
                color: #51cf66; font-weight: bold;
                border-left: 3px solid #51cf66;
            }}""")
            b.clicked.connect(lambda _=None, k=key: self._nav_click(k))
            self.nav_buttons[key] = b
            lay.addWidget(b)

        lay.addStretch(1)

        copy = QLabel("©2026 zyx7263 QQ:2807043960")
        copy.setWordWrap(True)
        copy.setStyleSheet("color: #aaa; font-size: %dpx; padding: 4px 8px;" % fs(7))
        lay.addWidget(copy)

        return side

    def choose_avatar(self):
        self.choose_avatar_dialog()

    def _nav_click(self, key):
        for k, b in self.nav_buttons.items():
            b.setProperty("active", "true" if k == key else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.goto(key)

    def build_pages(self):
        self.stack = QStackedWidget()
        pages = [self.page_home(), self.page_download(), self.page_server(),
                 self.page_tools(), self.page_settings(), self.page_news()]
        for page in pages:
            self.stack.addWidget(self._scrollable(page))
        return self.stack

    @staticmethod
    def _scrollable(page):
        """页面内容可滚动，窗口缩小时不会被布局最小高度卡住。"""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        area.setWidget(page)
        return area

    def page_home(self):
        """4.0.1：MC 风格主页——横幅 + 启动设置（左侧）+ 账号/Java/内存（右侧）+ 日志。"""
        w = QWidget()
        ml = QVBoxLayout(w)
        ml.setContentsMargins(22, 18, 22, 18)
        ml.setSpacing(14)
        hero = QFrame()
        hero.setObjectName("mcHero")
        hero.setFixedHeight(148)
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(22, 16, 22, 16)
        hv = QVBoxLayout()
        hv.setSpacing(4)
        hv.addStretch(1)
        h1 = QLabel("Minecraft Java Edition")
        h1.setFont(QFont("Microsoft YaHei UI", fpt(18), QFont.Bold))
        hv.addWidget(h1)
        sub = QLabel("正版 / 离线双模式 · 私服直连 · 支持最新 %s" % LATEST_RELEASE)
        sub.setObjectName("sub")
        sub.setFont(QFont("Microsoft YaHei UI", fpt(9)))
        hv.addWidget(sub)
        hv.addStretch(1)
        hl.addLayout(hv, 1)
        deco = QLabel("\u2588\u2588\u2588\u2588\n \u2588\u2588\u2588\u2588\n  \u2588\u2588\u2588\n   \u2588\u2588")
        deco.setFont(QFont("Consolas", 11))
        deco.setObjectName("mcDeco")
        deco.setAlignment(Qt.AlignCenter)
        hl.addWidget(deco)
        ml.addWidget(hero)
        row = QHBoxLayout()
        row.setSpacing(14)
        left_card = card()
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(18, 16, 18, 16)
        ll.setSpacing(10)
        ll.addWidget(SectionTitle("\u25B6 启动设置"))
        ll.addWidget(QLabel("游戏版本"))
        self.version_combo = AnimatedComboBox()
        ll.addWidget(self.version_combo)
        ll.addWidget(QLabel("私服地址（留空即进入主菜单）"))
        self.server_edit = QLineEdit()
        self.server_edit.setPlaceholderText("例如 mc.hypixel.net 或 127.0.0.1:25565")
        ll.addWidget(self.server_edit)
        ll.addSpacing(6)
        self.launch_btn = AnimatedButton("\u25B6 启 动 游 戏", left_card, "primary", 12, 52)
        self.launch_btn.setFont(QFont("Microsoft YaHei UI", fpt(13), QFont.Bold))
        self.launch_btn.clicked.connect(self.launch_game)
        ll.addWidget(self.launch_btn)
        lr = QHBoxLayout()
        self.login_ms_btn = AnimatedButton("微软正版登录", left_card, "ghost", 8, 34)
        self.login_off_btn = AnimatedButton("离线登录", left_card, "ghost", 8, 34)
        self.login_ms_btn.clicked.connect(lambda: self.start_auth("ms"))
        self.login_off_btn.clicked.connect(self.ask_offline)
        lr.addWidget(self.login_ms_btn)
        lr.addWidget(self.login_off_btn)
        ll.addLayout(lr)
        ll.addStretch(1)
        row.addWidget(left_card, 5)
        right_panel = QVBoxLayout()
        right_panel.setSpacing(14)
        ac = card()
        al = QVBoxLayout(ac)
        al.setContentsMargins(16, 14, 16, 14)
        al.addWidget(SectionTitle("\u263A 当前账号"))
        self.acc_info = QLabel("尚未登录")
        self.acc_info.setObjectName("sub")
        self.acc_info.setWordWrap(True)
        al.addWidget(self.acc_info)
        right_panel.addWidget(ac, 0)
        info = card()
        il = QVBoxLayout(info)
        il.setContentsMargins(16, 14, 16, 14)
        il.setSpacing(8)
        il.addWidget(SectionTitle("\u2699 快捷工具"))
        hint = QLabel("常用工具一键直达")
        hint.setObjectName("sub")
        il.addWidget(hint)
        grid = QGridLayout()
        grid.setSpacing(6)
        quick = [("清理内存", self.clean_memory), ("检测 Java", self.check_java),
                 ("清理日志", self.clean_game_logs), ("打开目录", self.open_game_dir),
                 ("导出脚本", self.export_script), ("刷新版本", self.refresh_versions)]
        for i, (txt, fn) in enumerate(quick):
            b = AnimatedButton(txt, info, "ghost", 7, 30)
            b.clicked.connect(fn)
            grid.addWidget(b, i // 2, i % 2)
        il.addLayout(grid, 0)
        il.addStretch(1)
        right_panel.addWidget(info, 0)
        right_panel.addStretch(1)
        row.addLayout(right_panel, 3)
        ml.addLayout(row, 1)
        logc = card()
        logc.setFixedHeight(120)
        logl = QVBoxLayout(logc)
        logl.setContentsMargins(14, 8, 14, 8)
        logh = QHBoxLayout()
        lab = QLabel("游戏日志")
        lab.setFont(QFont("Microsoft YaHei UI", fpt(10), QFont.Bold))
        logh.addWidget(lab)
        logh.addStretch(1)
        clear = AnimatedButton("清空", logc, "ghost", 6, 24)
        clear.clicked.connect(lambda: self.game_log.clear())
        logh.addWidget(clear)
        logl.addLayout(logh)
        self.game_log = QPlainTextEdit()
        self.game_log.setReadOnly(True)
        logl.addWidget(self.game_log)
        ml.addWidget(logc)
        return w

    def page_news(self):
        """4.0.1：新闻资讯页面"""
        w = QWidget()
        ml = QVBoxLayout(w); ml.setContentsMargins(22,18,22,18); ml.setSpacing(12)
        ml.addWidget(SectionTitle("📰 新闻资讯"))
        self.news_container = QWidget()
        self.news_container_layout = QVBoxLayout(self.news_container)
        self.news_container_layout.setSpacing(8)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.news_container)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        ml.addWidget(scroll, 1)
        self._refresh_news()
        refresh_btn = AnimatedButton("刷新", w, "ghost", 6, 28)
        refresh_btn.clicked.connect(self._refresh_news)
        ml.addWidget(refresh_btn, 0, Qt.AlignRight)
        return w

    def _refresh_news(self):
        """加载内置示例新闻 + 远端拉取"""
        layout = self.news_container_layout
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        news_items = [
            ("NovaMC 4.0.1 发布", "2026-12-25",
             "全新 MC 风格 UI，启动更快更流畅，下载源迁移至蓝奏云。"),
            ("Minecraft 1.21.4 支持", "2026-12-20",
             "已适配 Minecraft 1.21.4，支持最新 Fabric 0.16.9 和 Forge 47.3.0。"),
            ("更新通道升级", "2026-12-11",
             "更新源整体迁移至蓝奏云，下载提速 300%，不再依赖百度网盘。"),
        ]
        for title, date, summary in news_items:
            c = card()
            c.setObjectName("newsCard")
            cl = QVBoxLayout(c); cl.setContentsMargins(16,12,16,12); cl.setSpacing(4)
            h = QHBoxLayout()
            t = QLabel(title); t.setFont(QFont("Microsoft YaHei UI", fpt(11), QFont.Bold))
            h.addWidget(t); h.addStretch(1)
            dt = QLabel(date); dt.setObjectName("sub")
            h.addWidget(dt); cl.addLayout(h)
            s = QLabel(summary); s.setObjectName("sub"); s.setWordWrap(True)
            cl.addWidget(s)
            layout.addWidget(c)
        layout.addStretch(1)

    def page_download(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        head = QHBoxLayout()
        head.addWidget(SectionTitle("版本下载"))
        head.addStretch(1)
        self.source_combo = AnimatedComboBox()
        self.source_combo.addItem("官方源", "official")
        self.source_combo.addItem("BMCLAPI 镜像", "mirror")
        self.source_combo.setCurrentIndex(1 if self.cfg.get("download_source") == "mirror" else 0)
        self.source_combo.currentIndexChanged.connect(self.on_source_change)
        head.addWidget(QLabel("下载源："))
        head.addWidget(self.source_combo)
        lay.addLayout(head)
        top = card()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 14, 16, 14)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索版本号，如 %s / 1.21 / snapshot" % LATEST_RELEASE)
        self.search_edit.textChanged.connect(self.filter_versions)
        tl.addWidget(self.search_edit, 2)
        self.type_combo = AnimatedComboBox()
        for txt, val in (("全部类型", "all"), ("正式版", "release"),
                         ("快照", "snapshot"), ("远古版本", "old")):
            self.type_combo.addItem(txt, val)
        self.type_combo.currentIndexChanged.connect(self.filter_versions)
        tl.addWidget(self.type_combo)
        refresh = AnimatedButton("刷新清单", top, "ghost", 8)
        refresh.clicked.connect(lambda: self.load_manifest(True))
        tl.addWidget(refresh)
        lay.addWidget(top)
        content = QHBoxLayout()
        content.setSpacing(14)
        self.version_list = QListWidget()
        self.version_list.setFixedWidth(300)
        self.version_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.version_list.currentItemChanged.connect(self.on_version_selected)
        content.addWidget(self.version_list)
        det = card()
        dl = QVBoxLayout(det)
        dl.setContentsMargins(22, 20, 22, 20)
        dl.setSpacing(10)
        self.det_title = SectionTitle("选择一个版本")
        dl.addWidget(self.det_title)
        self.det_info = QLabel("支持从 1.0 到最新版 %s 的所有官方版本；快照与历史版本同样可下载。"
                               % LATEST_RELEASE)
        self.det_info.setObjectName("sub")
        self.det_info.setWordWrap(True)
        dl.addWidget(self.det_info)
        self.det_tip = QLabel("下载内容包含客户端、资源包、依赖库与原生库，下载完成后自动校验 SHA1。")
        self.det_tip.setObjectName("sub")
        self.det_tip.setWordWrap(True)
        dl.addWidget(self.det_tip)
        dl.addSpacing(6)

        # ---- 模组加载器选择（对应问题 2.2，位置明显）----
        loader_box = QFrame()
        loader_box.setObjectName("loaderBox")
        lbo = QVBoxLayout(loader_box)
        lbo.setContentsMargins(12, 10, 12, 10)
        lbo.setSpacing(8)
        lh = QHBoxLayout()
        lt = QLabel("模组加载器")
        lt.setFont(QFont("Microsoft YaHei UI", fpt(10), QFont.Bold))
        lh.addWidget(lt)
        lh.addStretch(1)
        lbo.addLayout(lh)
        lr = QHBoxLayout()
        lr.setSpacing(8)
        self.loader_combo = AnimatedComboBox()
        for txt, val in (("无（原版）", ""), ("Fabric", "fabric"),
                         ("Forge", "forge"), ("NeoForge", "neoforge")):
            self.loader_combo.addItem(txt, val)
        self.loader_version_combo = AnimatedComboBox()
        self.loader_version_combo.setMinimumWidth(120)
        lr.addWidget(QLabel("类型"))
        lr.addWidget(self.loader_combo)
        lr.addWidget(QLabel("版本"))
        lr.addWidget(self.loader_version_combo, 1)
        lbo.addLayout(lr)
        lr2 = QHBoxLayout()
        self.install_loader_btn = AnimatedButton("安装加载器", loader_box, "ghost", 8, 32)
        lr2.addWidget(self.install_loader_btn)
        lr2.addStretch(1)
        lbo.addLayout(lr2)
        self.loader_hint = QLabel("选择 Fabric / Forge / NeoForge 后会自动列出可用版本；需先安装对应原版。")
        self.loader_hint.setObjectName("sub")
        self.loader_hint.setWordWrap(True)
        lbo.addWidget(self.loader_hint)
        # 3.2.2：防抖 + 单请求。快速连点时只查询最后一次选择，旧请求立即取消。
        self._loader_query_timer = QTimer(self)
        self._loader_query_timer.setSingleShot(True)
        self._loader_query_timer.setInterval(220)
        self._loader_query_timer.timeout.connect(self._start_loader_query)
        self._loader_versions_worker = None
        self._loader_seq = 0
        self.loader_combo.currentIndexChanged.connect(self.on_loader_changed)
        self.install_loader_btn.clicked.connect(self.install_loader)
        dl.addWidget(loader_box)
        dl.addSpacing(6)

        self.dl_progress = QProgressBar()
        self.dl_progress.setValue(0)
        dl.addWidget(self.dl_progress)
        self.dl_status = QLabel("空闲")
        self.dl_status.setObjectName("sub")
        dl.addWidget(self.dl_status)
        brow = QHBoxLayout()
        self.download_btn = AnimatedButton("开始下载", det, "primary", 9)
        self.download_btn.clicked.connect(self.start_download)
        self.cancel_dl_btn = AnimatedButton("取消", det, "ghost", 9)
        self.cancel_dl_btn.clicked.connect(self.cancel_download)
        self.repair_btn = AnimatedButton("修复当前版本", det, "ghost", 9)
        self.repair_btn.clicked.connect(lambda: self.start_download("repair"))
        brow.addWidget(self.download_btn)
        brow.addWidget(self.cancel_dl_btn)
        brow.addWidget(self.repair_btn)
        brow.addStretch(1)
        dl.addLayout(brow)
        dl.addStretch(1)
        content.addWidget(det, 1)
        lay.addLayout(content, 1)
        mgr = QHBoxLayout()
        self.installed_lbl = QLabel()
        self.installed_lbl.setObjectName("sub")
        mgr.addWidget(self.installed_lbl)
        mgr.addStretch(1)
        mgr.addWidget(QLabel("已安装："))
        self.installed_combo = AnimatedComboBox()
        self.installed_combo.setEditable(False)   # 版本名称固定，不允许在启动器内改名
        self.installed_combo.setMinimumWidth(140)
        mgr.addWidget(self.installed_combo)
        del_btn = AnimatedButton("删除所选版本", det, "danger", 8, 32)
        del_btn.clicked.connect(self.delete_version)
        mgr.addWidget(del_btn)
        lay.addLayout(mgr)
        lock_tip = QLabel("版本名称由官方版本 ID 决定，启动器内不可改名；重复下载会被拦截并提示“已安装”。")
        lock_tip.setObjectName("sub")
        lock_tip.setWordWrap(True)
        lay.addWidget(lock_tip)
        return w

    def page_server(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        lay.addWidget(SectionTitle("私服直连"))
        tip = QLabel("选择或添加服务器，点击「以此服务器启动」即可跳过主菜单直接进入游戏。仅连接离线模式服务器时需要离线账号。")
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        top = card()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 14, 16, 14)
        self.srv_name = QLineEdit()
        self.srv_name.setPlaceholderText("服务器备注名")
        self.srv_addr = QLineEdit()
        self.srv_addr.setPlaceholderText("地址，如 mc.example.com:25565")
        add = AnimatedButton("添加", top, "primary", 8, 36)
        add.clicked.connect(self.add_server)
        tl.addWidget(self.srv_name, 1)
        tl.addWidget(self.srv_addr, 2)
        tl.addWidget(add)
        lay.addWidget(top)
        self.server_list = QListWidget()
        lay.addWidget(self.server_list, 1)
        brow = QHBoxLayout()
        ping = AnimatedButton("测试全部延迟", w, "ghost")
        ping.clicked.connect(self.ping_all)
        launch = AnimatedButton("以此服务器启动", w, "primary")
        launch.clicked.connect(self.launch_from_server)
        remove = AnimatedButton("移除所选", w, "ghost")
        remove.clicked.connect(self.remove_server)
        brow.addWidget(ping)
        brow.addWidget(remove)
        brow.addStretch(1)
        brow.addWidget(launch)
        lay.addLayout(brow)
        return w

    def page_tools(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        lay.addWidget(SectionTitle("实用工具"))
        grid = QHBoxLayout()
        grid.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)
        mem = card()
        ml = QVBoxLayout(mem)
        ml.setContentsMargins(20, 18, 20, 18)
        ml.setSpacing(10)
        ml.addWidget(SectionTitle("内存优化"))
        self.mem_lbl = QLabel()
        ml.addWidget(self.mem_lbl)
        self.mem_slider = QSlider(Qt.Horizontal)
        self.mem_slider.setRange(1, 32)
        self.mem_slider.setValue(int(self.cfg.get("memory", 4)))
        self.mem_slider.valueChanged.connect(self.on_mem_change)
        ml.addWidget(self.mem_slider)
        self.mem_advice = QLabel()
        self.mem_advice.setObjectName("sub")
        self.mem_advice.setWordWrap(True)
        ml.addWidget(self.mem_advice)
        gcrow = QHBoxLayout()
        gcrow.addWidget(QLabel("GC 策略："))
        self.gc_combo = AnimatedComboBox()
        for txt, val in (("跟随游戏默认（推荐）", "auto"), ("G1GC 低延迟", "g1"),
                         ("ZGC 大内存", "zgc"), ("Parallel 高吞吐", "parallel"),
                         ("Serial 低配", "serial")):
            self.gc_combo.addItem(txt, val)
        idx = self.gc_combo.findData(self.cfg.get("gc", "auto"))
        self.gc_combo.setCurrentIndex(max(0, idx))
        self.gc_combo.currentIndexChanged.connect(self.on_gc_change)
        gcrow.addWidget(self.gc_combo, 1)
        ml.addLayout(gcrow)
        self.optimize_check = QCheckBox("启用启动参数优化（UTF-8 编码 / 精简堆栈）")
        self.optimize_check.setChecked(bool(self.cfg.get("optimize", True)))
        self.optimize_check.stateChanged.connect(self.on_optimize_change)
        ml.addWidget(self.optimize_check)
        clean = AnimatedButton("一 键 清 理 内 存", mem, "success", 9, 40)
        clean.clicked.connect(self.clean_memory)
        ml.addWidget(clean)
        self.clean_lbl = QLabel("回收进程工作集并统计可用内存，不会关闭任何程序。")
        self.clean_lbl.setObjectName("sub")
        self.clean_lbl.setWordWrap(True)
        ml.addWidget(self.clean_lbl)
        left.addWidget(mem)

        java = card()
        jl = QVBoxLayout(java)
        jl.setContentsMargins(20, 18, 20, 18)
        jl.setSpacing(9)
        jl.addWidget(SectionTitle("Java 环境检测"))
        self.java_lbl = QLabel("尚未检测")
        self.java_lbl.setObjectName("sub")
        self.java_lbl.setWordWrap(True)
        jl.addWidget(self.java_lbl)
        jr = QHBoxLayout()
        b1 = AnimatedButton("检测 Java", java, "ghost", 8, 36)
        b1.clicked.connect(self.check_java)
        b2 = AnimatedButton("下载并安装 Java 25", java, "ghost", 8, 36)
        b2.clicked.connect(self.install_java)
        jr.addWidget(b1)
        jr.addWidget(b2)
        jl.addLayout(jr)
        self.java_progress = QProgressBar()
        self.java_progress.hide()
        jl.addWidget(self.java_progress)
        left.addWidget(java)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(14)
        misc = card()
        mcl = QVBoxLayout(misc)
        mcl.setContentsMargins(20, 18, 20, 18)
        mcl.setSpacing(10)
        mcl.addWidget(SectionTitle("小工具"))
        for text, fn in (
            ("清理游戏日志与崩溃报告", self.clean_game_logs),
            ("导出当前版本启动脚本 (.bat)", self.export_script),
            ("打开游戏目录", self.open_game_dir),
            ("查看微软正版登录说明", self.show_auth_help)
        ):
            b = AnimatedButton(text, misc, "ghost", 8, 36)
            b.clicked.connect(fn)
            mcl.addWidget(b)
        mcl.addStretch(1)
        right.addWidget(misc, 1)
        grid.addLayout(right, 1)
        lay.addLayout(grid, 1)
        return w

    def page_settings(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        head = QHBoxLayout()
        head.addWidget(SectionTitle("设置"))
        head.addStretch(1)
        about = AnimatedButton("关于", w, "ghost", 8, 32)
        about.clicked.connect(self.show_about)
        head.addWidget(about)
        if not LITE:
            prank = AnimatedButton("千万不要点击", w, "danger", 8, 32)
            prank.clicked.connect(self.show_prank)
            head.addWidget(prank)
        lay.addLayout(head)
        c = card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(24, 20, 24, 20)
        cl.setSpacing(12)
        cl.addWidget(setting_group("路径与环境"))

        def path_row(label, key, browse_dir=False):
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setFixedWidth(140)
            row.addWidget(lab)
            edit = QLineEdit(str(self.cfg.get(key, "")))
            edit.editingFinished.connect(lambda: self.set_cfg(key, edit.text().strip()))
            row.addWidget(edit, 1)
            btn = AnimatedButton("浏览", c, "ghost", 7, 32)
            def pick():
                p = QFileDialog.getExistingDirectory(self, "选择目录") if browse_dir else \
                    QFileDialog.getOpenFileName(self, "选择 java.exe", filter="java.exe (java.exe);;所有文件 (*.*)")[0]
                if p:
                    edit.setText(p)
                    self.set_cfg(key, p)
            btn.clicked.connect(pick)
            row.addWidget(btn)
            cl.addLayout(row)
            return edit

        path_row("游戏目录", "game_dir", True)
        path_row("Java 安装目录", "java_dir", True)
        path_row("Java 路径", "java_path", False)
        storage_note = QLabel("下载内容默认保存在 %s（新旧版本共用，无需重复下载）；"
                              "上方目录均可自定义，也可用下方按钮导入已有内容。" % SHARED_DIR)
        storage_note.setObjectName("sub")
        storage_note.setWordWrap(True)
        cl.addWidget(storage_note)
        imp = QHBoxLayout()
        b_import_game = AnimatedButton("导入已有 MC 目录", c, "ghost", 8, 32)
        b_import_game.clicked.connect(self.import_game_dir)
        b_import_java = AnimatedButton("导入已有 Java", c, "ghost", 8, 32)
        b_import_java.clicked.connect(self.import_java)
        imp.addWidget(b_import_game)
        imp.addWidget(b_import_java)
        imp.addStretch(1)
        cl.addLayout(imp)
        cl.addSpacing(6)
        cl.addWidget(setting_group("账号与登录"))
        idrow = QHBoxLayout()
        lab = QLabel("微软 Client ID")
        lab.setFixedWidth(140)
        idrow.addWidget(lab)
        self.client_id_edit = QLineEdit(str(self.cfg.get("client_id", DEFAULT_CLIENT_ID)))
        self.client_id_edit.editingFinished.connect(lambda: self.set_cfg("client_id", self.client_id_edit.text().strip()))
        idrow.addWidget(self.client_id_edit, 1)
        cl.addLayout(idrow)
        compat = QCheckBox("兼容模式：改用浏览器授权码登录（设备码不可用时才需要）")
        compat.setChecked(is_legacy_client(self.cfg.get("client_id")))
        def toggle_compat(state):
            cid = LEGACY_CLIENT_ID if state else V2_CLIENT_ID
            self.set_cfg("client_id", cid)
            self.client_id_edit.setText(cid)
        compat.stateChanged.connect(toggle_compat)
        cl.addWidget(compat)
        note = QLabel("默认使用设备码登录：浏览器打开 microsoft.com/link 输入代码即可，无需复制网址。"
                      "若设备码被限制，可勾选兼容模式或填入自己的 Azure 公有客户端 Client ID。")
        note.setObjectName("sub")
        note.setWordWrap(True)
        cl.addWidget(note)
        cl.addSpacing(4)

        # 3.0.2：个性化分组（界面语言 / 软件壁纸 / 支持一下）
        cl.addWidget(setting_group("个性化"))
        langrow = QHBoxLayout()
        # 3.2.0：标签双语化「语言（language）」，英文选项写 English
        langrow.addWidget(QLabel("语言（language）"))
        self.language_combo = AnimatedComboBox()
        self.language_combo.addItem("中文", "zh")
        self.language_combo.addItem("English", "en")
        li = self.language_combo.findData(self.cfg.get("language", "zh"))
        self.language_combo.setCurrentIndex(max(0, li))
        self.language_combo.currentIndexChanged.connect(
            lambda: self.set_cfg("language", self.language_combo.currentData()))
        langrow.addWidget(self.language_combo)
        support_btn = AnimatedButton("支持一下", c, "support", 8, 34)
        support_btn.clicked.connect(self.show_support)
        self._support_buttons.append(support_btn)
        langrow.addWidget(support_btn)
        langrow.addStretch(1)
        cl.addLayout(langrow)

        # 3.2.0：用户可调字体大小滑块（实时预览，重启后完整生效于所有对话框）
        fontrow = QHBoxLayout()
        fontrow.addWidget(QLabel("界面字体："))
        self.font_slider = QSlider(Qt.Horizontal)
        self.font_slider.setRange(85, 200)
        self.font_slider.setValue(int(round(FONT_SCALE * 100)))
        self.font_slider.setSingleStep(5)
        self.font_slider.setPageStep(5)
        self.font_slider.setFixedWidth(220)
        self.font_value_lab = QLabel("%.2f×" % FONT_SCALE)
        self.font_value_lab.setObjectName("accentText")
        self.font_slider.valueChanged.connect(self._on_font_scale_changed)
        fontrow.addWidget(self.font_slider)
        fontrow.addWidget(self.font_value_lab)
        fontrow.addStretch(1)
        cl.addLayout(fontrow)

        wprow = QHBoxLayout()
        wprow.addWidget(QLabel("软件壁纸："))
        self.wallpaper_edit = QLineEdit(str(self.cfg.get("wallpaper_path", "")))
        self.wallpaper_edit.setReadOnly(True)
        wprow.addWidget(self.wallpaper_edit, 1)
        choose_wp = AnimatedButton("选择壁纸", c, "ghost", 8, 32)
        choose_wp.clicked.connect(self.choose_wallpaper)
        clear_wp = AnimatedButton("恢复默认", c, "ghost", 8, 32)
        clear_wp.clicked.connect(self.clear_wallpaper)
        wprow.addWidget(choose_wp)
        wprow.addWidget(clear_wp)
        cl.addLayout(wprow)

        # 3.2.3：液态玻璃颜色与浓度（启用壁纸后所有覆盖壁纸的 UI 自动玻璃化）
        glassrow = QHBoxLayout()
        glassrow.addWidget(QLabel("液态玻璃颜色："))
        self.glass_swatch = QToolButton()
        self.glass_swatch.setObjectName("glassSwatch")
        self.glass_swatch.setFixedSize(36, 26)
        self.glass_swatch.setCursor(QCursor(Qt.PointingHandCursor))
        self.glass_swatch.clicked.connect(self.choose_glass_color)
        glassrow.addWidget(self.glass_swatch)
        self.glass_color_lab = QLabel()
        self.glass_color_lab.setObjectName("sub")
        glassrow.addWidget(self.glass_color_lab)
        glassrow.addWidget(QLabel("玻璃浓度："))
        self.glass_slider = QSlider(Qt.Horizontal)
        self.glass_slider.setRange(8, 60)
        self.glass_slider.setValue(glass_alpha(self.cfg))
        self.glass_slider.setFixedWidth(130)
        self.glass_slider.valueChanged.connect(self._on_glass_alpha_changed)
        glassrow.addWidget(self.glass_slider)
        self.glass_alpha_lab = QLabel("%d%%" % glass_alpha(self.cfg))
        self.glass_alpha_lab.setObjectName("accentText")
        glassrow.addWidget(self.glass_alpha_lab)
        glassrow.addStretch(1)
        cl.addLayout(glassrow)
        self.refresh_glass_swatch()

        cl.addWidget(setting_group("游戏"))
        optrow = QHBoxLayout()
        optrow.addWidget(QLabel("窗口尺寸："))
        self.w_spin = ModernSpinBox()
        self.w_spin.setRange(640, 3840)
        self.w_spin.setValue(int(self.cfg.get("width", 1280)))
        self.w_spin.valueChanged.connect(lambda v: self.set_cfg("width", v))
        self.h_spin = ModernSpinBox()
        self.h_spin.setRange(480, 2160)
        self.h_spin.setValue(int(self.cfg.get("height", 720)))
        self.h_spin.valueChanged.connect(lambda v: self.set_cfg("height", v))
        optrow.addWidget(self.w_spin)
        optrow.addWidget(QLabel("×"))
        optrow.addWidget(self.h_spin)
        optrow.addStretch(1)
        fs = QCheckBox("全屏启动")
        fs.setChecked(bool(self.cfg.get("fullscreen")))
        fs.stateChanged.connect(lambda s: self.set_cfg("fullscreen", bool(s)))
        optrow.addWidget(fs)
        ac = QCheckBox("游戏退出后关闭启动器")
        ac.setChecked(bool(self.cfg.get("auto_close")))
        ac.stateChanged.connect(lambda s: self.set_cfg("auto_close", bool(s)))
        optrow.addWidget(ac)
        cl.addLayout(optrow)

        iso = QCheckBox("版本隔离（默认开启）：存档/模组/配置保存在 versions\\<版本> 文件夹内")
        iso.setChecked(bool(self.cfg.get("version_isolation", True)))
        iso.stateChanged.connect(lambda s: self.set_cfg("version_isolation", bool(s)))
        cl.addWidget(iso)
        lang = QCheckBox("启动游戏后自动使用简体中文界面（写入该版本目录的 options.txt）")
        lang.setChecked(bool(self.cfg.get("force_chinese", True)))
        lang.stateChanged.connect(lambda s: self.set_cfg("force_chinese", bool(s)))
        cl.addWidget(lang)
        cl.addWidget(setting_group("系统"))
        tray_cb = QCheckBox("启用系统托盘")
        tray_cb.setChecked(bool(self.cfg.get("tray_enabled", True)))
        def toggle_tray(s):
            self.set_cfg("tray_enabled", bool(s))
            if bool(s):
                self._init_tray()
            elif self.tray:
                self.tray.hide()
                self.tray = None
        tray_cb.stateChanged.connect(toggle_tray)
        cl.addWidget(tray_cb)
        min_game = QCheckBox("启动游戏后自动缩小到托盘")
        min_game.setChecked(bool(self.cfg.get("minimize_on_game_start", False)))
        min_game.stateChanged.connect(lambda s: self.set_cfg("minimize_on_game_start", bool(s)))
        cl.addWidget(setting_group("更新（蓝奏云）"))
        updrow = QHBoxLayout()
        updrow.addWidget(QLabel("分享链接："))
        self.update_url_edit = QLineEdit(str(self.cfg.get("lanzou_url", "") or ""))
        self.update_url_edit.setPlaceholderText("蓝奏云文件夹分享链接，留空则不检查更新")
        self.update_url_edit.editingFinished.connect(
            lambda: self.set_cfg("lanzou_url", self.update_url_edit.text().strip()))
        updrow.addWidget(self.update_url_edit, 1)
        check_upd = AnimatedButton("检查更新", c, "ghost", 8, 32)
        check_upd.clicked.connect(lambda: self.check_app_update(True))
        updrow.addWidget(check_upd)
        cl.addLayout(updrow)
        pwdrow = QHBoxLayout()
        pwdrow.addWidget(QLabel("提取码："))
        self.lanzou_pwd_edit = QLineEdit(str(self.cfg.get("lanzou_pwd", "") or ""))
        self.lanzou_pwd_edit.setPlaceholderText("可选：分享链接的提取码")
        self.lanzou_pwd_edit.editingFinished.connect(
            lambda: self.set_cfg("lanzou_pwd", self.lanzou_pwd_edit.text().strip()))
        pwdrow.addWidget(self.lanzou_pwd_edit, 1)
        cl.addLayout(pwdrow)
        upd_note = QLabel("分享文件夹内放置 NovaMC_4.0.0.exe 与「NovaMC更新日志.txt」，"
                          "软件启动时匿名读取文件名判断版本（无需登录/无需凭证），"
                          "发现新版本弹窗显示更新日志，点「现在更新」直接在浏览器下载。"
                          "需蓝奏云免费账号（单文件 ≤100MB，完整版 46MB 可用）。")
        upd_note.setObjectName("sub")
        upd_note.setWordWrap(True)
        cl.addWidget(upd_note)
        mig = AnimatedButton("迁移根目录存档到所选版本", w, "ghost", 8, 32)
        mig.clicked.connect(self.migrate_saves)
        cl.addWidget(mig)

        cl.addWidget(setting_group("主题与性能"))
        th = QHBoxLayout()
        if not LITE:
            th.addWidget(QLabel("界面主题："))
            self.theme_combo = AnimatedComboBox()
            for name in THEME_PRESETS:
                self.theme_combo.addItem(name, name)
            self.theme_combo.addItem("自定义配色…", "__custom__")
            cur_theme = self.cfg.get("theme", "浅色 · 默认")
            if cur_theme == "custom":
                idx = self.theme_combo.findData("custom")
                if idx < 0:
                    self.theme_combo.addItem("自定义配色", "custom")
                    idx = self.theme_combo.findData("custom")
            else:
                idx = self.theme_combo.findData(cur_theme)
            self.theme_combo.setCurrentIndex(max(0, idx))
            self.theme_combo.currentIndexChanged.connect(self.on_theme_change)
            th.addWidget(self.theme_combo)
            edit_theme = AnimatedButton("颜色版", w, "ghost", 7, 32)
            edit_theme.setToolTip("打开颜色版自定义边框、按钮、背景等配色")
            edit_theme.clicked.connect(self.open_theme_editor)
            th.addWidget(edit_theme)
        th.addWidget(QLabel("游戏进程优先级："))
        self.prio_combo = AnimatedComboBox()
        for txt, val in (("正常", "normal"), ("高于正常", "above"), ("高", "high")):
            self.prio_combo.addItem(txt, val)
        pi = self.prio_combo.findData(self.cfg.get("priority", "normal"))
        self.prio_combo.setCurrentIndex(max(0, pi))
        self.prio_combo.currentIndexChanged.connect(lambda: self.set_cfg("priority", self.prio_combo.currentData()))
        th.addWidget(self.prio_combo)
        th.addStretch(1)
        cl.addLayout(th)
        lay.addWidget(c, 1)
        foot = QHBoxLayout()
        about = QLabel("%s v%s · Product By mzhzyx · 单文件启动器" % (APP, VER))
        about.setObjectName("sub")
        foot.addWidget(about)
        foot.addStretch(1)
        reset = AnimatedButton("恢复默认设置", w, "ghost", 8, 34)
        reset.clicked.connect(self.reset_settings)
        foot.addWidget(reset)
        lay.addLayout(foot)
        return w

    # ---------- 主题 / 导航 ----------
    def apply_theme(self):
        global GLASS_ACTIVE, GLASS_TINT
        sheet = qss()
        wp = self.cfg.get("wallpaper_path", "")
        if wp and os.path.isfile(wp):
            url = wp.replace("\\", "/")
            # shell 本身继续承载壁纸；上面的所有覆盖层改为 3.2.3 液态玻璃
            sheet += "\nQFrame#shell { border-image: url('%s') 0 0 0 0 stretch stretch; }" % url
            GLASS_ACTIVE = True
            GLASS_TINT = QColor(self.cfg.get("glass_color", "#ffffff"))
            sheet += glass_qss(self.cfg)
        else:
            GLASS_ACTIVE = False
        self.setStyleSheet(sheet)
        for b in self.findChildren(AnimatedButton):
            try:
                b.update()
            except Exception:
                pass
        if hasattr(self, "side_account"):
            self.side_account.apply_style()
            self.side_account.set_user(
                self.account_label(), effective_avatar_path({**self.cfg, "avatar_path":
                    self.cfg.get("avatar_path") or (MS_AVATAR_PATH if os.path.isfile(MS_AVATAR_PATH) else "")}))
        # 4.0.0 BETA3：UI 组件随主题重绘（顶部卡片行已移除）
        for b in getattr(self, "nav_buttons", {}).values():
            try:
                b.update()
            except Exception:
                pass
        if hasattr(self, "startup_overlay"):
            self.startup_overlay.apply_style()
        for name in ("w_spin", "h_spin"):
            sp = getattr(self, name, None)
            if sp is not None and hasattr(sp, "apply_style"):
                sp.apply_style()
        if hasattr(self, "launch_overlay"):
            self.launch_overlay.card.setStyleSheet(
                "QFrame#launchCard { background:%s; border:1px solid %s; border-radius:16px; } "
                "QLabel#launchTitle { color:%s; font-size:15px; font-weight:bold; } "
                "QPlainTextEdit#launchLog { background:%s; color:%s; border:1px solid %s; "
                "border-radius:10px; padding:8px; font-family:Consolas,'Microsoft YaHei UI'; font-size:10px; }" %
                (THEME["panel"], THEME["line"], THEME["accent"],
                 THEME["input"], THEME["text"], THEME["line"]))
        for b in getattr(self, "_support_buttons", []):
            try:
                b.kind = "support"
                b.update()
            except Exception:
                pass
        self.refresh_hero()

    def set_cfg(self, key, value):
        self.cfg[key] = value
        save_cfg(self.cfg)
        if key == "game_dir":
            self.load_versions_local()
            self.load_servers()
        if key == "language":
            self.apply_language()
        if key in ("wallpaper_path", "glass_color", "glass_alpha"):
            self.apply_theme()

    # ---------- 3.0.0：系统托盘 / 在线加载守护 / 壁纸 / 语言 ----------
    def _init_tray(self):
        if not self.cfg.get("tray_enabled", True) or not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip("%s %s" % (APP, VER))
        menu = QMenu()
        self.tray_show_action = menu.addAction(tr_text("显示主窗口", self.cfg.get("language")))
        self.tray_show_action.triggered.connect(self.restore_from_tray)
        self.tray_quit_action = menu.addAction(tr_text("退出 NovaMC", self.cfg.get("language")))
        self.tray_quit_action.triggered.connect(self.quit_from_tray)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.restore_from_tray()

    def _check_show_event(self):
        if not self._show_event or os.name != "nt":
            return
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            k32.WaitForSingleObject.restype = ctypes.c_ulong
            if k32.WaitForSingleObject(self._show_event, 0) == 0:  # WAIT_OBJECT_0
                k32.ResetEvent(self._show_event)
                self.restore_from_tray()
                self.toast("已唤醒正在运行的 NovaMC", True)
        except Exception:
            pass

    def restore_from_tray(self):
        self._force_quit = False
        self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self._position_overlays()

    def hide_to_tray(self):
        if self.tray:
            self.hide()
            self.tray.showMessage(APP, "NovaMC 已缩小到系统托盘，再次打开 exe 可唤醒。",
                                  app_icon(), 2500)
        else:
            self.showMinimized()

    def quit_from_tray(self):
        self._force_quit = True
        self.tray.hide() if self.tray else None
        QApplication.instance().quit()

    def _position_overlays(self):
        if not hasattr(self, "shell"):
            return
        r = self.shell.rect()
        st = getattr(self, "startup_overlay", None)
        if st is not None:
            st.setGeometry(self.rect())
        lo = getattr(self, "launch_overlay", None)
        if lo is not None:
            lo.setGeometry(r)
        bg = getattr(self, "blur_bg", None)
        if bg is not None and bg.isVisible():
            bg.setGeometry(r)
            pix = bg.pixmap()
            if pix is not None and pix.size() != r.size():
                bg.setPixmap(pix.scaled(r.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        for key, b in getattr(self, "_online_buttons", {}).items():
            if b is not None and b.isVisible():
                b.move(r.right() - 52, r.bottom() - 52 - list(self._online_buttons).index(key) * 46)

    def watch_online(self, key, reload_cb):
        """在线加载项超过 5 秒未完成，就在右下角显示刷新按钮。"""
        if key in self._online_tasks:
            self.finish_online(key)
        self._online_tasks[key] = {"done": False, "reload": reload_cb}
        QTimer.singleShot(5000, lambda: self._show_online_refresh(key))

    def finish_online(self, key):
        t = self._online_tasks.get(key)
        if t:
            t["done"] = True
        b = self._online_buttons.pop(key, None)
        if b:
            b.hide()
            b.deleteLater()
        self._position_overlays()

    def _show_online_refresh(self, key):
        t = self._online_tasks.get(key)
        if not t or t.get("done") or key in self._online_buttons:
            return
        btn = AnimatedButton("↻", self.shell, "support", 8, 40)
        btn.setFixedWidth(40)
        btn.setToolTip("在线内容加载较慢，点击刷新")
        btn.clicked.connect(lambda: self._reload_online(key))
        self._online_buttons[key] = btn
        self._position_overlays()
        btn.show()
        btn.raise_()

    def _reload_online(self, key):
        t = self._online_tasks.get(key)
        self.finish_online(key)
        if t and callable(t.get("reload")):
            t["reload"]()

    def apply_language(self):
        lang = self.cfg.get("language", "zh")
        if hasattr(self, "tray") and self.tray:
            self.tray.setToolTip("%s %s" % (APP, VER))
            if hasattr(self, "tray_show_action"):
                self.tray_show_action.setText(tr_text("显示主窗口", lang))
            if hasattr(self, "tray_quit_action"):
                self.tray_quit_action.setText(tr_text("退出 NovaMC", lang))
        # 3.2.0 修复：旧实现把「当前显示的文本」当 key 查表，切到英文后再切回中文时
        # 中文表 I18N["zh"] 为空直接 return，界面卡在英文、只有重启才恢复。
        # 新方案：为每个可翻译控件记住它的原始中文文本（存到动态属性），
        # 每次切换都从原文出发翻译，中文态还原、英文态查 zh→en，可反复来回切换。
        en_table = I18N.get("en", {})
        # 3.2.1：以英文启动时，setting_group 等控件可能在 apply_language 之前
        # 已经通过 tr_text 变成英文，单靠「中文 key → 英文 value」无法找回原文。
        # 增加反向表，让英文态首次登记时也能恢复原始中文，双向切换不再丢字。
        en_to_zh = {v: k for k, v in en_table.items() if k != v}

        def apply_to(w):
            # 下拉项不是 QWidget.text() 能覆盖的，单独记住每一项的原文。
            if isinstance(w, QComboBox):
                orig_items = w.property("_i18n_orig_items")
                if orig_items is None:
                    orig_items = [w.itemText(i) for i in range(w.count())]
                    w.setProperty("_i18n_orig_items", orig_items)
                for i, orig in enumerate(orig_items):
                    target = en_table.get(orig, orig) if lang == "en" else orig
                    if w.itemText(i) != target:
                        w.setItemText(i, target)
                return
            try:
                cur = w.text()
            except Exception:
                return
            orig = w.property("_i18n_orig")
            if orig is None:
                if cur in en_table:
                    orig = cur
                elif cur in en_to_zh:
                    orig = en_to_zh[cur]
                else:
                    return
                w.setProperty("_i18n_orig", orig)
            target = en_table.get(orig, orig) if lang == "en" else orig
            if cur != target:
                try:
                    w.setText(target)
                except Exception:
                    pass

        for w in self.findChildren(QWidget):
            apply_to(w)

    def _on_font_scale_changed(self, value):
        """3.2.0：字体倍率滑块——即时保存并应用全局字体（QSS 字号由 fs() 统一缩放）。"""
        global FONT_SCALE
        FONT_SCALE = round(max(FONT_MIN, min(FONT_MAX, value / 100.0)), 2)
        self.set_cfg("font_scale", FONT_SCALE)
        if hasattr(self, "font_value_lab"):
            self.font_value_lab.setText("%.2f×" % FONT_SCALE)
        # 立即重刷样式表，让 QSS 里走 fs() 的字号即时生效
        try:
            self.apply_theme()
        except Exception:
            pass

    def show_support(self):
        SupportDialog(self).exec()

    def choose_wallpaper(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择软件壁纸", "", "图片文件 (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path or not os.path.isfile(path):
            return
        ensure_dir(WALLPAPER_DIR)
        dest = os.path.join(WALLPAPER_DIR, "wallpaper" + os.path.splitext(path)[1].lower())
        try:
            shutil.copy2(path, dest)
        except Exception:
            dest = path
        self.set_cfg("wallpaper_path", dest)
        self.apply_theme()
        self.toast("软件壁纸已应用", True)

    def clear_wallpaper(self):
        self.set_cfg("wallpaper_path", "")
        self.apply_theme()
        self.toast("已恢复默认背景")

    # ---------- 3.2.3：液态玻璃 ----------
    def refresh_glass_swatch(self):
        color = str(self.cfg.get("glass_color", "#ffffff") or "#ffffff")
        if hasattr(self, "glass_swatch"):
            self.glass_swatch.setStyleSheet(
                "QToolButton#glassSwatch { background:%s; border:1px solid rgba(255,255,255,160); "
                "border-radius:6px; }" % color)
            self.glass_swatch.setToolTip(tr_text("自定义玻璃色") + "：%s\n%s" %
                                         (color, tr_text("启用软件壁纸后自动生效")))
        if hasattr(self, "glass_color_lab"):
            self.glass_color_lab.setText(color.upper())
        if hasattr(self, "glass_alpha_lab"):
            self.glass_alpha_lab.setText("%d%%" % glass_alpha(self.cfg))

    def choose_glass_color(self):
        init = QColor(self.cfg.get("glass_color", "#ffffff"))
        c = QColorDialog.getColor(init, self, "选择液态玻璃颜色")
        if c.isValid():
            self.set_cfg("glass_color", c.name())
            self.refresh_glass_swatch()
            self.toast("液态玻璃颜色已更新", True)

    def _on_glass_alpha_changed(self, value):
        if hasattr(self, "glass_alpha_lab"):
            self.glass_alpha_lab.setText("%d%%" % int(value))
        self.set_cfg("glass_alpha", int(value))

    def maybe_show_support(self):
        """3.0.0：第 3 次启动弹支持页，之后每 10 次再弹一次。"""
        try:
            n = int(self.cfg.get("launch_count", 0)) + 1
        except Exception:
            n = 1
        self.set_cfg("launch_count", n)
        if n == 3 or (n > 3 and (n - 3) % 10 == 0):
            QTimer.singleShot(400, self.show_support)

    def sync_ms_avatar(self):
        """3.0.0：每次启动同步微软头像；用户手动设置过头像则跳过。"""
        if self.cfg.get("avatar_path"):
            return
        acc = self.current_account()
        if not acc or acc.get("type") != "microsoft":
            return
        self.finish_online("avatar")
        self.watch_online("avatar", self.sync_ms_avatar)
        try:
            self._avatar_worker = AvatarWorker(acc)
        except Exception:
            return
        self._avatar_worker.ok.connect(self.on_avatar_synced)
        self._avatar_worker.fail.connect(lambda _: self.finish_online("avatar"))
        self._avatar_worker.finished.connect(lambda: self.finish_online("avatar"))
        self._avatar_worker.start()

    def on_avatar_synced(self, path):
        log_line("微软账号图像更新成功")
        self.refresh_user()
        self.toast("微软账号图像更新成功", True)
        self.finish_online("avatar")

    def center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.move((screen.width() - self.width()) // 2, (screen.height() - self.height()) // 2)

    def _suggest_size(self):
        """3.1.3：窗口按逻辑屏幕自适应；UI_SCALE 会让实际像素更小，物理尺寸仍不超出屏幕。"""
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(max(1180, int(screen.width() * 0.85)), max(1000, screen.width() - 48))
        h = min(max(760, int(screen.height() * 0.88)), max(700, screen.height() - 48))
        return w, h

    def toggle_max(self):
        if self._maximized:
            if self._normal_geometry:
                self.setGeometry(self._normal_geometry)
            self._maximized = False
        else:
            self._normal_geometry = self.geometry()
            geo = QApplication.primaryScreen().availableGeometry()
            self.setGeometry(geo.adjusted(8, 8, -8, -8))
            self._maximized = True
        if hasattr(self, "max_btn"):
            self.max_btn.setText("❐" if self._maximized else "□")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        p = getattr(self, "_toast_popup", None)
        if p is not None and p.isVisible():
            p.move(max(12, (self.width() - p.width()) // 2), 62)
        if hasattr(self, "news_view") and hasattr(self, "news_title"):
            anim = getattr(self, "_news_anim", None)
            if anim is None or anim.state() != QPropertyAnimation.Running:
                self._news_label_geometry()
                self.news_title.move(0, 0)
                self.news_slide.hide()
        self._position_overlays()

    def _hit_edge(self, pos):
        """返回鼠标所在的可缩放边缘：left/right/top/bottom 或角。"""
        m = 8
        x, y, w, h = pos.x(), pos.y(), self.width(), self.height()
        left, right = x <= m, x >= w - m
        top, bottom = y <= m, y >= h - m
        if left and top:
            return "lt"
        if right and top:
            return "rt"
        if left and bottom:
            return "lb"
        if right and bottom:
            return "rb"
        if left:
            return "l"
        if right:
            return "r"
        if top:
            return "t"
        if bottom:
            return "b"
        return None

    def _cleanup_page_anim(self):
        """3.0.1：强制结束残留的切换动画，清除覆盖层与透明度效果，避免遮挡点击。"""
        for attr in ("_page_anims_in", "_page_anims"):
            g = getattr(self, attr, None)
            if g is not None:
                try:
                    g.stop()
                except Exception:
                    pass
                setattr(self, attr, None)
        for attr in ("_anim_old", "_anim_new"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.setGraphicsEffect(None)
                except (RuntimeError, Exception):
                    pass
                setattr(self, attr, None)
        ov = getattr(self, "_page_overlay", None)
        if ov is not None:
            ov.hide()
        self._animating_page = False

    def goto(self, key, animate=True):
        keys = ("home", "download", "server", "tools", "settings", "news")
        if key not in keys:
            return
        idx = keys.index(key)
        if idx == self.stack.currentIndex() and not getattr(self, "_animating_page", False):
            return
        if getattr(self, "_animating_page", False):
            self._cleanup_page_anim()
        if not animate:
            self._switch_page_now(idx, key)
            return
        self._animating_page = True
        old = self.stack.currentWidget()
        # 3.0.1：白色过渡层只创建一次并复用，且对鼠标事件透明；
        # 原先每次新建 QFrame 并在异常路径下残留，会盖住设置页按钮导致点不进去。
        overlay = getattr(self, "_page_overlay", None)
        if overlay is None or overlay.parent() is not self.content:
            overlay = QWidget(self.content)
            overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._page_overlay = overlay
            ov_eff = QGraphicsOpacityEffect(overlay)
            overlay.setGraphicsEffect(ov_eff)
            self._page_overlay_eff = ov_eff
        # 4.0.0：覆盖层颜色跟随当前主题背景。此前固定白色在暗色主题下切屏会闪一下白光。
        # 用主题背景色后淡入淡出与页面同色，视觉上无闪烁；壁纸场景下也不会突兀爆白。
        overlay.setStyleSheet("background:%s;" % THEME["bg"])
        overlay.setGeometry(self.stack.geometry())
        overlay.raise_()
        ov_eff = self._page_overlay_eff
        ov_eff.setOpacity(0.0)
        overlay.show()

        # 3.0.3：不再对旧页面/新页面本身设置 QGraphicsOpacityEffect。
        # 半透明窗口下，页面淡出到 0 时该区域会真正透明，露出后面的窗口或壁纸；
        # 现在始终由不透明的白色覆盖层完成切换，页面自身始终完全不透明。
        self._anim_old = None
        self._anim_new = None
        a_white_in = QPropertyAnimation(ov_eff, b"opacity", self)
        a_white_in.setDuration(170)
        a_white_in.setStartValue(0.0)
        a_white_in.setEndValue(1.0)
        a_white_in.setEasingCurve(QEasingCurve.InOutCubic)

        def finish_switch():
            self._switch_page_now(idx, key)
            a_white_out = QPropertyAnimation(ov_eff, b"opacity", self)
            a_white_out.setDuration(260)
            a_white_out.setStartValue(1.0)
            a_white_out.setEndValue(0.0)
            a_white_out.setEasingCurve(QEasingCurve.InOutCubic)

            def cleanup():
                overlay.hide()
                self._anim_old = None
                self._anim_new = None
                self._animating_page = False
            group = QParallelAnimationGroup(self)
            group.addAnimation(a_white_out)
            group.finished.connect(cleanup)
            self._page_anims = group
            group.start()

        group_in = QParallelAnimationGroup(self)
        group_in.addAnimation(a_white_in)
        group_in.finished.connect(finish_switch)
        self._page_anims_in = group_in
        group_in.start()

    def _switch_page_now(self, idx, key):
        self.stack.setCurrentIndex(idx)
        for k, b in self.nav_buttons.items():
            b.active = (k == key)
            b.update()
        self.stack.currentWidget().setFocus()
        if key == "server":
            self.load_servers()
        if key == "tools":
            self.refresh_tools()

    def toast(self, text, ok=True):
        self.title_status.setText(text)
        self.title_status.setStyleSheet("color:%s;" % (THEME["good"] if ok else THEME["bad"]))
        old = getattr(self, "_toast_popup", None)
        if old is not None:
            try:
                old.close_now()
            except Exception:
                pass
        popup = ToastPopup(self, text, ok)
        self._toast_popup = popup
        popup.move(max(12, (self.width() - popup.width()) // 2), 62)
        popup.show()
        popup.raise_()

    def show_about(self):
        AboutDialog(self).exec()

    def show_first_run_notices(self):
        """2.4.0 首次启动：先展示联系方式，再要求确认免责声明。返回是否允许继续使用。"""
        if not self.cfg.get("about_shown_v240"):
            AboutDialog(self).exec()
            self.set_cfg("about_shown_v240", True)
        if not self.cfg.get("disclaimer_accepted_v240"):
            d = DisclaimerDialog(self)
            if d.exec() != QDialog.Accepted:
                self.close()
                QTimer.singleShot(0, QApplication.instance().quit)
                return False
            self.set_cfg("disclaimer_accepted_v240", True)
        return True

    # ---------- 整蛊彩蛋（设置页红色按钮） ----------
    def show_prank(self):
        d = QDialog(self)
        d.setWindowTitle("警告")
        d.setStyleSheet(dialog_qss())
        d.setMinimumWidth(440)
        lay = QVBoxLayout(d)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        warn = QLabel("NovaMC开发团队不会对你的操作负责！！！")
        warn.setWordWrap(True)
        warn.setAlignment(Qt.AlignCenter)
        warn.setFont(QFont("Microsoft YaHei UI", fpt(13), QFont.Bold))
        warn.setStyleSheet("color:%s;" % THEME["bad"])
        lay.addWidget(warn)
        tip = QLabel("下面三个按钮……好像都写着“确定”？")
        tip.setObjectName("sub")
        tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(tip)
        row = QHBoxLayout()
        for fn in (self.prank_tiny, self.prank_flood, self.prank_wander):
            b = AnimatedButton("确定", d, "primary", 8, 36)
            b.clicked.connect(lambda _, f=fn, dl=d: (dl.accept(), QTimer.singleShot(100, f)))
            row.addWidget(b)
        lay.addLayout(row)
        # 2.3.1 修复：之前只创建了对话框却没有显示，按钮看起来毫无反应
        d.exec()

    def prank_tiny(self):
        if getattr(self, "_prank_tiny_state", None):
            return
        self._prank_tiny_state = (self.geometry(), self.minimumWidth(), self.minimumHeight())
        self.setMinimumSize(220, 150)
        self.resize(260, 180)
        self.center()
        self.toast("嘿嘿，缩成小不点了！", True)
        QTimer.singleShot(3500, self._restore_prank_tiny)

    def _restore_prank_tiny(self):
        st = getattr(self, "_prank_tiny_state", None)
        if not st:
            return
        self._prank_tiny_state = None
        self.setMinimumSize(st[1], st[2])
        self.setGeometry(st[0])

    def prank_wander(self):
        if getattr(self, "_prank_timer", None) and self._prank_timer.isActive():
            return
        self._prank_origin = self.pos()
        self._prank_timer = QTimer(self)
        self._prank_timer.setInterval(70)
        self._prank_timer.timeout.connect(self._prank_move)
        self._prank_timer.start()
        self.toast("抓不到我吧～", True)
        QTimer.singleShot(5000, self._stop_prank_wander)

    def _prank_move(self):
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(random.randint(scr.x(), max(scr.x(), scr.right() - self.width())),
                  random.randint(scr.y(), max(scr.y(), scr.bottom() - self.height())))

    def _stop_prank_wander(self):
        t = getattr(self, "_prank_timer", None)
        if t:
            t.stop()
            self._prank_timer = None
        if hasattr(self, "_prank_origin"):
            self.move(self._prank_origin)

    def prank_flood(self):
        """满屏整蛊：复制大量缩小的 NovaMC 程序窗口铺满屏幕，而不是文字窗口。"""
        self._close_prank_windows()
        scr = QApplication.primaryScreen().availableGeometry()
        shot = self.grab()
        cols, rows = 6, 5
        cw = max(150, scr.width() // cols)
        ch = max(95, scr.height() // rows)
        self._prank_windows = []
        for row in range(rows):
            for col in range(cols):
                child = QWidget(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
                child.setFixedSize(cw - 10, ch - 10)
                child.setStyleSheet(
                    "QWidget { background:%s; border:1px solid %s; border-radius:8px; }" %
                    (THEME["panel"], THEME["line"]))
                l = QVBoxLayout(child)
                l.setContentsMargins(2, 2, 2, 2)
                l.setSpacing(0)
                title = QLabel("  ◆ NovaMC  %s" % VER)
                title.setFixedHeight(18)
                title.setStyleSheet("color:#ffffff; background:%s; border-radius:6px;" % THEME["accent"])
                title.setFont(QFont("Microsoft YaHei UI", fpt(8), QFont.Bold))
                l.addWidget(title)
                view = QLabel()
                if not shot.isNull():
                    view.setPixmap(shot.scaled(cw - 16, ch - 30, Qt.KeepAspectRatio,
                                               Qt.SmoothTransformation))
                view.setAlignment(Qt.AlignCenter)
                l.addWidget(view, 1)
                x = scr.x() + col * cw + random.randint(0, 8)
                y = scr.y() + row * ch + random.randint(0, 8)
                child.move(x, y)
                child.show()
                child.raise_()
                self._prank_windows.append(child)
        self.toast("惊喜！桌面已铺满 NovaMC～", True)
        QTimer.singleShot(4500, self._close_prank_windows)

    def _close_prank_windows(self):
        for child in getattr(self, "_prank_windows", []):
            try:
                child.close()
            except Exception:
                pass
        self._prank_windows = []

    @staticmethod
    def _interactive_at(widget, pos):
        """判断窗口坐标某点是否落在可交互控件上（含子控件）。"""
        w = widget.childAt(pos.toPoint() if hasattr(pos, "toPoint") else pos)
        while w is not None and w is not widget:
            if isinstance(w, (QAbstractButton, QLineEdit, QComboBox, QSlider,
                              QSpinBox, QCheckBox, QListWidget, QPlainTextEdit)):
                return True
            w = w.parentWidget()
        return False

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self._maximized:
            pos = e.position()
            if self._interactive_at(self, pos):
                # 按在按钮/输入框等控件上时，绝不接管为窗口拖动，避免按钮点击失效
                self._drag = None
                self._edge = None
            else:
                edge = self._hit_edge(pos)
                if edge:
                    self._edge = edge
                    self._resizing = True
                    self._drag = (e.globalPosition().toPoint(), self.geometry())
                elif pos.y() <= 48:
                    # 只有标题栏空白区域才可拖动
                    self._drag = (e.globalPosition().toPoint(), self.pos())
                    self._resizing = False
                else:
                    self._drag = None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag and e.buttons() & Qt.LeftButton:
            gp = e.globalPosition().toPoint()
            if self._resizing:
                g = self._drag[1]
                dx = gp.x() - self._drag[0].x()
                dy = gp.y() - self._drag[0].y()
                edge = self._edge
                x, y, w, h = g.x(), g.y(), g.width(), g.height()
                if "l" in edge:
                    nw = max(self.minimumWidth(), w - dx)
                    x = g.right() - nw
                    w = nw
                if "r" in edge:
                    w = max(self.minimumWidth(), w + dx)
                if "t" in edge:
                    nh = max(self.minimumHeight(), h - dy)
                    y = g.bottom() - nh
                    h = nh
                if "b" in edge:
                    h = max(self.minimumHeight(), h + dy)
                self.setGeometry(x, y, w, h)
            else:
                _, p = self._drag
                self.move(p + gp - self._drag[0])
        elif not self._drag:
            edge = self._hit_edge(e.position()) if not self._maximized else None
            cur = Qt.ArrowCursor
            if edge in ("l", "r"):
                cur = Qt.SizeHorCursor
            elif edge in ("t", "b"):
                cur = Qt.SizeVerCursor
            elif edge in ("lt", "rb"):
                cur = Qt.SizeFDiagCursor
            elif edge in ("rt", "lb"):
                cur = Qt.SizeBDiagCursor
            self.setCursor(QCursor(cur))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag = None
        self._resizing = False
        self._edge = None
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        pos = e.position()
        if e.button() == Qt.LeftButton and pos.y() <= 58 and not self._interactive_at(self, pos):
            self.toggle_max()
        super().mouseDoubleClickEvent(e)

    def closeEvent(self, e):
        self._close_prank_windows()
        self._stop_prank_wander()
        self._restore_prank_tiny()
        # 3.0.0：首次关闭让用户在「最小化到托盘 / 退出程序」中选择，并记住选择
        if not self._force_quit and self.cfg.get("tray_enabled", True) and self.tray:
            remembered = self.cfg.get("close_action", "")
            action = remembered if self.cfg.get("close_action_remembered") and remembered in ("tray", "quit") else ""
            if not action:
                d = CloseChoiceDialog(self)
                d.exec()
                action = d.action
                if d.remember.isChecked():
                    self.set_cfg("close_action", action)
                    self.set_cfg("close_action_remembered", True)
            if action == "tray":
                self.hide()
                e.ignore()
                return
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.stop()
            self.download_worker.wait(2000)
        if self.auth_worker and self.auth_worker.isRunning():
            self.auth_worker.stop()
            self.auth_worker.wait(1500)
        if self.proc and self.proc.state() != QProcess.NotRunning:
            pass
        e.accept()

    # ---------- 初始化数据 ----------
    def _auto_late_init(self):
        if getattr(self, "_defer_init", True):
            self.late_init()

    def late_init(self):
        # 3.0.0：主窗口出现后先播放渐变启动页，读完条再进入主界面
        self.apply_language()
        self.startup_overlay.play(lambda: QTimer.singleShot(0, self._late_init_body))

    def _late_init_body(self):
        if not self.show_first_run_notices():
            return
        self.goto("home", animate=False)
        self.load_versions_local()
        self.load_servers()
        self.refresh_user()
        self.refresh_hero()
        self.refresh_tools()
        # 主页内存占用每秒刷新一次
        # 4.0.0：内存/状态刷新由 1s 降到 2s，减少后台 CPU 唤醒与对象分配，降低内存占用与帧率抖动
        self._mem_timer = QTimer(self)
        self._mem_timer.setInterval(2000)
        self._mem_timer.timeout.connect(self.refresh_hero)
        self._mem_timer.start()
        self.load_news()
        # 2.5.1：每次启动强制刷新一次官方清单，只取 latest.release 更新主版本号
        QTimer.singleShot(300, lambda: self.load_manifest(True))
        QTimer.singleShot(600, self.auto_check_java)
        # 3.0.0：微软头像同步 + 支持页弹出频率
        QTimer.singleShot(900, self.sync_ms_avatar)
        QTimer.singleShot(1200, self.maybe_show_support)
        # 3.1.1：每次启动自动检查更新，发现新版本弹窗展示日志供用户选择
        QTimer.singleShot(1800, self.check_app_update)
        # 4.0.0：每次启动后台检查蓝奏云分享文件夹更新
        # 3.3.4：首次启动且未登录网盘时提示一次；用户选择后不再打扰
        self.apply_language()

    def load_versions_local(self):
        vers = sorted([v["id"] for v in installed_versions(self.cfg)],
                      key=lambda x: (not re.match(r"^\d", x), x), reverse=True)
        cur = self.version_combo.currentText()
        self.version_combo.clear()
        self.version_combo.addItems(vers if vers else ["（尚未安装版本）"])
        if cur in vers:
            self.version_combo.setCurrentText(cur)
        elif self.cfg.get("last_version") in vers:
            self.version_combo.setCurrentText(self.cfg["last_version"])
        self.installed_lbl.setText("已安装版本：%d 个 · 游戏目录：%s" %
                                   (len(vers), self.cfg["game_dir"]))
        if hasattr(self, "installed_combo"):
            cur = self.installed_combo.currentText()
            self.installed_combo.clear()
            self.installed_combo.addItems(vers)
            if cur in vers:
                self.installed_combo.setCurrentText(cur)

    def delete_version(self):
        """删除选中的已安装版本（问题 2.5）。"""
        vid = self.installed_combo.currentText() if hasattr(self, "installed_combo") else ""
        if not vid or vid.startswith("（"):
            QMessageBox.information(self, "提示", "没有可删除的版本。")
            return
        # 不允许删除当前正在使用的版本
        if vid == self.version_combo.currentText() and self.proc and self.proc.state() != QProcess.NotRunning:
            QMessageBox.warning(self, "无法删除", "该版本正在运行中，请先关闭游戏。")
            return
        if QMessageBox.question(
                self, "删除版本",
                "确定删除版本 %s 吗？\n\n将删除该版本的游戏文件、存档与模组，此操作不可恢复。\n"
                "（共享的 libraries / assets 不会被删除）" % vid,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        root = os.path.join(self.cfg["game_dir"], "versions", safe_name(vid))
        try:
            if os.path.isdir(root):
                shutil.rmtree(root, ignore_errors=True)
            self.toast("已删除版本 %s" % vid, True)
        except Exception as e:
            QMessageBox.warning(self, "删除失败", str(e))
            return
        self.load_versions_local()
        if hasattr(self, "installed_lbl"):
            self.installed_lbl.setText("已安装版本：%d 个 · 游戏目录：%s" %
                                       (len(installed_versions(self.cfg)), self.cfg["game_dir"]))

    def migrate_saves(self):
        """把 .minecraft 根目录的存档/模组等移入当前所选版本文件夹。"""
        if not self.cfg.get("version_isolation", True):
            QMessageBox.information(self, "提示", "请先开启「版本隔离」再迁移存档。")
            return
        vid = self.version_combo.currentText()
        if not vid or vid.startswith("（"):
            QMessageBox.information(self, "提示", "请先在「游戏主页」选择一个已安装版本。")
            return
        root = self.cfg["game_dir"]
        target = ensure_dir(os.path.join(root, "versions", safe_name(vid)))
        names = ["saves", "mods", "config", "resourcepacks", "shaderpacks",
                 "crash-reports", "options.txt", "servers.dat"]
        items = []
        for n in names:
            src = os.path.join(root, n)
            if os.path.exists(src) and not os.path.exists(os.path.join(target, n)):
                items.append(n)
        if not items:
            QMessageBox.information(self, "无需迁移",
                                    "根目录没有待迁移内容，或该版本目录中已存在同名项目。")
            return
        if QMessageBox.question(self, "迁移存档",
                "将以下内容移动到版本 %s 的文件夹：\n%s\n\n原位置将不再保留，继续吗？" %
                (vid, "\n".join(items)), QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        moved = []
        for n in items:
            try:
                shutil.move(os.path.join(root, n), os.path.join(target, n))
                moved.append(n)
            except Exception as e:
                log_line("migrate %s failed: %s" % (n, e))
        msg = "已移动 %d 项到：\n%s" % (len(moved), target)
        if len(moved) != len(items):
            msg += "\n\n有 %d 项迁移失败，请查看启动器日志。" % (len(items) - len(moved))
        QMessageBox.information(self, "迁移完成", msg)









    def check_app_update(self, force=False):
        """4.0.0：匿名检查蓝奏云分享文件夹，免登录浏览器直下。"""
        url = str(self.cfg.get("lanzou_url", "") or "").strip()
        if not url:
            if force:
                self.toast("请先在设置页填写蓝奏云分享链接", False)
            return
        if getattr(self, "_update_worker", None) and self._update_worker.isRunning():
            return
        pwd = str(self.cfg.get("lanzou_pwd", "") or "").strip()
        self._update_worker = LanzouCheckWorker(url, pwd, 12)
        self._update_worker.result.connect(lambda info: self.on_update_checked(info, force))
        self._update_worker.start()

    def on_update_checked(self, info, force=False):
        if not info:
            if force:
                self.toast("检查更新失败", False)
            return
        error = str(info.get("error") or "").strip()
        ver = str(info.get("version") or "").strip()
        if error and not ver:
            log_line("蓝奏云更新检查失败：%s" % error)
            if force:
                self.toast("检查更新失败：%s" % error, False)
            return
        if not ver or parse_version(ver) <= parse_version(VER):
            if force:
                self.toast("当前已是最新版本" + ("（网盘 %s）" % ver if ver else ""), True)
            return
        target = str(info.get("url") or "").strip() or str(self.cfg.get("lanzou_url", "") or "")
        if not force and self.cfg.get("lanzou_notified") == ver:
            return
        notes = str(info.get("notes") or "").strip() or "-修复已知问题"
        box = QMessageBox(self)
        box.setWindowTitle("发现新版本")
        box.setIcon(QMessageBox.Information)
        box.setText("%s版本更新！\n本次更新的内容有：\n【%s】" % (ver, notes))
        box.setStyleSheet(messagebox_qss())
        now_btn = box.addButton("现在更新", QMessageBox.AcceptRole)
        later_btn = box.addButton("下次一定", QMessageBox.RejectRole)
        box.setDefaultButton(now_btn)
        box.exec()
        if box.clickedButton() == now_btn:
            self.set_cfg("lanzou_notified", ver)
            log_line("用户选择现在更新 %s，打开蓝奏云" % ver)
            try:
                QDesktopServices.openUrl(QUrl(target))
            except Exception:
                webbrowser.open(target)
        else:
            log_line("用户选择下次一定，暂不更新 %s" % ver)

    def apply_latest_release(self, version_id):
        """2.5.1：启动时刷新一次最新正式版，只显示 26.4 / 26.3 这类主版本号。"""
        global LATEST_RELEASE
        major = release_major(version_id)
        if not major:
            return
        LATEST_RELEASE = major
        # 3.0.2：英雄卡片右侧保持空白，不再显示紫色版本号大字
        if hasattr(self, "hero_subtitle"):
            self.hero_subtitle.setText("正版 / 离线双模式 · 私服直连 · 支持至最新 Java 版 %s" % major)
        if hasattr(self, "det_info"):
            self.det_info.setText("支持从 1.0 到最新版 %s 的所有官方版本；快照与历史版本同样可下载。"
                                  % major)
        if hasattr(self, "search_edit"):
            ph = self.search_edit.placeholderText()
            if re.search(r"\d+\.\d+", ph):
                self.search_edit.setPlaceholderText(
                    re.sub(r"\d+(?:\.\d+)+", major, ph, count=1))

    def load_manifest(self, force=False):
        def done(data):
            if data:
                self.manifest = data
                self.filter_versions()
                self.apply_latest_release((data.get("latest") or {}).get("release", LATEST_RELEASE))
        self.watch_online("manifest", lambda: self.load_manifest(force))
        def finished(data):
            self.finish_online("manifest")
            done(data)
        self._manifest_worker = ManifestWorker(self.cfg, force)
        self._manifest_worker.result.connect(finished)
        self._manifest_worker.start()

    def filter_versions(self):
        if not self.manifest:
            return
        kw = self.search_edit.text().strip().lower()
        typ = self.type_combo.currentData()
        self.version_list.clear()
        for v in self.manifest.get("versions", []):
            vt = v.get("type", "")
            if typ == "release" and vt != "release":
                continue
            if typ == "snapshot" and vt not in ("snapshot",):
                continue
            if typ == "old" and vt not in ("old_beta", "old_alpha"):
                continue
            if kw and kw not in v["id"].lower():
                continue
            it = QListWidgetItem("%s  [%s]" % (v["id"], vt))
            it.setData(Qt.UserRole, v)
            self.version_list.addItem(it)
        if not kw and typ == "all":
            for i in range(min(6, self.version_list.count())):
                it = self.version_list.item(i)
                f = it.font()
                f.setBold(True)
                it.setFont(f)

    def on_version_selected(self, cur, prev):
        if not cur:
            return
        v = cur.data(Qt.UserRole)
        self.det_title.setText("版本 " + v["id"])
        self.det_info.setText("类型：%s  ·  发布时间：%s" %
                              (v.get("type"), (v.get("releaseTime") or "")[:10]))
        loaded = any(x["id"] == v["id"] for x in installed_versions(self.cfg))
        self.det_tip.setText("状态：%s · 包含客户端、资源、依赖库与原生库，自动校验 SHA1。" %
                             ("已安装" if loaded else "未安装"))
        # 切换版本时清空上一次的进度与状态，避免进度条残留
        busy = self.download_worker and self.download_worker.isRunning()
        if not busy:
            self._reset_progress()
        # 同步模组加载器可用项
        if hasattr(self, "loader_combo"):
            self.refresh_loader_options(v["id"])

    def on_source_change(self):
        self.set_cfg("download_source", self.source_combo.currentData())
        self.load_manifest(True)

    # ---------- 模组加载器 ----------
    def _retire_loader_worker(self, worker):
        """取消请求但保留 QThread 对象直到 finished，避免线程运行时对象被回收。"""
        if worker is None:
            return
        try:
            worker.result.disconnect()
        except Exception:
            pass
        worker.cancel()
        if not worker.isRunning():
            worker.deleteLater()
            return
        if not hasattr(self, "_loader_old_workers"):
            self._loader_old_workers = []
        if worker not in self._loader_old_workers:
            self._loader_old_workers.append(worker)

        def _cleanup(w=worker):
            try:
                self._loader_old_workers.remove(w)
            except Exception:
                pass
            w.deleteLater()

        try:
            worker.finished.connect(_cleanup)
        except Exception:
            pass

    def on_loader_changed(self):
        """3.2.2：快速点击/切换时先取消旧请求并防抖，避免多线程并发拉高 CPU。"""
        loader = self.loader_combo.currentData()
        self._loader_query_timer.stop()
        old = getattr(self, "_loader_versions_worker", None)
        if old is not None:
            self._retire_loader_worker(old)
            self._loader_versions_worker = None
        self._loader_seq += 1
        self.loader_version_combo.clear()
        self.install_loader_btn.setEnabled(False)
        if not loader:
            self.loader_hint.setText("选择 Fabric / Forge / NeoForge 后会自动列出可用版本；需先安装对应原版。")
            return
        item = self.version_list.currentItem()
        gv = item.data(Qt.UserRole)["id"] if item else self.det_title.text().replace("版本 ", "")
        if not gv or gv.startswith("（"):
            self.loader_hint.setText("请先在左侧列表选择一个要安装加载器的游戏版本。")
            return
        self._loader_gv = gv
        self.loader_hint.setText("正在准备获取 %s 可用版本..." % loader)
        self._loader_query_timer.start()

    def _start_loader_query(self):
        """防抖结束后真正发起查询；只保留一个在途请求。"""
        loader = self.loader_combo.currentData()
        item = self.version_list.currentItem()
        gv = item.data(Qt.UserRole)["id"] if item else getattr(self, "_loader_gv", "")
        if not loader or not gv:
            return
        token = self._loader_seq

        # 3.0.1 修复：原来在子线程里调用 QTimer.singleShot（非 GUI 线程）会破坏
        # Qt 事件循环，造成偶发卡死。改用 QThread + 信号回传主线程。
        def done(vers, err, seq):
            # 令牌唯一，过期请求直接丢弃；不再用 sender() 的 Python 包装身份比较。
            if seq != self._loader_seq:
                return
            if self._loader_versions_worker is worker:
                self._loader_versions_worker = None
            self._retire_loader_worker(worker)
            self.loader_version_combo.clear()
            if err or not vers:
                self.loader_hint.setText("无法获取版本列表%s；可稍后重试或检查网络。" %
                                         ("（%s）" % err[:60] if err else ""))
                return
            self.loader_version_combo.addItems(vers)
            self.install_loader_btn.setEnabled(True)
            self.loader_hint.setText("已找到 %d 个可用版本，选择后点击「安装加载器」。" % len(vers))

        worker = LoaderVersionsWorker(
            loader, gv, self.cfg.get("download_source", "official"), token=token)
        self._loader_versions_worker = worker
        worker.result.connect(done)
        worker.start()

    def refresh_loader_options(self, game_version):
        """切换游戏版本时刷新加载器版本列表。"""
        if hasattr(self, "loader_combo") and self.loader_combo.currentData():
            self.on_loader_changed()

    def install_loader(self):
        loader = self.loader_combo.currentData()
        ver = self.loader_version_combo.currentText().strip()
        gv = getattr(self, "_loader_gv", "")
        if not loader or not ver or not gv:
            QMessageBox.information(self, "提示", "请选择加载器类型、版本，并先在左侧选中游戏版本。")
            return
        self.install_loader_btn.setEnabled(False)
        self.dl_status.setText("正在安装加载器 %s..." % loader)
        self._loader_worker = LoaderWorker(self.cfg, gv, loader, ver)
        self._loader_worker.status.connect(lambda s: (self.dl_status.setText(s), self.toast(s)))
        self._loader_worker.ok.connect(self.on_loader_ok)
        self._loader_worker.already.connect(self.on_loader_already)
        self._loader_worker.fail.connect(self.on_loader_fail)
        self._loader_worker.start()

    def on_loader_ok(self, vid):
        self.install_loader_btn.setEnabled(True)
        self.dl_status.setText("完成：加载器版本 %s 已安装" % vid)
        self.toast("模组加载器已安装：%s" % vid, True)
        self.load_versions_local()
        QMessageBox.information(self, "安装完成",
                                "已安装加载器版本：%s\n\n在「游戏主页」选择该版本即可启动模组游戏。" % vid)

    def on_loader_already(self, vid):
        self.install_loader_btn.setEnabled(True)
        self.dl_status.setText("版本 %s 已安装，无需重复安装" % vid)
        self.toast("加载器版本已安装", True)
        self.load_versions_local()

    def on_loader_fail(self, msg):
        self.install_loader_btn.setEnabled(True)
        self.dl_status.setText("加载器安装失败")
        self.toast("加载器安装失败", False)
        d = DownloadResultDialog(self, "加载器安装失败",
                                 "模组加载器未能安装完成，请确认已安装对应原版并检查网络后重试。",
                                 detail=msg, retry=False, switch=False)
        d.exec()

    # ---------- 账号 ----------
    def current_account(self):
        acc_id = self.cfg.get("last_account", "")
        for a in self.accounts:
            if a.get("id") == acc_id:
                return a
        return None

    def account_label(self):
        a = self.current_account()
        return (a["name"] + ("  ✔" if a.get("type") == "microsoft" else "  ◌")) if a else "未登录 · 点击登录"

    def refresh_user(self):
        self.side_account.set_user(self.account_label(), effective_avatar_path(self.cfg))
        a = self.current_account()
        if not a:
            self.acc_info.setText("尚未登录。可使用微软正版账号，或输入离线用户名直接开始游戏。")
        else:
            self.acc_info.setText("玩家：%s\n类型：%s\nUUID：%s" %
                                  (a["name"], "微软正版" if a.get("type") == "microsoft" else "离线",
                                   a.get("uuid", "")))

    def show_account_menu(self):
        if not self.accounts:
            self.start_auth("ms")
            return
        menu = QMenu(self)
        menu.setStyleSheet("QMenu{background:%s;color:%s;border:1px solid %s;border-radius:8px;padding:5px;}"
                           % (THEME["panel"], THEME["text"], THEME["line"]))
        for a in self.accounts:
            mark = "✔ " if a.get("id") == self.cfg.get("last_account") else "   "
            menu.addAction(mark + a["name"] + (" (正版)" if a.get("type") == "microsoft" else " (离线)"),
                           lambda acc=a: self.switch_account(acc))
        menu.addSeparator()
        menu.addAction("＋ 微软正版登录", lambda: self.start_auth("ms"))
        menu.addAction("＋ 离线登录", self.ask_offline)
        if self.current_account():
            menu.addAction("－ 移除当前账号", self.remove_account)
        menu.addSeparator()
        menu.addAction("◉ 更换头像", self.choose_avatar)
        if self.cfg.get("avatar_path"):
            menu.addAction("◌ 恢复默认头像", self.reset_avatar)
        menu.exec(QCursor.pos())

    def choose_avatar(self):
        """用户自定义头像：统一转换后保存到 AppData，跨版本保留。"""
        p, _ = QFileDialog.getOpenFileName(
            self, "选择头像图片", "", "图片文件 (*.png *.jpg *.jpeg *.bmp *.webp);;所有文件 (*.*)")
        if not p:
            return
        try:
            img = QImage(p)
            if img.isNull():
                raise RuntimeError("无法读取该图片")
            ensure_dir(BASE)
            if not img.save(AVATAR_PATH, "PNG"):
                raise RuntimeError("头像保存失败")
            self.set_cfg("avatar_path", AVATAR_PATH)
            self.refresh_user()
            self.toast("头像已更新", True)
        except Exception as e:
            self.toast("头像设置失败：%s" % e, False)

    def reset_avatar(self):
        self.set_cfg("avatar_path", "")
        try:
            if os.path.isfile(AVATAR_PATH):
                os.remove(AVATAR_PATH)
        except Exception:
            pass
        self.refresh_user()
        self.toast("已恢复默认头像", True)

    def switch_account(self, acc):
        self.set_cfg("last_account", acc.get("id", ""))
        self.refresh_user()

    def remove_account(self):
        a = self.current_account()
        if not a:
            return
        if QMessageBox.question(self, "移除账号", "确定移除账号 %s 吗？" % a["name"]) != QMessageBox.Yes:
            return
        self.accounts = [x for x in self.accounts if x.get("id") != a.get("id")]
        save_accounts(self.accounts)
        self.set_cfg("last_account", "")
        self.refresh_user()

    def ask_offline(self):
        d = InputDialog(self, "离线登录", "输入 3-16 位玩家名（字母、数字、下划线）：",
                        placeholder="例如 Steve")
        if d.exec() == QDialog.Accepted:
            self.start_auth("offline", d.value())

    def start_auth(self, mode, name=""):
        if self.auth_worker and self.auth_worker.isRunning():
            self.toast("正在登录中，请稍候", False)
            return
        self.auth_worker = AuthWorker(mode, name, str(self.cfg.get("client_id") or DEFAULT_CLIENT_ID))
        self.auth_worker.status.connect(lambda s: self.toast(s))
        self.auth_worker.device.connect(self.on_device_code)
        self.auth_worker.live_url.connect(self.on_live_url)
        self.auth_worker.ok.connect(self.on_auth_ok)
        self.auth_worker.fail.connect(self.on_auth_fail)
        self.auth_worker.start()

    def on_device_code(self, info):
        self.device_dialog = DeviceDialog(self, info, self.auth_worker)
        self.device_dialog.show()

    def on_live_url(self, url):
        self.live_dialog = LiveLoginDialog(self, url, self.auth_worker)
        self.live_dialog.show()
        QApplication.clipboard().setText(url)
        QDesktopServices.openUrl(QUrl(url))

    def close_auth_dialogs(self):
        if self.device_dialog:
            self.device_dialog.worker = None
            self.device_dialog.accept()
            self.device_dialog = None
        if self.live_dialog:
            self.live_dialog.worker = None
            self.live_dialog.submitted = True
            self.live_dialog.accept()
            self.live_dialog = None

    def on_auth_ok(self, res):
        self.close_auth_dialogs()
        acc_id = ("ms_" if res["type"] == "microsoft" else "off_") + hashlib.sha1(
            (res["name"] + res["uuid"]).encode()).hexdigest()[:10]
        used_client = getattr(self.auth_worker, "client_id", None) or self.cfg.get("client_id") or DEFAULT_CLIENT_ID
        acc = {"id": acc_id, "type": res["type"], "name": res["name"], "uuid": res["uuid"],
               "xuid": res.get("xuid", ""), "client_id": str(used_client)}
        if res.get("refresh"):
            acc["refresh"] = dpapi_protect(res["refresh"].encode())
        self.accounts = [a for a in self.accounts if a.get("id") != acc_id]
        self.accounts.append(acc)
        save_accounts(self.accounts)
        self.set_cfg("last_account", acc_id)
        self.refresh_user()
        self.toast("登录成功：%s" % res["name"], True)

    def on_auth_fail(self, msg):
        self.close_auth_dialogs()
        QMessageBox.warning(self, "登录失败", msg)
        self.toast("登录失败", False)

    def show_auth_help(self):
        # 3.2.1：显式样式，避免深色主题下正文被继承的浅色 QLabel 文字色盖成空白。
        box = QMessageBox(self)
        box.setWindowTitle("微软正版登录说明")
        box.setIcon(QMessageBox.Information)
        box.setText(
            "1. 默认使用设备码登录：启动器显示一个代码，您在浏览器打开 microsoft.com/link "
            "并输入该代码即可，无需在启动器里输入密码，也不需要复制浏览器网址。\n"
            "2. 如果设备码方式被微软限制，启动器会自动切换到兼容的浏览器授权码流程；"
            "也可在「设置」中手动勾选兼容模式。\n"
            "3. 兼容模式下，浏览器地址栏会出现包含 code= 的网址；"
            "请把它粘贴到登录窗口并点击“完成登录”（这是 Live 官方流程，代码仅用于向微软换取令牌）。\n"
            "4. 离线账号可正常游玩单人游戏及 online-mode=false 的私服。")
        box.setStyleSheet(messagebox_qss())
        box.addButton(QMessageBox.Ok)
        box.exec()

    # ---------- 下载 ----------
    def start_download(self, mode="install"):
        if self.download_worker and self.download_worker.isRunning():
            self.toast("已有下载任务进行中", False)
            return
        item = self.version_list.currentItem()
        vid = item.data(Qt.UserRole)["id"] if item else self.det_title.text().replace("版本 ", "")
        if not vid or vid.startswith("（"):
            QMessageBox.information(self, "提示", "请先选择一个版本")
            return
        if mode != "repair" and any(v["id"] == vid for v in installed_versions(self.cfg)):
            QMessageBox.information(self, "已安装",
                                    "版本 %s 已经安装，无需重复下载。\n如需重新下载文件，请点击「修复当前版本」。" % vid)
            self.dl_status.setText("版本 %s 已安装" % vid)
            return
        self._last_dl_vid = vid
        self._last_dl_mode = mode
        self.dl_progress.setMaximum(100)
        self.dl_progress.setValue(0)
        self.download_worker = DownloadWorker(self.cfg, vid, mode)
        self.download_worker.status.connect(lambda s: (self.dl_status.setText(s), self.toast(s)))
        self.download_worker.progress.connect(self.on_dl_progress)
        self.download_worker.ok.connect(self.on_dl_ok)
        self.download_worker.already.connect(self.on_dl_already)
        self.download_worker.fail.connect(self.on_dl_fail)
        self.download_worker.start()
        self.download_btn.setEnabled(False)
        self.cancel_dl_btn.setEnabled(True)

    def on_dl_progress(self, done, total, speed):
        self.dl_progress.setMaximum(total)
        self.dl_progress.setValue(min(done, total))
        self.dl_status.setText("下载中：%s / %s" % (human_size(done), human_size(total)))

    def on_dl_ok(self, vid):
        self.download_btn.setEnabled(True)
        self.cancel_dl_btn.setEnabled(False)
        self.dl_status.setText("完成：%s 已安装" % vid)
        self.dl_progress.setValue(self.dl_progress.maximum())
        self.toast("版本 %s 安装完成" % vid, True)
        self.load_versions_local()
        self.version_combo.setCurrentText(vid)
        self._last_dl_vid = vid

    def on_dl_already(self, vid):
        self.download_btn.setEnabled(True)
        self.cancel_dl_btn.setEnabled(False)
        self.dl_status.setText("版本 %s 已安装，无需重复下载" % vid)
        self.toast("版本 %s 已安装" % vid, True)
        self.load_versions_local()

    def on_dl_fail(self, msg):
        self.download_btn.setEnabled(True)
        self.cancel_dl_btn.setEnabled(False)
        self.dl_status.setText("下载未完成")
        self.toast("下载失败", False)
        d = DownloadResultDialog(
            self, "下载未完成",
            "版本下载未能完成，可能是网络波动或资源暂时不可用。\n你可以重试，或切换到另一下载源后再试。",
            detail=msg, retry=True, switch=True)
        d.exec()
        if d.result == "retry":
            QTimer.singleShot(60, lambda: self.start_download(getattr(self, "_last_dl_mode", "install")))
        elif d.result == "switch":
            self.source_combo.setCurrentIndex(0 if self.source_combo.currentIndex() == 1 else 1)

    def _reset_progress(self):
        """切换版本/取消后清空进度条，避免残留旧的进度状态。"""
        self.dl_progress.setMaximum(100)
        self.dl_progress.setValue(0)
        self.dl_status.setText("空闲")

    def cancel_download(self):
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.stop()
            self.download_btn.setEnabled(True)
            self.cancel_dl_btn.setEnabled(False)
            self._reset_progress()
            self.toast("已取消下载，正在清理未完成的临时文件...")

    # ---------- 私服 ----------
    def load_servers(self):
        self.server_list.clear()
        for s in self.cfg.get("servers", []):
            self.server_list.addItem("%s  —  %s" % (s.get("name", ""), s.get("address", "")))

    def add_server(self):
        name = self.srv_name.text().strip()
        addr = self.srv_addr.text().strip()
        host, port = parse_server(addr)
        if not host:
            QMessageBox.warning(self, "地址无效", "请输入合法的服务器地址，如 mc.example.com:25565")
            return
        if not name:
            name = host
        servers = list(self.cfg.get("servers", []))
        servers.append({"name": name, "address": host + ":" + str(port)})
        self.set_cfg("servers", servers)
        self.srv_name.clear()
        self.srv_addr.clear()
        self.load_servers()
        self.toast("服务器已添加")

    def remove_server(self):
        row = self.server_list.currentRow()
        if row < 0:
            return
        servers = list(self.cfg.get("servers", []))
        servers.pop(row)
        self.set_cfg("servers", servers)
        self.load_servers()

    def ping_all(self):
        servers = self.cfg.get("servers", [])
        for i, s in enumerate(servers):
            host, port = parse_server(s.get("address", ""))
            if not host:
                continue
            w = PingWorker(host, port, str(i))
            w.result.connect(self.on_ping)
            self.ping_workers.append(w)
            w.start()

    def on_ping(self, idx, value):
        try:
            row = int(idx)
            servers = list(self.cfg.get("servers", []))
            if row >= len(servers):
                return
            delay = ("%d ms" % value) if isinstance(value, int) else "不可达"
            self.server_list.item(row).setText("%s  —  %s  [%s]" %
                (servers[row].get("name"), servers[row].get("address"), delay))
        except Exception:
            pass

    def launch_from_server(self):
        row = self.server_list.currentRow()
        servers = self.cfg.get("servers", [])
        if row < 0 or row >= len(servers):
            QMessageBox.information(self, "提示", "请先选择一个服务器")
            return
        self.server_edit.setText(servers[row].get("address", ""))
        self.goto("home")
        self.toast("已填入服务器地址，点击启动即可直连")

    # ---------- 工具 ----------
    def refresh_tools(self):
        total, avail, load = memory_status()
        mem = int(self.cfg.get("memory", 4))
        self.mem_lbl.setText("物理内存：%s  ·  可用：%s  ·  已分配：%d GB" %
                             (human_size(total * 1048576), human_size(avail * 1048576), mem))
        advice = max(2, min(16, int(total // 1024 * 0.35)))
        self.mem_advice.setText("建议：原版 %d GB / 大型整合包 %d GB。分配过大反而会触发长时间 GC。" %
                                (max(2, advice // 2), advice))
        self.java_lbl.setText("当前 Java：%s" % (self.cfg.get("java_path") or "自动检测 (java.exe)"))

    def on_mem_change(self, v):
        self.set_cfg("memory", v)
        self.refresh_tools()

    def on_gc_change(self):
        self.set_cfg("gc", self.gc_combo.currentData())

    def on_optimize_change(self, s):
        self.set_cfg("optimize", bool(s))

    def clean_memory(self):
        if getattr(self, "_clean_worker", None) and self._clean_worker.isRunning():
            self.toast("内存清理正在进行中", False)
            return
        self.clean_lbl.setText("正在清理...")
        # QThread 必须保持强引用，否则线程运行时对象被回收会导致进程闪退
        self._clean_worker = CleanWorker()
        w = self._clean_worker
        w.status.connect(lambda s: self.clean_lbl.setText(s))
        w.ok.connect(self.on_clean_ok)
        w.fail.connect(lambda s: self.clean_lbl.setText("清理失败：" + s))
        w.finished.connect(lambda: setattr(self, "_clean_worker", None))
        w.start()

    def on_clean_ok(self, before, after):
        self.clean_lbl.setText("清理完成：可用内存 %s → %s（释放 %s）" %
                               (human_size(before * 1048576), human_size(after * 1048576),
                                human_size(max(0, after - before) * 1048576)))
        self.refresh_tools()

    def auto_check_java(self):
        """启动时自动检测 Java；找不到时提示安装或手动指定。"""
        configured = str(self.cfg.get("java_path") or "").strip()
        if configured and os.path.isfile(configured):
            return
        javas = detect_javas()
        if javas:
            path, major = javas[0]
            self.set_cfg("java_path", path)
            self.refresh_tools()
            self.toast("已自动检测到 Java %d" % major, True)
            return
        box = QMessageBox(self)
        box.setWindowTitle("未检测到 Java")
        box.setIcon(QMessageBox.Warning)
        box.setText("未检测到 Java 运行环境。\n\n"
                    "Minecraft 1.21+ 需要 Java 21，26.x 需要 Java 25。\n"
                    "点击“下载 Java 25”可自动安装，或到设置中手动指定 java.exe。")
        dl = box.addButton("下载 Java 25", QMessageBox.AcceptRole)
        manual = box.addButton("手动指定", QMessageBox.ActionRole)
        box.addButton("稍后再说", QMessageBox.RejectRole)
        box.setDefaultButton(dl)
        box.exec()
        if box.clickedButton() is dl:
            self.goto("tools")
            self.install_java()
        elif box.clickedButton() is manual:
            self.goto("settings")

    def check_java(self):
        js = detect_javas()
        if not js:
            msg = "未找到 Java，请在设置中指定 java.exe，或点击「下载并安装 Java 25」。"
            self.java_lbl.setText(msg)
            # 3.2.1：主页快捷工具点击后用户看不到工具页标签，必须弹窗/浮层明确反馈。
            QMessageBox.information(self, tr_text("未检测到 Java", self.cfg.get("language")), msg)
            self.toast(tr_text("未检测到 Java", self.cfg.get("language")), False)
            return
        need = 25 if "26." in self.version_combo.currentText() else 21
        lines = []
        for p, major in js[:6]:
            lines.append("Java %d  ·  %s" % (major, p))
        good = [j for j in js if j[1] >= need]
        lines.append("\n检测到 %d 个 Java；%s" %
                     (len(js), "建议使用上表中 Java %d+ 的版本。" % need if good
                      else "未找到 Java %d+，最新版 %s 将无法启动。" % (need, LATEST_RELEASE)))
        self.java_lbl.setText("\n".join(lines))
        if good and not self.cfg.get("java_path"):
            self.set_cfg("java_path", good[0][0])
        self.toast("检测到 %d 个 Java" % len(js), True)

    def install_java(self):
        if hasattr(self, "_java_worker") and self._java_worker and self._java_worker.isRunning():
            self.toast("Java 正在下载中", False)
            return
        self.java_progress.show()
        self.java_progress.setValue(0)
        self._java_worker = JavaDownloadWorker(self.cfg.get("java_dir") or DEFAULT_JAVA_DIR)
        self._java_worker.status.connect(lambda s: (self.java_lbl.setText(s), self.toast(s)))
        self._java_worker.progress.connect(self.on_java_progress)
        self._java_worker.ok.connect(self.on_java_ok)
        self._java_worker.fail.connect(self.on_java_fail)
        self._java_worker.start()

    def on_java_progress(self, done, total):
        self.java_progress.setMaximum(max(1, total))
        self.java_progress.setValue(done)
        self.java_lbl.setText("正在下载 Java 25：%s / %s" % (human_size(done), human_size(total)))

    def on_java_ok(self, path):
        self.java_progress.hide()
        self.set_cfg("java_path", path)
        self.java_lbl.setText("Java 25 已安装：%s" % path)
        self.toast("Java 25 安装完成", True)

    def on_java_fail(self, msg):
        self.java_progress.hide()
        self.java_lbl.setText("安装失败：" + msg)
        QMessageBox.warning(self, "Java 安装失败", msg)

    def clean_game_logs(self):
        root = self.cfg["game_dir"]
        targets = []
        for dname in ("crash-reports", "logs", "launcher-logs"):
            d = os.path.join(root, dname)
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                p = os.path.join(d, fn)
                if os.path.isfile(p) and time.time() - os.path.getmtime(p) > 2 * 86400:
                    targets.append(p)
        if not targets:
            QMessageBox.information(self, "清理完成", "没有超过 2 天的日志或崩溃报告。")
            return
        size = sum(os.path.getsize(p) for p in targets)
        if QMessageBox.question(self, "确认清理",
                "将移除 %d 个日志文件（共 %s），仅针对启动器自己的游戏目录：\n%s\n继续吗？" %
                (len(targets), human_size(size), "\n".join(targets[:8]) + ("\n..." if len(targets) > 8 else "")),
                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        removed = 0
        for p in targets:
            try:
                os.remove(p)
                removed += 1
            except Exception:
                pass
        QMessageBox.information(self, "清理完成", "已移除 %d 个文件，释放 %s。" %
                                (removed, human_size(size)))

    def export_script(self):
        a = self.current_account()
        if not a:
            box = QMessageBox(self)
            box.setWindowTitle("提示")
            box.setIcon(QMessageBox.Information)
            box.setText(tr_text("请先登录账号", self.cfg.get("language")))
            box.setStyleSheet(messagebox_qss())
            box.addButton(QMessageBox.Ok)
            box.exec()
            return
        try:
            cmd, _ = build_command(self.cfg, a, self.version_combo.currentText(), self.server_edit.text())
            path, _ = QFileDialog.getSaveFileName(self, "保存启动脚本", os.path.join(BASE, "start-game.bat"),
                                                  "批处理文件 (*.bat)")
            if path:
                with open(path, "w", encoding="gbk", errors="ignore") as f:
                    f.write("@echo off\ncd /d \"%s\"\n" % self.cfg["game_dir"])
                    f.write(" ".join('"%s"' % x if " " in x else x for x in cmd) + "\npause\n")
                self.toast("启动脚本已导出")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    def open_game_dir(self):
        # 3.2.1：目录不存在时 QDesktopServices.openUrl 会静默失败，
        # 用户在主页/实用工具点击后没有任何反馈，这里补明确提示。
        path = self.cfg.get("game_dir") or DEFAULT_GAME_DIR
        if not os.path.isdir(path):
            msg = ("当前游戏目录尚不存在：\n%s\n\n"
                   "请先到「版本下载」安装一个版本，或在「设置」中选择已有 .minecraft 目录。" % path)
            QMessageBox.information(self, tr_text("游戏目录不存在", self.cfg.get("language")), msg)
            self.toast(tr_text("游戏目录不存在", self.cfg.get("language")), False)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.toast(tr_text("已打开游戏目录", self.cfg.get("language")), True)

    def import_game_dir(self):
        """把已有的 .minecraft 内容合并导入共享目录，避免重复下载。"""
        src = QFileDialog.getExistingDirectory(self, "选择已有的 .minecraft 文件夹")
        if not src:
            return
        target = self.cfg.get("game_dir") or DEFAULT_GAME_DIR
        if same_path(src, target):
            self.toast("该目录已是当前游戏目录，无需导入", True)
            return
        if not os.path.isdir(src):
            return
        n = merge_copy(src, target)
        if QMessageBox.question(self, "导入完成",
                                "已导入 %d 个文件到：\n%s\n\n是否把此目录设为当前游戏目录？" % (n, target)) == QMessageBox.Yes:
            self.set_cfg("game_dir", target)
        self.load_versions_local()
        self.load_servers()
        self.refresh_hero()
        self.toast("已导入 %d 个文件，已有文件自动跳过" % n, True)

    def import_java(self):
        """把已有的 java.exe 所在 JDK 整个复制/导入共享 Java 目录。"""
        p, _ = QFileDialog.getOpenFileName(self, "选择已有的 java.exe",
                                           filter="java.exe (java.exe);;所有文件 (*.*)")
        if not p or not os.path.isfile(p):
            return
        jdk = os.path.dirname(os.path.dirname(os.path.abspath(p)))
        root = self.cfg.get("java_dir") or DEFAULT_JAVA_DIR
        dest = os.path.join(root, os.path.basename(jdk))
        java_exe = p
        if not same_path(jdk, dest):
            n = merge_copy(jdk, dest)
            java_exe = os.path.join(dest, "bin", "java.exe")
            if not os.path.isfile(java_exe):
                self.toast("导入失败：目标目录未找到 java.exe", False)
                return
            self.toast("已导入 %d 个 Java 文件" % n, True)
        self.set_cfg("java_path", java_exe)
        self.refresh_tools()

    def on_theme_change(self):
        val = self.theme_combo.currentData()
        if val == "__custom__":
            self.open_theme_editor()
            # 用户取消编辑时恢复到之前的主题
            prev = self.cfg.get("theme", "浅色 · 默认")
            idx = self.theme_combo.findData(prev)
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(max(0, idx))
            self.theme_combo.blockSignals(False)
            return
        self.set_cfg("theme", val)
        self.cfg = load_cfg()
        THEME.clear()
        THEME.update(palette_from_cfg(self.cfg))
        self.apply_theme()

    def open_theme_editor(self):
        """2.5.0 自定义配色：颜色版逐项调整 + 预设，实时预览。"""
        dlg = ThemeEditorDialog(self, self.cfg)
        if dlg.exec() == QDialog.Accepted:
            self.cfg = load_cfg()
            THEME.clear()
            THEME.update(palette_from_cfg(self.cfg))
            self.apply_theme()
            if hasattr(self, "theme_combo"):
                idx = self.theme_combo.findData("custom")
                if idx < 0:
                    self.theme_combo.addItem("自定义配色", "custom")
                    idx = self.theme_combo.findData("custom")
                self.theme_combo.blockSignals(True)
                self.theme_combo.setCurrentIndex(idx)
                self.theme_combo.blockSignals(False)
            self.toast("自定义配色已保存")

    def apply_live_theme(self, colors, dark=False):
        """主题编辑器实时预览用。"""
        THEME.clear()
        base = dict(DARK if dark else LIGHT)
        base.update({k: v for k, v in colors.items() if k in COLOR_KEYS})
        THEME.update(base)
        self.apply_theme()

    def reset_settings(self):
        if QMessageBox.question(self, "恢复默认", "确定恢复所有设置为默认值吗？账号与游戏文件不会被删除。") == QMessageBox.Yes:
            save_json(CFG_PATH, DEFAULT_CFG)
            self.cfg = load_cfg()
            QMessageBox.information(self, "完成", "设置已恢复。部分选项需要重启启动器后生效。")

    # ---------- 启动游戏 ----------
    def launch_game(self):
        a = self.current_account()
        if not a:
            QMessageBox.information(self, "尚未登录", "请先进行微软正版登录或离线登录。")
            return
        vid = self.version_combo.currentText()
        if not vid or vid.startswith("（"):
            QMessageBox.information(self, "尚未安装版本", "请先到「版本下载」页面安装一个游戏版本。")
            self.goto("download")
            return
        host, port = parse_server(self.server_edit.text())
        if self.server_edit.text().strip() and not host:
            QMessageBox.warning(self, "地址无效", "私服地址格式不正确，请检查后重试。")
            return
        self.set_cfg("last_version", vid)
        self.launch_btn.setEnabled(False)
        self.launch_btn.setText("正在准备启动...")
        self.toast("正在准备启动...")
        self.begin_launch_overlay()
        self.launch_overlay.append("准备启动 %s" % vid)
        self._prelaunch(vid, a)

    def begin_launch_overlay(self):
        """3.0.0：程序内启动窗口 + 内容层虚化；3.0.2 记录起始时间保证停留 5 秒。"""
        if not hasattr(self, "launch_overlay"):
            return
        self._position_overlays()
        self.launch_overlay.log.setPlainText("")
        # 3.1.2：抓取当前界面的静态快照再虚化。旧方案直接给实时 content 挂
        # QGraphicsBlurEffect，鼠标悬停使子控件重绘时，对应区域会绕过父级效果而失去模糊。
        try:
            pix = self.shell.grab()
            bg = getattr(self, "blur_bg", None)
            if bg is None:
                bg = QLabel(self.shell)
                bg.setObjectName("blurBackground")
                self.blur_bg = bg
            bg.setGeometry(self.shell.rect())
            bg.setPixmap(pix)
            blur = QGraphicsBlurEffect(bg)
            blur.setBlurRadius(9)
            bg.setGraphicsEffect(blur)
            # 3.1.5：屏蔽虚化底图的鼠标事件，让它只做背景，绝不参与交互
            bg.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            bg.raise_()
            bg.show()
        except Exception:
            pass
        # 3.1.5 核心修复：隐藏实时内容层。旧方案只叠一张静态虚化快照，
        # 但 content 仍是活动控件树，鼠标点击会落到原来的按钮上并触发局部重绘，
        # 该重绘直接画在虚化快照之上，表现为「点哪里哪里虚化取消」。
        # 隐藏 content 后点击只会落到吞事件的覆盖层，从根上杜绝局部重绘。
        try:
            self.content.hide()
            # content 隐藏会触发布局重算，重新定位确保虚化底图/覆盖层铺满 shell
            self._position_overlays()
        except Exception:
            pass
        self.launch_overlay.show_overlay()
        self.launch_overlay.raise_()
        self._launch_overlay_start = time.monotonic()

    def _restore_launch_content(self):
        """3.1.5：统一恢复启动等待期间被隐藏的内容层与虚化快照。"""
        try:
            bg = getattr(self, "blur_bg", None)
            if bg is not None:
                bg.hide()
                bg.setGraphicsEffect(None)
                bg.clear()
            # 兼容旧状态：若实时内容层曾挂上模糊效果，这里一并清除
            self.content.setGraphicsEffect(None)
        except Exception:
            pass
        try:
            self.content.show()
            self._position_overlays()
        except Exception:
            pass

    def end_launch_overlay(self, delay=0):
        def hide():
            if hasattr(self, "launch_overlay"):
                self.launch_overlay.hide_overlay()
            self._restore_launch_content()
        # 3.0.7：无论启动成功或失败，游戏启动纯文字等待至少停留 5 秒
        elapsed_ms = int((time.monotonic() - getattr(self, "_launch_overlay_start", time.monotonic())) * 1000)
        wait_ms = max(int(delay or 0), LAUNCH_MIN_MS - elapsed_ms)
        if wait_ms > 0:
            QTimer.singleShot(wait_ms, hide)
        else:
            hide()

    def _prelaunch(self, vid, a):
        def done(token_info=None, err=None):
            if err:
                self.launch_btn.setEnabled(True)
                self.launch_btn.setText("启 动 游 戏")
                self.launch_overlay.append("启动失败：" + str(err))
                self.end_launch_overlay(1200)
                QMessageBox.warning(self, "启动失败", err)
                return
            acc = dict(a)
            if token_info:
                acc.update(token_info)
                if token_info.get("refresh"):
                    for i, x in enumerate(self.accounts):
                        if x.get("id") == a.get("id"):
                            self.accounts[i]["refresh"] = dpapi_protect(token_info["refresh"].encode())
                    save_accounts(self.accounts)
            self.launch_overlay.append("正在验证游戏文件")
            try:
                # 每次启动都重建原生库目录，兼容旧版本下载留下的旧布局。
                extract_natives(self.cfg["game_dir"], vid,
                                load_version_json(self.cfg["game_dir"], vid))
            except Exception as e:
                self.launch_overlay.append("原生库检查：" + str(e))
            try:
                cmd, d = build_command(self.cfg, acc, vid, self.server_edit.text())
                self.launch_overlay.append("正在启动 Java")
            except Exception as e:
                done(err=str(e))
                return
            if not os.path.isfile(cmd[0]) and cmd[0] != "java.exe":
                done(err="找不到 Java：%s\n请在设置中指定正确的 java.exe。" % cmd[0])
                return
            need = d.get("javaVersion", {}).get("majorVersion", 8)
            major = self.java_major(cmd[0])
            if need >= 21 and major and major < need:
                r = QMessageBox.question(self, "Java 版本过低",
                    "版本 %s 需要 Java %d，当前 Java 为 %d。仍要尝试启动吗？" % (vid, need, major),
                    QMessageBox.Yes | QMessageBox.No)
                if r != QMessageBox.Yes:
                    self.launch_btn.setEnabled(True)
                    self.launch_btn.setText("启 动 游 戏")
                    self.launch_overlay.append("已取消启动")
                    self.end_launch_overlay(600)
                    return
            self.do_start(cmd, d, acc, vid)
        if a.get("type") == "microsoft" and a.get("refresh"):
            w = AuthWorker("refresh", client_id=str(a.get("client_id") or self.cfg.get("client_id") or DEFAULT_CLIENT_ID),
                           refresh=dpapi_unprotect(a["refresh"]).decode("utf-8", "ignore"))
            def ok(res):
                done(token_info=res)
            w.ok.connect(ok)
            w.fail.connect(lambda msg: done(err=msg))
            w.start()
            self.auth_worker = w
        else:
            done()

    def java_major(self, exe):
        try:
            r = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=6,
                               creationflags=0x08000000)
            m = re.search(r'version\s+"?(\d+)', (r.stderr or r.stdout or ""))
            return int(m.group(1)) if m else 0
        except Exception:
            return 0

    def do_start(self, cmd, d, acc, vid):
        from PySide6.QtCore import QProcess
        self.proc = QProcess(self)
        self.proc.setProgram(cmd[0])
        self.proc.setArguments(cmd[1:])
        self.proc.setWorkingDirectory(self.cfg["game_dir"])
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyRead.connect(self.on_game_output)
        self.proc.finished.connect(lambda code, status: self.on_game_exit(code, status, vid))
        self.proc.errorOccurred.connect(lambda err: self.on_game_error(err))
        ensure_dir(os.path.join(LOG_DIR, "game"))
        line = ui_log("启动 %s (%s)" % (vid, acc["name"]))
        self.game_log.appendPlainText(line)
        self.launch_overlay.append("启动 %s (%s)" % (vid, acc["name"]))
        self.proc.start()
        if not self.proc.waitForStarted(8000):
            self.on_game_error(self.proc.error())
            return
        try:
            pid = self.proc.processId()
            if pid:
                prio = {"normal": 0x00000020, "above": 0x00008000, "high": 0x00000080}.get(
                    self.cfg.get("priority", "normal"), 0x00000020)
                h = ctypes.windll.kernel32.OpenProcess(0x0200, False, pid)
                if h:
                    ctypes.windll.kernel32.SetPriorityClass(h, prio)
                    ctypes.windll.kernel32.CloseHandle(h)
        except Exception:
            pass
        self.start_time = time.time()
        self.launch_btn.setEnabled(True)
        self.launch_btn.setText("启 动 游 戏")
        self.launch_overlay.append("游戏已启动")
        self.end_launch_overlay(2200)
        self.toast("游戏已启动", True)
        if self.cfg.get("minimize_on_game_start", False):
            QTimer.singleShot(900, self.hide_to_tray)

    def on_game_output(self):
        try:
            data = bytes(self.proc.readAll()).decode("utf-8", "ignore")
            text = "".join(ch for ch in data if ch == "\n" or ch == "\r" or ord(ch) >= 32)
            self.game_log.appendPlainText(text.rstrip())
            with open(os.path.join(LOG_DIR, "game", "latest.log"), "a", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass

    def on_game_error(self, err):
        self.launch_btn.setEnabled(True)
        self.launch_btn.setText("启 动 游 戏")
        self.toast("启动失败: %s" % err, False)
        text = ui_log("启动失败：%s" % err)
        self.game_log.appendPlainText(text)
        self.launch_overlay.append("启动失败：" + str(err))
        self.end_launch_overlay(1200)

    def on_game_exit(self, code, status, vid):
        dur = int(time.time() - self.start_time)
        self.game_log.appendPlainText(ui_log("游戏已退出（代码 %s，时长 %d 秒）" % (code, dur)))
        self.toast("游戏已退出", True)
        self.refresh_hero()

    def refresh_hero(self):
        total, avail, load = memory_status()
        a = self.current_account()
        vid = self.version_combo.currentText() if hasattr(self, "version_combo") else "-"
        self.hero_stat.setText("账号：%s   ·   版本：%s   ·   内存占用：%d%%" %
                               (a["name"] if a else "未登录", vid, load))

    # ---------- Minecraft 新闻（3.0.1：横向滑动轮播） ----------
    def load_news(self):
        if LITE or not hasattr(self, "news_title"):
            return
        self._news_items = news_fallback()
        self._news_idx = 0
        # 3.0.1 修复：轮播定时器只建一次，避免刷新时反复 new QTimer 叠加导致卡顿
        if not hasattr(self, "_news_timer") or self._news_timer is None:
            self._news_timer = QTimer(self)
            self._news_timer.setInterval(3000)
            self._news_timer.timeout.connect(self.news_next)
        self.watch_online("news", self.load_news)
        old_worker = getattr(self, "_news_worker", None)
        if old_worker is not None and old_worker.isRunning():
            old_worker.stop() if hasattr(old_worker, "stop") else old_worker.terminate()
        self._news_worker = NewsWorker(self)
        self._news_worker.result.connect(self.on_news)
        self._news_worker.finished.connect(lambda: self.finish_online("news"))
        self._news_worker.start()
        self._news_timer.start()
        self.show_news(animate=False)

    def on_news(self, items):
        if items:
            self._news_items = items
            self._news_idx = 0
            self.show_news(animate=False)

    def _news_label_geometry(self):
        w = max(1, self.news_view.width())
        h = max(1, self.news_view.height())
        self.news_title.setGeometry(0, 0, w, h)
        self.news_slide.setGeometry(0, 0, w, h)

    def _news_apply(self, label, item):
        title = item.get("title", "")
        label.setText("• " + title)
        # 3.2.1：超长标题即使两行仍可能省略，鼠标悬停可看完整标题与链接。
        label.setToolTip("%s\n%s" % (title, item.get("url", "")))

    def show_news(self, animate=True, direction=1):
        items = getattr(self, "_news_items", [])
        if not items or not hasattr(self, "news_title"):
            return
        idx = getattr(self, "_news_idx", 0) % len(items)
        item = items[idx]
        self.news_progress.setText("%d / %d" % (idx + 1, len(items)))
        if hasattr(self, "news_image"):
            pix = QPixmap(item.get("image_path") or "")
            if pix.isNull():
                pix = app_icon().pixmap(280, 118)
            if not pix.isNull():
                self.news_image.setPixmap(pix.scaled(280, 118, Qt.KeepAspectRatio,
                                                    Qt.SmoothTransformation))
        if not animate or not hasattr(self, "news_slide"):
            self.news_slide.hide()
            self._news_label_geometry()
            self._news_apply(self.news_title, item)
            return
        # 4.0.0：横向滑动动画对象复用——此前每 3 秒 new 两个动画 + 一个 group，
        # 长期运行持续分配对象抬高内存；现在只创建一次，之后仅更新起止值。
        w = max(1, self.news_view.width())
        h = max(1, self.news_view.height())
        self.news_title.setGeometry(0, 0, w, h)
        self.news_slide.setGeometry(0, 0, w, h)
        self._news_apply(self.news_slide, item)
        off = w if direction > 0 else -w
        self.news_title.move(0, 0)
        self.news_slide.move(off, 0)
        self.news_slide.show()
        self.news_slide.raise_()
        group = getattr(self, "_news_anim", None)
        if group is None:
            a_old = QPropertyAnimation(self.news_title, b"pos", self)
            a_old.setDuration(460)
            a_old.setEasingCurve(QEasingCurve.InOutCubic)
            a_new = QPropertyAnimation(self.news_slide, b"pos", self)
            a_new.setDuration(460)
            a_new.setEasingCurve(QEasingCurve.InOutCubic)
            group = QParallelAnimationGroup(self)
            group.addAnimation(a_old)
            group.addAnimation(a_new)

            def done():
                self.news_title.setText(self.news_slide.text())
                self.news_title.setToolTip(self.news_slide.toolTip())
                self.news_title.move(0, 0)
                self.news_slide.hide()
                self.news_slide.move(max(1, self.news_view.width()), 0)

            group.finished.connect(done)
            self._news_anim = group
        else:
            group.stop()
            a_old, a_new = group.animationAt(0), group.animationAt(1)
        a_old.setStartValue(QPoint(0, 0))
        a_old.setEndValue(QPoint(-off, 0))
        a_new.setStartValue(QPoint(off, 0))
        a_new.setEndValue(QPoint(0, 0))
        group.start()

    def news_next(self):
        items = getattr(self, "_news_items", [])
        if not items:
            return
        self._news_idx = (getattr(self, "_news_idx", 0) + 1) % len(items)
        self.show_news(animate=True, direction=1)

    def news_prev(self):
        items = getattr(self, "_news_items", [])
        if not items:
            return
        self._news_idx = (getattr(self, "_news_idx", 0) - 1) % len(items)
        self.show_news(animate=True, direction=-1)

    def news_open(self):
        items = getattr(self, "_news_items", [])
        if not items:
            return
        url = items[getattr(self, "_news_idx", 0) % len(items)].get("url", "")
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def refresh_versions(self):
        self.load_versions_local()
        self.load_manifest(True)
        self.toast("版本列表已刷新", True)


def acquire_single_instance():
    """3.0.0：同进程抑制；若已有实例在托盘，则唤醒它而不是再开窗口。"""
    if os.name != "nt":
        return True, None
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        name = "NovaMC.SingleInstance." + VER
        # 3.2.2：CreateMutexW 成功时不一定重置 LastError，残留的 183 会把
        # 首次启动误判为重复运行并直接退出；调用前显式清零。
        ctypes.set_last_error(0)
        mutex = k32.CreateMutexW(None, False, name)
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            if not signal_show_event():
                try:
                    ctypes.windll.user32.MessageBoxW(
                        None, u"NovaMC 已经在运行，请不要重复打开多个窗口。",
                        u"NovaMC 提示", 0x40)
                except Exception:
                    pass
            return False, None
        return True, mutex
    except Exception:
        return True, None


def _enable_hires_timer():
    """3.3.1：把 Windows 定时器精度提到 1ms，让 8ms 滚动帧稳定触发。"""
    try:
        if os.name == "nt":
            ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass


def main():
    global APP, LATEST_RELEASE, FONT_SCALE, KINETIC_SCROLL
    _enable_hires_timer()
    ok, mutex = acquire_single_instance()
    if not ok:
        return 0
    os.makedirs(BASE, exist_ok=True)
    # 3.2.0：load_cfg 此时已定义，刷新用户字体倍率（模块顶部只能拿到默认值）
    FONT_SCALE = load_font_scale()
    log_line("启动 NovaMC %s" % VER)
    log_line("UI 缩放 %.2f · 字体倍率 %.2f" % (UI_SCALE, FONT_SCALE))
    # 让 Windows 任务栏使用独立的应用 ID 与图标，而不是 Qt 默认图标
    try:
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID(
            (u"NovaMC.Launcher.Lite." if LITE else u"NovaMC.Launcher.") + VER)
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setApplicationVersion(VER)
    app.setOrganizationName("mzhzyx")
    # 4.0.0：统一全局字体（含 placeholder / 英文数字），消除中英混排字体回退导致的参差不齐
    _ui_font = QFont("Microsoft YaHei UI", fpt(10), QFont.Normal)
    _ui_font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(_ui_font)
    # 3.3.0：全局弹簧惯性滚动，先加速后减速且不回弹
    KINETIC_SCROLL = KineticScroll(app)
    icon = app_icon()
    app.setWindowIcon(icon)
    # pyi_splash 由 PyInstaller 引导程序在解压前显示；源码运行时用 Qt 启动图代替
    qt_splash = None
    if pyi_splash is None:
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        sp = os.path.join(base_dir, "splash_lite.png" if LITE else "splash.png")
        if not os.path.isfile(sp):
            sp = os.path.join(base_dir, "splash.png")
        if os.path.isfile(sp):
            qt_splash = QSplashScreen(QPixmap(sp), Qt.WindowStaysOnTopHint)
            qt_splash.show()
            app.processEvents()
    w = MainWindow()
    w._defer_init = False
    w.setWindowIcon(icon)
    w.show()

    def finish_splash():
        log_line("启动画面已关闭")
        if pyi_splash is not None:
            try:
                pyi_splash.close()
            except Exception:
                pass
        if qt_splash is not None:
            qt_splash.finish(w)

    # 必须在首启弹窗（late_init 的模态对话框）之前关闭，否则启动图会盖住它们
    finish_splash()
    app.processEvents()
    QTimer.singleShot(120, w.late_init)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
