# Review mirror for DotaBpAssistant

只读审查镜像。产品仓库（Forgejo，私有）不在此镜像；此仓库只放**每次交付的评审材料**，
供外部审查工具通过 HTTPS 读取。不含密钥、凭据、游戏原始截图或完整产品代码树。

## 约定

- 每次交付一个目录：`<任务编号>/`，例如 `POC-DRAFT-001/`
- 目录内文件名一律 ASCII，内容 UTF-8
- 每个交付目录都自带 `MANIFEST.json` 与 `CHECKSUMS.sha256`，可逐字节核对
- 交付目录一旦验收通过不再改写；后续修正放在新目录，旧目录保留

## 交付索引

| 交付 | 基线 → 头部 | 状态 |
|---|---|---|
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 待复审 |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `POC-DRAFT-001/`：

1. `POC-DRAFT-001/REVIEW-NOTES.md` —— 任务、基线、做了什么、关键决策、测试与环境发现
2. `POC-DRAFT-001/changes.patch` —— 相对基线的累积 diff（5 文件 +1224/−0）
3. `POC-DRAFT-001/changed-files/` —— 变更后的完整源文件（`draft_model.py`、`test_draft001.py`、`README.md`）
4. `POC-DRAFT-001/reports/` —— `draft001-report.json`（27/27）及 CV 侧五份原样报告
5. `POC-DRAFT-001/evidence/mutation-results.txt` —— 六项源码变异的捕获结果
6. `POC-DRAFT-001/evidence/cv-suite-environment-drift.txt` —— **DOTA2 客户端更新导致 CV 侧读实时客户端的用例失效**的归因证据
7. `POC-DRAFT-001/MANIFEST.json` —— commit、分支、测试结论、逐文件 sha256

## 地址

```
https://github.com/ForeverR10/iwangtest/blob/main/POC-DRAFT-001/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-DRAFT-001/REVIEW-NOTES.md
```

本仓库是公开的。任何写进这里的材料都视为可公开内容。
