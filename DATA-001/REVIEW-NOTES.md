# DATA-001 审查指南

结论先行：**GO，带三条硬边界**。STRATZ（免费 Default Token）能支撑"当前版本 + 高分段 + 分位置"
的英雄统计，含真实对线、Counter、Synergy；OpenDota 只能做辅助。

三条边界：
1. Counter / Synergy 只到 `bracketBasicIds:[DIVINE_IMMORTAL]`，**不能单切 Immortal**；单切 Immortal 的只有 `winWeek`。
2. 7.42a（id 192）在 `winGameVersion` 无行，最新只有 7.42（id 191）——"当前版本"只能用 `winWeek` 周桶。
3. 最薄格 37 场、Counter 单对位最少 4 场 < 30；不设样本门槛会拿到 1 场 56.4 分的"顶级协同"。

## 建议按这个顺序复核

1. `reports/data001-report.json` 的 `p0` / `p1`：每格 status 是否被对应 evidence 支撑。
   重点看三格：`Divine / Immortal 段位筛选`（STRATZ=available / OpenDota=unavailable）、
   `Synergy / 阵容组合`（available / unavailable）、`Immortal Draft 可识别性`（两源 unavailable）。
2. `reports/data001-report.json` 的 `anomalies`：4 条，其中两条是同一个坑——
   英雄 2 省略 `positionIds` 时样本 3.26×/5.65×、胜率 65.9%/64.3%，逐位置合计是 46.4%/47.3%。
   这不是笔误，是接口行为，所以报告里写的是"无位置聚合不可信"。
3. `samples/synergy_1.json`：`with` 里未过滤第一名 hero 89 只有 **1 场**、synergy 56.395；
   n≥30 后第一名是 hero 108、70 场、13.233。用于证明"组合分数必须配样本门槛"。
4. `samples/lane_safelane.json`：`win+loss+draw+stompWin+stompLoss == matchCount` 在 124 行上成立，
   说明 **stomp 是独立分类而非 win/loss 子集**——这是"真实对线 vs 全场对阵"最容易读错的地方。
5. `samples/opendota_herostats_subset.json`：`bracket_totals["8"]` 为 `{"pick":0,"win":0}`，
   而 B7 有 296 万。这是 OpenDota 判 unavailable 的唯一依据，请核对这个 0 不是缺失字段而是恒空。

## 离线复跑（不需要令牌）

```bat
cd poc\POC-DATA-001
python tools\data001_report.py
python tools\test_data001.py
```

`test_data001.py` 38 项断言全部只读 `samples/`，会逐条复核上表结论，包括
"样本中不含 Bearer/JWT"这一项。报告与断言输出不入库，可由脚本重建。

## 目录

```
REVIEW-NOTES.md            本文件
changes.patch              00c95fc..bebbb26（本轮全部改动）
changed-files/             4 个脚本 + README + 结论文档的完整版
reports/                   data001-report.json（可用性表）、data001-tests.json（38 项）
samples/                   38 份原始 API 返回 + _meta.json（每条的查询文本与 HTTP 状态）
evidence/                  P0/P1 表、异常、交叉核对、限流响应头、脱敏检查
MANIFEST.json              文件清单
CHECKSUMS.sha256           清单的 sha256（含 MANIFEST 自身）
```

## 明确未验证

- 真实游戏识别准确率：仍沿用 CV-006 边界，未验收。
- Immortal Draft：两源都无模式枚举或标志位，只有 `pickBans.order`；**没有标签就不判定**。
- 未做全量英雄抓取、未批量下载历史比赛、未购买任何套餐、未绕过限流。
- 未建库、未写更新器、未设计推荐算法。
