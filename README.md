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
| `DATA-003-S0/` | `0cf85f1` → `b01978d` | 待代码复审（任务 A 已收尾） |
| `DATA-002-S0-R1/` | `7e36166` → `913c2d6` | 验收关闭，**PARTIAL GO** |
| `POC-DRAFT-001-R1/` | `268009f` → `6f2a019` | 待复审 |
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 复审未通过（问题见 R1 说明） |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `DATA-003-S0/`（位置级 Counter / Synergy 可用性，含本轮四个缺陷的修正）：

1. `DATA-003-S0/INDEX.md` —— 交付范围、结论（0 可用对子）、三条复现命令
2. `DATA-003-S0/REVIEW-NOTES.md` —— 审查三点逐条答复；本轮自己发现并修正的四个缺陷
3. `DATA-003-S0/changes.patch` —— 相对 `0cf85f1` 的完整差异（8 文件 +6164）
4. `DATA-003-S0/tools/` —— `pairs_model.py`、`pairs_cli.py`、`test_pairs.py`、`recheck.py`
5. `DATA-003-S0/out/` —— `summary.json`、`pairs-observed.csv`、`coverage.csv`
6. `DATA-003-S0/test-output.txt` —— 20/20 与 64/64 的实跑输出
7. `DATA-003-S0/MANIFEST.json` —— commit、分支、测试结论、逐文件 sha256

上一轮 `DATA-002-S0-R1/` 保留原样，不再改写。
7. `POC-DRAFT-001-R1/MANIFEST.json` —— commit、分支、测试结论、逐文件 sha256

上一轮 `POC-DRAFT-001/` 保留原样，不再改写。

## 地址

```
https://github.com/ForeverR10/iwangtest/blob/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
```

本仓库是公开的。任何写进这里的材料都视为可公开内容。
