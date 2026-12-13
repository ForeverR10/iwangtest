# POC-REC-001-FIX-003 — 审查镜像

这是产品仓库 `poc/POC-REC-001` 在 `d764855` 的**审查副本**，不是产品提交，不是合并，不是验收。它存在的唯一原因是：产品仓库在私有 Forgejo 上，审查方需要一个能直接用 HTTPS 读到的版本。

上一轮（`POC-REC-001-FIX-002/`）把结论改对了方向，但把判定口径搞错了：它只数 TOP5 内部的**相邻对**（4 对，全部重叠），却据此断言头部候选之间都不存在区间分离。位置 4 的第 1 名与第 5 名不相邻，区间并不重叠——相邻口径看不见它。本轮的改动就是换口径、补数字、并把守卫改成按数据生成结论。

## 目录

| 内容 | 用途 |
|---|---|
| `files/` | `d764855` 上**实际变更的 6 个文件**，逐字节副本，子路径与仓库内一致 |
| `changes.patch` | `37bc2cb..d764855`，6 文件 +628/−179，62,355 B，全 LF |
| `MANIFEST.json` | 基/头 commit 与子树哈希、逐文件 `sha256_base` / `sha256_head` / `git_blob_sha1_head` |
| `CHECKSUMS.sha256` | 包内每个文件（除自身）的 sha256，路径相对仓库根 |
| `REVIEW-NOTES.md` | 这一轮改了什么、两种口径差在哪、守卫怎么算、负向验证的归属 |
| `semantic-negative.txt` | 8 种变异各自被哪条检查拦下（从 `test-output.json` 派生） |
| `test-output.txt` | `test_recommend.py` 44/44 与 `recheck.py` 114/114 的实跑输出；`test-output.json` 是同一次运行的机读版本 |
| `verify-output.txt` | 补丁前向/反向、`files/` 与提交的逐文件比对 |

`poc/POC-REC-001` 在 `37bc2cb` 有 13 个文件，本轮只动 6 个。其余 7 个没变：其中 5 个在 `POC-REC-001-FIX-002/files/`，全部 13 个在 `POC-REC-001-FIX-001/files/`。

## 三分钟读完

1. `files/README.md` 第 11–41 行：第一节。开篇第一句是结论，由 `out/` 生成；表格有两列重叠数（相邻 `0 / 4`、两两 `0 或 1 / 10`）；下面一段把两种口径分开数，再一段给出位置 4 那一对的四个区间端点。
2. `files/tools/recheck.py` 搜 `def lead_sentence`、`def pair_figures`、`def top_pairwise`：判定口径与结论生成都在这里。
3. `files/out/summary.json` 搜 `top_pairwise`：10 对/位置、50 对合计、1 对不重叠，含那一对的位置、名次、英雄与四个端点。
4. `semantic-negative.txt`：改名、改数、删句、恢复旧断言，各自被哪条拦下。

## 一致性怎么核

```bash
sha256sum -c POC-REC-001-FIX-003/CHECKSUMS.sha256   # 在仓库根跑，14/14 OK
```

逐文件 sha256 在 `MANIFEST.json` 的 `files[].sha256_head`；它对得上 `files/` 与 `CHECKSUMS` 两处，就等于拿到了 `d764855` 那 6 个文件的字节。

补丁的两个方向见 `verify-output.txt`。**有一个坑必须说**：本机上直接跑 `git apply` 会把新增的每一行改写成 CRLF（`core.autocrlf=false` 也没拦住），于是树哈希对不上而内容其实一致。要复现就带上 `git -c core.autocrlf=false apply ...`，导出/`add` 时同理。`files/` 里的文件本身是全 LF（`MANIFEST.files[].cr_bytes` 全为 0）。

`files/` 只有 6 个文件，所以它自己的树哈希**不等于** `poc/POC-REC-001` 的子树哈希；这一点在 `MANIFEST.tree_identity.caveat` 里写明，等价性用逐文件比对（`verify-output.txt` 第 2、3 步）。

## 边界

产品侧未动：`main` 仍 `c659a9b`，`task/REC-001` 仍 `5ce2eae`，`task/REC-001-FIX-001` 仍 `b178482`，`task/REC-001-FIX-002` 仍 `37bc2cb`；本轮只新建 `task/REC-001-FIX-003` = `d764855`。未合并、未打标签、未验收。
