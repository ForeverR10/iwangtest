# DATA-001-R1 审查说明

分支：`task/DATA-001`　提交：`f735993`（R1）　首轮：`bebbb26`
基线：`00c95fc`（=`accepted-poc-cv-006`）　`main` **未动，未合并，未打 accepted 标签**

## 这次改了什么（对照你的四点要求）

| 你的要求 | 落地位置 | 结果 |
|---|---|---|
| Counter / Synergy 的 P0 改为 `partial`，写明合并段位、非位置专属 | `reports/data001-report.json` → `p0[3]`、`p0[4]` | `available` → `partial`，`scope.brackets=[DIVINE_IMMORTAL]`、`scope.position_specific=false`，证据文本逐字写明 |
| 当前版本统计补说明：`winWeek` 是周窗口、样本 5 个英雄 | `p0[0]` + 新增 `probe_scope` | 该格也由 `available` 改为 `partial`；`evidence` 写"不是按 7.42a 补丁过滤""只抽样 5/128 个英雄" |
| 对线数据明确标记合并档 | `p0[6]`、`p1[0]` | 两格均由 `available` 改为 `partial`，`scope.brackets=[DIVINE_IMMORTAL]` |
| 同步报告、测试断言、简短说明；不扩大抓取 | 见下 | 断言 38 → **53**；新增 10 条对照查询（不换英雄/不加周/不批量）；文档同步 3 处 |

另外把 `scope` 做成**结构约束**而非散文：每格都带 `brackets` / `position_specific` / `window`，
并有断言 `no_merged_bracket_cell_is_ever_available`——只要哪一格在合并档下标了 `available`，测试就红。
这样后续开发者"只看机器报告"也不会再误判。

## 顺带发现并纠正了三处口径（第 2 条是首轮我自己的错）

1. **`week` 输入与回显不是同一套编码。** 传 `1796256000`（Unix 周起始秒）回显 `week: 2970`
   （= `1796256000 / 604800`，周序号）；传 `2970` 或 `2971` 直接返回 `[]`。首轮把回显的
   `2971` 当成"某个 Unix 周"，其实它是周序号。
2. **`laneOutcome` 行里的 `bracketBasicIds` 回显是废字段。** 请求 `DIVINE_IMMORTAL`、
   `HERALD_GUARDIAN`、不传，三次回显**全是** `UNCALIBRATED`。首轮把请求文本里的
   `bracketBasicIds:[DIVINE_IMMORTAL]` 当成"段位归属的证据"是错的——段位是否生效只能看总量。
   已写入 `anomalies`，并有断言 `the_echoed_bracket_field_is_inert` 钉住。
   好消息：过滤**确实生效**（见下表三档总量），所以"合并档"这个标签本身没冤枉它。
3. **省略 `week` 拿到的是残周。** counter 23,025 vs 整周 116,390、synergy 18,476 vs 93,108、
   lane 8,681 vs 43,039 —— 比值 0.198 / 0.198 / 0.202。也就是说**不传 `week` 时样本会悄悄缩到约 1/5，
   接口不告警、字段也不标"残周"**。这条比"合并档"更容易让下游算错，已写进 anomalies 与文档 §3.4。

另外确认了一个不能做的动作：`matchCountVs` 恒等于 `Σ vs[].matchCount`，它是**对位次数不是场次**，
与 `winWeek` 同周场次比 3.31 倍且非整数，**不能除以 5 折算**。

## 建议按这个顺序复核（5 步，都不需要令牌）

1. `reports/data001-report.json`：`p0` 7 行逐行看 `status` + `scope`，确认 Counter/Synergy/
   对线/当前版本四格都是 `partial`，且 `scope.brackets` 不再是 `IMMORTAL`。
2. `evidence/scope-controls.json`：三组对照实验的原始数字
   （lane 8,681/4,563/65,987；counter 116,390/68,630/923,385；残周比值 0.198/0.198/0.202）。
3. `evidence/argument-surface.txt`：introspection 出来的字段参数表——`matchUp` /
   `heroVsHeroMatchup` 确实没有 `positionIds`，"非位置专属"是 schema 决定，不是本轮没查。
4. `evidence/anomalies.json`：8 条，其中 4 条是 R1 新增（残周、回显废字段、计数单位、week 编码）。
5. `samples/lane_bracket_low.json` 与 `samples/lane_no_bracket.json`：想看原始返回就看这两份，
   与 `lane_safelane.json` 只差一个段位参数。

## 离线复跑（无网络、无令牌）

```bat
python tools\data001_report.py                        :: 重建报告
python tools\test_data001.py --json testdata\data001-tests.json   :: 53 项
```

`tools\stratz_probe.py` 新增 `r1` / `r1ctl` / `r1ctl2` / `r1ctl3` 四个探针组共 10 条查询，
需要令牌才能重跑；**复现 R1 结论不需要令牌**，因为原始返回已全部落在 `samples/`。

## 仍未验证（不要当成已通过）

- 全 128 英雄的覆盖率、缺失率、低样本分布——只证明过 5 个英雄。
- `DIVINE_IMMORTAL` 是否**严格等于** `winWeek` 的 `IMMORTAL + DIVINE` 之和——只证明了它比全池窄，
  没有证明它的构成。
- Immortal 单档的 Counter / Synergy——schema 不给，只能另立任务自建聚合（DATA-002）。
- Immortal Draft 识别——两源都无标志位，保持 NO-GO。

## 目录

```
REVIEW-NOTES.md            本文件
changes.patch              bebbb26..f735993 增量（R1 的全部改动）
changes-from-baseline.patch 00c95fc..f735993 全量（含首轮）
changed-files/             R1 触及的 6 个文件全文
reports/                   data001-report.json（schema_version 2）、data001-tests.json（53/53）
samples/                   48 份原始返回 + _meta.json（每条查询文本可复跑）
evidence/                  p0-p1-table.txt、scope-controls.json、argument-surface.txt、
                           anomalies.json、cross-check.json、limits-and-auth.txt、secret-scan.txt
MANIFEST.json / CHECKSUMS.sha256
```
