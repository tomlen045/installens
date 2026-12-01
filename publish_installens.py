#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""publish_installens.py — 双仓发布：GitHub + Gitee，含建仓、推送、置公开、匿名读回。
家规口径：token 不回显；push URL 带用户名段；Gitee 先 push 再 PATCH 公开。"""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "installens"
GH_USER, GE_USER = "tomlen045", "tomlen"

TOK = open(os.path.expanduser("~/.hermes/cache/scratch/.gh_token")).read().strip()
ge_tok = open(os.path.expanduser("~/.hermes/cache/scratch/gitee_tokens.txt")).read().strip().splitlines()[0].strip()


def run(cmd):
    e = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, shell=True, env=e, timeout=300)
    return r.returncode, (r.stdout + r.stderr).strip()


def gh_api(path, body=None, method="GET"):
    req = urllib.request.Request("https://api.github.com" + path,
        data=json.dumps(body).encode() if body else None, method=method,
        headers={"User-Agent": "curl/8.0", "Authorization": "Bearer " + TOK,
                 "Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=30)
        return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]


# ---------- git init + commit ----------
if not os.path.exists(os.path.join(HERE, ".git")):
    run("git init -b main && git add -A && git -c user.name=hermes -c user.email=hermes@local commit -m 'installens 1.0.0: install archaeology lens (8 verdicts, 3-source date chain, read-only)'")
rc, out = run("git add -A && git -c user.name=hermes -c user.email=hermes@local commit -m 'installens 1.0.0' --allow-empty || true")
rc, out = run("git log --oneline -1")
print("LOCAL HEAD:", out)

# ---------- GitHub ----------
code, body = gh_api("/repos/%s/%s" % (GH_USER, REPO))
if code == 404:
    code, body = gh_api("/user/repos", {"name": REPO, "private": False,
        "description": "installens: macOS install archaeology lens - zombie dmgs, version stacks, arch mismatch, retention king. Read-only, zero deps."}, "POST")
    print("GH create:", code, body[:100])
else:
    print("GH repo exists:", code)
run("git remote remove gh 2>/dev/null")
run("git remote add gh https://%s:%s@github.com/%s/%s.git" % (GH_USER, TOK, GH_USER, REPO))
rc, out = run("git push -u gh main")
print("GH PUSH:", rc, out[-200:])
if rc != 0:
    sys.exit(1)
code, body = gh_api("/repos/%s/%s/commits/main" % (GH_USER, REPO))
remote_sha = json.loads(body)["sha"][:7]
print("GH remote head:", remote_sha)

# ---------- Gitee ----------
qt = urllib.parse.quote(ge_tok)
try:
    r = urllib.request.urlopen("https://gitee.com/api/v5/repos/%s/%s?access_token=%s" % (GE_USER, REPO, qt), timeout=25)
    print("GE repo exists, private =", json.loads(r.read()).get("private"))
except urllib.error.HTTPError as e:
    print("GE check:", e.code, "creating...")
    data = urllib.parse.urlencode({"access_token": ge_tok, "name": REPO,
        "description": "installens: macOS install archaeology lens - zombie dmgs, version stacks, arch mismatch, retention king. Read-only, zero deps.",
        "private": "false", "auto_init": "false"}).encode()
    r = urllib.request.urlopen(urllib.request.Request("https://gitee.com/api/v5/user/repos", data=data, method="POST"), timeout=30)
    print("GE created:", json.loads(r.read())["full_name"])
run("git remote remove origin 2>/dev/null")
run("git remote add origin https://%s:%s@gitee.com/%s/%s.git" % (GE_USER, ge_tok, GE_USER, REPO))
rc, out = run("git push -u origin main")
print("GE PUSH:", rc, out[-200:])
if rc != 0:
    sys.exit(2)
data = urllib.parse.urlencode({"access_token": ge_tok, "name": REPO, "private": "false"}).encode()
r = urllib.request.urlopen(urllib.request.Request("https://gitee.com/api/v5/repos/%s/%s" % (GE_USER, REPO), data=data, method="PATCH"), timeout=30)
print("GE PATCH private =", json.loads(r.read()).get("private"))

# ---------- readbacks ----------
for probe in ["https://github.com/%s/%s" % (GH_USER, REPO),
              "https://gitee.com/%s/%s" % (GE_USER, REPO),
              "https://gitee.com/%s/%s/raw/main/installens.py" % (GE_USER, REPO)]:
    try:
        print("READBACK", urllib.request.urlopen(probe, timeout=25).getcode(), probe)
    except Exception as ex:
        print("READBACK FAIL", str(ex)[:60], probe)
print("DONE")
