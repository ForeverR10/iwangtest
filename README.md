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
| `CORE-001-R2/` | `c659a9b` → `2d3871b` | **待复审**（修 R2 新 P1：确认状态绑定英雄；`slots` 里的 null 元素改为文档错误；157 例） |
| `CORE-001-R1/` | `c659a9b` → `cfce376` | 审查**未通过**（一个新 P1 + 一个边界），原样保留——被审的就是这一份 |
| `CORE-001/` | `c659a9b` → `d7c1b08` | 审查**未通过**（两个 P1），原样保留——被审的就是这一份 |
| `POC-REC-001-FIX-003/` | `37bc2cb` → `d764855` | **待审查**（TOP5 两两区间分离 + 由数据生成结论；镜像副本，非产品提交） |
| `POC-REC-001-FIX-002/` | `b178482` → `37bc2cb` | 第三轮审查未通过（只数相邻对，漏掉位置 4 的非相邻分离），作为基线原样保留 |
| `POC-REC-001-FIX-001/` | `5ce2eae` → `b178482` | 第二轮审查未通过（第一节结论与表格矛盾），作为基线原样保留 |
| `POC-REC-001/` | `86d4f47` → `5ce2eae` | 已被 FIX-001 取代，作为基线原样保留（一个字节未改） |
| `DATA-003-S0-R2/` | `0cf85f1` → `86d4f47` | 审查通过，研究阶段收束 |
| `DATA-003-S0/` | `0cf85f1` → `e46dbc6` | 已被 R2 替代（rev 3 只改一处文档笔误） |
| `DATA-002-S0-R1/` | `7e36166` → `913c2d6` | 验收关闭，**PARTIAL GO** |
| `POC-DRAFT-001-R1/` | `268009f` → `6f2a019` | 待复审 |
| `POC-DRAFT-001/` | `cb9ba46` → `268009f` | 复审未通过（问题见 R1 说明） |
| `POC-CV-005-R2/` | `676b7b7` → `cb9ba46` | 已验收（`accepted-poc-cv-005`） |

## 怎么读

最新交付 `CORE-001-R2/`（产品提交 `2d3871b` 的只读副本；基线 `main` 仍是 `c659a9b`，
上一版 `cfce376` 被独立审查判为不通过）——**如果只想看这轮改了什么，从 `revision.patch` 开始**：

1. `CORE-001-R2/revision.patch` —— `cfce376..2d3871b`，5 个文件 +331/−17，这一轮的全部改动
2. `CORE-001-R2/files/src/DotaBpAssistant.Core/Draft/DraftSession.cs` 第 212 行起 —— 确认状态**绑定英雄**的规则：先是一段散文，再是五个分支；注意哪两处**故意**不比对英雄身份，以及为什么那是 Q1
3. `CORE-001-R2/files/tests/DotaBpAssistant.Core.Tests/ConfirmationBindingTests.cs` —— 11 例；`A_reading_of_another_hero_keeps_the_wrong_hero_out_of_the_confirmed_list` 直接把 `ConfirmedHeroes` 读出来验，错误原先就是从那里外溢的
4. `CORE-001-R2/files/src/DotaBpAssistant.Core/Draft/DraftSession.Documents.cs` 第 229 行起 —— `ReadSlots` 的 null 检查（`null_slot`，带下标），以及 `Restore` 其余部分
5. `CORE-001-R2/REVIEW-NOTES.md` —— 两个发现的成因与改法、schema 仍为 3 的理由、我自行决定的 3 处
6. `CORE-001-R2/negative-output.txt` —— 六条反向变异（A–C 是 R1 的，重跑以证明旧修复仍在；D–F 是本轮的）
7. `CORE-001-R2/verify-output.txt` —— 两个补丁各自往返、整树哈希、逐文件比对
8. `CORE-001-R2/test-output.txt` —— 实跑构建与测试（157 通过）

上一版 `CORE-001-R1/` 与最早 `CORE-001/` 都原样保留：它们记录的是被审的那两份，各带当时的缺陷。
要对照读旧代码就进那里，但它们都已不代表当前实现。

这一份和前面几份的运行条件不同：需要 **.NET 10 SDK**（`dotnet test DotaBpAssistant.slnx`），
前面都是纯 Python。`verify.py` 与 `mutations.py` 都用参数传路径，不含本机信息。

再往前 `POC-REC-001-FIX-003/`（修正提交 `d764855` 的只读副本，只含本轮改动的 6 个文件）：

1. `POC-REC-001-FIX-003/files/README.md` 第 11–41 行 —— 结论由数据生成；表格两列重叠数（相邻 `0 / 4`、两两 `0 或 1 / 10`）；位置 4 那一对的四个区间端点
2. `POC-REC-001-FIX-003/files/tools/recheck.py` —— 搜 `def top_pairwise` / `def lead_sentence` / `def pair_figures`：判定口径、结论生成、逐端点校验
3. `POC-REC-001-FIX-003/files/out/summary.json` —— 搜 `top_pairwise`：50 对、1 对不重叠、具体候选与名次
4. `POC-REC-001-FIX-003/REVIEW-NOTES.md` —— 上一轮的错在哪、两种口径差在哪、守卫怎么随数据变
5. `POC-REC-001-FIX-003/semantic-negative.txt` —— 8 种变异各自被哪条检查拦下（含一条"故意由数字检查拦"）
6. `POC-REC-001-FIX-003/verify-output.txt` —— 补丁正向/反向与逐文件比对（`4eed366` ↔ `030d43b`）
7. `POC-REC-001-FIX-003/test-output.txt` —— 44/44 与 114/114

更早 `POC-REC-001-FIX-001/`（修正提交 `b178482` 的只读副本，13 个文件全在里面）：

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
https://github.com/ForeverR10/iwangtest/blob/main/CORE-001-R2/REVIEW-NOTES.md
https://raw.githubusercontent.com/ForeverR10/iwangtest/main/CORE-001-R2/files/src/DotaBpAssistant.Core/Draft/DraftSession.cs
```

要按某个固定版本读（避免 `main` 前进后内容变化），把 `main` 换成该次提交的 SHA 即可。
`.gitattributes` 里有 `<目录>/** -text`，检出与下载都不会做换行转换，所以
`CHECKSUMS.sha256` 是对实际字节算的哈希，直接下载后可在仓库根 `sha256sum -c` 复核。

本仓库是公开的。任何写进这里的材料都视为可公开内容。
