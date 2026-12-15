# SUBMISSION

## 好任务

**面向的任务**：科研写作中最常见、也最容易写歪的一步——根据研究记录和合作者的讨论提纲，起草论文的讨论正文。

**适用对象与场景**：已有实验记录（含具体数值、设计条件、阴性结果）和一份提纲，需要先出一版能继续打磨的讨论初稿的作者；也适用于多人协作中由学生先起草、导师再改的情形。

**典型输入**：`/input/case.json`（`case_id`、提纲列表（每项带来源状态 `read` / `unread` / `missing` / `access_failed`）、文体与字数要求）+ `/input/materials/`（研究记录，逐条列出测得的数值、实验条件、未做的表征）。

**期望产出**：一版落在指定字数区间内、可直接继续编辑的讨论正文；机器可读结果写 `/app/output/result.json`（含 `case_id`、`result.text`、`evidence`、`status`、`uncertainties` 等）。

**明确不处理**：不生成图表、不改写已有稿件、不做文献综述、不检索外部资料、不补造未记录的数据或引用；案例要求的字数若材料不足以支撑，如实报 `word_count_out_of_range` 而不是灌水。

**为什么值得做**：讨论初稿最典型的失败不是"写得不好"，而是三类越界：把提纲里待核实的问题写成研究已有的缺陷；给有依据的发现加上没有材料支撑的退让；把设计边界或阴性结果写丢。这三类都能被机械检查，因此适合做成 Skill 而不是靠叮嘱。本题的评分也指向同一处：R1 防御性表达预防 40 分、R2 必要信息与科学边界 30 分，合计七成。

## 好作品

**分工**：入口 `SKILL.md` 只写契约（路径、字段、判定规则、异常处置、最小示例）；判定与核验放在脚本里，可复算；示例案例放在 `example/`，供他人照抄格式。

- `scripts/case_io.py`：定位并解码案例（utf-8 → gb18030 回退），解析提纲与记录；提纲项按 `item/text/content` 类键取文本，避免把 `source_status` 的值当成提纲句。
- `scripts/prepare.py`：把提纲判成 `fact` / `recommendation` / `unverified` 三类——先看是否前瞻表述，再看是否命中证据（数值命中优先，其次中文二元组覆盖），最后看来源状态；同时从记录里识别 `limitation` / `design` / `negative` 三类边界，优先级就是这个顺序（"未观察更长周期"属范围限制，不写成阴性结果）。产出 `brief.json`、`outline_plan.md`、`boundary.md`。
- `scripts/compose.py`：给一版合规底稿。事实句逐字沿用记录原句（数值不动），待核实写成开放问题，边界逐条引用，长度不足时只追加"由记录派生的条件句/重述句"，不新增事实。
- `scripts/finalize.py`：回读正文做 7 项审计（数值可回溯、断言有据、退让有据、不把问题写成缺陷、边界不丢、字数与文体、不越材料），出 `result.json` + `discussion.md` + `claim_ledger.json` + `audit.json`，并调用 `artifacts.py` 一次写齐另外 6 件产物；Agent 自写正文不合格而底稿合格时，交付底稿并标 `status=partial`、`body_source=baseline`，违规正文不外发。
- `scripts/artifacts.py`：只从 brief/audit/result 派生 6 件可机械核验的产物——`evidence.json`（锚点明细，记录行带 material+line，提纲行 `claim:Oxx` 的 anchors 全部可解析，dangling=0）、`boundary.json`（边界清单：原文、材料与行号、覆盖率、是否保留）、`plan.json`（提纲三分类 + 判定规则名 + 阈值 + 命中分数）、`summary.md`（指标表 + 提纲表 + 边界表 + 审计发现 + 产物清单）、`run-log.json`（确定性步骤日志，无墙钟时间）、`manifest.json`（其余九件的 sha256 与字节数）。无时钟、无随机、无集合顺序依赖。
- `scripts/run_case.py`：一条命令串起三步。
- `scripts/verify_outputs.py`：独立复核器（不 import 任何内核脚本），读取输出目录（可选 `--input-dir` 回原文核对行号）用自身代码重算每一个数字：字数/段落/句数/语言/是否在字数区间、逐句台账与正文句子的对应、审计各计数、边界覆盖率与 covered、evidence 锚点可解析性、claim 行与 plan 行一一对应、plan 计数、summary 指标表、run-log 计数、manifest 哈希，输出 `problems: N`。

**主要判断规则**：事实必须有锚点（数值命中或措辞覆盖）；退让必须有据（落在待核实提纲或限制记录上）；边界必须逐条落地（覆盖 ≥0.50 才算保留）；数字必须逐字来自记录（位数变短也算降级）。阈值都写在 `SKILL.md` 里，可被复核者重算。

**调用与复用**：`run_case.py --input-dir <案例目录> --work <工作目录> --out <输出目录>`；换案例只换 `/input`，改文风/字数只改 `case.json` 的 `style`、`word_range`，不改脚本。SKILL.md 第 8 节给了逐步做法。

## 好效果

以下都是本地真跑过的（Python 3.13 标准库，无网络、无第三方包）：

- **三个示例案例端到端全绿**：C01（光催化产氢，5 条提纲，600–800 字）603 字、16 句；C02（电催化 CO2 还原，7 条提纲，含 `missing` / `access_failed` 来源）630 字；C03（小鼠应激模型，6 条提纲，含"会不会还有别的因素"这类未核实项）610 字。三案审计均 0 issue，边界 3/3、4/4、3/3 全覆盖，数值 0 编造。每案一次运行落盘 10 件产物。
- **幂等**：同一输入连跑两次，10 件产物（`result.json` / `discussion.md` / `claim_ledger.json` / `audit.json` / `evidence.json` / `boundary.json` / `plan.json` / `summary.md` / `run-log.json` / `manifest.json`）md5 逐字节一致（无随机、无时间戳、无 set 遍历顺序）。
- **反例（关键行为）**：手写一段含"可能受到多种因素的影响""尚需进一步研究""存在较大不足…是缺陷""效应量约 1.5"（编造）"Smith et al."（外部引用）的正文，审计报出多处问题；由于底稿合格，交付改为底稿，`status=partial`、`audit.body_source=baseline`，违规正文没有出现在任何产物里。
- **异常路径（四个都留契约同形的产物）**：缺 `case.json` → 退出码 2，`brief.json` 写明原因，且 `/app/output/result.json` 仍是 `status=partial`、`case_id=null`、`audit.issues[0].code=case_unusable` 的空记录；`case.json` 非法 JSON → 同样退出码 2 并留 `result.json`；提纲为空 → 退出码 6，`code=no_outline`，不编造提纲；只有一条记录、材料不足以撑满字数 → 产出正文并如实报 `word_count_out_of_range`、`status=partial`（不灌水凑字数）。四种情况输出目录都不为空：前三种属步骤 1 提前返回，写 `brief.json` 与 `result.json`；进入步骤 3 的路径（含各类降级）一次写齐 10 件产物。
- **每条依据都能回指文件与行号**：`evidence.json` 里凡被正文引用或被任一 `claim:` 锚点引用的记录都出一行（`material` + `line` + `numbers` + `used_in_body`），因此 `claim:*` 的每个 anchor 都能解析到具体行，`dangling_anchors=0`；`boundary.json` 每条边界也带材料与行号，`coverage` 可用正文与原文三元组覆盖率直接复算。
- **独立复核器三案均通过**：`scripts/verify_outputs.py --out <产物目录> --input-dir <案例输入>` 对 C01/C02/C03 各输出 `problems: 0`，并回原文核对每条 evidence 行与 boundary 引文的 `material`+`line` 确实成立；Agent 正文被拒回落底稿（`agent_body_rejected`、`status=partial`）与单记录字数不足（`word_count_out_of_range`、`status=partial`）两种降级产物同样写齐 10 件且复核 `problems: 0`。
- **示例产物随包提供**：`example/outputs/C01..C03/` 是上面三次真跑的原始产物（每案 10 件），重跑会得到逐字节相同的文件，便于评审核对「输入 → 判定 → 产物」的对应关系。
- **反证测试（复核器确实能抓错）**：人为改坏 `char_count`、边界覆盖率、manifest 哈希、evidence 锚点、summary 数字、台账类型、引用行号，复核器每次都输出 `problems: 1+` 并以非 0 退出（本地 7 项篡改全部被抓到）。
- **耗时**：单案例端到端（prepare → compose → finalize，写齐 10 件产物）实测 0.8–0.9 秒，三案例 <3 秒，相对 900 秒预算余量充足。

**仍会失败或有限制**：① 底稿的句子是从记录原句拼出来的，可读但偏"台账口吻"，长篇成稿仍建议由 Agent 按 `brief.json` 自写正文（`finalize.py` 会审计它）；② 匹配是词面二级（中文二元组 + 数值），同一事实改用完全不同措辞且不带数值时可能被误判为"无据"，此时会退化为待核实而不是编造——方向安全但保守；③ 英文案例的二元组匹配未单独调参，英文写作案例只做了字段级支持；④ 总结里的每个数字都来自 `result.json`/`audit.json` 等同一批产物，不是独立的新测量；`SUBMISSION.md` 不含任何未做过的基准分数。
