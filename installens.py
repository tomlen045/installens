#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""installens — 安装考古镜（透镜套件第十二件）

Downloads 夹是每台 Mac 沉淀最厚的进料口：三年前的 dmg、下载了两遍的安装包、
x64 架构错配的版本、同一软件五六个版本的僵尸堆。installens 只读盘点这个进料口，
用三条降级链取每个安装包的真实落地日期（Spotlight → quarantine xattr → mtime），
再给出 8 类判决和「可释放合计」。删什么永远由你决定——本工具不碰任何文件。

判决体系
  IL-01  僵尸安装包    dmg/pkg 在，对应 App 已不在（疑似，人工确认后删）
  IL-02  老古董        落地超过 fossil-days（默认 730 天）
  IL-03  滞留王        年龄 × 体积最大的那个（真·占地方冠军）
  IL-04  架构错配      x64 安装包跑在 Apple Silicon 上（要 Rosetta 或装错）
  IL-05  版本堆叠      同一软件多个版本共存，只留最新
  IL-06  老收据        pkgutil 收据超龄，可 --forget（只给命令不执行）
  IL-07  重复下载      同内容装包下载了两遍（"(1).dmg" 类）
  IL-90/91/92           基线漂移：新进料 / 已离场 / 体积变了

不变量
  I1 只读：绝不删除/移动/改写任何被盘点文件，处置命令只打印
  I2 零依赖零联网：Python 3.8+ 标准库，全部本地元数据
  I3 不读文件内容：只碰文件名、大小、时间戳、xattr、Spotlight 元数据
  I4 降级链透明：每个文件记录日期来源 spotlight/xattr/mtime/none
  I5 fixture 全合成：自测不依赖真机任何真实文件
"""
import argparse
import datetime
import json
import os
import platform
import re
import subprocess
import sys
import time

VERSION = "1.0.0"
TOOL = "installens"

FOSSIL_DEFAULT_DAYS = 730
INSTALLER_EXT = (".dmg", ".pkg", ".mpkg")
ARCHIVE_EXT = (".zip",)  # 仅在 --include-zip 时纳入

VERDICT_ORDER = ["IL-07", "IL-05", "IL-01", "IL-04", "IL-02", "IL-03"]


# ---------------------------------------------------------------- data sources

def spotlight_date(path):
    """kMDItemDownloadedDate，Spotlight 没建索引时返回 None。"""
    try:
        r = subprocess.run(["mdls", "-name", "kMDItemDownloadedDate", "-raw", str(path)],
                           capture_output=True, text=True, timeout=10)
        # -raw 对数组值输出形如 "(2023-12-06 04:08:27 +0000)"
        val = (r.stdout or "").strip().strip("()").strip().strip('"').strip()
        if r.returncode == 0 and val and val != "(null)" and "(" not in val:
            dt = datetime.datetime.strptime(val, "%Y-%m-%d %H:%M:%S %z")
            return dt.timestamp()
    except Exception:
        pass
    return None


def spotlight_where(path):
    """kMDItemWhereFroms 的首个下载来源 URL（拿不到返回 None）。"""
    try:
        r = subprocess.run(["mdls", "-name", "kMDItemWhereFroms", "-raw", str(path)],
                           capture_output=True, text=True, timeout=10)
        m = re.search(r"https?://[^\s\"'(),]+", r.stdout or "")
        if m:
            return m.group(0).rstrip(").,")
    except Exception:
        pass
    return None


def quarantine_date(path):
    """com.apple.quarantine xattr 里的十六进制时间戳。"""
    try:
        r = subprocess.run(["xattr", "-p", "com.apple.quarantine", str(path)],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            parts = (r.stdout or "").strip().split(";")
            if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{8}", parts[1]):
                return int(parts[1], 16)
    except Exception:
        pass
    return None


def date_chain(path):
    """降级链：Spotlight → quarantine xattr → mtime。返回 (ts, source)。"""
    ts = spotlight_date(path)
    if ts:
        return ts, "spotlight"
    ts = quarantine_date(path)
    if ts:
        return ts, "xattr"
    try:
        return os.path.getmtime(path), "mtime"
    except OSError:
        return None, "none"


# ---------------------------------------------------------------- classifiers

_VER_NOISE = re.compile(
    r"[\s_\-.]*v?\d+([._]\d+)+[^\s_\-]*|[\s_\-.]*v\d+[\s_\-.]*|[\s_\-.]*\d{4}[\s_\-.]*|"
    r"[\s_\-.]*(arm64|x64|x86_64|universal|aarch64|intel|apple[\s_]?silicon|darwin|"
    r"mac|macos|osx|setup|installer|install|win64|win32|full|free|download|latest|"
    r"final|rc\.\d+)[\s_\-.]*",
    re.IGNORECASE)


def _is_noise_token(tl):
    """哈希碎片（含数字的 4+ 位十六进制串）与纯数字残渣。"""
    if len(tl) >= 4 and re.fullmatch(r"[0-9a-f]+", tl) and any(c.isdigit() for c in tl):
        return True
    return bool(re.fullmatch(r"\d{3,}", tl))


def clean_stem(name):
    """去掉扩展名与版本/平台噪声，留下软件家族名。"""
    stem = os.path.splitext(name)[0]
    prev = None
    while prev != stem:
        prev = stem
        stem = _VER_NOISE.sub(" ", stem)
    stem = re.sub(r"\(\s*\d+\s*\)", " ", stem)          # " (1)" 重复下载序号
    toks = [t.lower() for t in re.split(r"[\s_\-.,]+", stem) if t]
    toks = [t for t in toks if not _is_noise_token(t)]
    return " ".join(toks) or name.lower()


def family_key(name):
    s = clean_stem(name)
    return re.sub(r"\s+", "", s) or name.lower()


def guess_app_name(name):
    """从安装包名猜 App 名（僵尸判定用，启发式）。"""
    return clean_stem(name).replace(" ", "")


def find_app(app_name, apps_dirs):
    if not app_name:
        return True  # 猜不出名字 → 不判僵尸（宁可漏报）
    for d in apps_dirs:
        try:
            for entry in os.listdir(d):
                if entry.lower().startswith(app_name.lower()) and entry.lower().endswith(".app"):
                    return True
        except OSError:
            continue
    return False


def dup_seq(name):
    m = re.search(r"\(\s*(\d+)\s*\)(?=\.[^.]+$)", name)
    return int(m.group(1)) if m else 0


def is_x64(name):
    return bool(re.search(r"(x64|x86_64|i386|win32|win64)", name, re.IGNORECASE))


# 泛称家族：名字太通用，判「App 已不在」是噪声 → 跳过 IL-01
GENERIC_TOKENS = {"tool", "grabber", "app", "pack", "setup", "install", "installer",
                  "package", "update", "patch", "client", "server", "driver",
                  "suite", "pro", "lite", "software", "download"}


def is_generic_family(app_guess):
    return (not app_guess or len(app_guess) < 4
            or app_guess in GENERIC_TOKENS)


# ---------------------------------------------------------------- core scan

def scan_dir(root, fossil_days=FOSSIL_DEFAULT_DAYS, apps_dirs=None, include_zip=False):
    apps_dirs = apps_dirs or ["/Applications", os.path.expanduser("~/Applications")]
    now = time.time()
    items = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            low = fn.lower()
            if not low.endswith(INSTALLER_EXT) and not (include_zip and low.endswith(ARCHIVE_EXT)):
                continue
            p = os.path.join(dirpath, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            ts, src = date_chain(p)
            age_days = max(0, (now - ts) / 86400.0) if ts else None
            items.append({
                "path": p, "name": fn, "size": st.st_size,
                "date_ts": ts, "date_src": src,
                "age_days": round(age_days, 1) if age_days is not None else None,
                "where": spotlight_where(p),
                "dup_seq": dup_seq(fn),
                "x64": is_x64(fn),
                "family": family_key(fn),
                "app_guess": guess_app_name(fn),
            })
    verdicts = assign_verdicts(items, fossil_days, apps_dirs, now)
    return items, verdicts


def assign_verdicts(items, fossil_days, apps_dirs, now):
    used = set()          # 可释放口径：一个文件只计一次，防重复计数
    out = []              # [{code, label, paths:[(path,size,extra)], reclaim}]
    by_code = {}

    def emit(code, label, path, size, extra="", reclaim=False):
        by_code.setdefault(code, {"code": code, "label": label, "hits": [], "reclaim": 0})
        by_code[code]["hits"].append({"path": path, "size": size, "extra": extra})
        if reclaim and path not in used:
            used.add(path)
            by_code[code]["reclaim"] += size

    # IL-07 重复下载：同名 "(1)" 序号或同族同体积
    fam_groups = {}
    for it in items:
        fam_groups.setdefault(it["family"], []).append(it)
    il07_fams = set()
    for fam, members in fam_groups.items():
        if len(members) < 2:
            continue
        members_sorted = sorted(members, key=lambda x: (-(x["date_ts"] or 0), x["name"]))
        keep = members_sorted[0]
        for m in members_sorted[1:]:
            if m["dup_seq"] or m["size"] == keep["size"]:
                il07_fams.add(fam)
                emit("IL-07", "重复下载", m["path"], m["size"],
                     "与 %s 同内容，留新版" % keep["name"], reclaim=True)

    # IL-05 版本堆叠：同族多个不同版本（体积不同或带版本号）；
    # 已判「重复下载」的家族跳过——重复是更精确的诊断，不再叠加堆叠判决
    for fam, members in fam_groups.items():
        if len(members) < 2 or fam in il07_fams:
            continue
        versions = [m for m in members if re.search(r"\d+([._]\d+)+", m["name"])]
        rest = [m for m in members if m not in versions]
        pool = versions or rest
        if len(pool) >= 2:
            pool_sorted = sorted(pool, key=lambda x: (-(x["date_ts"] or 0), x["name"]))
            keep = pool_sorted[0]
            for m in pool_sorted[1:]:
                emit("IL-05", "版本堆叠", m["path"], m["size"],
                     "家族「%s」留最新 %s" % (fam, keep["name"]), reclaim=True)

    for it in items:
        # IL-04 架构错配（Apple Silicon 上的 x64 包）
        if it["x64"] and platform.machine() == "arm64":
            emit("IL-04", "架构错配", it["path"], it["size"],
                 "x64 包装在 Apple Silicon 上", reclaim=False)
        # IL-01 僵尸：对应 App 不在（泛称家族跳过——噪声）
        if it["name"].lower().endswith(".dmg") and not is_generic_family(it["app_guess"]):
            if not find_app(it["app_guess"], apps_dirs):
                emit("IL-01", "僵尸安装包(疑似)", it["path"], it["size"],
                     "App「%s」已不在" % it["app_guess"], reclaim=True)
        # IL-02 老古董
        if it["age_days"] is not None and it["age_days"] > fossil_days:
            emit("IL-02", "老古董", it["path"], it["size"],
                 "落地 %d 天" % it["age_days"], reclaim=False)

    # IL-03 滞留王：年龄×体积冠军（有日期的文件才参与）
    dated = [it for it in items if it["age_days"] is not None]
    if dated:
        king = max(dated, key=lambda x: x["age_days"] * x["size"])
        if king["age_days"] > 30:
            emit("IL-03", "滞留王", king["path"], king["size"],
                 "%d 天 × %s" % (king["age_days"], human(king["size"])), reclaim=False)

    out = [by_code[c] for c in VERDICT_ORDER if c in by_code]
    # 兜底顺序：不在预定顺序里的判决（IL-90+ 由 baseline 单独产出）排后面
    out += [v for c, v in sorted(by_code.items()) if c not in VERDICT_ORDER]
    return out


def reclaim_total(verdicts):
    seen, total = set(), 0
    for v in verdicts:
        for h in v["hits"]:
            if h["path"] not in seen and v["code"] in ("IL-07", "IL-05", "IL-01"):
                seen.add(h["path"])
                total += h["size"]
    return total


# ---------------------------------------------------------------- pkg receipts

def scan_receipts(fossil_days=FOSSIL_DEFAULT_DAYS):
    try:
        r = subprocess.run(["pkgutil", "--pkgs"], capture_output=True, text=True, timeout=30)
        pkgs = [p for p in (r.stdout or "").splitlines() if p.strip()]
    except Exception:
        return [], len([])
    third = [p for p in pkgs if not p.startswith("com.apple.")]
    old = []
    now = time.time()
    for p in third:
        try:
            info = subprocess.run(["pkgutil", "--pkg-info", p],
                                  capture_output=True, text=True, timeout=10).stdout
            m = re.search(r"install-time:\s*(\d+)", info)
            if not m:
                continue
            it = int(m.group(1))
            age = (now - it) / 86400.0
            if age > fossil_days:
                old.append({"pkg": p, "age_days": int(age)})
        except Exception:
            continue
    return old, len(third)


# ---------------------------------------------------------------- baseline

def baseline_paths(root, include_zip=False):
    items, _ = scan_dir(root, include_zip=include_zip)
    return {it["path"]: {"size": it["size"], "mtime": int(it["date_ts"] or 0)} for it in items}


def check_baseline(root, basefile, include_zip=False):
    with open(basefile, encoding="utf-8") as f:
        base = json.load(f)
    if isinstance(base, dict) and "files" in base and isinstance(base["files"], dict):
        base = base["files"]          # 兼容 baseline 动作的包装格式
    now = baseline_paths(root, include_zip=include_zip)
    new = sorted(set(now) - set(base))
    gone = sorted(set(base) - set(now))
    changed = sorted(p for p in set(now) & set(base)
                     if now[p]["size"] != base[p]["size"])
    return {"IL-90": new, "IL-91": gone, "IL-92": changed,
            "now": now, "base_n": len(base)}


# ---------------------------------------------------------------- output

def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % n
        n /= 1024.0


def print_report(items, verdicts, root, receipts_old=None, receipts_n=None,
                 fossil_days=FOSSIL_DEFAULT_DAYS):
    src_stat = {}
    for it in items:
        src_stat[it["date_src"]] = src_stat.get(it["date_src"], 0) + 1
    print("=" * 62)
    print("installens 安装考古镜 · %s" % root)
    print("=" * 62)
    print("安装包: %d 个 | 合计 %s" % (len(items), human(sum(i["size"] for i in items))))
    print("日期来源: %s" % " ".join("%s×%d" % (k, v) for k, v in sorted(src_stat.items())))
    print("")
    if not verdicts:
        print("✓ 未命中任何判决，进料口干净。")
    for v in verdicts:
        print("[%s] %s（%d 处）" % (v["code"], v["label"], len(v["hits"])))
        for h in v["hits"][:20]:
            sz = human(h["size"])
            print("   · %s (%s) %s" % (os.path.basename(h["path"]), sz, h["extra"]))
        if len(v["hits"]) > 20:
            print("   … 还有 %d 处" % (len(v["hits"]) - 20))
        print("")
    if receipts_old is not None:
        print("[IL-06] 老收据（%d 处 / 第三方收据共 %d）" % (len(receipts_old), receipts_n or 0))
        for r in receipts_old[:10]:
            print("   · %s（%d 天）→ pkgutil --forget %s" % (r["pkg"], r["age_days"], r["pkg"]))
        print("")
    rt = reclaim_total(verdicts)
    print("可释放合计（僵尸+堆叠+重复，去重口径）: %s" % human(rt))
    print("处置守则: 本工具只盘点不删除（不变量 I1）；删除/forget 前人工确认。")


# ---------------------------------------------------------------- cli

def main(argv=None):
    ap = argparse.ArgumentParser(prog=TOOL, description="安装考古镜：Downloads 进料口只读盘点")
    ap.add_argument("action", nargs="?", default="scan",
                    choices=["scan", "baseline", "check", "demo", "version"])
    ap.add_argument("--dir", default=os.path.expanduser("~/Downloads"))
    ap.add_argument("--fossil-days", type=int, default=FOSSIL_DEFAULT_DAYS)
    ap.add_argument("--apps-dir", action="append", default=None,
                    help="额外 App 目录（可多次；测试用）")
    ap.add_argument("--include-zip", action="store_true")
    ap.add_argument("--deep", action="store_true", help="附带 pkgutil 收据考古")
    ap.add_argument("--baseline", help="check: 基线 JSON 路径")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if a.action == "version":
        print("%s %s" % (TOOL, VERSION))
        return 0
    if a.action == "demo":
        return demo()

    if a.action == "scan":
        apps = ["/Applications", os.path.expanduser("~/Applications")] + (a.apps_dir or [])
        items, verdicts = scan_dir(a.dir, a.fossil_days, apps, a.include_zip)
        r_old = r_n = None
        if a.deep:
            r_old, r_n = scan_receipts(a.fossil_days)
        if a.json:
            print(json.dumps({"items": len(items), "reclaim": reclaim_total(verdicts),
                              "verdicts": verdicts, "receipts_old": r_old or []},
                             ensure_ascii=False, indent=1))
        else:
            print_report(items, verdicts, a.dir, r_old, r_n, a.fossil_days)
        bad = any(v["code"] in ("IL-01", "IL-04", "IL-05", "IL-07") for v in verdicts)
        return 1 if bad else 0

    if a.action == "baseline":
        snap = baseline_paths(a.dir, a.include_zip)
        with open(a.baseline, "w", encoding="utf-8") as f:
            json.dump({"ts": int(time.time()), "dir": a.dir, "n": len(snap), "files": snap},
                      f, ensure_ascii=False, indent=1)
        print("baseline saved: %d installers -> %s" % (len(snap), a.baseline))
        return 0

    if a.action == "check":
        if not a.baseline:
            print("check 需要 --baseline <file>")
            return 2
        d = check_baseline(a.dir, a.baseline, a.include_zip)
        n_new, n_gone, n_chg = len(d["IL-90"]), len(d["IL-91"]), len(d["IL-92"])
        if a.json:
            print(json.dumps({k: d[k] for k in ("IL-90", "IL-91", "IL-92")},
                             ensure_ascii=False, indent=1))
        else:
            print("新进料(IL-90): %d" % n_new)
            for p in d["IL-90"][:15]:
                print("   +", p)
            print("已离场(IL-91): %d" % n_gone)
            for p in d["IL-91"][:15]:
                print("   -", p)
            print("体积变了(IL-92): %d" % n_chg)
            for p in d["IL-92"][:15]:
                print("   ~", p)
        return 1 if (n_new or n_gone or n_chg) else 0
    return 2


# ---------------------------------------------------------------- demo (synthetic)

def demo():
    """合成数据演示：不读真机任何文件（I5）。"""
    now = time.time()
    day = 86400.0
    mb = 1024 * 1024
    items = [
        dict(path="~/Downloads/PhpStorm-2023.2.4.dmg", name="PhpStorm-2023.2.4.dmg",
             size=594 * mb, date_ts=now - 1100 * day, date_src="spotlight",
             age_days=1100.0, where="https://download.example.com/phpstorm.dmg",
             dup_seq=0, x64=False, family="phpstorm", app_guess="phpstorm"),
        dict(path="~/Downloads/Tool-2.0.1-arm64.dmg", name="Tool-2.0.1-arm64.dmg",
             size=180 * mb, date_ts=now - 5 * day, date_src="xattr", age_days=5.0,
             where=None, dup_seq=0, x64=False, family="tool", app_guess="tool"),
        dict(path="~/Downloads/Tool-1.9.0-arm64.dmg", name="Tool-1.9.0-arm64.dmg",
             size=172 * mb, date_ts=now - 60 * day, date_src="xattr", age_days=60.0,
             where=None, dup_seq=0, x64=False, family="tool", app_guess="tool"),
        dict(path="~/Downloads/NetDisk_4.38.0_x64.dmg", name="NetDisk_4.38.0_x64.dmg",
             size=315 * mb, date_ts=now - 400 * day, date_src="mtime", age_days=400.0,
             where=None, dup_seq=0, x64=True, family="netdisk", app_guess="netdisk"),
        dict(path="~/Downloads/Grabber (1).dmg", name="Grabber (1).dmg",
             size=90 * mb, date_ts=now - 2 * day, date_src="spotlight", age_days=2.0,
             where=None, dup_seq=1, x64=False, family="grabber", app_guess="grabber"),
        dict(path="~/Downloads/Grabber.dmg", name="Grabber.dmg",
             size=90 * mb, date_ts=now - 3 * day, date_src="spotlight", age_days=3.0,
             where=None, dup_seq=0, x64=False, family="grabber", app_guess="grabber"),
    ]
    verdicts = assign_verdicts([dict(it) for it in items], FOSSIL_DEFAULT_DAYS,
                               ["/nonexistent-apps"], now)
    print_report(items, verdicts, "~/Downloads（合成演示数据）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
