# 讨论起草小结｜C02

| 指标 | 值 |
|---|---|
| case_id | C02 |
| status | ok |
| body_source | baseline |
| char_count | 630 |
| word_range | 600-800 |
| in_range | true |
| paragraphs | 5 |
| sentences | 14 |
| language | zh |
| outline_total | 7 |
| outline_fact | 3 |
| outline_unverified | 3 |
| outline_recommendation | 1 |
| boundary_covered | 4 |
| boundary_total | 4 |
| evidence_rows | 15 |
| claim_rows | 14 |
| issues | 0 |
| uncertainties | 3 |

## 提纲判定（7 条）

| 编号 | 判定 | 来源状态 | 规则 | 锚定记录 | 提纲原句 |
|---|---|---|---|---|---|
| O01 | fact | read | read_status+numeric_hit | R01,R06,R02 | Cu2O 衍生催化剂在 -1.1 V vs RHE 下 CO 法拉第效率为 71% |
| O02 | fact | read | read_status+wording_coverage | R02 | 粗糙化处理后 C2 产物比例提升 |
| O03 | fact | read | read_status+numeric_hit | R03,R04 | 12 h 恒电位电解后电流密度保持原值的 88% |
| O04 | unverified | missing | source_status:missing | R05,R02 | 电解液中 K+ 浓度对 C2/C1 选择性的影响尚未取得数据 |
| O05 | unverified | unread | source_status:unread | R04,R06 | 原位拉曼所测表面 Cu+ 物种在反应 1 h 内是否完全还原 |
| O06 | unverified | access_failed | source_status:access_failed | R07,R01 | 不同电位区间的产物分布差异是否由局部 pH 变化主导 |
| O07 | recommendation | read | forward_marker_without_numeric_hit | R03,R08 | 建议后续结合流动池与气体扩散电极进一步放大电流 |

## 边界清单（共 4 条，保留 4 条）

| 编号 | 类型 | 记录（材料 行） | 覆盖率 | 保留 | 原文 |
|---|---|---|---|---|---|
| B01 | limitation | R04（research_records.md 第 6 行） | 1.000 | true | 所有电解测试均在同一批电极上完成，每个电位点只测一次，未做多次平行取样。 |
| B02 | limitation | R05（research_records.md 第 7 行） | 1.000 | true | 电解液中 K+ 浓度梯度实验未进行，C2/C1 选择性随 K+ 变化的数据缺失。 |
| B03 | design | R06（research_records.md 第 8 行） | 1.000 | true | 原位拉曼仅在开路与 -1.1 V 两个状态采集，反映反应中间态的连续谱未采集。 |
| B04 | limitation | R07（research_records.md 第 9 行） | 0.964 | true | 不同电位区间局部 pH 的原位测量受参比电极位置限制，未能开展。 |

## 审计发现

无。

## 待核实与不确定性（3 条）

- O04（missing）：电解液中 K+ 浓度对 C2/C1 选择性的影响尚未取得数据
- O05（unread）：原位拉曼所测表面 Cu+ 物种在反应 1 h 内是否完全还原
- O06（access_failed）：不同电位区间的产物分布差异是否由局部 pH 变化主导

## 产物清单（10 件）

| 文件 | 用途 |
|---|---|
| result.json | 外层契约结果（case_id / status / result / evidence / claim_ledger / boundary / audit / uncertainties / reproducibility） |
| discussion.md | 交付的讨论正文（纯文本，可直接继续编辑） |
| claim_ledger.json | 逐句台账（S01…：claim_type、anchors、evidence_coverage、checks） |
| audit.json | 七项审计结论与计数（ok / checks / issues / sentence_types） |
| evidence.json | 锚点明细（记录行带 material+line；提纲行 id 为 claim:<提纲编号>） |
| boundary.json | 边界清单（类型、原文、材料与行号、覆盖率、是否保留） |
| plan.json | 提纲三分类明细与判定规则（fact / unverified / recommendation） |
| summary.md | 一页小结（指标表 + 提纲判定表 + 边界表 + 审计发现 + 产物清单） |
| run-log.json | 确定性流水线日志（步骤、输入、输出、计数；无墙钟时间） |
| manifest.json | 其余九件产物的 sha256 与字节数（不含自身） |
