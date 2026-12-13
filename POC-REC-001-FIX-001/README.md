# POC-REC-001-FIX-001 — 审查镜像副本

**这是一个已存在的产品提交的只读副本，不是产品提交、不是合并、不是验收。**

它存在的唯一原因：上一轮 `POC-REC-001/` 是最初版本（`526ab78`），
而 REC-001-FIX-001 的修正提交 `b178482` 只在私有 Forgejo 上。
没有这个目录，审查方在 GitHub 上只能读到旧代码，看不到本轮改动。

## 一、坐标

| 项 | 值 |
|---|---|
| 任务 | REC-001-FIX-001 |
| 产品仓库 | Forgejo `ssh://git@106.54.204.9:2222/iwang/DotaBpAssistant.git` |
| 基线 | `task/REC-001` = `5ce2eae70200555a27224b84f06b186bfeb7719c` |
| 头部 | `task/REC-001-FIX-001` = `b178482b25a6c262cbba795aa44fe9f55a9b505f` |
| 目录子树 | 基线 `0dd457413b011caf8d3db9bdf720aeeaf41233f4` → 头部 `1a30211739fd21645a2559fa5c884d7b8ef71f9b` |
| `main` | `c659a9bcf767c9ee9f2b3334ecbbd1998c02222d`，未移动 |
| 变更规模 | 13 文件，+966 / −499 |
| 产品仓路径 | `poc/POC-REC-001/` |

镜像侧提交 SHA 见交付报告；本目录内容由 `CHECKSUMS.sha256` 固定，
不随镜像提交信息变化。

## 二、这里有什么

| 文件 | 是什么 |
|---|---|
| `files/` | `b178482` 的 **13 个文件逐字副本**，子路径与仓库内一致（`files/tools/recommend.py` ↔ `poc/POC-REC-001/tools/recommend.py`）。要在浏览器里读新代码，读这里 |
| `changes.patch` | `5ce2eae..b178482` 的 unified diff，117,515 字节，全 LF（0 个 CR） |
| `MANIFEST.json` | 基线与头部 SHA、树哈希、逐文件 `sha256_base` / `sha256_head` / `git_blob_sha1_head` |
| `CHECKSUMS.sha256` | 本目录每个文件的 sha256（根相对路径，不含自身） |
| `REVIEW-NOTES.md` | 六项修正分别在哪个文件哪一行，以及支撑数字 |
| `test-output.txt` | `test_recommend.py` 与 `recheck.py` 的实跑输出（28/28、81/81） |
| `cli-output.txt` | 位置 2 的完整终端输出 + 四个拒绝用例的真实报错与 exit code |
| `verify-output.txt` | 补丁重现头部树的验证记录 |

## 三、怎么核对（三步，互不依赖）

**第 1 步：确认 patch 能落在基线副本上**

在镜像仓库根目录执行（`POC-REC-001/` 就是基线副本）：

```
git apply --check -p2 POC-REC-001-FIX-001/changes.patch
```

`-p2` 是因为补丁路径形如 `a/poc/POC-REC-001/tools/recommend.py`，要剥掉 `a/` 和 `poc/` 两层。
无输出即通过。

**第 2 步：逐文件比对内容**

`MANIFEST.json` 里每个文件都有 `sha256_head`。对 `files/<子路径>` 逐个算 sha256 比即可。
`verify-output.txt` 第 2 段是这条比较的实跑记录：13/13 一致，
同时比对的是"把 patch 打到 `POC-REC-001/` 副本后得到的文件"，所以它同时验证了
"副本 + patch = files/" 和 "files/ = 头部"。

**第 3 步：树级身份（这一条需要 Forgejo 访问，作者侧完成）**

把基线提交的 `poc/POC-REC-001` 导出、`git add`、读子树哈希 → `0dd4574…`；
打上 `changes.patch`、再 `git add`、再读 → `1a30211…`。
而 `1a30211…` 正是从 Forgejo 远端 `b178482` 取回的同一棵树。
即：两侧在 **git 对象层**一致，不只是文本看起来一样。

## 四、和旧目录的关系

`POC-REC-001/` **原样保留，未改动一个字节**。它是本次改动的基线，
两者对比就是本轮 diff。本目录不覆盖它、不替换它。

注意：`POC-REC-001/` 除了产品树的 13 个文件，还带了三个**审查专用**项——
`s0/`（内置参考工具与样本）、`cli-output.txt`、`test-output.txt`。
所以**不要对整个目录算树哈希**去比 `0dd4574…`/`1a30211…`，那只覆盖产品树；
要比就比 13 个文件。`verify-output.txt` 第 4 段写了这件事。

## 五、这里没有什么

- **没有 `s0/`**：本次提交没动它，且 `POC-REC-001/s0/` 已有同一份内容。
  因此本目录**不能独立跑测试**——要跑，把两个目录拼起来，或用产品仓库。
  本轮按要求没有重跑全套回归，`test-output.txt` 只含本次实际执行的两个脚本。
- **没有产品历史**：只复制本提交触及的 13 个文件，不做完整仓库镜像。
- **没有密钥、凭据、游戏截图**：本仓库公开。

## 六、状态

**待第二轮代码审查。** 未合并、未打任何 accepted 标签、`main` 未移动。
审查通过与否由项目负责人决定；本目录不构成验收。
