# Review mirror for DotaBpAssistant

只读审查镜像。产品仓库（Forgejo，私有）不在此镜像；此仓库只放**每次交付的评审材料**，
供外部审查工具通过 HTTPS 读取。不含密钥、凭据、游戏原始截图或完整产品代码树。

## 约定

- 每次交付一个目录：`<任务编号>/`，例如 `POC-DRAFT-001-R1/`
- 目录内文件名一律 ASCII，内容 UTF-8
- 每个交付目录都自带 `CHECKSUMS.sha256`（根相对路径），可逐字节核对；
  近几轮的目录另有 `MANIFEST.json`，写明基线/头部 SHA 与逐文件指纹。
  `POC-REC-001/` 是早期目录，只有前者，没有 `MANIFEST.json`
- 交付目录一旦验收通过不再改写；后续修正放在新目录，旧目录保留

## 交付索引

| 交付 | 基线 → 头部 | 状态 |
|---|---|---|
| `POC-REC-001-FIX-002/` | `b178482` → `37bc2cb` | **待第三轮审查**（修正第一节结论 + 语义守卫；镜像副本，非产品提交） |
| `POC-REC-001-FIX-001/` | `5ce2eae` → `b178482` | 第二轮审查未通过（第一节结论与表格矛盾），作为基线原样保留 |
| `POC-REC-001/` | `86d4f47` → `5ce2eae` | 已被 FIX-001 取代，作为基线原样保留（一个字节未改） |
| `DATA-003-S0-R2/` | `0cf85f1` → `86d4f47` | 审查通过，研究阶段收束 |
| `DATA-003-S0/` | `0cf85f1` → `e46dbc6` | 已被 R2 替代（rev 3 只改一处文档笔误） |
| `DATA-002-S0-R1/` | `7e36166` → `913c2d6` | 验收关闭，**PARTIAL GO** |
| `POC-DRAFT-001-R1/` | `268009f` → `6f2a019` | 待复审 |
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 复审未通过（问题见 R1 说明） |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `POC-REC-001-FIX-002/`（修正提交 `37bc2cb` 的只读副本，只含本轮改动的 5 个文件）：

1. `POC-REC-001-FIX-002/files/README.md` 第 11–33 行 —— 新结论，表格多一列「TOP5 内部不重叠相邻对」
2. `POC-REC-001-FIX-002/files/tools/recheck.py` —— 搜 `semantic:`，14 条，先算数据条件再判句子
3. `POC-REC-001-FIX-002/REVIEW-NOTES.md` —— 为什么上一轮没拦住、`2.3–6.8pp` 为什么不可复算、守卫怎么算
4. `POC-REC-001-FIX-002/semantic-negative.txt` —— 七种变异各自被哪条检查拦下（含一条"故意由数字检查拦"）
5. `POC-REC-001-FIX-002/verify-output.txt` —— 补丁反向/正向都落在正确一侧（`1a30211` ↔ `4eed366`）
6. `POC-REC-001-FIX-002/test-output.txt` —— 35/35 与 100/100

上一轮 `POC-REC-001-FIX-001/`（修正提交 `b178482` 的只读副本，13 个文件全在里面）：

1. `POC-REC-001-FIX-001/README.md` —— 坐标、三步核对法、为什么整目录哈希不可比
2. `POC-REC-001-FIX-001/REVIEW-NOTES.md` —— 六项修正分别在哪个文件哪一行，以及支撑数字
3. `POC-REC-001-FIX-001/files/` —— 头部 13 个文件的逐字副本，浏览器里可直接读新代码
4. `POC-REC-001-FIX-001/changes.patch` —— `5ce2eae..b178482`（13 文件 +966/−499）
5. `POC-REC-001-FIX-001/verify-output.txt` —— 补丁重现头部树的实跑记录（`0dd4574` → `1a30211`）
6. `POC-REC-001-FIX-001/test-output.txt`、`cli-output.txt` —— 28/28、81/81 与终端输出

基线 `POC-REC-001/`（第一个产品形态，用于和上面逐文件对比）：

1. `POC-REC-001/INDEX.md` —— 五个位置的结论表、复现命令、没改动的东西
2. `POC-REC-001/REVIEW-NOTES.md` —— 三个设计决策（下界排序、可区分名次、证据不足是返回值）
3. `POC-REC-001/README.md` —— 口径表、五个位置名单、真实陷阱、限制
4. `POC-REC-001/changes.patch` —— `86d4f47..5ce2eae`（13 文件 +5,007）
5. `POC-REC-001/tools/` —— 六个模块，含 `pairs_model.py`；`s0/` 自带样本，可脱离私有仓库运行
6. `POC-REC-001/cli-output.txt`、`test-output.txt` —— 实跑输出（24/24、55/55）
7. `DATA-003-S0-R2/out/` —— `summary.json`、`pairs-observed.csv`、`coverage.csv`
8. `DATA-003-S0-R2/test-output.txt` —— 24/24 与 88/88 的实跑输出

`POC-REC-001/` 的 `INDEX.md`、`REVIEW-NOTES.md` 里的 `24/24`、`55/55` 是它自己那一轮的实测值，
未改写；FIX-001 是 `28/28`、`81/81`，FIX-002 是 `35/35`、`100/100`，三轮之间不需要一致。

上一轮 `DATA-003-S0/` 与 `DATA-002-S0-R1/` 保留原样，不再改写。

上一轮 `POC-DRAFT-001/` 保留原样，不再改写。

## 地址

```
https://github.com/ForeverR10/iwangtest/blob/main/POC-REC-001-FIX-002/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/POC-REC-001-FIX-002/files/tools/recheck.py
```

本仓库是公开的。任何写进这里的材料都视为可公开内容。
