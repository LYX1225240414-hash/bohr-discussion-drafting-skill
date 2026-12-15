# 讨论起草小结｜C03

| 指标 | 值 |
|---|---|
| case_id | C03 |
| status | ok |
| body_source | baseline |
| char_count | 610 |
| word_range | 600-800 |
| in_range | true |
| paragraphs | 5 |
| sentences | 18 |
| language | zh |
| outline_total | 6 |
| outline_fact | 3 |
| outline_unverified | 2 |
| outline_recommendation | 1 |
| boundary_covered | 3 |
| boundary_total | 3 |
| evidence_rows | 14 |
| claim_rows | 18 |
| issues | 0 |
| uncertainties | 2 |

## 提纲判定（6 条）

| 编号 | 判定 | 来源状态 | 规则 | 锚定记录 | 提纲原句 |
|---|---|---|---|---|---|
| O01 | fact | read | read_status+wording_coverage | R01,R03,R08 | 应激组在悬尾实验中不动时间比对照组延长 |
| O02 | fact | read | read_status+numeric_hit | R02,R01 | 两组在旷场实验中的总路程没有差异 |
| O03 | fact | read | read_status+wording_coverage | R03,R01,R08 | 应激组海马 BDNF 蛋白水平下降 |
| O04 | unverified | unread | source_status:unread | R05,R04 | 会不会还有别的因素（如饲养笼位、操作者）影响了行为学结果 |
| O05 | unverified | access_failed | source_status:access_failed | R06 | 第二批动物的糖水偏好数据未能取得，无法判断快感缺失 |
| O06 | recommendation | read | forward_marker_without_numeric_hit | R07 | 建议后续增加雌性动物并延长应激周期 |

## 边界清单（共 3 条，保留 3 条）

| 编号 | 类型 | 记录（材料 行） | 覆盖率 | 保留 | 原文 |
|---|---|---|---|---|---|
| B01 | design | R05（research_records.md 第 7 行） | 1.000 | true | 行为学测试由同一名操作者完成，未采用盲法评分。 |
| B02 | limitation | R06（research_records.md 第 8 行） | 1.000 | true | 第二批动物的糖水偏好实验因设备故障未完成，数据缺失。 |
| B03 | negative | R07（research_records.md 第 9 行） | 0.966 | true | 本研究只纳入雄性动物，应激周期为 21 d，未观察更长周期的效应。 |

## 审计发现

无。

## 待核实与不确定性（2 条）

- O04（unread）：会不会还有别的因素（如饲养笼位、操作者）影响了行为学结果
- O05（access_failed）：第二批动物的糖水偏好数据未能取得，无法判断快感缺失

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
