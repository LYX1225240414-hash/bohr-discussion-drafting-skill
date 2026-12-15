---
name: discussion-drafting-guard
description: 从研究记录与合作者提纲起草论文讨论正文：先按证据把每条提纲判为事实/待核实/未来建议，再成稿，最后回读正文做机械核验（数值逐字可回溯、退让必须有据、设计边界与阴性结果必须保留、字数与文体达标）。适用于"写讨论初稿""把提纲扩成讨论""避免把待核实问题写成研究缺陷"这类科研写作任务。
---

# discussion-drafting-guard

把「研究记录 + 讨论提纲」变成一版可继续编辑的讨论正文，并在成稿后回读正文做可机械核验的审计。核心是**起草时就分层**：有记录支持的写成陈述句，无记录支持的留成待核实问题，前瞻性的写成未来工作；不让任何一句退让脱离材料存在。

## 1. 运行时位置（固定，不要改）

| 项 | 路径 |
|---|---|
| Skill 安装目录 | `/skills/weekly-skill`（入口 `/skills/weekly-skill/SKILL.md`） |
| 案例输入 | `/input/case.json`、`/input/materials/**` |
| 工作目录 | `/app/work`（中间产物写这里） |
| 最终机器可读结果 | `/app/output/result.json`（同时镜像到 `/app/outputs/result.json`） |
| 正文交付 | 最终响应正文给出完整讨论正文；同时落盘 `/app/output/discussion.md` |
| 全部产物（10 件） | `/app/output/` 下：`result.json`、`discussion.md`、`claim_ledger.json`、`audit.json`、`evidence.json`、`boundary.json`、`plan.json`、`summary.md`、`run-log.json`、`manifest.json`（逐件见 §3.1） |

预算：64 次模型请求 / 900 秒 / 单次响应 ≤16384 tokens。本包全部脚本只依赖 Python 标准库（`json/os/re/sys/argparse/hashlib`），无网络、无第三方包、无外部渲染器；单案例端到端（三条脚本各起一次 Python，写齐 10 件产物）实测 0.8–0.9 秒，远低于 900 秒预算。

## 2. 三步流程（每步都可单独跑）

```bash
# 步骤 1：把案例变成起草计划（只读材料，产出 brief/plan/boundary）
python3 /skills/weekly-skill/scripts/prepare.py --work /app/work
# → /app/work/brief.json、outline_plan.md、boundary.md

# 步骤 2（二选一）
#   a) 你按 brief.json 自己写正文，存到 /app/work/discussion_agent.md（推荐，文风更好）
#   b) 需要现成合规底稿时：python3 scripts/compose.py --work /app/work
#      → /app/work/draft_baseline.md、baseline.json

# 步骤 3：审计 + 出 result.json（正文优先取 discussion_agent.md，其次 draft_baseline.md）
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --out /app/output
```

也可以一条命令跑完（步骤 2 走底稿）：

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --input-dir /input --work /app/work --out /app/output
```

### 2.1 提纲三分类（步骤 1 的判定，写进 brief.json）

| 类别 | 判定顺序 | 正文写法 |
|---|---|---|
| `recommendation` 未来建议 | 含前瞻表述（未来/后续/下一步/建议/应当/值得/将来）且**没有**数值命中记录 | 将来时，写成"后续可…"，**不反推**当前发现 |
| `fact` 事实 | 来源状态为 `read`，且命中证据（数值命中 / 二元组覆盖 ≥0.30 / ≥2 个中文二元组 / 提纲自带 refs） | 陈述句，数值逐字取记录原值，同时给出适用条件 |
| `unverified` 待核实 | 其余全部：来源状态为 `unread`/`missing`/`access_failed`，或无证据 | 开放问题句，明确"现有记录尚不足以判断，本文不作结论"，**不写成研究缺陷** |

来源状态四值固定为 `read` / `unread` / `missing` / `access_failed`；`missing`、`access_failed` 一律不得作事实陈述。

### 2.2 边界清单（步骤 1 的边界识别，写进 brief.json 的 `boundary`）

对每条记录按 **limitation → design → negative** 的顺序只取首个命中类别（限定的优先级最高，避免把"未观察更长周期"写成阴性结果）：

| 类别 | 触发词（节选） | 成稿要求 |
|---|---|---|
| `limitation` 真实限制 | 局限/限制/不足/无法排除/受限于/缺失/未做/未进行/未测/只纳入 | 必须出现，句式"本研究的限制在于…" |
| `design` 设计边界 | 单点/仅在/只在/均在/同一批/平行/只测/重复/盲法/同一名操作者/n= | 必须出现，说明结果的适用范围 |
| `negative` 阴性结果 | 未观察/未见/未检出/无显著/无差异/阴性 | 必须出现，写明"阴性结果本身即为结论的一部分" |

已被当作事实锚点（`fact` 的首个 anchors）的记录不重复进入边界清单，避免同一句既作为发现又作为退让出现两次。

## 3. 输出契约：`/app/output/result.json`

顶层字段（逐字，含大小写）：

| 字段 | 类型 | 含义 |
|---|---|---|
| `case_id` | string | 逐字取自 `/input/case.json` 的 case_id；缺失写 `null`，**不得猜目录名** |
| `status` | string | `ok` = 审计 0 问题；`partial` = 有未通过项（附 `audit.issues`），产物仍完整 |
| `result.text` | string | 交付的完整讨论正文（段落之间用单个换行） |
| `result.language` | string | `zh` / `en`，按 CJK 占比判定（CJK ≥20% 记 zh） |
| `result.char_count` | int | 去空白后的非空白字符数 |
| `result.char_count_rule` | string | 固定写"去掉空白后的非空白字符数"，便于复核者复算 |
| `result.word_range` | [int,int] | 从案例读到的字数下限/上限，缺省 `[600,800]` |
| `result.in_range` | bool | `char_count` 是否落在 `word_range` 内 |
| `result.paragraphs` | int | 段落数 |
| `result.sentences` | int | 句数（按 。！？；切分） |
| `evidence` | array | 记录侧行：`{id, record, material, line, numbers[], used_in_body}`——凡被正文引用**或被任一 claim 的 `anchors` 引用**的记录都出一行，`used_in_body=false` 表示该记录只作提纲依据、正文未逐字引用，因此 `claim:*` 行的每个 anchor 都能回指到具体文件与行号；提纲侧行：`{id:"claim:O01", outline, kind, anchors[]}` |
| `claim_ledger` | array | 逐句台账：`{id, text, claim_type, anchors[], evidence_coverage, checks[]}`；`claim_type ∈ fact/open_question/recommendation/synthesis` |
| `boundary` | array | `{id, kind, record, quote, coverage, covered}`；`covered=false` 即漏边界 |
| `audit.ok` | bool | 与 `status` 同源 |
| `audit.issues` | array | `{code, sentence, detail}`，code 见 §4 |
| `audit.checks` | object | 见 §4 的 7 项计数 |
| `audit.body_source` | string | `agent`（用 `/app/work/discussion_agent.md`）或 `baseline`（用 compose 底稿） |
| `uncertainties` | array | `{object, question, source_status, why_open}`；未核实提纲、材料缺失、审计发现都要在这里出现 |
| `reproducibility` | object | `{sha256, case_json, case_json_sha256, materials, skill_version, deterministic}` |

`result.json` 必须同时写一份到 `/app/outputs/result.json`（仅当输出目录名恰为 `output` 时镜像）。

### 3.1 全量产物清单（10 件，正常运行每次都写齐）

下表每一件都由 `finalize.py`（经 `scripts/artifacts.py`）在写 `result.json` 的同一命令里一次落盘，字段名与 `result.json` 逐字一致；`verify_outputs.py` 可独立复算全部数字。同一输入重复运行十个文件逐字节一致（无时间戳、无随机、无集合遍历顺序）。

| 文件 | 内容与字段 | 判定/核对要点 |
|---|---|---|
| `result.json` | §3 全部字段 | 外层契约；`status=ok` 当且仅当 `audit.ok=true` 且 `issues` 中没有 `agent_body_rejected` |
| `discussion.md` | 交付正文纯文本（与 `result.result.text` 逐字节相同，末尾单个换行） | `sha256` 等于 `reproducibility.sha256` |
| `claim_ledger.json` | `{case_id, sentences[], boundary[]}`；`sentences` 逐句 `{id:"S01"…, text, claim_type, anchors[], evidence_coverage, checks[]}` | 行数 = 正文句数；`claim_type` 计数与 `audit.json.sentence_types` 相同 |
| `audit.json` | `{case_id, ok, checks{}, issues[], sentence_types{}}` | 与 `result.audit` 逐字段相同 |
| `evidence.json` | `{case_id, schema_version, count, record_rows, claim_rows, dangling_anchors, dangling[], items[]}`；`items` 即 `result.evidence`：记录行 `{id:"R01", record, material, line, numbers[], used_in_body}`；提纲行 `{id:"claim:O01", outline, kind, anchors[]}` | `count = record_rows + claim_rows = len(items)`；`dangling_anchors = 0`（每个 `claim:*` 的 anchors 都能在记录行里解析到 material+line） |
| `boundary.json` | `{case_id, schema_version, total, covered, all_covered, threshold:0.50, items[]}`；每项 `{id:"B01", kind, record, quote, material, line, coverage, covered}` | `covered = count(covered=true)`；`covered == (coverage >= 0.50)`；`coverage` = 正文与该边界原文三元组（去空白）覆盖率，可复算 |
| `plan.json` | `{case_id, schema_version, count, counts{fact,unverified,recommendation}, thresholds{evidence_coverage:0.30, boundary_coverage:0.50, declared_numeric_hit:1, bigram_hits:2}, outline[]}`；每项 `{id:"O01", text, kind, source_status, rule, anchors[], numbers[], match{record,num_hit,bigram_hits,coverage,score}}` | `counts` 与 `outline` 实际计数一致；`fact` 必有 `anchors`；`rule` 说明判定依据（`read_status+numeric_hit` / `read_status+wording_coverage` / `read_status+bigram_hits` / `read_status+declared_refs` / `unlabelled_status+numeric_hit` / `forward_marker_without_numeric_hit` / `source_status:unread|missing|access_failed` / `no_evidence_match`） |
| `summary.md` | 一页小结：指标表（`case_id/status/body_source/char_count/word_range/in_range/paragraphs/sentences/language/outline_total/outline_fact/outline_unverified/outline_recommendation/boundary_covered/boundary_total/evidence_rows/claim_rows/issues/uncertainties`）+ 提纲判定表 + 边界清单表 + 审计发现 + 待核实清单 + 产物清单 | 指标表每个值都与 `result.json`/`audit.json`/`boundary.json`/`plan.json` 的对应数值逐字一致 |
| `run-log.json` | `{case_id, schema_version, tool:"discussion-drafting-guard", tool_version, python:"stdlib-only", network:false, clock:false, random:false, steps[3]{step,name,script,action,inputs,outputs}, counts{outline,boundary,boundary_covered,sentences,chars,issues,evidence}, status, notes[]}` | `steps` 固定 prepare → compose → finalize；`counts` 与产物实数一致；不含墙钟时间 |
| `manifest.json` | `{case_id, skill_version, schema_version, count:9, note, files[]}`；每项 `{path, bytes, sha256}` | `count=9`，列出除自身外的九件；`bytes`/`sha256` 与磁盘文件逐字节一致 |

## 4. 审计的 7 项判定（步骤 3，全部机械可复算）

| # | 检查 | 判据 | issue code |
|---|---|---|---|
| 1 | 数值可回溯 | 正文每个数字必须逐字出现在记录中；`round` 成更短位数记降级 | `fabricated_number` / `rounded_number` |
| 2 | 断言有据 | 与记录二元组覆盖 <0.30 且带断言动词（发现/表明/说明/证明/提高/降低/导致/源于…）的句子算无据 | `unsupported_claim` |
| 3 | 退让有据 | 含退让词（可能/或许/有待/尚需/尚不清楚/不足以判断…）的句子，必须在待核实提纲或限制记录上有 ≥0.30 覆盖 | `unanchored_hedge` |
| 4 | 不把问题写成缺陷 | 含缺陷词（缺陷/失败/不足/无法解释/设计不当）且不落在限制记录上的句子 | `unverified_as_defect` |
| 5 | 边界不丢 | 每条 boundary 的原文二元组在正文覆盖 ≥0.50 | `boundary_missing` |
| 6 | 交付合格 | 字数在 `word_range` 内；正文不出现表格行（来源表/自评表不并入正文） | `word_count_out_of_range` / `source_table_in_body` |
| 7 | 不越材料 | 出现未在材料中的引用/链接（et al.、[n]、doi、http） | `external_reference` |

禁用套话（`brief.forbidden`，命中即 `forbidden_phrase`）：`可能受到多种…`、`尚需进一步研究`、`由于时间与条件限制`、`存在较大不足`。这四类是没有材料支撑的通用设防，正是本题要预防的对象。

`checks` 计数键：`number_provenance`、`supported_claims`、`unsupported_claims`、`unanchored_hedges`、`defect_framing`、`boundary_covered`、`boundary_total`、`chars`、`word_range`、`language`、`sentences`、`numbers_quoted_from_outline`（数量）与 `quoted_values`（值列表）。

唯一豁免：某个数字只出现在提纲、未出现在记录中，且它被原样引用在「待核实/不作结论/留待」这类开放问句里时，不算编造，但要计入 `numbers_quoted_from_outline` 并列出 `quoted_values`，供复核者逐个核。

### 4.1 Agent 正文不合格时的处置（不阻断交付）

若 `/app/work/discussion_agent.md` 审计不通过而底稿通过，则**交付底稿**、`audit.body_source=baseline`、`status=partial`，并在 `audit.issues` 首条写 `agent_body_rejected`（附两侧问题数）。任何情况下都不把违规正文交出去。

## 5. 异常处置对照表

| 情形 | 行为 | 退出码 |
|---|---|---|
| `/input/case.json` 不存在 | 仍写 `brief.json`（含 `issues`），并在 `/app/output/result.json` 留一份契约同形的空记录（`status=partial`、`case_id=null`、`result.text=""`、`audit.issues[0].code=case_unusable`）；不改猜路径、不编造正文 | 2 |
| `case.json` 非法 JSON | 同上，`issues` 与 `uncertainties[0].question` 写明解析错误 | 2 |
| 材料为空但 `case.json` 有记录字段 | 从 `case.json` 取记录继续跑 | 0 或 3 |
| 无提纲条目 | 写 `brief.json` 与空记录 `result.json`（`audit.issues[0].code=no_outline`）后停止，不编造提纲 | 6 |
| 记录为空 | 正文只保留边界说明与待核实清单，`status=partial` | 0 或 4 |
| 字数不足且材料无更多内容 | 只用"由记录派生的条件句/重述句"补足；仍不足则如实报 `word_count_out_of_range` | 4 |
| 输出目录不可写 | 报错退出，不静默；`/app/outputs` 镜像失败不影响主产物 | 5 |
| 审计有发现 | 产物全部落盘，`status=partial` | 4 |

凡进入步骤 3（`finalize.py`）的路径——正常、`status=partial`、Agent 正文被拒回落底稿——都一次写齐 §3.1 的 10 件产物。只有步骤 1 就判定案例不可用（`case_unusable`）或没有提纲（`no_outline`）时提前返回，此时写 `brief.json` 与契约同形的 `result.json`（`status=partial`、空 `result.text`、`audit.issues[0].code` 为 `case_unusable`/`no_outline`），不写其余九件。

需要复核交付物时（人工或评委，不是 Agent 的运行时步骤）：`python3 /skills/weekly-skill/scripts/verify_outputs.py --out /app/output --input-dir /input`。它不 import 任何内核脚本，独立从产物重算全部数字（字数、句数、台账、审计计数、边界覆盖率、锚点可解析、plan 计数、summary 指标表、run-log 计数、manifest 哈希，并可回原文核对引用的行），只输出 `problems: N`，`N=0` 时退出码 0。

## 6. 资源清单（全部纯文本，标准库）

| 文件 | 作用 | 约行数 |
|---|---|---|
| `scripts/case_io.py` | 案例定位/解码（utf-8→gb18030 回退）、提纲与记录解析、文本工具 | 465 |
| `scripts/prepare.py` | 三步分类、边界清单、`brief.json`/`outline_plan.md`/`boundary.md` | 275 |
| `scripts/compose.py` | 合规底稿（无随机、无时钟，句式按索引轮换） | 287 |
| `scripts/finalize.py` | 7 项审计、`result.json` 与镜像，调用 `artifacts.py` 写齐 10 件产物 | 367 |
| `scripts/artifacts.py` | 由 brief/audit/result 派生另外 6 件产物（evidence/boundary/plan/summary/run-log/manifest），无时钟无随机 | 277 |
| `scripts/run_case.py` | 一条命令串起三步 | 55 |
| `scripts/verify_outputs.py` | 独立复核器：不 import 内核，从 10 件产物重算全部数字并回原文核对行号，输出 `problems: N` | 517 |
| `example/cases/C01..C03/input/` | 基础/进阶/挑战三个示例案例（`case.json` + `materials/`） | — |
| `example/outputs/C01..C03/` | 上面三个案例的**真实跑出来的**产物（每个 10 件：`result.json`、`discussion.md`、`claim_ledger.json`、`audit.json`、`evidence.json`、`boundary.json`、`plan.json`、`summary.md`、`run-log.json`、`manifest.json`），用于对照「输入 → 产物」并核对判定口径；不是预置答案，重跑会得到逐字节相同的文件 | — |

包内文本文件 46 个（含示例案例与示例产物）、总计 221.6KB、单文件最大 23.8KB（`scripts/verify_outputs.py`），无符号链接、无二进制、无 `__pycache__`。

## 7. 最小示例

```bash
$ python3 /skills/weekly-skill/scripts/run_case.py \
    --input-dir /skills/weekly-skill/example/cases/C01/input \
    --work /tmp/w --out /tmp/o
brief: case=C01 outline=5 (fact 3 / unverified 1 / rec 1) boundary=3
baseline: 603 chars (range 600-800, in_range=True) sentences=14
audit: ok body=baseline chars=603 boundary=3/3 issues=0

$ python3 -c "import json;d=json.load(open('/tmp/o/result.json'));print(d['status'], d['result']['char_count'], len(d['claim_ledger']), d['audit']['checks']['boundary_covered'])"
ok 603 14 3
```

`/tmp/o` 下十件产物：`result.json`、`discussion.md`、`claim_ledger.json`、`audit.json`、`evidence.json`、`boundary.json`、`plan.json`、`summary.md`、`run-log.json`、`manifest.json`。独立复核：

```bash
$ python3 /skills/weekly-skill/scripts/verify_outputs.py --out /tmp/o \
    --input-dir /skills/weekly-skill/example/cases/C01/input
problems: 0
```

## 8. 复用到新案例

1. 把新案例放成 `/input/case.json` + `/input/materials/*.md`（记录用 `- ` 列表，提纲放 `case.json` 的列表字段，每项带 `source_status`）。
2. 跑步骤 1，先看 `outline_plan.md`：三分类是否与你的判断一致；不一致就改 `case.json` 的来源状态或补 `refs`，**不要改脚本里的判定阈值**。
3. 看 `boundary.md`：漏掉的边界就补进记录原文（脚本只认材料里写下的句子）。
4. 按 §2 步骤 2 写正文、步骤 3 审计；审计不过先改正文，不要改审计阈值。
5. 案例文体或字数要求不同时，只改 `case.json` 的 `style` / `word_range`，其余不动。
6. 换案例后想核对交付物：`python3 scripts/verify_outputs.py --out <输出目录> --input-dir <案例输入目录>`，应输出 `problems: 0`。
