#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""smoke_installens.py — 真机冒烟：真实 Downloads 扫描 + 收据考古 + 基线闭环，
统计落 shots/_stats.json（封面与文章统一口径），敏感字段不落盘。"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import installens as ins

DL = os.path.expanduser("~/Downloads")
APPS = ["/Applications", os.path.expanduser("~/Applications")]

t0 = time.time()
items, verdicts = ins.scan_dir(DL, 730, APPS, False)
elapsed = time.time() - t0

src_stat = {}
for it in items:
    src_stat[it["date_src"]] = src_stat.get(it["date_src"], 0) + 1

total_size = sum(i["size"] for i in items)
reclaim = ins.reclaim_total(verdicts)
fossils = [h for v in verdicts if v["code"] == "IL-02" for h in v["hits"]]
zombies = [h for v in verdicts if v["code"] == "IL-01" for h in v["hits"]]
stacks = [h for v in verdicts if v["code"] == "IL-05" for h in v["hits"]]
dups = [h for v in verdicts if v["code"] == "IL-07" for h in v["hits"]]
arch = [h for v in verdicts if v["code"] == "IL-04" for h in v["hits"]]
king = [h for v in verdicts if v["code"] == "IL-03" for h in v["hits"]]

# 收据考古（限时防卡）
t1 = time.time()
r_old, r_n = ins.scan_receipts(730)
r_elapsed = time.time() - t1

# 基线闭环（基线文件放 scratch，不入仓）
base_file = "/Users/len/.hermes/cache/scratch/installens_base.json"
ins.baseline_paths(DL)
snap = ins.baseline_paths(DL)
with open(base_file, "w", encoding="utf-8") as f:
    json.dump({"ts": int(time.time()), "dir": DL, "n": len(snap), "files": snap}, f)
d = ins.check_baseline(DL, base_file)
drift_clean = len(d["IL-90"]) + len(d["IL-91"]) + len(d["IL-92"])

# CLI 冒烟：demo / version / json
r_demo = subprocess.run([sys.executable, os.path.join(HERE, "installens.py"), "demo"],
                        capture_output=True, text=True, timeout=60)
r_ver = subprocess.run([sys.executable, os.path.join(HERE, "installens.py"), "version"],
                       capture_output=True, text=True, timeout=30)

S = {
    "n_items": len(items), "total_size": total_size,
    "elapsed_s": round(elapsed, 2), "receipts_elapsed_s": round(r_elapsed, 1),
    "src_stat": src_stat,
    "n_fossil": len(fossils), "n_zombie": len(zombies), "n_stack": len(stacks),
    "n_dup": len(dups), "n_arch": len(arch),
    "king": {"name": os.path.basename(king[0]["path"]), "size": king[0]["size"],
             "extra": king[0]["extra"]} if king else None,
    "reclaim": reclaim,
    "receipts_third": r_n, "receipts_old": len(r_old),
    "oldest_receipt": r_old[0]["pkg"] if r_old else None,
    "oldest_receipt_days": r_old[0]["age_days"] if r_old else None,
    "baseline_n": len(snap), "drift_clean": drift_clean,
    "demo_rc": r_demo.returncode, "version": r_ver.stdout.strip(),
    "fossil_oldest": max([int(re.search(r"(\d+)", f["extra"]).group(1)) for f in fossils],
                         default=None),
    "zombie_sample": [os.path.basename(h["path"]) for h in zombies[:8]],
    "stack_sample": [os.path.basename(h["path"]) for h in stacks[:8]],
    "dup_sample": [os.path.basename(h["path"]) for h in dups[:6]],
    "arch_sample": [os.path.basename(h["path"]) for h in arch[:6]],
}
os.makedirs(os.path.join(HERE, "shots"), exist_ok=True)
with open(os.path.join(HERE, "shots", "_stats.json"), "w", encoding="utf-8") as f:
    json.dump(S, f, ensure_ascii=False, indent=1)
print(json.dumps(S, ensure_ascii=False, indent=1))
