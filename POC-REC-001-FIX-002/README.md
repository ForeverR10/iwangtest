# POC-REC-001-FIX-002 — 审查镜像

这是产品仓库 `poc/POC-REC-001` 在 `37bc2cb` 的**审查副本**，不是产品提交，不是合并，不是验收。它存在的唯一原因是：产品仓库在私有 Forgejo 上，审查方需要一个能直接用 HTTPS 读到的版本。

上一轮（`POC-REC-001-FIX-001/`）修了六项代码语义，本轮的改动是接着它的第二处：**第一节的开篇结论与同一页的表格互相矛盾，而 81 项检查一条都没拦住**，因为那些检查全在读数字，没有一条在读结论。

## 目录

| 内容 | 用途 |
|---|---|
| `files/` | `37bc2cb` 上**实际变更的 5 个文件**，逐字节副本，子路径与仓库内一致 |
| `changes.patch` | `b178482..37bc2cb`，5 文件 +322/−25，31,661 B，全 LF |
| `MANIFEST.json` | 基/头 commit 与子树哈希、逐文件 `sha256_base` / `sha256_head` / `git_blob_sha1_head` |
| `CHECKSUMS.sha256` | 包内每个文件（除自身）的 sha256，路径相对仓库根 |
| `REVIEW-NOTES.md` | 这一轮改了什么、守卫怎么算、负向验证的归属 |
| `semantic-negative.txt` | 七种变异下各自被哪条检查拦下 |
| `test-output.txt` | `test_recommend.py` 35/35 与 `recheck.py` 100/100 的实跑尾部 |
| `verify-output.txt` | 补丁反向/正向都落在正确一侧的完整记录 |

`poc/POC-REC-001` 在 `b178482` 有 13 个文件，本轮只动 5 个。其余 8 个没变，去 `POC-REC-001-FIX-001/files/` 读，或按 `verify-output.txt` 第 2 步重建 13 文件的树。

## 三分钟读完

1. `files/README.md` 第 11–33 行：新结论。开篇第一句就是结论，表格多了一列「TOP5 内部不重叠相邻对」，五位置全为 `0 / 4`。
2. `files/tools/recheck.py` 里搜 `semantic:`：14 条检查，先算数据条件再判句子。
3. `semantic-negative.txt`：把旧结论塞回去 / 删掉结论 / 把结论挪到文末 / 改任一派生数字，各自被哪一条拦下。
4. `REVIEW-NOTES.md` 第三节：`2.3–6.8pp` 这个数字为什么不可能复算，以及它被换成了哪两个有定义的量。

## 一致性怎么核

```bash
sha256sum -c POC-REC-001-FIX-002/CHECKSUMS.sha256   # 在仓库根跑，12/12 OK
```

逐文件 sha256 在 `MANIFEST.json` 的 `files[].sha256_head`；对得上 `files/` 与 `CHECKSUMS` 两处，就等于拿到了 `37bc2cb` 那 5 个文件的字节。

## 边界

产品侧未动：`main` 仍 `c659a9b`，`task/REC-001` 仍 `5ce2eae`，`task/REC-001-FIX-001` 仍 `b178482`，本轮只新建 `task/REC-001-FIX-002` = `37bc2cb`。未合并、未打标签、未验收。
