# POC-DATA-001 免费数据源验证

一句话：**免费额度能拿到"当前版本 + 高分段（Divine/Immortal）+ 分位置"的英雄统计，
但 Counter/Synergy 只能取到 `DIVINE_IMMORTAL` 合并档**，所以推荐模型必须按这条边界设计。

- 详细结论、口径辨析、额度与风险：`docs/DATA-001-免费数据源验证.md`
- 可用性表与全部指标：`testdata/data001-report.json`（由 `tools/data001_report.py` 生成）
- 原始返回样本：`samples/*.json`（每条查询文本记在 `samples/_meta.json`）

## 怎么复跑

```bat
:: 1) 令牌放仓库外（Steam 登录 https://stratz.com/api 取 Default Token，免费）
::    C:\Users\<you>\.workbuddy\secrets\stratz_token.txt
python tools\stratz_probe.py                    :: 30 个查询，落 samples/
python tools\opendota_probe.py --proxy http://127.0.0.1:7890
python tools\data001_report.py                  :: 生成可用性表，写 testdata/
python tools\test_data001.py                    :: 38 项离线断言，不需要网络
```

`test_data001.py` 与 `data001_report.py` **不访问网络**，只读 `samples/`，
所以复审时不需要令牌也能验证结论。

## 目录

```
tools/stratz_probe.py      STRATZ GraphQL 探针（令牌只从环境/仓库外文件读，不打印）
tools/opendota_probe.py    OpenDota 探针（匿名，记录限流响应头）
tools/data001_report.py    样本 -> 可用性表/指标/anomalies
tools/test_data001.py      离线断言（38 项）
samples/                   原始响应 + _meta.json（HTTP 状态、字节数、查询文本）
docs/                      结论与证据说明
```

## 三条必须遵守的边界

1. Counter / Synergy 只到 `DIVINE_IMMORTAL`，不能声称是 Immortal 单档。
2. 当前补丁（7.42a）在 `winGameVersion` 尚无行；"当前版本"只能用 `winWeek` 周桶。
3. 任何统计都要带最小样本门槛：本次抽样里出现过 1 场 56.4 分的"顶级协同"和 37 场的胜率格。
