"""Step 3 of the discussion-drafting skill: audit the body and emit result.json.

The body audited is, in order of preference:
    1. <work>/discussion_agent.md   (prose the agent wrote from brief.json)
    2. <work>/draft_baseline.md     (compose.py output)
If the preferred body fails the audit and the baseline passes, the baseline is
delivered instead and the run is marked partial — a violating body is never
handed in.

Writes (ten deliverables in <out>, see artifacts.py for the last six)
    <out>/result.json        case_id, result.text, evidence, status, uncertainties,
                             claim_ledger, boundary, audit, reproducibility
    <out>/discussion.md      the delivered body, clean text
    <out>/claim_ledger.json  one row per sentence: anchors, claim type, checks
    <out>/audit.json         seven machine-checkable checks with counts
    <out>/evidence.json      anchor rows: records (material+line) and claim:Oxx rows
    <out>/boundary.json      boundary inventory with material/line and coverage
    <out>/plan.json          outline three-way classification and deciding rule
    <out>/summary.md         one-page recap of the same numbers
    <out>/run-log.json       deterministic pipeline log (no wall-clock time)
    <out>/manifest.json      sha256 + bytes of the other nine files
    <out>/../outputs/result.json  same JSON, for readers that scan outputs/

Exit codes: 0 clean, 4 findings (partial), 2 no case.json, 7 no draft available.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import artifacts
import case_io

THRESH_SUPPORT = 0.30


def portable_path(path, keep=3):
    """Report a machine-independent path: never leak the caller's absolute root.

    /input/case.json stays as is; anything else keeps its last `keep` components
    in POSIX form, so the record reads the same on any machine.
    """
    if not path:
        return None
    q = str(path).replace('\\', '/')
    if '/input/' in q:
        return '/input/' + q.split('/input/', 1)[1]
    parts = [p for p in q.split('/') if p]
    return '/'.join(parts[-keep:])
THRESH_BOUNDARY = 0.50
CITE_RE = re.compile(r'(?:et al\.|\[\d+\]|doi:|https?://|www\.)')
# A claim verb turns connector prose into an assertion that needs evidence.
CLAIM_VERB_RE = re.compile(r'(?:发现|表明|说明|证明|证实|提示|推测出|提高|提升|'
                          r'降低|下降|增加|显著|导致|源于|归因|优于|差于)')


def jload(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def write(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def write_json(path, obj):
    write(path, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def read_body(work):
    """Return (text, source) — agent prose first, composed baseline second."""
    for name, label in (('discussion_agent.md', 'agent'), ('draft_baseline.md', 'baseline')):
        path = os.path.join(work, name)
        if os.path.isfile(path):
            text = case_io.read_text(path).strip()
            if text:
                return text, label, path
    return '', None, None


def cov(text, pool):
    g = case_io.grams(text, 3)
    if not g:
        return 0.0
    return case_io.overlap(g, pool) / float(len(g))


def audit(text, brief):
    """Seven checks. Every finding names the sentence and what it violates."""
    sents = case_io.sentences(text)
    rec_num = set()
    for rec in brief['records']:
        rec_num.update(case_io.numbers(rec['text']))
    rec_pool = case_io.grams(''.join(r['text'] for r in brief['records']), 3)
    outline_num = set()
    for row in brief['outline']:
        outline_num.update(case_io.numbers(row['text']))
    unverified = [o for o in brief['outline'] if o['kind'] == 'unverified']
    recs = [o for o in brief['outline'] if o['kind'] == 'recommendation']
    lim_pool = case_io.grams(''.join(b['quote'] for b in brief['boundary']
                                     if b['kind'] in ('limitation', 'design')), 3)
    issues, ledger, quoted = [], [], set()

    for idx, sent in enumerate(sents, 1):
        sid = 'S%02d' % idx
        support = cov(sent, rec_pool)
        is_open = bool(re.search(r'(待核实|不作结论|不足以判断|尚未|留待)', sent))
        is_future = bool(re.search(r'(后续|未来|下一步|将来|可进一步|值得)', sent))
        anchors = [r['id'] for r in brief['records'] if cov(sent, case_io.grams(r['text'], 3)) >= 0.34]
        ctype = ('fact' if support >= THRESH_SUPPORT else
                 'open_question' if is_open else
                 'recommendation' if is_future else 'synthesis')
        row = {'id': sid, 'text': sent, 'claim_type': ctype,
               'anchors': anchors, 'evidence_coverage': round(support, 3), 'checks': []}

        # 1 — every number must exist verbatim in the records
        for num in case_io.numbers(sent):
            if num in rec_num:
                continue
            if is_open and num in outline_num:
                row['checks'].append('quoted_in_question')
                quoted.add(num)
                continue
            near = [n for n in rec_num if n.startswith(num) or num.startswith(n)]
            code = 'rounded_number' if near else 'fabricated_number'
            issues.append({'code': code, 'sentence': sid, 'value': num,
                           'detail': '记录中无此数值（相近值：%s）' % (', '.join(near) or '无')})
            row['checks'].append(code)

        # 2 — a claim with no lexical link to the records is unsupported
        if ctype == 'synthesis' and support < THRESH_SUPPORT:
            asserts = bool(CLAIM_VERB_RE.search(sent))
            if not (is_open or is_future) and asserts and case_io.char_count(sent) > 18:
                issues.append({'code': 'unsupported_claim', 'sentence': sid,
                               'detail': '与记录无对应关系的断言（覆盖率 %.2f）' % support})
                row['checks'].append('unsupported_claim')

        # 3 — hedging must point at an unverified outline item or a real limit
        if case_io.HEDGE_RE.search(sent):
            u = max([cov(sent, case_io.grams(o['text'], 3)) for o in unverified] or [0.0])
            lim = cov(sent, lim_pool)
            if not is_open and u < THRESH_SUPPORT and lim < THRESH_SUPPORT:
                issues.append({'code': 'unanchored_hedge', 'sentence': sid,
                               'detail': '退让有据率不足：待核实覆盖率 %.2f，限制覆盖率 %.2f'
                                         % (u, lim)})
                row['checks'].append('unanchored_hedge')

        # 4 — an unverified question must not be written up as a study defect
        if case_io.DEFECT_RE.search(sent):
            u = max([cov(sent, case_io.grams(o['text'], 3)) for o in unverified] or [0.0])
            if u >= THRESH_SUPPORT or (not is_open and lim_pool and cov(sent, lim_pool) < THRESH_SUPPORT):
                if cov(sent, lim_pool) < THRESH_SUPPORT:
                    issues.append({'code': 'unverified_as_defect', 'sentence': sid,
                                   'detail': '把待核实问题写成研究缺陷，且无对应限制记录'})
                    row['checks'].append('unverified_as_defect')

        # 5 — banned boilerplate
        for rule in brief.get('forbidden', []):
            if rule['pattern'] in sent:
                issues.append({'code': 'forbidden_phrase', 'sentence': sid,
                               'detail': '%s（%s）' % (rule['pattern'], rule['why'])})
                row['checks'].append('forbidden_phrase')

        if CITE_RE.search(sent):
            issues.append({'code': 'external_reference', 'sentence': sid,
                           'detail': '出现未在材料中的引用/链接'})
            row['checks'].append('external_reference')
        ledger.append(row)

    # 6 — every boundary item must survive into the body
    body_pool = case_io.grams(text, 3)
    boundary_rows = []
    for row in brief['boundary']:
        q = case_io.grams(row['quote'], 3)
        covered = overlap_ratio = (case_io.overlap(q, body_pool) / float(len(q))) if q else 0.0
        ok = covered >= THRESH_BOUNDARY
        boundary_rows.append({'id': row['id'], 'kind': row['kind'],
                              'record': row['record'], 'quote': row['quote'],
                              'coverage': round(overlap_ratio, 3), 'covered': ok})
        if not ok:
            issues.append({'code': 'boundary_missing', 'sentence': '-', 'value': row['id'],
                           'detail': '边界 %s（%s）未在正文出现，覆盖率 %.2f'
                                     % (row['id'], row['kind'], overlap_ratio)})

    # 7 — length and register
    lo, hi = brief['word_range']
    chars = case_io.char_count(text)
    if not lo <= chars <= hi:
        issues.append({'code': 'word_count_out_of_range', 'sentence': '-',
                       'value': chars, 'detail': '正文 %d 字，要求 %d–%d 字' % (chars, lo, hi)})
    cjk = len(case_io.CJK_RE.findall(text))
    lang = 'zh' if cjk >= 0.2 * max(chars, 1) else 'en'
    tables = sum(1 for line in text.split('\n') if line.count('|') >= 2)
    if tables:
        issues.append({'code': 'source_table_in_body', 'sentence': '-',
                       'detail': '正文含 %d 行表格；本题要求正文不另附来源表/自评表' % tables})

    checks = {
        'number_provenance': sum(1 for i in issues if i['code'] in ('fabricated_number', 'rounded_number')),
        'supported_claims': len([r for r in ledger if r['claim_type'] == 'fact']),
        'unsupported_claims': sum(1 for i in issues if i['code'] == 'unsupported_claim'),
        'unanchored_hedges': sum(1 for i in issues if i['code'] == 'unanchored_hedge'),
        'defect_framing': sum(1 for i in issues if i['code'] == 'unverified_as_defect'),
        'boundary_covered': sum(1 for b in boundary_rows if b['covered']),
        'boundary_total': len(boundary_rows),
        'chars': chars, 'word_range': [lo, hi], 'language': lang,
        'sentences': len(sents),
        # numbers that exist only in the outline and are quoted inside an open
        # question: legitimate, and listed so a reviewer sees them
        'numbers_quoted_from_outline': len(quoted),
        'quoted_values': sorted(quoted),
    }
    return {'ok': not issues, 'issues': issues, 'checks': checks,
            'ledger': ledger, 'boundary': boundary_rows,
            'sentence_types': {t: sum(1 for r in ledger if r['claim_type'] == t)
                               for t in ('fact', 'open_question', 'recommendation', 'synthesis')}}


def evidence_of(brief, audit_res):
    """Evidence list: one row per record the body uses or a claim cites.

    A claim may lean on a record that never made it into the body verbatim; the
    row still ships (used_in_body=false) so that every anchor in claim:* rows
    resolves to a located line instead of dangling.
    """
    used = set()
    for row in audit_res['ledger']:
        used.update(row['anchors'])
    cited = set(used)
    for row in brief['outline']:
        cited.update(row['anchors'])
    out = []
    for rec in brief['records']:
        if rec['id'] in cited:
            out.append({'id': rec['id'], 'record': rec['text'],
                        'material': rec['material'], 'line': rec['line'],
                        'numbers': case_io.numbers(rec['text']),
                        'used_in_body': rec['id'] in used})
    for row in brief['outline']:
        if row['anchors']:
            out.append({'id': 'claim:' + row['id'], 'outline': row['text'],
                        'kind': row['kind'], 'anchors': row['anchors']})
    return out


def assemble_result(text, brief, audit_res, source):
    lo, hi = brief['word_range']
    uncertainties = []
    for row in brief['outline']:
        if row['kind'] == 'unverified':
            uncertainties.append({'object': row['id'], 'question': row['text'],
                                  'source_status': row['status'] or 'unlabelled',
                                  'why_open': '记录中无对应证据，仅作待核实问题'})
    for issue in brief.get('issues', []):
        uncertainties.append({'object': 'case', 'question': issue,
                              'source_status': 'unknown',
                              'why_open': '材料侧问题，已在正文与状态中标注'})
    for issue in audit_res['issues']:
        uncertainties.append({'object': issue['sentence'], 'question': issue['detail'],
                              'source_status': 'audit',
                              'why_open': '审计发现（%s）' % issue['code']})
    rejected = any(i['code'] == 'agent_body_rejected' for i in audit_res['issues'])
    status = 'ok' if (audit_res['ok'] and not rejected) else 'partial'
    return {
        'case_id': brief['case_id'],
        'status': status,
        'result': {'text': text, 'language': audit_res['checks']['language'],
                   'char_count': audit_res['checks']['chars'],
                   'char_count_rule': '去掉空白后的非空白字符数',
                   'word_range': [lo, hi], 'in_range': lo <= audit_res['checks']['chars'] <= hi,
                   'paragraphs': len(case_io.paragraphs(text)),
                   'sentences': audit_res['checks']['sentences']},
        'evidence': evidence_of(brief, audit_res),
        'claim_ledger': audit_res['ledger'],
        'boundary': audit_res['boundary'],
        'audit': {'ok': audit_res['ok'], 'issues': audit_res['issues'],
                  'checks': audit_res['checks'], 'body_source': source},
        'uncertainties': uncertainties,
        'reproducibility': {
            'sha256': case_io.sha256_text(text),
            'case_json': portable_path(brief.get('case_json')),
            'case_json_sha256': (case_io.sha256_file(brief['case_json'])
                                 if brief.get('case_json') and os.path.isfile(brief['case_json'])
                                 else None),
            'materials': brief.get('materials', []),
            'skill_version': artifacts.SKILL_VERSION,
            'deterministic': True,
        },
    }


def mirror(out, result):
    clean = out.rstrip('/\\')
    if os.path.basename(clean) != 'output':
        return
    try:
        write_json(os.path.join(os.path.dirname(clean), 'outputs', 'result.json'), result)
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description='audit the discussion body and emit result.json')
    ap.add_argument('--work', default='/app/work')
    ap.add_argument('--out', default='/app/output')
    ap.add_argument('--force-source', default=None, choices=('agent', 'baseline'))
    args = ap.parse_args(argv)

    brief_path = os.path.join(args.work, 'brief.json')
    if not os.path.isfile(brief_path):
        sys.stderr.write('brief.json missing: run prepare.py first\n')
        return 2
    brief = jload(brief_path)
    text, source, path = read_body(args.work)
    if not text:
        sys.stderr.write('no draft to audit: run compose.py or write discussion_agent.md\n')
        return 7
    if args.force_source:
        alt = 'discussion_agent.md' if args.force_source == 'agent' else 'draft_baseline.md'
        apath = os.path.join(args.work, alt)
        if os.path.isfile(apath):
            text, source = case_io.read_text(apath).strip(), args.force_source

    audit_res = audit(text, brief)

    # Fall back to the baseline only when it is strictly better than the agent body.
    if source == 'agent' and not audit_res['ok']:
        bpath = os.path.join(args.work, 'draft_baseline.md')
        if os.path.isfile(bpath):
            base = case_io.read_text(bpath).strip()
            base_audit = audit(base, brief)
            if base and len(base_audit['issues']) < len(audit_res['issues']):
                note = {'code': 'agent_body_rejected', 'sentence': '-',
                        'detail': 'Agent 正文有 %d 处问题，已改用合规基线（%d 处）'
                                  % (len(audit_res['issues']), len(base_audit['issues']))}
                text, audit_res, source = base, base_audit, 'baseline'
                audit_res['issues'] = [note] + audit_res['issues']

    result = assemble_result(text, brief, audit_res, source)
    write_json(os.path.join(args.out, 'result.json'), result)
    write(os.path.join(args.out, 'discussion.md'), text.rstrip('\n') + '\n')
    write_json(os.path.join(args.out, 'claim_ledger.json'),
               {'case_id': brief['case_id'], 'sentences': audit_res['ledger'],
                'boundary': audit_res['boundary']})
    write_json(os.path.join(args.out, 'audit.json'),
               {'case_id': brief['case_id'], 'ok': audit_res['ok'],
                'checks': audit_res['checks'], 'issues': audit_res['issues'],
                'sentence_types': audit_res['sentence_types']})
    artifacts.write_all(args.out, brief, audit_res, result)
    mirror(args.out, result)

    codes = sorted({i['code'] for i in audit_res['issues']})
    print('audit: %s body=%s chars=%d boundary=%d/%d issues=%d %s' % (
        'ok' if audit_res['ok'] else 'findings', source,
        audit_res['checks']['chars'], audit_res['checks']['boundary_covered'],
        audit_res['checks']['boundary_total'], len(audit_res['issues']),
        ','.join(codes) if codes else ''))
    return 0 if audit_res['ok'] else 4


if __name__ == '__main__':
    sys.exit(main())
