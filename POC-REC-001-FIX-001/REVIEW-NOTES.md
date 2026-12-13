# REVIEW-NOTES — 六项修正分别落在哪里

行号指向本目录 `files/` 下的副本（= `b178482` 的 `poc/POC-REC-001/`）。
括号里的数字都是 `out/summary.json`、`test-output.txt`、`cli-output.txt` 里能查到的实跑值。

---

## ① 分档指标：`distinguishable_prefix` → `bands`

**旧**：`separation.distinguishable_prefix`，从第 1 名起数"相邻排序键差 ≥1pp"的连续长度，
被读成"能区分几个名次"，但没做任何区间比较。

**新**（`files/tools/recommend.py:388–445`）：

- `bands`：按相邻 gap 是否 ≥ `display_threshold_pp`(=1.0) 切出的**每档行数**；
- `leading_band_size`：首档行数，即旧字段想表达但表达错的那个量；
- `bands_meaning`：字段自身的定义句，防止被当成别的意思；
- `adjacent_pairs` / `adjacent_ci_overlaps`：相邻对总数、其中 95% 可信区间**重叠**的对数；
- `is_statistical_test: false` + `basis`：写明这是排版分档，不是检验。

**支撑数字**：五个位置合计 **409 个相邻对，408 对区间重叠**。

| 位置 | 旧 prefix | 新 `leading_band_size` | `bands` | 重叠/相邻对 |
|---|---|---|---|---|
| 1 | 1 | **63** | `[63, 1, 1]` | 63/64 |
| 2 | 1 | **104** | `[104]` | 103/103 |
| 3 | 2 | **1** | `[1, 81]` | 81/81 |
| 4 | 2 | **1** | `[1, 84, 3]` | 87/87 |
| 5 | 1 | **73** | `[73, 2]` | 74/74 |

**语义比旧的更不利，不是更好看**：旧指标说"位置 2 只能区分 1 名"，
新指标说"位置 2 的 104 个合格候选全在同一档"。位置 1 和 5 也类似（63、73 行同档），
只有位置 3、4 的第 1 与第 2 名之间存在 ≥1pp 的断点。

**唯一不重叠的那一对**在位置 1 的尾部：第 64 名 `lina`（下界 0.3949）对第 65 名
`gyrocopter`（上界 0.3910）。它离头部 60 名，不影响"TOP5 是短名单"的结论，
但它说明"1pp 阈值"确实可能切开一对统计上真能分开的行——所以阈值只能叫展示阈值。

对应的守卫：`files/tools/test_recommend.py:174`（分档能由自己的 gap 重建）、
`:201`（整列同档的位置必须说出来）。

---

## ② 区间术语：CI → CrI

Beta 后验分位数不是频率学派区间，先验是声明的、未校准的，没有重复抽样保证。

改动点：

- `files/tools/recommend.py:4`、`:8`（模块 docstring）、`:288`、`:350`、`:423`；
- `files/tools/recommend_cli.py:79`（表注：`lower end of the 95% credible interval`）；
- `files/README.md`（口径表与正文）。

守卫（`files/tools/recheck.py:197–200`）：README 出现 `95% CI`、`confidence interval`、
`置信区间` 任一即 FAIL。**连否定句也禁**——所以正文写的是"不是频率学派意义上的区间"，
而不是"这不是 confidence interval"。这样这条守卫不需要例外，也就没有例外的漏洞。

终端侧还有一条运行时守卫：`files/tools/test_recommend.py:445` 直接抓 CLI 输出，
断言 `credible interval` 存在且 `95% CI` / `confidence` 不存在。

---

## ③ 基线口径：raw 与 shrunk 分开

**旧测试**：断 `position_context(pos)["pick_weighted_shrunk"]` 在 0.5±0.01。
容差是实际偏差的 6 倍，且验的是收缩后的统计量，不是构造事实。

**新**（`files/tools/recommend.py:203` 新增 `pick_weighted_raw`）：

| 量 | 实测 | 是否为恒等式 |
|---|---|---|
| `pick_weighted_raw` | **0.499945–0.500198** | 构造上是 0.5；偏差 ≤2e-4 来自记录完整性 |
| `pick_weighted_shrunk` | **0.500655–0.501506** | 不是；收缩把每格往 0.5 拉，位置上有系统性偏移 |

测试改为两条（`files/tools/test_recommend.py:73`、`:90`）：raw 用 2e-3 容差并说明
容差为什么是这个量级；shrunk 只断言"与 raw 的漂移 ≤0.5pp"，并写明它是统计量。
第 90 行那条如果按旧口径写，会在合法的实现上失败——这正是原测试验错对象的证据。

---

## ④ 参数边界：守卫放在计算入口

`check_min_n` / `check_strength` / `check_top`（`files/tools/recommend.py:58`、`:73`、`:95`）
被 `cell_rows`、`position_context`、`recommend`、`sweep` 各自调用，
所以 `import recommend` 直接调用也拦得住，不是只有 argparse 拦。

- `strength`：必须是有限正数。NaN 是最危险的输入——它通过 `float()`，
  与所有 tier 边界比较都为假，会静默把整个候选表清空。
- `min_n`：必须是正整数；`True` 也被拒（`bool` 是 `int` 的子类，不显式判断会漏）。
- `top`：必须是正整数，`2.5` 被拒。

拒绝用例：**17 个计算入口用例 + 11 个 CLI 用例 = 28 个**
（`files/tools/test_recommend.py:404`、`:374`）。CLI 只把异常转成一行
`invalid argument: ...`（`files/tools/recommend_cli.py:169`），无 traceback；
`cli-output.txt` 末尾是四个真实报错与 exit=1。

同时有一条反向断言：合法的 `strength=50.0`、`min_n=30`、`top=3` 必须仍然可用，
避免守卫变成一堵墙。

---

## ⑤ `withheld` 排序跟随 `rank_by`

**旧**：`withheld` 恒按 `shrunk` 排，主列表按 `ci_lo` 排，两个列表的"下一个会是谁"不是同一件事。

**新**：`files/tools/recommend.py:236` 的 `_withheld_key` 用与主列表相同的键和方向；
无值的行（`no_cell`）沉底而不是因为 `None` 被当成最大。

这条改的过程里抓到一个真 bug：第一版把 `None` 写成 `-1e9`，
结果 `bex`（五个位置都没有格子）排到了 `withheld` 最前面，被 `:314` 的测试直接打回。
现在 `test_recommend.py:314` 对 `rank_by=ci_lo` 与 `rank_by=shrunk` 各跑一遍，
断言两侧都单调、且无值行在末尾。

---

## ⑥ 文档数字：48/48 → 81/81

不是机械替换。`recheck.py` 本轮新增 5 条检查（分档自洽 2 条、正文数字 3 条），
总数从 55 变 81；测试从 24 变 28。

更关键的是加了两条**自指**守卫：

- `files/tools/recheck.py:218`：README 里写的 `N/N` 被脚本回读，与本轮实际条数比对；
- `files/tools/recheck.py:204–210`：测试项数由 `ast` 数源码里的 `@check(` 得出，
  不采信 README 自称。

负向验证过：把 README 写回 `# 48/48` 和 `# 24/24`，两条都 FAIL 并指名。
旧的 `48/48` 能活过一整轮评审，就是因为没有任何东西回读它。

**一处口径说明**：任务书提到"README 与 `INDEX.md`、`REVIEW-NOTES.md` 不一致"。
这两份文件不在产品仓库，只在旧镜像目录 `POC-REC-001/` 里，
且它们写的是 `24/24` 与 `55/55`（不含 README 的 `48/48` 笔误）。
本轮没有改旧镜像目录（那属于改写已发布材料），本目录的数字是当前实测值。

---

## 没做的事（边界）

- 没动 `WIN_PRIOR=200`，它仍未校准，且它直接影响排序与入选。
- 没加时间切分回测；没接实时数据；没引入 Counter/Synergy；没做 UI。
- 没改 `posterior()`、`tier()` 阈值、`hero_win_rates()` 公式——只改表达、边界、测试口径。
- 没合并 `main`，没打任何 accepted 标签。

## 两个我认为需要负责人知道的口径限制

1. **分档是启发式**。1pp 是展示阈值，`is_statistical_test` 明确为 false；
   408/409 的相邻对区间重叠，所以分档**不能**被引用为"这两行显著不同"。
   真正能回答的是"这行是否强于位置中位数"（差 2.3–6.8pp）。
2. **`bands` 与旧 `prefix` 不可比**。旧值 1/2 表示"能区分的名次"，
   新值 63/104 表示"首档行数"，方向相反（数值越大表示越分不开）。
   任何把两者直接对比的读法都是错的。
