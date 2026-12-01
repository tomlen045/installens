#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_sensitive.py — 交付前敏感信息扫描（installens 仓库全文本）。
检查：公司网段/门牌号/token 形态/内部主机串。fixture 用显眼合成串故不命中。"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {".git", "__pycache__", "shots", ".hermes"}
SKIP_FILES = {"installens_base.json", "scan_sensitive.py"}   # 基线含本机路径不入仓；扫描器自身含规则串
TEXT_EXT = {".py", ".md", ".json", ".txt", ".sh", ".html", ".yml", ".yaml", ".toml"}

PATTERNS = [
    ("corp-net-172.16", r"172\.16\."),
    ("corp-net-172.18", r"172\.18\."),
    ("door-10.92", r"10\.92[\.\s]"),
    ("gh-token", r"gh[pousr]_[A-Za-z0-9]{20,}"),
    ("hex32", r"[0-9a-f]{32}"),
    ("gitee-token-32hex", r"access_token=[0-9a-f]{32}"),
    ("internal-host", r"(aixdr|appmobsf|mobsf#|boss驾驶舱|远航8180)", ),
    ("password-str", r"(Aixdr#2026|Appmobsf#2026)"),
]

hits = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
    for fn in files:
        p = os.path.join(root, fn)
        if fn in SKIP_FILES:
            continue
        if os.path.splitext(fn)[1].lower() not in TEXT_EXT:
            continue
        try:
            txt = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for name, pat in PATTERNS:
            for m in re.finditer(pat, txt, re.IGNORECASE):
                ctx = txt[max(0, m.start() - 100):m.start()]
                if name == "hex32" and "jsdelivr.net/gh/" in ctx:
                    continue  # CDN SHA 锚定 URL 白名单
                hits.append((name, os.path.relpath(p, HERE), m.group(0)[:24]))

for h in hits:
    print("HIT %-18s %-28s %s" % h)
print("TOTAL HITS:", len(hits))
sys.exit(1 if hits else 0)
