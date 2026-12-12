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
| `POC-DRAFT-001-R1/` | `268009f` → `6f2a019` | 待复审 |
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 复审未通过（问题见 R1 说明） |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `POC-DRAFT-001-R1/`（修正两条业务约束）：

1. `POC-DRAFT-001-R1/REVIEW-NOTES.md` —— 两个问题的确认、修法、同槽位规则、测试与变异
2. `POC-DRAFT-001-R1/changes.patch` —— 本轮增量（5 文件 +479/−40）
3. `POC-DRAFT-001-R1/changes-from-baseline.patch` —— 相对主线 `cb9ba46` 的累积（6 文件 +1663）
4. `POC-DRAFT-001-R1/changed-files/` —— `draft_model.py`、`test_draft001.py`、`probe_draft001_mutations.py`、`README.md` 全文
5. `POC-DRAFT-001-R1/reports/draft001-report.json` —— 35/35，`commit=6f2a019`、`dirty=false`
6. `POC-DRAFT-001-R1/evidence/mutation-results.txt` —— 9 项变异逐项的红色用例清单
7. `POC-DRAFT-001-R1/MANIFEST.json` —— commit、分支、测试结论、逐文件 sha256

上一轮 `POC-DRAFT-001/` 保留原样，不再改写。

## 地址

```
https://github.com/ForeverR10/iwangtest/blob/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-DRAFT-001-R1/REVIEW-NOTES.md
```

本仓库是公开的。任何写进这里的材料都视为可公开内容。
