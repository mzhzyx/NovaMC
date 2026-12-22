# -*- coding: utf-8 -*-
"""NovaMC Lite 3.3.1 - 极限压缩版启动器（tkinter 单文件）。

保留核心：正版/离线登录、版本下载、版本启动、自动中文、共享目录、首次启动声明、单实例抑制。
精简：新闻、主题颜色版、壁纸液态玻璃外观、整蛊、私服管理、内存工具与大量 Qt 模块。
"""
import os
import re
import sys
import json
import time
import uuid
import ctypes
import hashlib
import base64
import shutil
import socket
import platform
import math
import threading
import subprocess
import zipfile
import datetime
import webbrowser
import queue
from urllib.parse import urlencode, urlparse

import requests

try:
    import pyi_splash  # PyInstaller 启动画面，主窗口出现后必须显式关闭
except Exception:
    pyi_splash = None

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext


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

# 3.2.2：用户可调字体倍率（默认 1.59，较 3.2.0 放大 50%），范围 0.85~2.00。
# load_json 此时尚未定义，main() 启动时会从配置刷新 FONT_SCALE。
FONT_MIN, FONT_MAX, FONT_DEFAULT = 0.85, 2.00, 1.59
FONT_SCALE = FONT_DEFAULT


def scaled_font(size, weight=None, family="Microsoft YaHei UI"):
    """3.1.3/3.2.0：字号按屏幕缩放 × 用户字体倍率，最低 7 号保证中文可读。"""
    s = max(7, int(round(size * UI_SCALE * FONT_SCALE)))
    return (family, s, weight) if weight else (family, s)


def scaled_px(value):
    return max(1, int(round(value * UI_SCALE)))


def scaled_wh(w, h):
    return "%dx%d" % (max(320, scaled_px(w)), max(200, scaled_px(h)))


# 3.3.1：Lite 全局滚动弹簧。所有滚动控件共用一个 8ms ticker，
# 连续滚轮只累加目标位置；速度从 0 增大再衰减，且显式禁止越过目标（不回弹）。
_KINETIC_STATES = {}
_KINETIC_JOB = None
# 3.3.1：8ms ticker + 更柔和弹簧，约 22 帧到位，避免低帧率的大步跳跃
_KINETIC_K = 0.006
_KINETIC_DAMP = 0.985


def _kinetic_tick():
    global _KINETIC_JOB
    finished = []
    for widget, st in list(_KINETIC_STATES.items()):
        try:
            if not widget.winfo_exists():
                finished.append(widget)
                continue
            top, bottom = widget.yview()
        except Exception:
            finished.append(widget)
            continue
        lo = 0.0
        hi = max(lo, 1.0 - (bottom - top))
        if hi <= lo:
            finished.append(widget)
            continue
        target = max(lo, min(hi, st["target"]))
        vel = (st["vel"] + (target - top) * _KINETIC_K) * _KINETIC_DAMP
        nxt = top + vel
        if (vel > 0 and nxt > target) or (vel < 0 and nxt < target):
            nxt, vel = target, 0.0
        if nxt <= lo:
            nxt, vel, target = lo, 0.0, lo
        elif nxt >= hi:
            nxt, vel, target = hi, 0.0, hi
        st["vel"] = vel
        st["target"] = target
        try:
            widget.yview("moveto", nxt)
        except Exception:
            finished.append(widget)
            continue
        if abs(target - nxt) < 0.0008 and abs(vel) < 0.0008:
            finished.append(widget)
    for widget in finished:
        _KINETIC_STATES.pop(widget, None)
    if _KINETIC_STATES:
        anchor = next(iter(_KINETIC_STATES))
        try:
            _KINETIC_JOB = anchor.after(8, _kinetic_tick)
        except Exception:
            _KINETIC_JOB = None
            _KINETIC_STATES.clear()
    else:
        _KINETIC_JOB = None


def bind_kinetic_scroll(widget, step=0.12):
    """3.3.0：tkinter 惯性滚动，先加速后减速、连续滚动累加、到边界不回弹。"""
    global _KINETIC_JOB

    def push(delta):
        global _KINETIC_JOB
        try:
            top, bottom = widget.yview()
        except Exception:
            return
        maximum = max(0.0, 1.0 - (bottom - top))
        if maximum <= 0:
            return
        st = _KINETIC_STATES.get(widget)
        base = st["target"] if st is not None else top
        amount = step * (abs(delta) / 120.0)
        target = max(0.0, min(maximum, base - amount if delta > 0 else base + amount))
        if st is None:
            _KINETIC_STATES[widget] = {"target": target, "vel": 0.0}
        else:
            st["target"] = target
        if _KINETIC_JOB is None:
            try:
                _KINETIC_JOB = widget.after(8, _kinetic_tick)
            except Exception:
                _KINETIC_STATES.pop(widget, None)

    def on_wheel(event):
        delta = getattr(event, "delta", 0)
        if not delta:
            return
        push(delta)
        return "break"

    def on_button4(event):
        push(-120)
        return "break"

    def on_button5(event):
        push(120)
        return "break"

    widget.bind("<MouseWheel>", on_wheel, add="+")
    widget.bind("<Button-4>", on_button4, add="+")
    widget.bind("<Button-5>", on_button5, add="+")
    return widget


def configure_tk_fonts(root):
    """3.1.3：缩放 ttk 默认命名字体；4.0.0：统一字体家族，消除中英混排字体回退导致的参差不齐。"""
    for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont",
                 "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont"):
        try:
            f = tk.font.nametofont(name)
            size = int(f.cget("size"))
            # TkFixedFont 保持等宽字体（日志/代码区）；其余统一为中文 UI 字体
            family = f.cget("family")
            if name != "TkFixedFont" and family not in ("Microsoft YaHei UI", "Microsoft YaHei"):
                f.configure(family="Microsoft YaHei UI")
            if size > 0:
                f.configure(size=max(7, int(round(size * UI_SCALE))))
        except Exception:
            pass


VER = "4.0.0"
# 4.0.0 BETA：显示用版本标签（VER 保持纯数字以便版本比较）
VER_LABEL = "4.0.0 BETA3"
APP = "NovaMC Lite"
# 3.0.7：启动页纯文字等待至少停留 3 秒，游戏启动纯文字等待至少停留 5 秒
STARTUP_MIN_MS = 3000
LAUNCH_MIN_MS = 5000
LATEST_RELEASE = "26.3"
BASE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NovaMC")
SHARED = os.path.join(BASE, "SharedData")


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

# 3.2.0：支持方式改为爱发电（微信不支持识别截图收款码）
AIFADIAN_URL = "https://ifdian.net/a/mzhzyx"
# 4.0.0：更新源改为蓝奏云（免登录浏览器直下，匿名可读分享文件夹）。
# LANZOU_URL / LANZOU_PWD 由设置页配置；留空则不检查更新。
LANZOU_URL = "https://mzhzyx.lanzout.com/b01jtmfx3e"
LANZOU_PWD = "crsb"
LANZOU_FULL_URL = "https://mzhzyx.lanzout.com/ij9TW4jasnni"
LANZOU_LITE_URL = "https://mzhzyx.lanzout.com/iJ6cT4jasnrc"

def resource_path(name):
    """兼容源码运行与 PyInstaller onefile 的资源定位。"""

    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, name)
    return p if os.path.isfile(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def lanzou_check_worker(url, pwd, queue_obj, timeout=12):
    """4.0.0：Lite 后台匿名检查蓝奏云分享文件夹更新。"""
    try:
        queue_obj.put(("lanzou_update", fetch_lanzou_update(url, pwd, timeout)))
    except Exception as e:
        log_line("lanzou check: " + str(e))
        queue_obj.put(("lanzou_update", {"mtime": 0, "version": "", "notes": "", "url": "", "error": str(e)}))


DEFAULT_CFG = {
    "game_dir": os.path.join(SHARED, ".minecraft"),
    "java_dir": os.path.join(SHARED, "runtime"),
    "java_path": "",
    "memory": 4,
    "min_memory": 2,
    "download_source": "official",
    "fullscreen": False,
    "force_chinese": True,
    "version_isolation": True,
    "last_account": "",
    "last_version": "",
    "about_shown_v240": False,
    "disclaimer_accepted_v240": False,
    "launch_count": 0,
    # 4.0.0：蓝奏云更新源（免登录直下），留空则不检查更新
    "lanzou_url": "", "lanzou_pwd": "", "lanzou_notified": "",
    "font_scale": 1.59,  # 3.2.2：用户可调界面字体倍率（较 3.2.0 放大 50%）
    "font_scale_v2": True,  # 3.2.2：旧配置一次性放大迁移标记
}
CFG_PATH = os.path.join(BASE, "config.json")
ACC_PATH = os.path.join(BASE, "accounts.json")
MANIFEST_PATH = os.path.join(BASE, "manifest.json")
LOG_DIR = os.path.join(BASE, "logs")
OFFICIAL_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
MIRROR_MANIFEST = "https://bmclapi2.bangbang93.com/mc/game/version_manifest_v2.json"
CLIENT_ID = "4a07b708-b86d-4365-a55f-f4f23ecb85ab"
AUTH_SCOPE = "XboxLive.signin offline_access openid profile email"
STALL_SECONDS = 30

ABOUT_TEXT = """NovaMC 3.x系列 · Lite 精简版
Product By mzhzyx
QQ群1131970789
QQ 2807043960
VX mzhzyx_p
Email zyx7263@qq.com"""

DISCLAIMER_TEXT = """适用对象：NovaMC（以下简称"本启动器"）及其下载、更新功能。

一、项目性质
本启动器是由 mzhzyx 独立开发的第三方 Minecraft 启动工具，与 Mojang Studios、Microsoft Corporation、Minecraft 官方及任何关联方均无隶属、授权、赞助或背书关系。"Minecraft" 及相关商标、标识归其各自权利人所有。

二、版权与正版立场
本启动器不内置、不捆绑、不分发任何 Minecraft 游戏本体或受版权保护的官方素材；不提供、不鼓励任何绕过官方账号验证、正版校验或授权机制的功能。用户需自行持有合法有效的 Microsoft / Minecraft 账号，并遵守《Minecraft 最终用户许可协议》（EULA）。

三、下载功能说明（核心条款）
本启动器的下载功能仅提供资源索引与链接引导，不在本启动器服务器或本地存储、托管、上传、镜像或改写所下载的文件；实际文件由第三方源站提供，并受该源站自身的服务条款与版权声明约束。下载列表中可能出现的整合包、模组、资源包、地图等内容，其著作权、许可范围与合法性由原作者及发布者自行负责。用户不得利用本启动器下载、传播侵犯他人知识产权的内容，或从事违反所在地区法律法规的行为。因第三方源站关停、链接失效、内容下架、版权方投诉、网络或政策原因导致某项资源不可下载，属正常情况，本启动器不承担由此产生的任何责任。

四、用户责任
用户应自行判断所下载内容的安全性、完整性与合法性，自行承担使用风险；建议下载前进行病毒查杀，并提前备份存档与配置文件。因用户使用、修改或传播第三方内容而产生的任何纠纷、损失或法律责任，由用户自行承担。

五、责任限制
本启动器按"现状"提供，不作任何明示或默示的保证。在法律允许的最大范围内，作者不对因使用或无法使用本启动器及其下载功能而产生的任何直接、间接、偶然、特殊或后果性损失（包括但不限于数据丢失、设备损坏、账号被封禁等）承担责任。

六、侵权投诉与联系
若您认为本启动器索引或链接的第三方内容侵犯了您的合法权益，请通过zyx7263@qq.com提交包含以下信息的投诉：权属证明、涉嫌侵权内容的具体名称与链接、您的联系方式。我们在核实后将第一时间移除相关索引或链接。

七、其他
本免责声明可由作者适时更新，更新后在本启动器内或项目页面公布即生效。若您不同意本声明，请停止使用本启动器。"""


def log_line(text):
    """3.0.0：统一精简格式为 [时.分.秒]操作。"""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "launcher_lite.log"), "a", encoding="utf-8") as f:
            f.write("[%s]%s\n" % (datetime.datetime.now().strftime("%H.%M.%S"), text))
    except Exception:
        pass


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


def save_json(path, data):
    try:
        ensure_dir(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log_line("save_json %s: %s" % (path, e))


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(default, dict) and isinstance(data, dict):
            out = dict(default)
            out.update(data)
            return out
        return data
    except Exception:
        return default


def release_major(version_id):
    m = re.match(r"^(\d+(?:\.\d+)*)", str(version_id or "").strip())
    return m.group(1) if m else str(version_id or "").strip()


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(s)).strip().rstrip(".")


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return "%d B" % int(n) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024
    return "%.1f GB" % n


def sha1_file(path, block=1024 * 1024):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def is_arm():
    return platform.machine().lower() in ("arm64", "aarch64")


def os_arch():
    return "arm64" if is_arm() else "x86_64"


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








def extract_version_notes(text, version=None):
    """3.3.3：网盘更新日志 txt 与 CHANGELOG 内容相同，按时间正序、每版一节。
    只返回指定版本那一节的正文；version=None 取最新一节（末尾）。找不到返回 None。
    兼容两种标题：纯文本「3.3.3（2026-12-05）」与 Markdown「## 3.3.3（...）」。
    """
    if not text:
        return None
    lines = str(text).replace("\r\n", "\n").split("\n")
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
            prefix = target.split("Ver")[0]
            idx = next((k for k, (_, v) in enumerate(heads) if v == prefix), None)
        if idx is None:
            return None
    else:
        idx = len(heads) - 1
    start = heads[idx][0] + 1
    end = heads[idx + 1][0] if idx + 1 < len(heads) else len(lines)
    body_lines = [ln.rstrip() for ln in lines[start:end]]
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
                mn, mx = vr.get("min"), vr.get("max")
                if mn and (cv < parse_version(mn) or
                           (cv == parse_version(mn) and vr.get("minInclusive", True) is False)):
                    ok = False
                if mx and (cv > parse_version(mx) or
                           (cv == parse_version(mx) and not vr.get("maxInclusive", False))):
                    ok = False
        for k, v in (r.get("features") or {}).items():
            if bool(features.get(k, False)) != bool(v):
                ok = False
        if ok:
            allowed = r.get("action", "allow") == "allow"
    return allowed


def substitute(s, ctx):
    s = str(s)
    for k, v in ctx.items():
        s = s.replace("${" + k + "}", str(v))
    return s


def flatten_args(entries, ctx, features=None):
    out = []
    for e in entries or []:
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


def dedupe_libs(libs):
    seen, out = set(), []
    for lib in libs:
        key = lib.get("name", id(lib))
        if key in seen:
            continue
        seen.add(key)
        out.append(lib)
    return out


def lib_artifacts(lib):
    ds = lib.get("downloads", {}) or {}
    art, cls = ds.get("artifact"), (ds.get("classifiers") or {})
    name = lib.get("name", "")
    if "arm64" in name and not is_arm():
        return []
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


def load_version_json(mc_dir, vid, depth=0):
    path = os.path.join(mc_dir, "versions", safe_name(vid), safe_name(vid) + ".json")
    if not os.path.isfile(path):
        raise RuntimeError("版本 %s 尚未下载" % vid)
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    parent = d.get("inheritsFrom")
    if not parent or depth >= 8:
        return d
    p = load_version_json(mc_dir, parent, depth + 1)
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
    merged["id"] = vid
    return merged


def lang_code_for(vid):
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(vid))
    if not m:
        return None
    major, minor = int(m.group(1)), int(m.group(2))
    if major > 1 or (major == 1 and minor >= 13):
        return "zh_cn"
    if major == 1 and minor >= 6:
        return "zh_CN"
    return None


# 3.1.4：MCSR Ranked 兼容启动。1.16.1 专属 Fabric 竞技 mod，初始堆过大会直接崩溃。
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


def apply_chinese_options(game_dir, vid):
    code = lang_code_for(vid)
    if not code:
        return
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
        raise RuntimeError("版本 %s 的游戏主文件缺失，请重新下载" % vid)
    cp.append(client_jar)
    cp = [p for p in cp if os.path.isfile(p)]
    ai = d.get("assetIndex") or {}
    game_dir = ensure_dir(vdir) if cfg.get("version_isolation", True) else mc_dir
    # 3.1.4：检测 MCSR Ranked，启用兼容启动参数
    mcsr = has_mcsr_ranked(mc_dir, vid, game_dir)
    # MCSR Ranked 要求英文环境，跳过强制中文
    if cfg.get("force_chinese", True) and not mcsr:
        apply_chinese_options(game_dir, vid)
    ctx = {
        "auth_player_name": acc["name"], "version_name": vid,
        "game_directory": game_dir, "assets_root": os.path.join(mc_dir, "assets"),
        "assets_index_name": ai.get("id", "1.6"),
        "auth_uuid": str(acc.get("uuid", "")).replace("-", ""),
        "auth_access_token": acc.get("token", "0"), "clientid": "",
        "auth_xuid": acc.get("xuid", ""),
        "user_type": "msa" if acc.get("type") == "microsoft" else "legacy",
        "version_type": d.get("type", "release"), "natives_directory": nat_dir,
        "launcher_name": APP, "launcher_version": VER, "classpath": ";".join(cp),
        "library_directory": os.path.join(mc_dir, "libraries"), "classpath_separator": ";",
        "resolution_width": cfg.get("width", 1280), "resolution_height": cfg.get("height", 720),
        "quickPlayPath": "", "quickPlaySingleplayer": "", "quickPlayMultiplayer": "",
        "quickPlayRealms": "", "primary_jar": client_jar,
        "game_directory_path": game_dir, "java_executable": cfg.get("java_path") or "java.exe"
    }
    # 3.1.4：MCSR Ranked 初始堆固定 512M，避免启动崩溃
    start_heap = 512 if mcsr else int(cfg.get("min_memory", 2)) * 1024
    jvm = ["-Xms%dM" % start_heap,
           "-Xmx%dM" % (int(cfg.get("memory", 4)) * 1024)]
    if mcsr:
        jvm += MCSR_GC_ARGS
    else:
        auto = flatten_args(d.get("arguments", {}).get("default-user-jvm", []), ctx)
        jvm += [a for a in auto if not a.startswith("-Xms") and not a.startswith("-Xmx")]
        if not any("GC" in a for a in jvm):
            jvm += ["-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC", "-XX:-OmitStackTraceInFastThrow"]
    jvm += ["-Dfile.encoding=UTF-8"]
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
    game = flatten_args(d.get("arguments", {}).get("game", []), ctx,
                        {"has_custom_resolution": True})
    if not d.get("arguments", {}).get("game"):
        game = [substitute(x, ctx) for x in str(d.get("minecraftArguments", "")).split()]
        game += ["--width", str(cfg.get("width", 1280)), "--height", str(cfg.get("height", 720))]
    if cfg.get("fullscreen") and "--fullscreen" not in game:
        game.append("--fullscreen")
    server = server_text.strip()
    if server:
        if "://" in server:
            server = server.split("://", 1)[1]
        server = server.split("/")[0]
        if ":" in server:
            host, _, port = server.rpartition(":")
            if host and port.isdigit():
                game += ["--server", host, "--port", str(int(port))]
        elif server:
            game += ["--server", server]
    if mcsr:
        log_line("MCSR Ranked 兼容启动：Xms=512M、官方 G1 参数、英文环境")
    return [cfg.get("java_path") or "java.exe"] + jvm + \
           [d.get("mainClass", "net.minecraft.client.main.Main")] + game


# ---------------------------- 下载核心 ----------------------------
def mirror_passthrough(url):
    p = urlparse(url)
    if p.netloc in ("piston-meta.mojang.com", "piston-data.mojang.com",
                    "launchermeta.mojang.com", "launcher.mojang.com"):
        return "https://bmclapi2.bangbang93.com" + p.path
    return url


def mirror_url(url, src):
    if src != "mirror":
        return url
    if "resources.download.minecraft.net" in url:
        return "https://bmclapi2.bangbang93.com/assets/" + url.split("resources.download.minecraft.net/", 1)[-1]
    if "libraries.minecraft.net" in url:
        return "https://bmclapi2.bangbang93.com/maven/" + url.split("libraries.minecraft.net/", 1)[-1]
    return mirror_passthrough(url)


def download_candidates(url, src):
    out = []
    for u in (mirror_url(url, src), url):
        if u and u not in out:
            out.append(u)
    return out or [url]


def file_valid(path, sha1="", size=0):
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


def download_file(session, url, path, sha, size, src, stop, status_cb):
    ensure_dir(os.path.dirname(path))
    candidates = download_candidates(url, src)
    tmp = path + ".part"
    idx, last_err = 0, ""
    for _ in range(8):
        if stop.is_set():
            return False
        u = candidates[idx % len(candidates)]
        resume = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
        if size and resume >= size > 0:
            resume = 0
            try:
                os.remove(tmp)
            except Exception:
                pass
        headers = {"Range": "bytes=%d-" % resume} if resume > 0 else {}
        switched, stall = False, False
        try:
            with session.get(u, stream=True, timeout=(12, STALL_SECONDS), headers=headers) as r:
                if r.status_code not in (200, 206):
                    raise RuntimeError("HTTP %s" % r.status_code)
                append = r.status_code == 206 and resume > 0
                last = time.time()
                with open(tmp, "ab" if append else "wb") as f:
                    for chunk in r.iter_content(64 * 1024):
                        if stop.is_set():
                            return False
                        now = time.time()
                        if chunk:
                            f.write(chunk)
                            last = now
                        elif now - last >= STALL_SECONDS:
                            switched = True
                            status_cb("0 B/s 持续 %d 秒，切换镜像续传：%s" %
                                      (STALL_SECONDS, os.path.basename(path)))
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
            stall = isinstance(e, requests.exceptions.ReadTimeout) or "timeout" in last_err.lower()
            if stall:
                status_cb("0 B/s 持续 %d 秒，切换镜像续传：%s" %
                          (STALL_SECONDS, os.path.basename(path)))
            if os.path.isfile(tmp) and not (switched or stall):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
        idx += 1
    raise RuntimeError("%s 下载失败：%s" % (os.path.basename(path), last_err))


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


def build_task_list(mc_dir, d):
    tasks = []
    vid, vdir = d["id"], os.path.join(mc_dir, "versions", safe_name(d["id"]))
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
                    add_asset_tasks(tasks, mc_dir, ai, json.load(f))
            except Exception:
                pass
    lf = ((d.get("logging", {}) or {}).get("client", {}).get("file") or {})
    if lf.get("url"):
        tasks.append(("logging", lf["url"],
                      os.path.join(mc_dir, "assets", "logging", (lf.get("sha1") or "client") + ".xml"),
                      lf.get("sha1"), lf.get("size", 0), ""))
    return tasks


def extract_natives(mc_dir, vid, d):
    dest = os.path.join(mc_dir, "versions", safe_name(vid), "natives")
    shutil.rmtree(dest, ignore_errors=True)
    ensure_dir(dest)
    for sub in ("java", "jna", "lwjgl", "netty"):
        ensure_dir(os.path.join(dest, sub))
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
                        base = os.path.basename(name)
                        if name.endswith("/") or "META-INF" in name or \
                                not base.lower().endswith((".dll", ".so", ".dylib")):
                            continue
                        if is_arm() and "x64" in name.lower() and "arm64" not in name.lower():
                            continue
                        data = z.read(info)
                        writes = [os.path.join(dest, base), os.path.join(dest, "java", base),
                                  os.path.join(dest, "lwjgl", base)]
                        for wp in writes:
                            ensure_dir(os.path.dirname(wp))
                            with open(wp, "wb") as f:
                                f.write(data)
            except Exception as e:
                log_line("native: %s" % e)


def fetch_json(url, timeout=30):
    r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0 NovaMC Lite"})
    r.raise_for_status()
    return r.json()


def download_version(cfg, vid, stop, post):
    mc_dir = cfg["game_dir"]
    vdir = ensure_dir(os.path.join(mc_dir, "versions", safe_name(vid)))
    src = cfg.get("download_source", "official")
    mf_url = MIRROR_MANIFEST if src == "mirror" else OFFICIAL_MANIFEST
    try:
        mf = fetch_json(mf_url)
    except Exception:
        mf = fetch_json(OFFICIAL_MANIFEST)
    found = next((v for v in mf.get("versions", []) if v.get("id") == vid), None)
    if not found:
        raise RuntimeError("清单中找不到版本 " + vid)
    vjson = os.path.join(vdir, safe_name(vid) + ".json")
    if not os.path.isfile(vjson):
        post("正在下载版本配置...")
        jurl = ("https://bmclapi2.bangbang93.com/version/%s/json" % vid) if src == "mirror" \
            else found["url"]
        try:
            data = fetch_json(jurl)
        except Exception:
            data = fetch_json(found["url"])
        with open(vjson, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    d = load_version_json(mc_dir, vid)
    tasks = build_task_list(mc_dir, d)
    ai = d.get("assetIndex")
    if ai:
        idx_path = os.path.join(mc_dir, "assets", "indexes", ai["id"] + ".json")
        if not os.path.isfile(idx_path):
            post("正在下载资源索引 " + ai["id"] + " ...")
            iurl = mirror_passthrough(ai["url"]) if src == "mirror" else ai["url"]
            try:
                r = requests.get(iurl, timeout=40)
                r.raise_for_status()
                if ai.get("sha1") and hashlib.sha1(r.content).hexdigest() != ai["sha1"]:
                    raise RuntimeError("资源索引 SHA1 校验失败")
                ensure_dir(os.path.dirname(idx_path))
                with open(idx_path, "wb") as f:
                    f.write(r.content)
            except Exception:
                r = requests.get(ai["url"], timeout=40)
                r.raise_for_status()
                ensure_dir(os.path.dirname(idx_path))
                with open(idx_path, "wb") as f:
                    f.write(r.content)
        with open(idx_path, "r", encoding="utf-8") as f:
            add_asset_tasks(tasks, mc_dir, ai, json.load(f))
    uniq = {}
    for t in tasks:
        uniq[t[2]] = t
    pending = []
    virtual = []
    for t in uniq.values():
        if t[0] == "virtual":
            if not os.path.isfile(t[2]):
                virtual.append(t)
        elif not file_valid(t[2], t[3], t[4]):
            pending.append(t)
    total = sum(int(t[4] or 0) for t in pending) + len(pending) * 4096
    done = [0]
    post("共 %d 个文件待下载，约 %s" % (len(pending), human_size(total)))
    session = requests.Session()
    for i, t in enumerate(pending, 1):
        if stop.is_set():
            return False
        post("下载 %d/%d：%s" % (i, len(pending), os.path.basename(t[2])))
        download_file(session, t[1], t[2], t[3], t[4], src, stop, post)
        done[0] += int(t[4] or 0) + 4096
    for t in virtual:
        if stop.is_set():
            return False
        try:
            if os.path.isfile(t[5]):
                ensure_dir(os.path.dirname(t[2]))
                shutil.copyfile(t[5], t[2])
        except Exception:
            pass
    post("正在整理原生库...")
    extract_natives(mc_dir, vid, d)
    save_json(os.path.join(vdir, ".novamc-ok"),
              {"version": vid, "time": time.time(), "files": len(tasks)})
    post("版本 %s 下载完成" % vid)
    return True


# ---------------------------- 微软认证 ----------------------------
def ms_request(method, url, **kwargs):
    kwargs.setdefault("timeout", 25)
    return requests.request(method, url, **kwargs)


def xbox_chain(ms_token):
    h = {"x-xbl-contract-version": "1", "Accept": "application/json",
         "Content-Type": "application/json"}
    r = ms_request("POST", "https://user.auth.xboxlive.com/user/authenticate", headers=h, json={
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                       "RpsTicket": "d=" + ms_token},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    if r.status_code != 200:
        raise RuntimeError("Xbox Live 认证失败 (%s)" % r.status_code)
    xbl = r.json()["Token"]
    r = ms_request("POST", "https://xsts.auth.xboxlive.com/xsts/authorize", headers=h, json={
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    if r.status_code != 200:
        code = r.json().get("XErr")
        if code == 2148916233:
            raise RuntimeError("该微软账号尚未注册 Xbox 账号")
        raise RuntimeError("XSTS 授权失败 (%s)" % r.status_code)
    claims = r.json()["DisplayClaims"]["xui"][0]
    r = ms_request("POST", "https://api.minecraftservices.com/authentication/login_with_xbox", json={
        "identityToken": "XBL3.0 x=%s;%s" % (claims["uhs"], r.json()["Token"])})
    if r.status_code != 200:
        raise RuntimeError("获取 Minecraft 令牌失败 (%s)" % r.status_code)
    token = r.json()["access_token"]
    r = ms_request("GET", "https://api.minecraftservices.com/minecraft/profile",
                   headers={"Authorization": "Bearer " + token})
    if r.status_code == 404:
        raise RuntimeError("该微软账号未拥有 Minecraft Java 版")
    if r.status_code != 200:
        raise RuntimeError("读取游戏档案失败 (%s)" % r.status_code)
    p = r.json()
    return {"type": "microsoft", "name": p["name"], "uuid": p["id"],
            "token": token, "xuid": claims.get("xid", ""), "refresh": ""}


def offline_uuid(name):
    digest = hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest()
    return str(uuid.UUID(bytes=digest, version=3))


def acquire_single_instance():
    """3.0.0：重复打开 exe 时唤醒已有实例，而不是再开一个窗口。"""
    if os.name != "nt":
        return True, None, None
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # 3.2.2：CreateMutexW 成功时不一定重置 LastError，残留的 183 会把
        # 首次启动误判为重复运行并直接退出；调用前显式清零。
        ctypes.set_last_error(0)
        mutex = k32.CreateMutexW(None, False, "NovaMC.SingleInstance." + VER)
        if ctypes.get_last_error() == 183:
            try:
                h = k32.OpenEventW(0x0002, False, "NovaMC.ShowWindow." + VER)
                if h:
                    k32.SetEvent(h)
                    k32.CloseHandle(h)
                else:
                    ctypes.windll.user32.MessageBoxW(
                        None, u"NovaMC 已经在运行，请不要重复打开多个窗口。", u"NovaMC 提示", 0x40)
            except Exception:
                pass
            return False, None, None
        k32.CreateEventW.restype = ctypes.c_void_p
        show_event = k32.CreateEventW(None, True, False, "NovaMC.ShowWindow." + VER)
        return True, mutex, show_event
    except Exception:
        return True, None, None


# ---------------------------- 3.0.2 UI 组件 ----------------------------
_BTN_BG = "#f3f5fb"
_BTN_ACCENT = "#6154e8"
_BTN_ACCENT2 = "#0fa99c"
_BTN_GHOST1 = "#ffffff"
_BTN_GHOST2 = "#dfe3f0"


def _hex_mix(c1, c2, t):
    """在两个 #RRGGBB 颜色之间插值。"""
    t = max(0.0, min(1.0, float(t)))
    r = int(int(c1[1:3], 16) + (int(c2[1:3], 16) - int(c1[1:3], 16)) * t)
    g = int(int(c1[3:5], 16) + (int(c2[3:5], 16) - int(c1[3:5], 16)) * t)
    b = int(int(c1[5:7], 16) + (int(c2[5:7], 16) - int(c1[5:7], 16)) * t)
    return "#%02x%02x%02x" % (r, g, b)


class GradientButton(tk.Canvas):
    """3.0.2：tkinter 渐变按钮，悬停时渐变两端倒转，动画先快后慢。"""

    def __init__(self, master, text="", command=None, kind="primary",
                 height=38, radius=9, width=None):
        kw = {"height": height, "highlightthickness": 0, "bd": 0, "bg": _BTN_BG}
        if width is not None:
            kw["width"] = width
        super().__init__(master, **kw)
        self._text = text
        self._cmd = command
        self._kind = kind
        self._radius = radius
        self._hover = 0.0
        self._press = 0.0
        self._disabled = False
        self._anim_gen = 0
        self._text_id = self.create_text(0, 0, text=text, tags="fg",
                                         font=scaled_font(10, "bold"))
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda e: self._draw())
        self.after(1, self._draw)

    def _base_colors(self):
        if self._kind == "primary":
            return _BTN_ACCENT, _BTN_ACCENT2, "#ffffff"
        if self._kind == "support":
            return _BTN_ACCENT, _BTN_ACCENT2, "#ffffff"
        if self._kind == "danger":
            return "#e14b63", "#ff9aa8", "#ffffff"
        if self._kind == "success":
            return "#1aa96a", "#42d6c8", "#ffffff"
        return _BTN_GHOST1, _BTN_GHOST2, "#1d2136"

    def _grad_at(self, t):
        c1, c2, fg = self._base_colors()
        if self._disabled:
            return "#b9bdcc", "#b9bdcc", "#ffffff"
        if self._kind == "support":
            a = _hex_mix(c1, c2, self._hover)
            b = _hex_mix(c1, c1, self._hover)
        else:
            a = _hex_mix(c1, c2, self._hover)
            b = _hex_mix(c2, c1, self._hover)
        return _hex_mix(a, b, t), fg

    def _draw(self):
        try:
            w = max(1, self.winfo_width())
            h = max(1, self.winfo_height())
        except Exception:
            return
        self.delete("bg")
        # 3.3.0：旧版用 3px 宽矩形 + int() 取整算圆角，边缘形成明显台阶锯齿。
        # 现在用 1px 细列 + 浮点圆弧边界，再用圆弧/直线补 1px 柔和描边。
        r = min(float(self._radius), h / 2.0, w / 2.0)
        pad = 1.0 if self._press else 0.0
        left, right = pad, float(w) - pad
        top, bottom = pad, float(h) - pad
        x = left
        while x < right:
            x2 = min(x + 1.0, right)
            cx = (x + x2) / 2.0
            dx = 0.0
            if cx < left + r:
                dx = left + r - cx
            elif cx > right - r:
                dx = cx - (right - r)
            yoff = r - math.sqrt(max(0.0, r * r - dx * dx)) if dx > 0 else 0.0
            col, _fg = self._grad_at(cx / max(1.0, float(w)))
            self.create_rectangle(x, top + yoff, x2 + 0.15, bottom - yoff,
                                  fill=col, outline="", tags="bg")
            x = x2
        base = self._grad_at(0.5)[0]
        edge = _hex_mix(base, "#ffffff" if self._kind != "ghost" else "#aab0c2", 0.34)
        d = 2.0 * r
        for args in (
                (left, top, left + d, top + d, 90),
                (right - d, top, right, top + d, 0),
                (left, bottom - d, left + d, bottom, 180),
                (right - d, bottom - d, right, bottom, 270)):
            self.create_arc(args[0], args[1], args[2], args[3], start=args[4],
                            extent=90, style="arc", outline=edge, width=1, tags="bg")
        for x1, y1, x2, y2 in (
                (left + r, top, right - r, top),
                (left + r, bottom, right - r, bottom),
                (left, top + r, left, bottom - r),
                (right, top + r, right, bottom - r)):
            self.create_line(x1, y1, x2, y2, fill=edge, width=1, tags="bg")
        self.coords(self._text_id, w / 2.0, h / 2.0 - (1 if self._press else 0))
        self.itemconfigure(self._text_id,
                           fill="#777b8c" if self._disabled else self._base_colors()[2])
        self.tag_raise("fg")

    def _animate(self, target):
        self._anim_gen += 1
        gen = self._anim_gen
        start = self._hover
        steps = 12
        for i in range(1, steps + 1):
            t = i / float(steps)
            # 3.3.0：InOutCubic 先加速后减速，与完整版悬停曲线一致
            eased = 4 * t ** 3 if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2
            v = start + (target - start) * eased
            self.after(i * 18, lambda v=v, g=gen: self._set_hover(v, g))

    def _set_hover(self, v, gen):
        if gen != self._anim_gen:
            return
        self._hover = v
        self._draw()

    def _on_enter(self, event):
        if not self._disabled:
            self._animate(1.0)

    def _on_leave(self, event):
        self._press = 0.0
        self._animate(0.0)

    def _on_press(self, event):
        if self._disabled:
            return
        self._press = 1.0
        self._draw()

    def _on_release(self, event):
        self._press = 0.0
        self._draw()
        if (self._cmd and not self._disabled and 0 <= event.x <= self.winfo_width()
                and 0 <= event.y <= self.winfo_height()):
            self._cmd()

    def invoke(self):
        if self._cmd and not self._disabled:
            self._cmd()

    def set_disabled(self, disabled):
        self._disabled = bool(disabled)
        self._draw()


def animate_combo_popup(combo, root):
    """3.2.3：下拉框弹出改为先加速后减速（InOutCubic），顺滑展开。"""
    def animate():
        try:
            path = root.tk.call("ttk::combobox::PopdownWindow", str(combo))
            popup = root.nametowidget(path)
        except Exception:
            return
        if not popup.winfo_exists():
            return
        steps = 11

        def step(i):
            if i > steps or not popup.winfo_exists():
                return
            t = i / float(steps)
            eased = 4 * t ** 3 if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2
            try:
                popup.attributes("-alpha", eased)
            except Exception:
                return
            popup.after(20, lambda: step(i + 1))

        try:
            popup.attributes("-alpha", 0.0)
            step(1)
        except Exception:
            pass

    try:
        combo.configure(postcommand=lambda: combo.after(1, animate))
    except Exception:
        pass


# ---------------------------- GUI ----------------------------


class RailIconButton(tk.Canvas):
    """4.0.0 BETA2：左侧竖排图标导航项，hover 时在右侧弹出中文名。"""

    def __init__(self, master, key, glyph, name, command=None, active=False):
        w, h = scaled_px(56), scaled_px(50)
        super().__init__(master, width=w, height=h, bg=_BTN_BG,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.key = key
        self.name = name
        self._cmd = command
        self.active = active
        self._hover = False
        self._icon = self.create_text(w / 2, h / 2, text=glyph,
                                      font=("Segoe UI Symbol", scaled_px(19)),
                                      fill="#1d2136")
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def _redraw(self):
        if self.active:
            self.configure(bg=_BTN_ACCENT)
            self.itemconfigure(self._icon, fill="#ffffff")
        elif self._hover:
            self.configure(bg=_BTN_GHOST2)
            self.itemconfigure(self._icon, fill=_BTN_ACCENT)
        else:
            self.configure(bg=_BTN_BG)
            self.itemconfigure(self._icon, fill="#1d2136")

    def set_active(self, active):
        self.active = active
        self._redraw()

    def _on_enter(self, e):
        self._hover = True
        self._redraw()
        self._show_flyout()

    def _on_leave(self, e):
        self._hover = False
        self._redraw()
        self._hide_flyout()

    def _on_click(self, e):
        if self._cmd:
            self._cmd()

    def _show_flyout(self):
        tip = getattr(self.master, "_rail_flyout", None)
        if tip is None:
            tip = tk.Toplevel(self.winfo_toplevel())
            tip.overrideredirect(True)
            tip.attributes("-topmost", True)
            lbl = tk.Label(tip, text="", bg="#1d2136", fg="#ffffff",
                           font=scaled_font(10), padx=10, pady=5)
            lbl.pack()
            self.master._rail_flyout = tip
            tip._lbl = lbl
        tip._lbl.configure(text=self.name)
        tip.update_idletasks()
        x = self.winfo_rootx() + self.winfo_width() + 4
        y = self.winfo_rooty() + (self.winfo_height() - tip.winfo_height()) // 2
        tip.geometry("+%d+%d" % (x, y))
        tip.lift()

    def _hide_flyout(self):
        tip = getattr(self.master, "_rail_flyout", None)
        if tip is not None:
            tip.withdraw()


class App:
    def __init__(self, root, show_event=None):
        self.root = root
        self.show_event = show_event
        self.cfg = load_json(CFG_PATH, DEFAULT_CFG)
        self.accounts = load_json(ACC_PATH, [])
        self.manifest = load_json(MANIFEST_PATH, None)
        self.queue = queue.Queue()
        self.stop_download = threading.Event()
        self.root.title("%s %s" % (APP, VER_LABEL))
        # 3.1.3：窗口随 UI 缩放同步缩小，避免 1920x1080 等低像素屏上内部显得过大。
        # 3.1.2：显式指定居中坐标，避免「启动中」小窗先偏右上再跳回。
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w = min(max(760, int(1180 * UI_SCALE)), max(600, sw - 32))
        h = min(max(520, int(800 * UI_SCALE)), max(460, sh - 32))
        self.root.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2),
                                            max(0, (sh - h) // 2)))
        self.root.minsize(min(w, max(620, int(960 * UI_SCALE))),
                          min(h, max(440, int(640 * UI_SCALE))))
        # 3.0.3：下载等不确定进度条也使用参考图的浅蓝底 + 深蓝滑块
        try:
            style = ttk.Style()
            style.configure("Nova.Horizontal.TProgressbar",
                            troughcolor="#d6e6ff", background="#3a73e6",
                            bordercolor="#d6e6ff", lightcolor="#3a73e6", darkcolor="#3a73e6")
        except Exception:
            pass
        try:
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            icon = os.path.join(base, "NovaMC.ico")
            if os.path.isfile(icon):
                self.root.iconbitmap(icon)
            shell32 = ctypes.windll.shell32
            shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
            shell32.SetCurrentProcessExplicitAppUserModelID(u"NovaMC.Launcher.Lite." + VER)
        except Exception:
            pass
        self.build_ui()
        self.poll()
        self.root.after(350, self.poll_show_event)
        # startup 由 main() 在关闭 pyi_splash 后调度，避免启动画面遮挡弹窗
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def poll_show_event(self):
        """3.0.0：托盘/隐藏运行时，再次打开 exe 唤醒本窗口。"""
        if self.show_event and os.name == "nt":
            try:
                k32 = ctypes.WinDLL("kernel32", use_last_error=True)
                k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                k32.WaitForSingleObject.restype = ctypes.c_ulong
                if k32.WaitForSingleObject(self.show_event, 0) == 0:  # WAIT_OBJECT_0
                    k32.ResetEvent(self.show_event)
                    self.root.deiconify()
                    self.root.lift()
                    self.root.attributes("-topmost", True)
                    self.root.after(200, lambda: self.root.attributes("-topmost", False))
            except Exception:
                pass
        self.root.after(350, self.poll_show_event)

    def build_ui(self):
        """4.0.0 BETA2：Argus 风格布局——顶部标题栏 / 数据卡片行 / 左侧竖排图标栏 + 页面 / 底部状态栏。"""
        shell = ttk.Frame(self.root)
        shell.pack(fill="both", expand=True, padx=scaled_px(8), pady=scaled_px(8))
        # ---------- 顶部标题栏 ----------
        titlebar = tk.Frame(shell, bg="#ffffff", height=scaled_px(46))
        titlebar.pack(fill="x")
        titlebar.pack_propagate(False)
        tk.Label(titlebar, text="◈", fg=_BTN_ACCENT, bg="#ffffff",
                 font=("Segoe UI", scaled_px(17), "bold")).pack(side="left", padx=(14, 4))
        tk.Label(titlebar, text=APP, fg="#1d2136", bg="#ffffff",
                 font=scaled_font(12, "bold")).pack(side="left")
        tk.Label(titlebar, text=VER_LABEL, fg="#7a8099", bg="#ffffff",
                 font=("Segoe UI", scaled_px(9))).pack(side="left", padx=(6, 0))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(titlebar, textvariable=self.search_var,
                                     font=scaled_font(9), relief="flat", bg="#f3f5fb",
                                     fg="#1d2136", highlightthickness=1,
                                     highlightbackground="#dfe3f0", highlightcolor=_BTN_ACCENT)
        self.search_entry.pack(side="left", padx=24, ipady=4, fill="x", expand=True)
        self.search_entry.insert(0, "搜索游戏版本 / 按 Enter 前往版本下载")
        self.search_entry.bind("<FocusIn>", lambda e: self._search_placeholder_clear())
        self.search_entry.bind("<Return>", lambda e: self._global_search())
        self.title_status = tk.Label(titlebar, text="准备就绪", fg="#7a8099", bg="#ffffff",
                                     font=scaled_font(9))
        self.title_status.pack(side="right", padx=(8, 12))
        # 4.0.0 BETA3：移除数据卡片行（用户反馈遮挡且无用），保留标题栏与底部状态栏
        # ---------- 主体：竖排图标栏 + 页面容器 ----------
        body = tk.Frame(shell, bg="#ffffff", highlightbackground="#dfe3f0", highlightthickness=1)
        body.pack(fill="both", expand=True)
        rail = tk.Frame(body, bg=_BTN_BG, width=scaled_px(66))
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        tk.Label(rail, text="◈", fg=_BTN_ACCENT, bg=_BTN_BG,
                 font=("Segoe UI", scaled_px(18), "bold")).pack(pady=(12, 8))
        self.nb = ttk.Frame(body)   # 页面容器（兼容原有 build_* 写法）
        self.nb.pack(side="left", fill="both", expand=True)
        self._pages = {}
        self._rail_buttons = {}
        pages = [("home", "⌂", "游戏主页", self.build_home),
                 ("download", "⇩", "版本下载", self.build_download),
                 ("settings", "⚙", "设置", self.build_settings)]
        for key, glyph, name, builder in pages:
            btn = RailIconButton(rail, key, glyph, name,
                                 command=lambda k=key: self.show_page(k))
            btn.pack(pady=(2, 4))
            self._rail_buttons[key] = btn
            page = ttk.Frame(self.nb)
            builder_orig = builder
            # build_* 内部通过 self._current_page 创建控件
            self._current_page = page
            builder_orig()
            self._pages[key] = page
        self.show_page("home")
        # ---------- 底部状态栏 ----------
        status = tk.Frame(shell, bg="#ffffff", height=scaled_px(24))
        status.pack(fill="x", pady=(6, 0))
        tk.Label(status, text="%s  %s" % (APP, VER_LABEL), fg="#7a8099", bg="#ffffff",
                 font=scaled_font(7)).pack(side="left")
        self.status_mid = tk.Label(status, text="", fg="#7a8099", bg="#ffffff",
                                   font=scaled_font(7))
        self.status_mid.pack(side="left", padx=20)
        tk.Label(status, text="蓝奏云更新源 · 单实例", fg="#7a8099", bg="#ffffff",
                 font=scaled_font(7)).pack(side="right")
        self._start_ts = time.time()
        self.root.after(2000, self._lite_status_tick)
        self.refresh_installed()

    def show_page(self, key):
        """切换页面：只显示目标页，图标栏高亮对应项。"""
        for k, page in self._pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        for k, btn in self._rail_buttons.items():
            btn.set_active(k == key)

    def _search_placeholder_clear(self):
        if self.search_var.get().startswith("搜索游戏版本"):
            self.search_var.set("")

    def _global_search(self):
        q = self.search_var.get().strip()
        self.show_page("download")
        if q and not q.startswith("搜索游戏版本"):
            self.toast_lite("已前往版本下载，关键词：%s" % q)

    def toast_lite(self, text):
        try:
            self.title_status.configure(text=text, fg=_BTN_ACCENT)
        except Exception:
            pass

    def _lite_status_tick(self):
        try:
            s = int(time.time() - getattr(self, "_start_ts", time.time()))
            self.status_mid.configure(text="已运行 %d 分 %d 秒" % (s // 60, s % 60))
        except Exception:
            pass
        self.root.after(2000, self._lite_status_tick)

    def build_home(self):
        f = self._current_page
        f.configure(padding=scaled_px(16))
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="NovaMC Lite", font=scaled_font(18, "bold")).pack(side="left")
        ttk.Label(top, text="  %s" % VER).pack(side="left")
        # 3.0.2：移除主页紫色「26.3」大字，保留空白占位
        self.latest_lbl = ttk.Label(top, text="", foreground="#7c6cff")
        self.latest_lbl.pack(side="left")
        self.account_lbl = ttk.Label(f, text="当前账号：未登录")
        self.account_lbl.pack(anchor="w", pady=(12, 6))
        row = ttk.Frame(f)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="游戏版本：").pack(side="left")
        self.launch_version = ttk.Combobox(row, state="readonly", width=26)
        self.launch_version.pack(side="left", padx=(0, 12))
        animate_combo_popup(self.launch_version, self.root)
        ttk.Label(row, text="服务器：").pack(side="left")
        self.server_entry = ttk.Entry(row, width=28)
        self.server_entry.pack(side="left")
        ttk.Label(f, text="（服务器留空则进入游戏主菜单）", foreground="#888").pack(anchor="w")
        btns = ttk.Frame(f)
        btns.pack(fill="x", pady=14)
        GradientButton(btns, text="微软正版登录", command=self.microsoft_login,
                       kind="ghost", width=150).pack(side="left", padx=(0, 8))
        GradientButton(btns, text="离线登录", command=self.offline_login,
                       kind="ghost", width=120).pack(side="left", padx=(0, 8))
        GradientButton(btns, text="刷新版本", command=self.refresh_installed,
                       kind="ghost", width=110).pack(side="left")
        self.launch_btn = GradientButton(f, text="启 动 游 戏", command=self.launch_game,
                                         kind="primary", height=52, radius=12)
        self.launch_btn.pack(fill="x", pady=(4, 10))
        ttk.Label(f, text="运行日志").pack(anchor="w")
        # 3.0.2 修复：日志控件不能再占用 self.log，否则会遮蔽同名 log() 方法
        self.log_text = scrolledtext.ScrolledText(f, height=12, state="disabled")
        self.log_text.pack(fill="both", expand=True)
        bind_kinetic_scroll(self.log_text)

    def build_download(self):
        f = self._current_page
        f.configure(padding=scaled_px(16))
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="下载源：").pack(side="left")
        self.source = ttk.Combobox(top, values=["official", "mirror"], state="readonly", width=12)
        self.source.set(self.cfg.get("download_source", "official"))
        self.source.pack(side="left", padx=(0, 12))
        animate_combo_popup(self.source, self.root)
        GradientButton(top, text="刷新清单", command=self.load_manifest,
                       kind="ghost", width=100).pack(side="left")
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, pady=(10, 0))
        self.version_list = tk.Listbox(body, height=16)
        self.version_list.pack(side="left", fill="y")
        bind_kinetic_scroll(self.version_list, step=0.09)
        right = ttk.Frame(body, padding=(scaled_px(12), 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="选择一个版本后点击下载；已完成版本不会重复下载。",
                  wraplength=420).pack(anchor="w")
        GradientButton(right, text="下 载 所 选 版 本", command=self.download_selected,
                       kind="primary", height=44).pack(fill="x", pady=10)
        self.progress = ttk.Progressbar(right, mode="indeterminate",
                                        style="Nova.Horizontal.TProgressbar")
        self.progress.pack(fill="x")
        self.download_status = ttk.Label(right, text="准备就绪", wraplength=420)
        self.download_status.pack(anchor="w", pady=8)
        ttk.Label(right, text="下载内容：客户端、资源包、依赖库与原生库；SHA1 自动校验，"
                              "0 B/s 持续 30 秒自动换镜像并断点续传。",
                  wraplength=420).pack(anchor="w")

    def build_settings(self):
        f = self._current_page
        f.configure(padding=scaled_px(16))

        # 3.0.2：设置页按「游戏 / 个性化 / 系统」分组
        game = ttk.LabelFrame(f, text="游戏", padding=scaled_px(12))
        game.pack(fill="x", pady=(0, 10))
        ttk.Label(game, text="游戏目录", width=14).grid(row=0, column=0, sticky="w", pady=4)
        self.game_dir = ttk.Entry(game, width=52)
        self.game_dir.insert(0, self.cfg.get("game_dir", ""))
        self.game_dir.grid(row=0, column=1, sticky="w")
        GradientButton(game, text="浏览", command=self.pick_game_dir,
                       kind="ghost", width=70, height=32).grid(row=0, column=2, padx=6)
        ttk.Label(game, text="Java 路径", width=14).grid(row=1, column=0, sticky="w", pady=4)
        self.java_path = ttk.Entry(game, width=52)
        self.java_path.insert(0, self.cfg.get("java_path", ""))
        self.java_path.grid(row=1, column=1, sticky="w")
        GradientButton(game, text="浏览", command=self.pick_java,
                       kind="ghost", width=70, height=32).grid(row=1, column=2, padx=6)
        ttk.Label(game, text="内存 (GB)", width=14).grid(row=2, column=0, sticky="w", pady=4)
        self.memory = ttk.Spinbox(game, from_=2, to=32, width=8)
        self.memory.set(self.cfg.get("memory", 4))
        self.memory.grid(row=2, column=1, sticky="w")
        self.cn_var = tk.BooleanVar(value=bool(self.cfg.get("force_chinese", True)))
        ttk.Checkbutton(game, text="启动游戏后自动使用简体中文", variable=self.cn_var,
                        command=self.save_settings).grid(row=3, column=1, sticky="w", pady=4)
        self.fs_var = tk.BooleanVar(value=bool(self.cfg.get("fullscreen", False)))
        ttk.Checkbutton(game, text="全屏启动", variable=self.fs_var,
                        command=self.save_settings).grid(row=4, column=1, sticky="w", pady=4)

        personal = ttk.LabelFrame(f, text="个性化", padding=scaled_px(12))
        personal.pack(fill="x", pady=(0, 10))
        # 3.2.0：用户可调字体大小滑块（重启后完全生效于所有控件）
        font_box = ttk.Frame(personal)
        font_box.pack(fill="x", pady=(0, 8))
        ttk.Label(font_box, text="界面字体：").pack(side="left")
        self.font_var = tk.DoubleVar(value=FONT_SCALE)
        font_slider = ttk.Scale(font_box, from_=FONT_MIN, to=FONT_MAX, variable=self.font_var,
                                orient="horizontal", length=scaled_px(220),
                                command=self._on_font_slider)
        font_slider.pack(side="left", padx=6)
        self.font_value = ttk.Label(font_box, text="%.2f×" % FONT_SCALE)
        self.font_value.pack(side="left")
        ttk.Label(font_box, text="（重启后生效）", foreground="#888").pack(side="left", padx=6)
        row2 = ttk.Frame(personal)
        row2.pack(fill="x")
        GradientButton(row2, text="支持一下", command=self.show_support,
                       kind="support", width=120).pack(side="left")
        ttk.Label(row2, text="主题颜色版 / 壁纸液态玻璃仅在完整版提供",
                  foreground="#888").pack(side="left", padx=12)

        system = ttk.LabelFrame(f, text="系统", padding=scaled_px(12))
        system.pack(fill="x")
        update_box = ttk.Frame(system)
        update_box.pack(fill="x")
        ttk.Label(update_box, text="蓝奏云分享链接", width=14).grid(row=0, column=0, sticky="w", pady=4)
        self.update_url = ttk.Entry(update_box, width=52)
        self.update_url.insert(0, self.cfg.get("lanzou_url", ""))
        self.update_url.grid(row=0, column=1, sticky="w")
        GradientButton(update_box, text="检查更新", command=lambda: self.check_app_update(True),
                       kind="ghost", width=90, height=32).grid(row=0, column=2, padx=6)
        ttk.Label(update_box, text="提取码", width=14).grid(row=1, column=0, sticky="w", pady=4)
        self.lanzou_pwd = ttk.Entry(update_box, width=52)
        self.lanzou_pwd.insert(0, self.cfg.get("lanzou_pwd", ""))
        self.lanzou_pwd.grid(row=1, column=1, sticky="w")
        ttk.Label(update_box, text="文件夹内放 NovaMC_4.0.0.exe 与更新日志 txt；留空链接则不检查更新。"
                  "匿名读取无需登录，点「现在更新」直接浏览器下载。",
                  foreground="#888").grid(row=2, column=1, sticky="w")
        actions = ttk.Frame(system)
        actions.pack(fill="x")
        GradientButton(actions, text="保存设置", command=self.save_settings,
                       kind="primary", width=120).pack(side="left")
        GradientButton(actions, text="关于 / 免责声明", command=self.show_about,
                       kind="ghost", width=150).pack(side="left", padx=8)
        self.setting_status = ttk.Label(system, text="", foreground="#4ad991")
        self.setting_status.pack(anchor="w", pady=(6, 0))

    def poll(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "manifest":
                    self.on_manifest(payload)
                elif kind == "status":
                    self.download_status.configure(text=payload)
                elif kind == "download_done":
                    self.progress.stop()
                    self.refresh_installed()
                    messagebox.showinfo("下载完成", "版本 %s 已安装。" % payload)
                elif kind == "download_fail":
                    self.progress.stop()
                    messagebox.showerror("下载失败", str(payload))
                elif kind == "auth":
                    self.save_account(payload)
                elif kind == "error":
                    messagebox.showerror("错误", str(payload))
                elif kind == "log":
                    self.append_log(str(payload))
                elif kind == "update":
                    self.on_update_checked(payload)
                elif kind == "lanzou_update":
                    self.on_update_checked(payload)
        except queue.Empty:
            pass
        self.root.after(120, self.poll)

    def log(self, text):
        self.queue.put(("log", text))

    def append_log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", "[%s]%s\n" % (datetime.datetime.now().strftime("%H.%M.%S"), text))
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _wait_window(self, title, size=(320, 140), topmost=False):
        """3.0.7：按用户要求彻底移除转圈，等待窗口只显示纯文字“启动中......”。"""
        # 3.1.2：先刷新主窗口布局，再创建无边框等待窗口；
        # 如果在 Toplevel 创建后才 update_idletasks，窗口会先按默认 200×200+0+0 映射，
        # 随后再设 geometry 会丢失位置，正是「往右下跳一下」的来源。
        self.root.update_idletasks()
        win = tk.Toplevel(self.root)
        win.title(title)
        win.overrideredirect(not bool(title))
        w = max(220, scaled_px(size[0]))
        h = max(110, scaled_px(size[1]))
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - h) // 2)
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))
        if topmost:
            win.attributes("-topmost", True)
        else:
            win.transient(self.root)
        frame = tk.Frame(win, bg="#ffffff", highlightbackground="#dfe3f0", highlightthickness=1)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text="启动中......", bg="#ffffff", fg="#3a73e6",
                 font=scaled_font(15, "bold")).place(relx=0.5, rely=0.5, anchor="center")
        return win

    def show_startup(self):
        """3.0.7：主窗口出现后「启动中......」至少停留 3 秒。"""
        self._startup_start = time.monotonic()
        self._startup_win = self._wait_window("", topmost=True)
        self.root.after(STARTUP_MIN_MS, self._finish_startup)

    def _finish_startup(self):
        win = getattr(self, "_startup_win", None)
        if win is not None and win.winfo_exists():
            win.destroy()
        self._startup_win = None
        self.startup()

    def show_launch_overlay(self):
        """3.0.7：游戏启动中的纯文字等待窗口，至少停留 5 秒。"""
        self._launch_start = time.monotonic()
        self._launch_win = self._wait_window("启动中......", size=(300, 120))
        # 3.1.5：等待期间独占输入，防止点击穿透到主界面按钮重复触发启动
        try:
            self._launch_win.grab_set()
        except Exception:
            pass

    def end_launch_overlay(self):
        elapsed_ms = int((time.monotonic() - getattr(self, "_launch_start", time.monotonic())) * 1000)
        delay = max(0, LAUNCH_MIN_MS - elapsed_ms)
        self.root.after(delay, self._close_launch_overlay)

    def _close_launch_overlay(self):
        win = getattr(self, "_launch_win", None)
        if win is not None and win.winfo_exists():
            try:
                win.grab_release()
            except Exception:
                pass
            win.destroy()
        self._launch_win = None

    def startup(self):
        global LATEST_RELEASE
        if not self.first_run():
            return
        self.refresh_account()
        threading.Thread(target=self.refresh_manifest_worker, daemon=True).start()
        self.log("NovaMC Lite %s 已启动 · 最新正式版 %s" % (VER, LATEST_RELEASE))
        # 3.1.1：每次启动自动检查更新，发现新版本弹窗展示日志供用户选择
        self.check_app_update()
        # 3.3.3：后台检查百度网盘文件是否更新（服务器线路不通时的补充策略）
        # 3.3.4：首次启动且未登录网盘时提示一次
        self.maybe_show_support()

    def first_run(self):
        if not self.cfg.get("about_shown_v240"):
            messagebox.showinfo("关于 NovaMC", ABOUT_TEXT)
            self.cfg["about_shown_v240"] = True
            save_json(CFG_PATH, self.cfg)
        if not self.cfg.get("disclaimer_accepted_v240"):
            self.show_disclaimer(require_accept=True)
            if not self.cfg.get("disclaimer_accepted_v240"):
                return False
        return True








    def check_app_update(self, force=False):
        """4.0.0：匿名检查蓝奏云分享文件夹，免登录浏览器直下。"""
        url = str(self.cfg.get("lanzou_url", "") or LANZOU_URL).strip()
        if not url:
            if force:
                messagebox.showinfo("检查更新", "请先在设置页填写蓝奏云分享链接。", parent=self.root)
            return
        if getattr(self, "_update_running", False):
            return
        self._update_running = True
        if force:
            self.log("正在检查更新 ...")
        pwd = str(self.cfg.get("lanzou_pwd", "") or LANZOU_PWD).strip()
        threading.Thread(target=lanzou_check_worker,
                         args=(url, pwd, self.queue, 12), daemon=True).start()

    def on_update_checked(self, info):
        self._update_running = False
        if not isinstance(info, dict):
            info = {}
        error = str(info.get("error") or "").strip()
        ver = str(info.get("version") or "").strip()
        if error and not ver:
            self.log("蓝奏云更新检查失败：%s" % error)
            return
        if not ver or parse_version(ver) <= parse_version(VER):
            self.log("当前已是最新版本" + ("（网盘 %s）" % ver if ver else ""))
            return
        target = str(info.get("url") or "").strip() or str(self.cfg.get("lanzou_url", "") or LANZOU_URL)
        notes = str(info.get("notes") or "").strip() or "-修复已知问题"
        notes = "版本号：%s\n%s" % (ver, notes)
        choice = self.ask_update("%s版本更新" % ver, notes)
        if choice:
            self.cfg["lanzou_notified"] = ver
            save_json(CFG_PATH, self.cfg)
            self.log("用户选择现在更新 %s，打开蓝奏云" % ver)
            try:
                webbrowser.open(target)
            except Exception as exc:
                self.log("打开蓝奏云失败：%s" % exc)
        else:
            self.log("用户选择下次一定，暂不更新 %s" % ver)

    def ask_update(self, latest, notes):
        """3.1.1：显示「x.x.x版本更新！本次更新的内容有：【日志】」和两个按钮。"""
        win = tk.Toplevel(self.root)
        win.title("发现新版本")
        win.geometry(scaled_wh(520, 300))
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        ttk.Label(win, text="%s版本更新！" % latest,
                  font=scaled_font(14, "bold")).pack(pady=(18, 8))
        ttk.Label(win, text="本次更新的内容有：").pack(anchor="w", padx=20)
        box = tk.Text(win, wrap="word", height=8)
        box.pack(fill="both", expand=True, padx=20, pady=6)
        box.insert("1.0", "【%s】" % notes)
        box.configure(state="disabled")
        result = {"update": False}
        win.protocol("WM_DELETE_WINDOW", lambda: (result.update(update=False), win.destroy()))
        bar = ttk.Frame(win)
        bar.pack(fill="x", pady=(0, 14))
        ttk.Button(bar, text="下次一定", width=12,
                   command=lambda: (result.update(update=False), win.destroy())
                   ).pack(side="right", padx=(8, 20))
        ttk.Button(bar, text="现在更新", width=12,
                   command=lambda: (result.update(update=True), win.destroy())
                   ).pack(side="right")
        self.root.wait_window(win)
        return result["update"]


    def show_about(self):
        messagebox.showinfo("关于 NovaMC", ABOUT_TEXT)
        self.show_disclaimer(require_accept=False)

    def show_support(self):
        # 3.2.0：收款码改为爱发电链接
        txt = ("支持一下喵\n\n"
               "爱发电：%s\n\n"
               "BiliBili主页：https://space.bilibili.com/3493094416714362\n"
               "蓝奏云下载：%s" % (AIFADIAN_URL, LANZOU_LITE_URL))
        if messagebox.askyesno("支持一下", txt + "\n\n是否现在打开爱发电页面？", parent=self.root):
            webbrowser.open(AIFADIAN_URL)

    def maybe_show_support(self):
        try:
            n = int(self.cfg.get("launch_count", 0)) + 1
        except Exception:
            n = 1
        self.cfg["launch_count"] = n
        save_json(CFG_PATH, self.cfg)
        if n == 3 or (n > 3 and (n - 3) % 10 == 0):
            self.root.after(300, self.show_support)

    def show_disclaimer(self, require_accept=False):
        win = tk.Toplevel(self.root)
        win.title("NovaMC 免责声明")
        win.geometry(scaled_wh(840, 600))
        win.transient(self.root)
        win.grab_set()
        ttk.Label(win, text="NovaMC 完整免责声明",
                  font=scaled_font(16, "bold")).pack(pady=(12, 6))
        text = scrolledtext.ScrolledText(win, wrap="word", font=scaled_font(12))
        text.pack(fill="both", expand=True, padx=14)
        bind_kinetic_scroll(text)
        text.insert("1.0", DISCLAIMER_TEXT)
        text.configure(state="disabled")
        result = {"ok": False}
        bar = ttk.Frame(win)
        bar.pack(fill="x", pady=10)
        if require_accept:
            ttk.Button(bar, text="不同意并退出", command=lambda: (result.update(ok=False), win.destroy())
                       ).pack(side="right", padx=8)
            ttk.Button(bar, text="我已阅读并同意", command=lambda: (result.update(ok=True), win.destroy())
                       ).pack(side="right")
        else:
            ttk.Button(bar, text="关闭", command=win.destroy).pack(side="right")
        self.root.wait_window(win)
        if require_accept:
            if not result["ok"]:
                self.root.destroy()
                return
            self.cfg["disclaimer_accepted_v240"] = True
            save_json(CFG_PATH, self.cfg)

    def refresh_manifest_worker(self):
        try:
            url = MIRROR_MANIFEST if self.cfg.get("download_source") == "mirror" else OFFICIAL_MANIFEST
            try:
                data = fetch_json(url)
            except Exception:
                data = fetch_json(OFFICIAL_MANIFEST)
            save_json(MANIFEST_PATH, data)
            self.queue.put(("manifest", data))
        except Exception as e:
            log_line("manifest: %s" % e)
            if self.manifest:
                self.queue.put(("manifest", self.manifest))

    def on_manifest(self, data):
        global LATEST_RELEASE
        self.manifest = data
        LATEST_RELEASE = release_major((data.get("latest") or {}).get("release", LATEST_RELEASE))
        # 3.0.2：主页版本号大字位置保持空白
        self.latest_lbl.configure(text="")
        self.version_list.delete(0, "end")
        for v in data.get("versions", [])[:80]:
            self.version_list.insert("end", "%s  [%s]" % (v.get("id"), v.get("type")))

    def load_manifest(self):
        threading.Thread(target=self.refresh_manifest_worker, daemon=True).start()

    def installed_versions_lite(self):
        root = os.path.join(self.cfg.get("game_dir", ""), "versions")
        vers = []
        if os.path.isdir(root):
            for name in os.listdir(root):
                if os.path.isfile(os.path.join(root, name, ".novamc-ok")):
                    vers.append(name)
        vers.sort(reverse=True)
        return vers

    def refresh_installed(self):
        vers = self.installed_versions_lite()
        self.launch_version.configure(values=vers or ["（尚未安装版本）"])
        if vers:
            self.launch_version.set(self.cfg.get("last_version") if self.cfg.get("last_version") in vers
                                    else vers[0])
        else:
            self.launch_version.set("（尚未安装版本）")

    def download_selected(self):
        if not self.manifest:
            messagebox.showinfo("提示", "版本清单尚未加载完成，请稍候。")
            return
        sel = self.version_list.curselection()
        if not sel:
            messagebox.showinfo("提示", "请先在左侧选择一个版本。")
            return
        vid = self.manifest["versions"][sel[0]]["id"]
        vdir = os.path.join(self.cfg["game_dir"], "versions", safe_name(vid))
        if os.path.isfile(os.path.join(vdir, ".novamc-ok")):
            messagebox.showinfo("已安装", "版本 %s 已安装，无需重复下载。" % vid)
            return
        self.stop_download.clear()
        self.progress.start(12)
        self.download_status.configure(text="准备下载 " + vid)
        threading.Thread(target=self.download_worker, args=(vid,), daemon=True).start()

    def download_worker(self, vid):
        def post(text):
            self.queue.put(("status", text))
            self.log(text)
        try:
            ok = download_version(self.cfg, vid, self.stop_download, post)
            self.queue.put(("download_done" if ok else "download_fail", vid))
        except Exception as e:
            log_line("download: %s" % e)
            self.queue.put(("download_fail", str(e)))

    def refresh_account(self):
        acc_id = self.cfg.get("last_account")
        acc = next((a for a in self.accounts if a.get("id") == acc_id), None)
        if acc:
            self.account_lbl.configure(text="当前账号：%s（%s）" %
                                       (acc.get("name"), "正版" if acc.get("type") == "microsoft" else "离线"))
        else:
            self.account_lbl.configure(text="当前账号：未登录")

    def save_account(self, acc):
        acc = dict(acc)
        acc["id"] = acc.get("uuid") or acc.get("name")
        self.accounts = [a for a in self.accounts if a.get("id") != acc["id"]]
        self.accounts.append(acc)
        self.cfg["last_account"] = acc["id"]
        save_json(ACC_PATH, self.accounts)
        save_json(CFG_PATH, self.cfg)
        self.refresh_account()
        self.log("已登录：" + acc.get("name", ""))

    def current_account(self):
        acc_id = self.cfg.get("last_account")
        return next((a for a in self.accounts if a.get("id") == acc_id), None)

    def offline_login(self):
        name = simpledialog.askstring("离线登录", "请输入 3-16 位用户名（字母/数字/下划线）：",
                                      parent=self.root)
        if not name:
            return
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
            messagebox.showerror("用户名无效", "需为 3-16 位字母、数字或下划线。", parent=self.root)
            return
        self.save_account({"type": "offline", "name": name,
                           "uuid": offline_uuid(name), "token": "0", "xuid": "", "refresh": ""})

    def microsoft_login(self):
        try:
            data = {"client_id": CLIENT_ID, "scope": AUTH_SCOPE}
            r = ms_request("POST", "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode",
                           data=data)
            r.raise_for_status()
            dev = r.json()
        except Exception as e:
            messagebox.showerror("登录失败", str(e), parent=self.root)
            return
        win = tk.Toplevel(self.root)
        win.title("微软正版登录")
        win.geometry(scaled_wh(460, 260))
        win.transient(self.root)
        win.grab_set()
        ttk.Label(win, text="请在浏览器打开 microsoft.com/link 并输入以下代码：",
                  font=scaled_font(11)).pack(pady=(18, 8))
        code_lbl = ttk.Label(win, text=dev.get("user_code", ""),
                             font=scaled_font(24, "bold", "Consolas"), foreground="#7c6cff")
        code_lbl.pack()
        ttk.Button(win, text="打开浏览器",
                   command=lambda: webbrowser.open(dev.get("verification_uri") or
                                                   "https://microsoft.com/link")).pack(pady=12)
        status = ttk.Label(win, text="等待授权完成…")
        status.pack()

        def poll_device():
            interval = max(3, int(dev.get("interval", 5)))
            deadline = time.time() + int(dev.get("expires_in", 900))
            while time.time() < deadline:
                time.sleep(interval)
                try:
                    t = ms_request("POST", "https://login.microsoftonline.com/consumers/oauth2/v2.0/token",
                                   data={"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                         "device_code": dev["device_code"], "client_id": CLIENT_ID})
                    if t.status_code == 200:
                        acc = xbox_chain(t.json()["access_token"])
                        acc["refresh"] = t.json().get("refresh_token", "")
                        self.queue.put(("auth", acc))
                        self.queue.put(("log", "微软登录成功"))
                        win.after(0, win.destroy)
                        return
                    err = t.json().get("error", "")
                    if err == "slow_down":
                        interval += 2
                    if err in ("expired_token", "authorization_declined"):
                        self.queue.put(("error", "设备码已过期或被拒绝，请重新登录。"))
                        win.after(0, win.destroy)
                        return
                except Exception as e:
                    self.queue.put(("error", str(e)))
                    win.after(0, win.destroy)
                    return
            self.queue.put(("error", "设备码已过期，请重新登录。"))
            win.after(0, win.destroy)

        threading.Thread(target=poll_device, daemon=True).start()

    def launch_game(self):
        acc = self.current_account()
        if not acc:
            messagebox.showinfo("尚未登录", "请先进行微软正版或离线登录。", parent=self.root)
            return
        vid = self.launch_version.get()
        if not vid or vid.startswith("（"):
            messagebox.showinfo("尚未安装版本", "请先到「版本下载」下载一个版本。", parent=self.root)
            return
        # 3.0.7：游戏启动中的纯文字等待至少停留 5 秒
        self.show_launch_overlay()
        try:
            cmd = build_command(self.cfg, acc, vid, self.server_entry.get())
            game_dir = os.path.join(self.cfg["game_dir"], "versions", safe_name(vid)) \
                if self.cfg.get("version_isolation", True) else self.cfg["game_dir"]
            subprocess.Popen(cmd, cwd=game_dir)
            self.cfg["last_version"] = vid
            save_json(CFG_PATH, self.cfg)
            self.log("已启动 " + vid)
            self.end_launch_overlay()
            if self.cfg.get("auto_close"):
                self.root.after(LAUNCH_MIN_MS, self.root.destroy)
        except Exception as e:
            self.end_launch_overlay()
            messagebox.showerror("启动失败", str(e), parent=self.root)

    def pick_game_dir(self):
        from tkinter import filedialog
        p = filedialog.askdirectory(parent=self.root)
        if p:
            self.game_dir.delete(0, "end")
            self.game_dir.insert(0, p)
            self.save_settings()

    def pick_java(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self.root, filetypes=[("java.exe", "java.exe"),
                                                                   ("所有文件", "*.*")])
        if p:
            self.java_path.delete(0, "end")
            self.java_path.insert(0, p)
            self.save_settings()

    def _on_font_slider(self, value):
        """3.2.0：字体滑块即时回显数值并保存到配置；字号在下次启动时应用。"""
        global FONT_SCALE
        try:
            FONT_SCALE = round(max(FONT_MIN, min(FONT_MAX, float(value))), 2)
        except Exception:
            return
        if hasattr(self, "font_value"):
            self.font_value.configure(text="%.2f×" % FONT_SCALE)
        self.cfg["font_scale"] = FONT_SCALE
        save_json(CFG_PATH, self.cfg)

    def save_settings(self):
        self.cfg["game_dir"] = self.game_dir.get().strip() or DEFAULT_CFG["game_dir"]
        self.cfg["java_path"] = self.java_path.get().strip()
        try:
            self.cfg["memory"] = max(2, min(32, int(self.memory.get())))
        except Exception:
            self.cfg["memory"] = 4
        self.cfg["force_chinese"] = bool(self.cn_var.get())
        self.cfg["fullscreen"] = bool(self.fs_var.get())
        self.cfg["download_source"] = self.source.get()
        self.cfg["lanzou_url"] = self.update_url.get().strip()
        self.cfg["lanzou_pwd"] = self.lanzou_pwd.get().strip() if hasattr(self, "lanzou_pwd") else ""
        save_json(CFG_PATH, self.cfg)
        self.setting_status.configure(text="设置已保存")
        self.refresh_installed()

    def on_close(self):
        self.stop_download.set()
        self.root.destroy()


def _enable_hires_timer():
    """3.3.1：Windows 定时器精度提到 1ms，让 8ms 滚动帧稳定触发。"""
    try:
        if os.name == "nt":
            ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass


def main():
    global FONT_SCALE
    _enable_hires_timer()
    ok, mutex, show_event = acquire_single_instance()
    if not ok:
        return 0
    ensure_dir(BASE)
    # 3.2.2：默认字体放大 50%；旧配置一次性等比迁移，上限放宽到 2.00。
    cfg = load_json(CFG_PATH, DEFAULT_CFG)
    if not cfg.get("font_scale_v2"):
        try:
            old_scale = float(cfg.get("font_scale", 1.06))
        except Exception:
            old_scale = 1.06
        cfg["font_scale"] = round(max(FONT_MIN, min(FONT_MAX, old_scale * 1.5)), 2)
        cfg["font_scale_v2"] = True
        save_json(CFG_PATH, cfg)
    try:
        FONT_SCALE = round(max(FONT_MIN, min(FONT_MAX,
                         float(cfg.get("font_scale", FONT_DEFAULT)))), 2)
    except Exception:
        FONT_SCALE = FONT_DEFAULT
    log_line("启动 NovaMC Lite %s" % VER)
    log_line("UI 缩放 %.2f · 字体倍率 %.2f" % (UI_SCALE, FONT_SCALE))
    root = tk.Tk()
    configure_tk_fonts(root)
    app = App(root, show_event)
    root.update_idletasks()
    root.update()
    # 3.0.0 修复：PyInstaller 启动画面必须在主窗口出现后由脚本显式关闭，
    # 否则即使主窗口已显示，splash 也会一直留在屏幕上。
    if pyi_splash is not None:
        try:
            pyi_splash.close()
        except Exception:
            pass
    # 3.0.7：主窗口出现后先显示「启动中......」至少 3 秒，再做首启检查
    root.after(100, app.show_startup)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
