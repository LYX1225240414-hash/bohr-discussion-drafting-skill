"""Extra machine-checkable artifacts written next to result.json (v1.1.0).

Every file here is derived only from the brief (step 1), the audit (step 3)
and the assembled result. No clock, no randomness, no second reading of the
model's prose, so re-running on the same input rewrites identical bytes.

Writes into <out> (together with the four files finalize.py writes itself,
the normal run leaves ten deliverables):

    evidence.json   one row per anchor: record rows (material + line) and
                    outline rows (id "claim:Oxx" with the records they cite)
    boundary.json   boundary inventory with material/line and coverage
    plan.json       outline three-way classification with the deciding rule
    summary.md      human-readable recap of the same numbers
    run-log.json    deterministic pipeline log (no wall-clock timestamps)
    manifest.json   sha256/bytes of the other nine deliverables
"""
import hashlib
import json
import os

SCHEMA_VERSION = '1.0'
SKILL_VERSION = 'v1.1.0'
ARTIFACTS = ('result.json', 'discussion.md', 'claim_ledger.json', 'audit.json',
             'evidence.json', 'boundary.json', 'plan.json', 'summary.md',
             'run-log.json', 'manifest.json')
ARTIFACT_ROLES = {
    'result.json': '外层契约结果（case_id / status / result / evidence / claim_ledger / boundary / audit / uncertainties / reproducibility）',
    'discussion.md': '交付的讨论正文（纯文本，可直接继续编辑）',
    'claim_ledger.json': '逐句台账（S01…：claim_type、anchors、evidence_coverage、checks）',
    'audit.json': '七项审计结论与计数（ok / checks / issues / sentence_types）',
    'evidence.json': '锚点明细（记录行带 material+line；提纲行 id 为 claim:<提纲编号>）',
    'boundary.json': '边界清单（类型、原文、材料与行号、覆盖率、是否保留）',
    'plan.json': '提纲三分类明细与判定规则（fact / unverified / recommendation）',
    'summary.md': '一页小结（指标表 + 提纲判定表 + 边界表 + 审计发现 + 产物清单）',
    'run-log.json': '确定性流水线日志（步骤、输入、输出、计数；无墙钟时间）',
    'manifest.json': '其余九件产物的 sha256 与字节数（不含自身）',
}


def _write(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def _write_json(path, obj):
    _write(path, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def _cell(text, limit=None):
    s = str(text if text is not None else '').replace('\r', ' ').replace('\n', ' ')
    s = s.replace('|', '\\|')
    if limit and len(s) > limit:
        s = s[:limit] + '…'
    return s


def rule_of(item):
    """Name the rule that decided an outline item's class, from its fields."""
    kind = item.get('kind')
    status = item.get('status')
    match = item.get('match') or {}
    num = match.get('num_hit', 0) or 0
    cov = match.get('coverage', 0.0) or 0.0
    bi = match.get('bigram_hits', 0) or 0
    if kind == 'recommendation':
        return 'forward_marker_without_numeric_hit'
    if kind == 'fact':
        if status == 'read':
            if num >= 1:
                return 'read_status+numeric_hit'
            if cov >= 0.30:
                return 'read_status+wording_coverage'
            if bi >= 2:
                return 'read_status+bigram_hits'
            return 'read_status+declared_refs'
        return 'unlabelled_status+numeric_hit'
    if status in ('unread', 'missing', 'access_failed'):
        return 'source_status:' + status
    return 'no_evidence_match'


def plan_doc(brief):
    rows = []
    for item in brief.get('outline', []):
        match = item.get('match') or {}
        rows.append({
            'id': item['id'], 'text': item['text'], 'kind': item['kind'],
            'source_status': item.get('status'), 'rule': rule_of(item),
            'anchors': item.get('anchors', []), 'numbers': item.get('numbers', []),
            'match': {'record': match.get('record'),
                      'num_hit': match.get('num_hit', 0),
                      'bigram_hits': match.get('bigram_hits', 0),
                      'coverage': match.get('coverage', 0.0),
                      'score': match.get('score', 0.0)},
        })
    counts = brief.get('counts') or {}
    return {'case_id': brief.get('case_id'), 'schema_version': SCHEMA_VERSION,
            'count': len(rows),
            'counts': {k: counts.get(k, 0) for k in ('fact', 'unverified', 'recommendation')},
            'thresholds': {'evidence_coverage': 0.30, 'boundary_coverage': 0.50,
                           'declared_numeric_hit': 1, 'bigram_hits': 2},
            'outline': rows}


def evidence_doc(brief, result):
    rows = result.get('evidence', [])
    rec_ids = sorted(r['id'] for r in rows
                     if not str(r.get('id', '')).startswith('claim:'))
    known = set(rec_ids)
    dangling = []
    for row in rows:
        if str(row.get('id', '')).startswith('claim:'):
            for anchor in row.get('anchors', []):
                if anchor not in known:
                    dangling.append({'claim': row['id'], 'anchor': anchor})
    claim_rows = sum(1 for r in rows if str(r.get('id', '')).startswith('claim:'))
    return {'case_id': brief.get('case_id'), 'schema_version': SCHEMA_VERSION,
            'count': len(rows), 'record_rows': len(rec_ids),
            'claim_rows': claim_rows, 'dangling_anchors': len(dangling),
            'dangling': dangling,
            'note': '记录行带 material+line+numbers+used_in_body；提纲行 id 为 claim:<提纲编号>，其 anchors 必须在上面的记录行里可解析（dangling_anchors=0）',
            'items': rows}


def boundary_doc(brief, audit_res):
    meta = {b['id']: b for b in brief.get('boundary', [])}
    items = []
    for row in audit_res.get('boundary', []):
        m = meta.get(row['id'], {})
        items.append({'id': row['id'], 'kind': row['kind'], 'record': row['record'],
                      'quote': row['quote'], 'material': m.get('material'),
                      'line': m.get('line'), 'coverage': row['coverage'],
                      'covered': row['covered']})
    covered = sum(1 for r in items if r['covered'])
    return {'case_id': brief.get('case_id'), 'schema_version': SCHEMA_VERSION,
            'total': len(items), 'covered': covered,
            'all_covered': covered == len(items), 'threshold': 0.50,
            'note': 'coverage = 正文与该边界原文的三元组（去空白）覆盖率；coverage>=0.50 记 covered=true；漏一条即 boundary_missing',
            'items': items}


def _summary_table(brief, audit_res, result):
    res = result.get('result', {})
    lo, hi = (res.get('word_range') or [None, None])[:2]
    counts = brief.get('counts') or {}
    checks = audit_res.get('checks', {})
    rows = [
        ('case_id', result.get('case_id')),
        ('status', result.get('status')),
        ('body_source', (result.get('audit') or {}).get('body_source')),
        ('char_count', res.get('char_count')),
        ('word_range', '%s-%s' % (lo, hi)),
        ('in_range', 'true' if res.get('in_range') else 'false'),
        ('paragraphs', res.get('paragraphs')),
        ('sentences', res.get('sentences')),
        ('language', res.get('language')),
        ('outline_total', len(brief.get('outline', []))),
        ('outline_fact', counts.get('fact', 0)),
        ('outline_unverified', counts.get('unverified', 0)),
        ('outline_recommendation', counts.get('recommendation', 0)),
        ('boundary_covered', checks.get('boundary_covered', 0)),
        ('boundary_total', checks.get('boundary_total', 0)),
        ('evidence_rows', len(result.get('evidence', []))),
        ('claim_rows', len(result.get('claim_ledger', []))),
        ('issues', len((result.get('audit') or {}).get('issues', []))),
        ('uncertainties', len(result.get('uncertainties', []))),
    ]
    return rows


def summary_md(brief, audit_res, result):
    rows = _summary_table(brief, audit_res, result)
    lines = ['# 讨论起草小结｜%s' % _cell(result.get('case_id') or 'case_id 缺失'), '',
             '| 指标 | 值 |', '|---|---|']
    for key, val in rows:
        lines.append('| %s | %s |' % (key, _cell(val)))
    lines += ['', '## 提纲判定（%d 条）' % len(brief.get('outline', [])), '',
              '| 编号 | 判定 | 来源状态 | 规则 | 锚定记录 | 提纲原句 |',
              '|---|---|---|---|---|---|']
    for item in brief.get('outline', []):
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            item['id'], item.get('kind'), item.get('status') or '未标注',
            rule_of(item), ','.join(item.get('anchors', [])) or '无',
            _cell(item.get('text'), 60)))
    bmeta = {b['id']: b for b in brief.get('boundary', [])}
    boundary = audit_res.get('boundary', [])
    lines += ['', '## 边界清单（共 %d 条，保留 %d 条）' % (
        len(boundary), sum(1 for b in boundary if b.get('covered'))), '',
        '| 编号 | 类型 | 记录（材料 行） | 覆盖率 | 保留 | 原文 |',
        '|---|---|---|---|---|---|']
    for row in boundary:
        m = bmeta.get(row['id'], {})
        lines.append('| %s | %s | %s（%s 第 %s 行） | %.3f | %s | %s |' % (
            row['id'], row['kind'], row['record'], _cell(m.get('material')),
            _cell(m.get('line')), row.get('coverage', 0.0),
            'true' if row.get('covered') else 'false',
            _cell(row.get('quote'), 60)))
    if not boundary:
        lines.append('| - | - | - | 0.000 | - | 记录中未识别到边界条目 |')
    lines += ['', '## 审计发现', '']
    issues = (result.get('audit') or {}).get('issues', [])
    if issues:
        for issue in issues:
            lines.append('- [%s] 句 %s：%s' % (
                issue.get('code'), issue.get('sentence'), _cell(issue.get('detail'))))
    else:
        lines.append('无。')
    lines += ['', '## 待核实与不确定性（%d 条）' % len(result.get('uncertainties', [])), '']
    for row in result.get('uncertainties', []):
        lines.append('- %s（%s）：%s' % (
            row.get('object'), row.get('source_status'), _cell(row.get('question'))))
    if not result.get('uncertainties'):
        lines.append('无。')
    lines += ['', '## 产物清单（%d 件）' % len(ARTIFACTS), '',
              '| 文件 | 用途 |', '|---|---|']
    for name in ARTIFACTS:
        lines.append('| %s | %s |' % (name, _cell(ARTIFACT_ROLES[name])))
    lines.append('')
    return '\n'.join(lines)


def runlog_doc(brief, audit_res, result):
    checks = audit_res.get('checks', {})
    steps = [
        {'step': 1, 'name': 'prepare', 'script': 'scripts/prepare.py',
         'action': '提纲三分类（fact/recommendation/unverified）与边界清单（limitation>design>negative）',
         'inputs': ['case.json', 'materials/*'],
         'outputs': ['brief.json', 'outline_plan.md', 'boundary.md']},
        {'step': 2, 'name': 'compose', 'script': 'scripts/compose.py',
         'action': '生成合规底稿：事实句逐字取记录、待核实写成开放问题、边界逐条引用，不新增事实',
         'inputs': ['brief.json'], 'outputs': ['draft_baseline.md', 'baseline.json']},
        {'step': 3, 'name': 'finalize', 'script': 'scripts/finalize.py',
         'action': '回读正文做七项审计，写十件产物',
         'inputs': ['brief.json', 'discussion_agent.md|draft_baseline.md'],
         'outputs': list(ARTIFACTS)},
    ]
    return {'case_id': brief.get('case_id'), 'schema_version': SCHEMA_VERSION,
            'tool': 'discussion-drafting-guard', 'tool_version': SKILL_VERSION,
            'python': 'stdlib-only', 'network': False, 'clock': False, 'random': False,
            'steps': steps,
            'counts': {'outline': len(brief.get('outline', [])),
                       'boundary': len(brief.get('boundary', [])),
                       'boundary_covered': checks.get('boundary_covered', 0),
                       'sentences': checks.get('sentences', 0),
                       'chars': checks.get('chars', 0),
                       'issues': len(audit_res.get('issues', [])),
                       'evidence': len(result.get('evidence', []))},
            'status': result.get('status'),
            'notes': ['产物不含墙钟时间戳，同一输入重复运行逐字节一致；耗时只打印在终端。']}


def write_all(out, brief, audit_res, result):
    """Write the six extra deliverables, then the manifest over all ten."""
    _write_json(os.path.join(out, 'evidence.json'), evidence_doc(brief, result))
    _write_json(os.path.join(out, 'boundary.json'), boundary_doc(brief, audit_res))
    _write_json(os.path.join(out, 'plan.json'), plan_doc(brief))
    _write(os.path.join(out, 'summary.md'), summary_md(brief, audit_res, result))
    _write_json(os.path.join(out, 'run-log.json'), runlog_doc(brief, audit_res, result))
    files = []
    for name in sorted(ARTIFACTS):
        if name == 'manifest.json':
            continue
        path = os.path.join(out, name)
        if not os.path.isfile(path):
            continue
        with open(path, 'rb') as fh:
            raw = fh.read()
        files.append({'path': name, 'bytes': len(raw),
                      'sha256': hashlib.sha256(raw).hexdigest()})
    _write_json(os.path.join(out, 'manifest.json'),
                {'case_id': brief.get('case_id'), 'skill_version': SKILL_VERSION,
                 'schema_version': SCHEMA_VERSION, 'count': len(files),
                 'note': 'manifest.json 自身不列入；sha256 为该文件字节的 SHA-256',
                 'files': files})
    return [row['path'] for row in files] + ['manifest.json']
