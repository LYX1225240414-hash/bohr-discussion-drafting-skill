# 讨论起草小结｜C01

| 指标 | 值 |
|---|---|
| case_id | C01 |
| status | ok |
| body_source | baseline |
| char_count | 603 |
| word_range | 600-800 |
| in_range | true |
| paragraphs | 5 |
| sentences | 16 |
| language | zh |
| outline_total | 5 |
| outline_fact | 3 |
| outline_unverified | 1 |
| outline_recommendation | 1 |
| boundary_covered | 3 |
| boundary_total | 3 |
| evidence_rows | 11 |
| claim_rows | 16 |
| issues | 0 |
| uncertainties | 1 |

## 提纲判定（5 条）

| 编号 | 判定 | 来源状态 | 规则 | 锚定记录 | 提纲原句 |
|---|---|---|---|---|---|
| O01 | fact | read | read_status+numeric_hit | R01,R03,R07 | 在可见光下，Pt 负载量 3 wt% 时产氢速率最高 |
| O02 | fact | read | read_status+numeric_hit | R02,R01 | 420 nm 处的表观量子效率为 3.8% |
| O03 | fact | read | read_status+numeric_hit | R03,R02,R01 | 三次循环后活性保持稳定 |
| O04 | unverified | unread | source_status:unread | 无 | 负载量继续提高后速率下降的原因是否与遮蔽效应有关 |
| O05 | recommendation | read | forward_marker_without_numeric_hit | R06 | 建议后续用瞬态吸收光谱确认载流子寿命 |

## 边界清单（共 3 条，保留 3 条）

| 编号 | 类型 | 记录（材料 行） | 覆盖率 | 保留 | 原文 |
|---|---|---|---|---|---|
| B01 | negative | R04（research_records.md 第 6 行） | 0.975 | true | 5 wt% 样品产氢速率降至 1240 μmol g-1 h-1，未观察到样品颜色与晶相的变化。 |
| B02 | design | R05（research_records.md 第 7 行） | 1.000 | true | 全部实验均在 25 °C、常压、10 vol% 三乙醇胺水溶液中进行，每次实验只采一个气样，仅做单点采样。 |
| B03 | limitation | R06（research_records.md 第 8 行） | 1.000 | true | 本工作未进行瞬态吸收光谱表征，载流子寿命数据缺失。 |

## 审计发现

无。

## 待核实与不确定性（1 条）

- O04（unread）：负载量继续提高后速率下降的原因是否与遮蔽效应有关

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
