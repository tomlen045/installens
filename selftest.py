#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selftest — installens 不变量与判决体系双向验证（fixture 全合成，I5）。"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installens as ins

NOW = time.time()
DAY = 86400.0
MB = 1024 * 1024


def mk(path, size, ts):
    """造一个指定体积的稀疏文件（不占真实磁盘）。"""
    with open(path, "wb") as f:
        f.seek(size - 1)
        f.write(b"\0")
    os.utime(path, (ts, ts))


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="installens_t_")
        self.apps = tempfile.mkdtemp(prefix="installens_apps_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)
        shutil.rmtree(self.apps, ignore_errors=True)

    def scan(self, **kw):
        kw.setdefault("fossil_days", 730)
        kw.setdefault("apps_dirs", [self.apps])
        return ins.scan_dir(self.td, **kw)

    def codes(self, verdicts):
        return {v["code"]: v for v in verdicts}


class TestDateChain(Base):
    def test_i4_chain_falls_back_to_mtime(self):
        # 没有 spotlight/xattr 的普通文件 → 降级到 mtime
        p = os.path.join(self.td, "Old-1.0.dmg")
        mk(p, 5 * MB, NOW - 800 * DAY)
        items, _ = self.scan()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["date_src"], "mtime")
        self.assertGreater(items[0]["age_days"], 799)

    def test_xattr_source(self):
        p = os.path.join(self.td, "Tool-2.0.dmg")
        mk(p, 5 * MB, NOW - 10 * DAY)
        hex_ts = format(int(NOW - 10 * DAY), "x")
        subprocess.run(["xattr", "-w", "com.apple.quarantine",
                        "0183;%s;Safari;TESTUUID" % hex_ts, p], capture_output=True)
        items, _ = self.scan()
        self.assertEqual(items[0]["date_src"], "xattr")

    def test_none_date_uses_mtime_anyway(self):
        p = os.path.join(self.td, "Plain.dmg")
        mk(p, 2 * MB, NOW - 100 * DAY)
        items, _ = self.scan()
        self.assertIsNotNone(items[0]["date_ts"])


class TestVerdicts(Base):
    def test_il02_fossil(self):
        mk(os.path.join(self.td, "Ancient-2020.1.dmg"), 10 * MB, NOW - 900 * DAY)
        _, v = self.scan()
        self.assertIn("IL-02", self.codes(v))

    def test_il02_negative_young(self):
        mk(os.path.join(self.td, "Fresh-2026.1.dmg"), 10 * MB, NOW - 30 * DAY)
        _, v = self.scan()
        self.assertNotIn("IL-02", self.codes(v))

    def test_il05_version_stack(self):
        mk(os.path.join(self.td, "Tool-2.0.1.dmg"), 180 * MB, NOW - 5 * DAY)
        mk(os.path.join(self.td, "Tool-1.9.0.dmg"), 172 * MB, NOW - 60 * DAY)
        _, v = self.scan()
        c = self.codes(v)
        self.assertIn("IL-05", c)
        # 留新版：旧版进可释放名单
        paths = [h["path"] for h in c["IL-05"]["hits"]]
        self.assertTrue(any("1.9.0" in p for p in paths))
        self.assertFalse(any("2.0.1" in p for p in paths))

    def test_il05_negative_single_version(self):
        mk(os.path.join(self.td, "Solo-1.0.0.dmg"), 10 * MB, NOW - 5 * DAY)
        _, v = self.scan()
        self.assertNotIn("IL-05", self.codes(v))

    def test_il07_dup_download(self):
        mk(os.path.join(self.td, "Grabber.dmg"), 90 * MB, NOW - 3 * DAY)
        mk(os.path.join(self.td, "Grabber (1).dmg"), 90 * MB, NOW - 2 * DAY)
        _, v = self.scan()
        c = self.codes(v)
        self.assertIn("IL-07", c)
        # 语义：留最新（"(1)" 是浏览器重下后的新副本），旧版进释放名单
        paths = [h["path"] for h in c["IL-07"]["hits"]]
        self.assertTrue(any(p.endswith("Grabber.dmg") for p in paths))
        self.assertFalse(any("(1)" in p for p in paths))

    def test_il07_negative_different_content_same_family(self):
        mk(os.path.join(self.td, "Pack-1.dmg"), 50 * MB, NOW - 3 * DAY)
        mk(os.path.join(self.td, "Pack-2.dmg"), 80 * MB, NOW - 2 * DAY)
        _, v = self.scan()
        self.assertNotIn("IL-07", self.codes(v))

    def test_il04_arch_mismatch(self):
        mk(os.path.join(self.td, "NetDisk_4.38.0_x64.dmg"), 10 * MB, NOW - 100 * DAY)
        _, v = self.scan()
        if platform_arm64():
            self.assertIn("IL-04", self.codes(v))
        else:
            self.assertNotIn("IL-04", self.codes(v))

    def test_il04_negative_arm_package(self):
        mk(os.path.join(self.td, "NetDisk_4.38.0_arm64.dmg"), 10 * MB, NOW - 100 * DAY)
        _, v = self.scan()
        self.assertNotIn("IL-04", self.codes(v))

    def test_il01_zombie(self):
        mk(os.path.join(self.td, "GhostApp-3.2.1.dmg"), 10 * MB, NOW - 100 * DAY)
        _, v = self.scan()
        self.assertIn("IL-01", self.codes(v))

    def test_il01_negative_app_installed(self):
        mk(os.path.join(self.td, "GhostApp-3.2.1.dmg"), 10 * MB, NOW - 100 * DAY)
        os.makedirs(os.path.join(self.apps, "GhostApp.app"))
        _, v = self.scan()
        self.assertNotIn("IL-01", self.codes(v))

    def test_il03_retention_king(self):
        # 老而不大 vs 新而大：年龄×体积冠军应是老文件（3MB×800d > 500MB×2d）
        mk(os.path.join(self.td, "Small-1.0.dmg"), 3 * MB, NOW - 800 * DAY)
        mk(os.path.join(self.td, "Big-2.0.dmg"), 500 * MB, NOW - 2 * DAY)
        _, v = self.scan()
        c = self.codes(v)
        self.assertIn("IL-03", c)
        self.assertTrue(c["IL-03"]["hits"][0]["path"].endswith("Small-1.0.dmg"))


class TestInvariants(Base):
    def test_i1_readonly_scan_never_touches_files(self):
        p = os.path.join(self.td, "Keep-1.0.dmg")
        mk(p, 8 * MB, NOW - 900 * DAY)
        before = os.stat(p)
        items, verdicts = self.scan()
        after = os.stat(p)
        self.assertEqual(before.st_size, after.st_size)
        self.assertEqual(before.st_mtime, after.st_mtime)
        self.assertTrue(os.path.exists(p))          # 没被删
        # 报告只给建议命令，不执行
        self.assertTrue(all("rm " not in json.dumps(v) for v in verdicts))

    def test_i5_demo_reads_no_real_files(self):
        r = subprocess.run([sys.executable, ins.__file__, "demo"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertIn("合成演示数据", r.stdout)

    def test_reclaim_no_double_counting(self):
        # 同一文件同时命中 IL-01/IL-05 → 可释放合计只算一次
        mk(os.path.join(self.td, "Dup-1.0.dmg"), 100 * MB, NOW - 60 * DAY)
        mk(os.path.join(self.td, "Dup-2.0.dmg"), 100 * MB, NOW - 5 * DAY)
        _, v = self.scan()
        total = ins.reclaim_total(v)
        dup_paths = set()
        for verdict in v:
            for h in verdict["hits"]:
                dup_paths.add(h["path"])
        # Dup-1.0 同时是僵尸(无 App)和版本堆叠旧版 → 只计一次
        self.assertLessEqual(total, 100 * MB * 2)

    def test_exit_code_gate(self):
        mk(os.path.join(self.td, "Bad-1.0_x64.dmg"), 5 * MB, NOW - 900 * DAY)
        rc = subprocess.run([sys.executable, os.path.join(os.path.dirname(ins.__file__),
                            "installens.py"), "scan", "--dir", self.td,
                            "--apps-dir", self.apps],
                           capture_output=True, text=True).returncode
        self.assertEqual(rc, 1)   # 命中处置类判决 → 1


class TestBaseline(Base):
    def test_il90_91_92_drift(self):
        f1 = os.path.join(self.td, "A-1.0.dmg")
        mk(f1, 10 * MB, NOW - 30 * DAY)
        base_file = os.path.join(self.td, "_base.json")
        snap = ins.baseline_paths(self.td)
        with open(base_file, "w") as f:
            json.dump({"ts": 0, "dir": self.td, "n": len(snap), "files": snap}, f)
        # 漂移：A 变大、B 新进、A 的兄弟 C 离场
        mk(f1, 12 * MB, NOW - 30 * DAY)
        mk(os.path.join(self.td, "B-1.0.dmg"), 5 * MB, NOW - 1 * DAY)
        d = ins.check_baseline(self.td, base_file)
        self.assertEqual(len(d["IL-90"]), 1)
        self.assertTrue(d["IL-90"][0].endswith("B-1.0.dmg"))
        self.assertEqual(len(d["IL-91"]), 0)
        self.assertEqual(len(d["IL-92"]), 1)
        self.assertTrue(d["IL-92"][0].endswith("A-1.0.dmg"))

    def test_no_drift_clean(self):
        mk(os.path.join(self.td, "Calm-1.0.dmg"), 4 * MB, NOW - 3 * DAY)
        base_file = os.path.join(self.td, "_base.json")
        snap = ins.baseline_paths(self.td)
        with open(base_file, "w") as f:
            json.dump({"ts": 0, "dir": self.td, "n": len(snap), "files": snap}, f)
        d = ins.check_baseline(self.td, base_file)
        self.assertEqual(len(d["IL-90"]) + len(d["IL-91"]) + len(d["IL-92"]), 0)


class TestCleanStem(Base):
    def test_family_extraction(self):
        cases = [
            ("PhpStorm-2023.2.4.dmg", "phpstorm"),
            ("DSH-Desktop-2.0.9.dmg", "dsh desktop"),
            ("WorkBuddy-darwin-arm64-5.2.5.32793105-1067a2de.dmg", "workbuddy"),
            ("deepseek-harness-0.1.7-rc.2-mac-arm64.dmg", "deepseek harness"),
            ("Tool (3).dmg", "tool"),
            ("App-x64.dmg", "app"),
        ]
        for name, want in cases:
            got = ins.clean_stem(name)
            self.assertEqual(got, want, "%s -> %r (want %r)" % (name, got, want))

    def test_dup_seq(self):
        self.assertEqual(ins.dup_seq("Grabber (12).dmg"), 12)
        self.assertEqual(ins.dup_seq("Grabber (12) notes.dmg"), 0)
        self.assertEqual(ins.dup_seq("Grabber.dmg"), 0)


class TestSkewedReality(Base):
    """偏态现场：1 个真异常埋在 300 个正常文件里，只报那 1 个。"""

    def test_skewed_dir(self):
        for i in range(300):
            mk(os.path.join(self.td, "FreshApp-%d.0.dmg" % i), 5 * MB, NOW - (i % 20) * DAY)
        mk(os.path.join(self.td, "Fossil-2019.1.dmg"), 700 * MB, NOW - 2500 * DAY)
        _, v = self.scan()
        fossil_hits = []
        for verdict in v:
            if verdict["code"] == "IL-02":
                fossil_hits = [h["path"] for h in verdict["hits"]]
        self.assertEqual(len(fossil_hits), 1)
        self.assertTrue(fossil_hits[0].endswith("Fossil-2019.1.dmg"))


def platform_arm64():
    import platform as pl
    return pl.machine() == "arm64"


if __name__ == "__main__":
    unittest.main(verbosity=1)
