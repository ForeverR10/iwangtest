# Review mirror for DotaBpAssistant

只读审查镜像。产品仓库（Forgejo，私有）不在此镜像；此仓库只放**每次交付的评审材料**，
供外部审查工具通过 HTTPS 读取。不含密钥、凭据、游戏原始截图或完整产品代码树。

## 约定

- 每次交付一个目录：`<任务编号>/`，例如 `POC-DRAFT-001-R1/`
- 目录内文件名一律 ASCII，内容 UTF-8
- 每个交付目录都自带 `MANIFEST.json` 与 `CHECKSUMS.sha256`，可逐字节核对
- 交付目录一旦验收通过不再改写；后续修正放在新目录，旧目录保留

## 交付索引

| 交付 | 基线 → 头部 | 状态 |
|---|---|---|
| `DATA-003-S0-R2/` | `0cf85f1` → `86d4f47` | 待代码复审（替代 `DATA-003-S0`） |
| `DATA-003-S0/` | `0cf85f1` → `e46dbc6` | 已被 R2 替代（rev 3 只改一处文档笔误） |
| `DATA-002-S0-R1/` | `7e36166` → `913c2d6` | 验收关闭，**PARTIAL GO** |
| `POC-DRAFT-001-R1/` | `268009f` → `6f2a019` | 待复审 |
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 复审未通过（问题见 R1 说明） |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `DATA-003-S0-R2/`（样本模式口径 + 平滑参数复核，只改口径不改模型）：

1. `DATA-003-S0-R2/INDEX.md` —— 四项修正一张表、没变的东西、复现命令
2. `DATA-003-S0-R2/REVIEW-NOTES.md` —— 游戏模式审计（1,442 → 365 → 303 → 62）、字段改名、WIN_PRIOR 四档敏感性
3. `DATA-003-S0-R2/changes.patch` —— 本轮增量 `e46dbc6..86d4f47`（6 文件 +480/−29）
4. `DATA-003-S0-R2/changes-from-baseline.patch` —— 相对 `0cf85f1` 的累积差异
5. `DATA-003-S0-R2/tools/` —— `pairs_model.py`、`pairs_cli.py`、`test_pairs.py`、`recheck.py`
6. `DATA-003-S0-R2/out/` —— `summary.json`、`pairs-observed.csv`、`coverage.csv`
7. `DATA-003-S0-R2/test-output.txt` —— 24/24 与 88/88 的实跑输出

上一轮 `DATA-003-S0/` 与 `DATA-002-S0-R1/` 保留原样，不再改写。

上一轮 `POC-DRAFT-001/` 保留原样，不再改写。

## 地址

```
https://github.com/ForeverR10/iwangtest/blob/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
```

本仓库是公开的。任何写进这里的材料都视为可公开内容。
