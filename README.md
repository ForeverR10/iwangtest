# Review mirror for DotaBpAssistant

只读审查镜像。产品仓库（Forgejo，私有）不在此镜像；此仓库只放**每次交付的评审材料**，
供外部审查工具通过 HTTPS 读取。不含密钥、凭据、游戏原始截图或完整产品代码树。

## 约定

- 每次交付一个目录：`<任务编号>/`，例如 `POC-CV-005-R2/`
- 目录内文件名一律 ASCII，内容 UTF-8
- 每个交付目录都自带 `MANIFEST.json` 与 `CHECKSUMS.sha256`，可逐字节核对
- 交付目录一旦验收通过不再改写；后续修正放在新目录，旧目录保留

## 交付索引

| 交付 | 基线 → 头部 | 状态 |
|---|---|---|
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 待复审 |
| `POC-CV-005-R1/`（未发布） | `676b7b7` → `3cebf4c` | 复审未通过 |

## 怎么读

1. `POC-CV-005-R2/REVIEW-NOTES.md` —— 任务、基线、本轮改了什么、为什么
2. `POC-CV-005-R2/changes-since-r1.patch` —— 相对 R1 的增量（3 文件 +99/−23）
3. `POC-CV-005-R2/changes.patch` —— 相对基线的累积 diff（4 文件 +1108）
4. `POC-CV-005-R2/changed-files/` —— 变更后的完整源文件，避免只看上下文
5. `POC-CV-005-R2/reports/` —— 五套测试的结构化报告（5 份）
6. `POC-CV-005-R2/evidence/` —— 变异测试与 S1 回归探针的原始输出
7. `POC-CV-005-R2/MANIFEST.json` —— commit、分支、测试结论、逐文件 sha256

## 地址

- 浏览：`https://github.com/ForeverR10/iwangtest/blob/main/POC-CV-005-R2/REVIEW-NOTES.md`
- 原文：`https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-CV-005-R2/REVIEW-NOTES.md`

本仓库是公开的。任何写进这里的材料都视为可公开内容。
