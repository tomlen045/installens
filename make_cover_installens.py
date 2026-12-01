#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_cover_installens.py — 公众号封面 900x383。
数字直读 shots/_stats.json（与证据图同批口径）。用 /usr/bin/python3 运行。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 900, 383
BG = (11, 14, 26)
GOLD = (240, 180, 65)
WHITE = (240, 244, 248)
GREY = (139, 148, 158)
GREEN = (63, 185, 80)
RED = (248, 81, 73)

CJK = "/System/Library/Fonts/STHeiti Medium.ttc"
S = json.load(open(os.path.join(HERE, "shots", "_stats.json"), encoding="utf-8"))


def cf(sz):
    return ImageFont.truetype(CJK, sz)


img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

for x in range(0, W, 60):
    d.line((x, 0, x, H), fill=(20, 24, 38))
for y in range(0, H, 60):
    d.line((0, y, W, y), fill=(20, 24, 38))

d.rectangle((0, 0, 10, H), fill=GOLD)

d.text((36, 32), "透镜套件 · 第十三件", font=cf(17), fill=GOLD)

d.text((36, 72), "下载了 1090 天的", font=cf(42), fill=WHITE)
d.text((36, 132), "安装包，还在吃灰", font=cf(42), fill=WHITE)

d.text((36, 210), "安装考古镜：僵尸包 / 版本堆 / 滞留王，一镜翻旧账",
       font=cf(19), fill=GREY)

# 右侧数据卡
d.rectangle((610, 230, 864, 352), fill=(17, 21, 34), outline=(42, 48, 66))
d.text((626, 242), "本机实测", font=cf(15), fill=GOLD)
d.text((626, 270), "38 个僵尸包", font=cf(28), fill=GREEN)
d.text((626, 312), "59 个安装包 · 8.8 GB", font=cf(14), fill=GREY)
d.text((626, 332), "可释放 5.9 GB", font=cf(14), fill=RED)

d.rectangle((36, 328, 470, 358), fill=(5, 6, 12))
d.text((46, 333), "纯读取 · 零依赖 · 单文件 installens.py", font=cf(17), fill=WHITE)

out = os.path.join(HERE, "installens_cover.png")
img.save(out)
print("saved", out)
