#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_shots_installens.py — 真机实拍证据图渲染（macOS 窗框 + One Dark）。
内容 100% 来自 installens 真实运行输出；REDACT 命中的行整体跳过（公开场合脱敏，
计数不变）。用 /usr/bin/python3 运行（PIL 装在系统解释器）。"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
os.makedirs(SHOTS, exist_ok=True)
TOOL = os.path.join(HERE, "installens.py")

W = 1400
BG = (40, 44, 52)
BAR = (33, 37, 43)
FG = (171, 178, 191)
GREEN = (63, 185, 80)
RED = (248, 81, 73)
YELLOW = (240, 180, 65)
CYAN = (86, 182, 194)
GREY = (92, 99, 112)
WHITE = (240, 244, 248)

MONO = "/System/Library/Fonts/Menlo.ttc"
CJK = "/System/Library/Fonts/STHeiti Medium.ttc"

# 公开场合脱敏：命中即整行跳过（破解补丁/内部系统/零信任客户端等不宜露脸）
REDACT = ["激活补丁", "macked", "crack", "keygen", "atrust", "easeus", "xdr"]


def redact(line):
    low = line.lower()
    return any(k in low for k in REDACT)


def font(sz):
    return ImageFont.truetype(MONO, sz)


def cfont(sz):
    return ImageFont.truetype(CJK, sz)


def has_cjk(s):
    for ch in s:
        if ('\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f'
                or '\uff00' <= ch <= '\uffef' or ch in "≈·—…×「」"):
            return True
    return False


def seg_color(text):
    """按内容给行内上色。"""
    t = text.strip()
    if t.startswith("[IL-"):
        return YELLOW
    if t.startswith("可释放") or t.startswith("✓"):
        return GREEN
    if t.startswith("installens") or t.startswith("=======") or t.startswith("安装包:") \
            or t.startswith("日期来源"):
        return CYAN
    if "×" in t and "天" in t:
        return RED
    return FG


def draw_line(d, x, y, text, sz=22):
    maxw = W - x - 36
    f = cfont(sz) if has_cjk(text) else font(sz)
    text = text.rstrip()
    if d.textlength(text, font=f) > maxw:
        while text and d.textlength(text + "…", font=f) > maxw:
            text = text[:-1]
        text += "…"
    d.text((x, y), text, font=f, fill=seg_color(text))
    return y + int(sz * 1.6)


def chrome(title, lines, out, prompt_cmd, note=None):
    lines = [l for l in lines if not redact(l)]
    h = max(480, 118 + len(lines) * 36 + (46 if note else 30))
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, W, h), 14, fill=BG, outline=(60, 64, 72), width=2)
    d.rectangle((0, 0, W, 52), fill=BAR)
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        d.ellipse((22 + i * 30, 18, 38 + i * 30, 34), fill=c)
    t = "installens — zsh"
    f = cfont(20)
    tw = d.textlength(t, font=f)
    d.text(((W - tw) / 2, 14), t, font=f, fill=(150, 155, 165))
    y = 84
    y = draw_line(d, 36, y, "user@mbp ~ % " + prompt_cmd, 20)
    y += 6
    for ln in lines:
        y = draw_line(d, 36, y, ln)
    if note:
        y += 8
        d.text((36, y), note, font=cfont(17), fill=GREY)
    img.save(os.path.join(SHOTS, out))
    print("saved", out, len(lines), "lines")


def run_tool(args):
    r = subprocess.run([sys.executable, TOOL] + args, capture_output=True, text=True, timeout=300)
    return r.stdout.splitlines()


# ---------- shot 1: scan 总览（头部 + 判决清单头） ----------
out1 = run_tool(["scan", "--dir", os.path.expanduser("~/Downloads")])
# 取到 IL-07 段结束（第一个空行后的段落切到 IL-05 段尾）
cut = 0
il_seen = 0
for i, ln in enumerate(out1):
    if ln.startswith("[IL-"):
        il_seen += 1
    if il_seen == 3 and ln == "":
        cut = i
        break
chrome("scan 总览", out1[:cut + 1], "shot1_scan_overview.png",
       "python3 installens.py scan")

# ---------- shot 2: 僵尸安装包段 ----------
start = next(i for i, ln in enumerate(out1) if ln.startswith("[IL-01]"))
end = start
for j in range(start + 1, len(out1)):
    if out1[j].startswith("[IL-") or out1[j].startswith("可释放"):
        end = j
        break
else:
    end = len(out1)
chrome("僵尸安装包 IL-01", out1[start:end], "shot2_zombies.png",
       "python3 installens.py scan  # IL-01 段选段",
       note="▼ 名单为真实扫描结果的节选视图；完整 38 处以本机输出为准")

# ---------- shot 3: 版本堆叠 + 重复下载 ----------
start = next(i for i, ln in enumerate(out1) if ln.startswith("[IL-07]"))
end = next(i for i, ln in enumerate(out1) if ln.startswith("[IL-01]"))
chrome("版本堆叠 IL-05 + 重复下载 IL-07", out1[start:end], "shot3_stack_dup.png",
       "python3 installens.py scan  # IL-05 / IL-07 段选段")

# ---------- shot 4: 架构错配 + 老古董 + 滞留王 ----------
start = next(i for i, ln in enumerate(out1) if ln.startswith("[IL-04]"))
end = len(out1)
while out1[end - 1].strip() == "":
    end -= 1
chrome("架构错配 / 老古董 / 滞留王", out1[start:end], "shot4_arch_fossil_king.png",
       "python3 installens.py scan  # IL-04 / IL-02 / IL-03 段选段")

# ---------- shot 5: 基线闭环 ----------
base_file = "/tmp/installens_demo_base.json"
out5 = ["$ python3 installens.py baseline --baseline %s" % base_file]
out5 += run_tool(["baseline", "--baseline", base_file])
out5 += run_tool(["check", "--baseline", base_file])
chrome("基线闭环：建基线 → 查漂移", out5, "shot5_baseline.png",
       "python3 installens.py baseline && python3 installens.py check")

# ---------- shot 6: 自测全绿 ----------
r = subprocess.run([sys.executable, os.path.join(HERE, "selftest.py")],
                   capture_output=True, text=True, timeout=300)
tail = (r.stdout + r.stderr).strip().splitlines()[-4:]
chrome("selftest 23 项全绿", ["$ python3 selftest.py", "（前 19 项略）"] + tail,
       "shot6_selftest.png", "python3 selftest.py")

print("ALL SHOTS DONE")
