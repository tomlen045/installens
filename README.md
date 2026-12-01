# installens

[English](README_EN.md) | 简体中文

**安装考古镜** —— 你的 Downloads 夹是全机沉淀最厚的「进料口」：三年前下载的 dmg、下载了两遍的安装包、
x64 架构错配的版本、同一软件五六个版本的僵尸堆。`du` 只会报总量，不会告诉你哪些已经死了。

installens 只读盘点这个进料口，对每个安装包用三条降级链取**真实落地日期**
（Spotlight → quarantine xattr → mtime），然后给 8 类判决 +「可释放合计」。删什么，永远由你决定。

零依赖单文件 CLI，Python 3.8+ 标准库，拷走就能跑。macOS 为主（判决体系围绕 macOS 元数据），
Linux/Windows 下自动退化为基础判决（日期用 mtime、跳过 Spotlight/xattr/receipts）。

## 解决什么问题

* 「这个 dmg 还要留吗？」→ **IL-01 僵尸安装包**：App 已经卸了，安装包还躺在 Downloads 吃灰
* 「哪个最老最占地方？」→ **IL-03 滞留王**：年龄 × 体积的冠军，真·占地方元凶
* 「怎么同一软件五个版本？」→ **IL-05 版本堆叠**：家族比对，只留最新
* 「下载了两遍的 (1).dmg」→ **IL-07 重复下载**：同内容装包，留新版
* 「x64 装在 M 系芯片上」→ **IL-04 架构错配**：要靠 Rosetta 硬扛，或者根本装不上
* 「三年前的安装包」→ **IL-02 老古董**（默认 730 天）、**IL-06 老收据**（pkgutil，只给 `--forget` 命令）
* 「基线之后又堆了什么？」→ **IL-90/91/92**：新进料 / 已离场 / 体积变了

## 安装

```bash
# 方式一：直接拉单文件（仅标准库，Python 3.8+）
curl -fsSLO https://raw.githubusercontent.com/tomlen045/installens/main/installens.py

# 方式二：git clone 整仓（含 README / selftest 截图）
git clone https://github.com/tomlen045/installens.git
```

## 30 秒上手

```bash
# 1) 盘点 Downloads 进料口（默认 ~/Downloads）
python3 installens.py scan

# 2) 顺带考古 pkgutil 收据（第三方收据超龄提醒，只给 --forget 命令）
python3 installens.py scan --deep

# 3) 建基线 → 之后任何新进料/离场/体积变化一目了然
python3 installens.py baseline --baseline installens_base.json
python3 installens.py check --baseline installens_base.json

# 4) 接 cron：有处置类命中（僵尸/堆叠/重复/错配）退出码 1
python3 installens.py scan --quiet 2>/dev/null || echo "进料口该清了"
```

## 判决体系

| 编号 | 判决 | 说明 |
|---|---|---|
| IL-01 | 僵尸安装包(疑似) | dmg 在，对应 App 已不在（泛称家族不判，防噪声；删前人工确认） |
| IL-02 | 老古董 | 落地超过 730 天（`--fossil-days` 可调） |
| IL-03 | 滞留王 | 年龄 × 体积冠军（>30 天才参与） |
| IL-04 | 架构错配 | x64 安装包跑在 Apple Silicon 上 |
| IL-05 | 版本堆叠 | 同一软件多版本共存，只留最新 |
| IL-06 | 老收据 | pkgutil 第三方收据超龄，给 `--forget` 命令不执行（本机实测 5 条第三方收据 0 超龄，留着没毛病） |
| IL-07 | 重复下载 | "(1).dmg" 类重下副本，留最新 |
| IL-90/91/92 | 基线漂移 | 新进料 / 已离场 / 体积变了 |

## 三条铁律（不变量）

1. **I1 只读**：绝不删除/移动/改写任何被盘点文件，处置命令只打印
2. **I2 零依赖零联网**：Python 3.8+ 标准库，全部本地元数据
3. **I3 不读文件内容**：只碰文件名、大小、时间戳、xattr、Spotlight 元数据

## --baseline 兜底

日期链拿不到真实落地时间时自动降级 mtime（报告里 `日期来源` 一行注明各来源计数）；
建过基线的目录，漂移三判决（IL-90/91/92）是纯文件系统比对，不依赖任何元数据，
元数据缺失的环境里也能用。

## 自测

```bash
python3 selftest.py          # 23 项：正反例双向 + 基线闭环 + 偏态现场 + 只读不变量
python3 installens.py demo   # 合成数据演示（不读真机任何文件）
```

## 真机实测（2026-12-01，本机 Downloads）

```
安装包 59 个 / 8.8 GB，扫描 2.9 秒
日期来源: spotlight×14  xattr×37  mtime×8
僵尸安装包 38 · 老古董 23（最老 2783 天）· 版本堆叠 5 · 重复下载 5 · 架构错配 3
可释放合计 5.9 GB（僵尸+堆叠+重复，去重口径）
滞留王: PhpStorm-2023.2.4.dmg —— 落地 1090 天 × 593.7 MB
```

工具只盘点不删除；上面每一处命中都是本机真实文件，处置由人工逐条决定。

## License

MIT
