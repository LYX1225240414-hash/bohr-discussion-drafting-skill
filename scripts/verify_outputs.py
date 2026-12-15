"""Independent checker for the ten deliverables in an output directory.

Usage:
    python3 scripts/verify_outputs.py --out /app/output
    python3 scripts/verify_outputs.py --out /app/output --input-dir /input

It reads the output directory (and, when given, the case input directory to
re-locate source lines) and re-derives every number with its own code. It
does NOT import the pipeline scripts, so an error in the pipeline cannot
hide itself here. Prints one line per problem and a final `problems: N`;
exit code 0 only when N == 0.

What is recomputed (not copied):
  * char_count / paragraphs / sentences / language / in_range from result.text
  * claim_ledger rows against the sentences of result.text
  * audit.checks counters from the ledger, the issues and boundary.json
  * boundary coverage and covered=true/false from the body + quote trigrams
  * evidence anchors resolvable to record rows; claim rows match plan.json
  * plan.json counts; summary.md metric table values; run-log.json counts
  * manifest.json sha256/bytes against the files on disk
  * with --input-dir: each record/boundary line still holds its text
"""
import argparse
import hashlib
import json
import os
import re
import sys

ARTIFACTS = ('result.json', 'discussion.md', 'claim_ledger.json', 'audit.json',
             'evidence.json', 'boundary.json', 'plan.json', 'summary.md',
             'run-log.json', 'manifest.json')
SENT_SPLIT = re.compile(r'(?<=[。！？!?；;])')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')
BULLET = re.compile(r'^\s*(?:[-*+•]|\d+[.)])\s*')
LABEL = re.compile(r'^\s*(?:R\d+[::]?|【[^】]*】|\[[^\]]*\])\s*')
METRIC_KEYS = ('case_id', 'status', 'body_source', 'char_count', 'word_range',
               'in_range', 'paragraphs', 'sentences', 'language', 'outline_total',
               'outline_fact', 'outline_unverified', 'outline_recommendation',
               'boundary_covered', 'boundary_total', 'evidence_rows', 'claim_rows',
               'issues', 'uncertainties')
KINDS = ('fact', 'unverified', 'recommendation')


def squash(text):
    text = (text or '').replace('\u3000', ' ').replace('\r', '')
    text = re.sub(r'[“”]', '"', text)
    text = re.sub(r'[‘’]', "'", text)
    return re.sub(r'\s+', '', text)


def paragraphs(text):
    return [raw.strip() for raw in
            text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
            if raw.strip()]


def sentences(text):
    out = []
    for par in paragraphs(text):
        out.extend(s for s in (p.strip() for p in SENT_SPLIT.split(par)) if s)
    return out


def grams3(text):
    body = squash(text)
    if len(body) <= 3:
        return {body} if body else set()
    return {body[i:i + 3] for i in range(len(body) - 3 + 1)}


def coverage(body, quote):
    q = grams3(quote)
    if not q:
        return 0.0
    return len(q & grams3(body)) / float(len(q))


def load_json(path, problems):
    try:
        raw = open(path, encoding='utf-8').read()
    except OSError as exc:
        problems.append('cannot read %s: %s' % (os.path.basename(path), exc))
        return None
    if re.search(r'(?<![\w"])(NaN|-?Infinity)(?![\w"])', raw):
        problems.append('%s contains a non-JSON number literal' % os.path.basename(path))
    try:
        return json.loads(raw)
    except ValueError as exc:
        problems.append('%s is not valid JSON: %s' % (os.path.basename(path), exc))
        return None


def check_text_metrics(result, problems):
    text = result['result']['text']
    chars = len(squash(text))
    sents = sentences(text)
    pars = paragraphs(text)
    res = result['result']
    if res.get('char_count') != chars:
        problems.append('result.char_count %r != recomputed %d' % (res.get('char_count'), chars))
    if res.get('sentences') != len(sents):
        problems.append('result.sentences %r != recomputed %d' % (res.get('sentences'), len(sents)))
    if res.get('paragraphs') != len(pars):
        problems.append('result.paragraphs %r != recomputed %d' % (res.get('paragraphs'), len(pars)))
    wr = res.get('word_range') or [0, 0]
    if res.get('in_range') != (wr[0] <= chars <= wr[1]):
        problems.append('result.in_range inconsistent with word_range and char_count')
    cjk = len(CJK_RE.findall(text))
    lang = 'zh' if cjk >= 0.2 * max(chars, 1) else 'en'
    if res.get('language') != lang:
        problems.append('result.language %r != recomputed %r' % (res.get('language'), lang))
    dig = hashlib.sha256(text.encode('utf-8')).hexdigest()
    if (result.get('reproducibility') or {}).get('sha256') != dig:
        problems.append('reproducibility.sha256 does not match result.text')
    return chars, len(sents), wr, lang


def check_ledger(result, ledger_doc, audit_doc, problems):
    text_sents = sentences(result['result']['text'])
    ledger = result.get('claim_ledger') or []
    if ledger_doc.get('sentences') != ledger:
        problems.append('claim_ledger.json sentences != result.claim_ledger')
    if len(ledger) != len(text_sents):
        problems.append('ledger rows %d != sentences in text %d' % (len(ledger), len(text_sents)))
    type_counts = {k: 0 for k in ('fact', 'open_question', 'recommendation', 'synthesis')}
    for idx, row in enumerate(ledger, 1):
        if row.get('id') != 'S%02d' % idx:
            problems.append('ledger row %d has id %r' % (idx, row.get('id')))
        if idx <= len(text_sents) and row.get('text') != text_sents[idx - 1]:
            problems.append('ledger row %s text differs from sentence %d of result.text'
                            % (row.get('id'), idx))
        ctype = row.get('claim_type')
        if ctype in type_counts:
            type_counts[ctype] += 1
        else:
            problems.append('ledger row %s has unknown claim_type %r' % (row.get('id'), ctype))
    st = audit_doc.get('sentence_types') or {}
    for k, v in type_counts.items():
        if st.get(k) != v:
            problems.append('audit.sentence_types[%s]=%r != ledger count %d' % (k, st.get(k), v))
    return type_counts


def check_audit(result, audit_doc, boundary_doc, type_counts, chars, n_sents, wr, lang, problems):
    audit = result.get('audit') or {}
    checks = audit.get('checks') or {}
    issues = audit.get('issues') or []
    if audit_doc.get('ok') != audit.get('ok'):
        problems.append('audit.json ok != result.audit.ok')
    if audit_doc.get('checks') != checks:
        problems.append('audit.json checks != result.audit.checks')
    if audit_doc.get('issues') != issues:
        problems.append('audit.json issues != result.audit.issues')
    rejected = any(i.get('code') == 'agent_body_rejected' for i in issues)
    blocking = [i for i in issues if i.get('code') != 'agent_body_rejected']
    if audit.get('ok') != (len(blocking) == 0):
        problems.append('audit.ok=%r but issues has %d blocking rows'
                        % (audit.get('ok'), len(blocking)))
    expect_status = 'ok' if (audit.get('ok') and not rejected) else 'partial'
    if result.get('status') != expect_status:
        problems.append('status %r != expected %r from audit' % (result.get('status'), expect_status))
    if audit.get('body_source') not in ('agent', 'baseline'):
        problems.append('audit.body_source %r not in agent/baseline' % audit.get('body_source'))

    codes = [i.get('code') for i in issues]
    expect = {
        'number_provenance': sum(1 for c in codes if c in ('fabricated_number', 'rounded_number')),
        'supported_claims': type_counts.get('fact', 0),
        'unsupported_claims': codes.count('unsupported_claim'),
        'unanchored_hedges': codes.count('unanchored_hedge'),
        'defect_framing': codes.count('unverified_as_defect'),
        'boundary_covered': boundary_doc.get('covered'),
        'boundary_total': boundary_doc.get('total'),
        'chars': chars,
        'word_range': list(wr),
        'language': lang,
        'sentences': n_sents,
    }
    for key, val in expect.items():
        if checks.get(key) != val:
            problems.append('audit.checks[%s]=%r != recomputed %r' % (key, checks.get(key), val))
    qv = checks.get('quoted_values')
    if not isinstance(qv, list) or qv != sorted(set(qv)):
        problems.append('audit.checks.quoted_values is not a sorted unique list')
    elif checks.get('numbers_quoted_from_outline') != len(qv):
        problems.append('numbers_quoted_from_outline != len(quoted_values)')
    return issues


def check_evidence(result, evidence_doc, plan_doc, problems):
    rows = result.get('evidence') or []
    if evidence_doc.get('items') != rows:
        problems.append('evidence.json items != result.evidence')
    if evidence_doc.get('count') != len(rows):
        problems.append('evidence.json count != number of items')
    record_ids, claim_rows = set(), {}
    for row in rows:
        rid = str(row.get('id', ''))
        if rid.startswith('claim:'):
            claim_rows[rid.split(':', 1)[1]] = row
            continue
        record_ids.add(rid)
        if not isinstance(row.get('line'), int) or row.get('line') < 1:
            problems.append('evidence row %s has invalid line %r' % (rid, row.get('line')))
        if not row.get('material'):
            problems.append('evidence row %s has no material' % rid)
        if not isinstance(row.get('numbers'), list):
            problems.append('evidence row %s numbers is not a list' % rid)
        if not isinstance(row.get('used_in_body'), bool):
            problems.append('evidence row %s used_in_body is not bool' % rid)
    dangling = 0
    for pid, row in claim_rows.items():
        if not isinstance(row.get('anchors'), list) or not row.get('anchors'):
            problems.append('claim:%s has no anchors' % pid)
        for anchor in row.get('anchors', []):
            if anchor not in record_ids:
                dangling += 1
                problems.append('claim:%s anchor %s is dangling' % (pid, anchor))
    if evidence_doc.get('record_rows') != len(record_ids):
        problems.append('evidence.json record_rows != %d' % len(record_ids))
    if evidence_doc.get('claim_rows') != len(claim_rows):
        problems.append('evidence.json claim_rows != %d' % len(claim_rows))
    if evidence_doc.get('dangling_anchors') != dangling:
        problems.append('evidence.json dangling_anchors=%r != recomputed %d'
                        % (evidence_doc.get('dangling_anchors'), dangling))
    # claim rows <-> plan rows with anchors
    plan_rows = {r.get('id'): r for r in plan_doc.get('outline') or []}
    with_anchor = {k for k, r in plan_rows.items() if r.get('anchors')}
    if set(claim_rows) != with_anchor:
        problems.append('claim rows set != plan rows with anchors')
    for pid, row in claim_rows.items():
        prow = plan_rows.get(pid) or {}
        if row.get('anchors') != prow.get('anchors'):
            problems.append('claim:%s anchors != plan anchors' % pid)
        if row.get('outline') != prow.get('text'):
            problems.append('claim:%s outline text != plan text' % pid)
        if row.get('kind') != prow.get('kind'):
            problems.append('claim:%s kind != plan kind' % pid)
    return record_ids


def check_boundary(result, boundary_doc, problems):
    items = boundary_doc.get('items') or []
    body = result['result']['text']
    result_rows = result.get('boundary') or []
    if len(items) != len(result_rows):
        problems.append('boundary.json item count != result.boundary')
    for a, b in zip(items, result_rows):
        core = {k: a.get(k) for k in ('id', 'kind', 'record', 'quote', 'coverage', 'covered')}
        if core != b:
            problems.append('boundary.json item %r != result.boundary row' % a.get('id'))
    covered = 0
    for row in items:
        q = row.get('quote')
        if not q:
            problems.append('boundary %s has empty quote' % row.get('id'))
            continue
        cov = round(coverage(body, q), 3)
        if row.get('coverage') != cov:
            problems.append('boundary %s coverage %r != recomputed %.3f'
                            % (row.get('id'), row.get('coverage'), cov))
        expect_covered = row.get('coverage') >= 0.5
        if row.get('covered') != expect_covered:
            problems.append('boundary %s covered=%r inconsistent with coverage'
                            % (row.get('id'), row.get('covered')))
        if expect_covered:
            covered += 1
        if row.get('kind') not in ('limitation', 'design', 'negative'):
            problems.append('boundary %s has unknown kind %r' % (row.get('id'), row.get('kind')))
        if not row.get('material') or not isinstance(row.get('line'), int):
            problems.append('boundary %s lacks material/line' % row.get('id'))
    if boundary_doc.get('total') != len(items):
        problems.append('boundary.json total != len(items)')
    if boundary_doc.get('covered') != covered:
        problems.append('boundary.json covered %r != recomputed %d'
                        % (boundary_doc.get('covered'), covered))
    if boundary_doc.get('all_covered') != (covered == len(items)):
        problems.append('boundary.json all_covered inconsistent')


def check_plan(result, plan_doc, record_ids, problems):
    rows = plan_doc.get('outline') or []
    if plan_doc.get('count') != len(rows):
        problems.append('plan.json count != len(outline)')
    counts = {k: 0 for k in KINDS}
    for row in rows:
        if row.get('kind') not in counts:
            problems.append('plan row %s has unknown kind %r' % (row.get('id'), row.get('kind')))
            continue
        counts[row['kind']] += 1
        if row.get('source_status') not in (None, 'read', 'unread', 'missing', 'access_failed'):
            problems.append('plan row %s has unexpected source_status %r'
                            % (row.get('id'), row.get('source_status')))
        if not isinstance(row.get('rule'), str) or not row.get('rule'):
            problems.append('plan row %s lacks rule' % row.get('id'))
        if row['kind'] == 'fact' and not row.get('anchors'):
            problems.append('plan row %s is fact but has no anchors' % row.get('id'))
        for anchor in row.get('anchors', []):
            if anchor not in record_ids:
                problems.append('plan row %s anchor %s not in evidence' % (row.get('id'), anchor))
    if plan_doc.get('counts') != counts:
        problems.append('plan.json counts %r != recomputed %r' % (plan_doc.get('counts'), counts))
    if plan_doc.get('case_id') != result.get('case_id'):
        problems.append('plan.json case_id != result.case_id')
    return counts


def check_summary(result, summary_text, expect, problems):
    metrics = {}
    for line in summary_text.split('\n'):
        m = re.match(r'^\|\s*([a-z_]+)\s*\|\s*(.*?)\s*\|\s*$', line)
        if m and m.group(1) in METRIC_KEYS:
            metrics[m.group(1)] = m.group(2)
    for key, val in expect.items():
        if key not in metrics:
            problems.append('summary.md metric %s missing' % key)
        else:
            got = metrics[key]
            if str(val) != got:
                problems.append('summary.md %s=%r != expected %r' % (key, got, str(val)))
    for marker in ('## 提纲判定', '## 边界清单', '## 审计发现', '## 产物清单'):
        if marker not in summary_text:
            problems.append('summary.md lacks section %s' % marker)
    for name in ARTIFACTS:
        if name not in summary_text:
            problems.append('summary.md artifact list lacks %s' % name)


def check_runlog(result, runlog, expect, problems):
    if runlog.get('case_id') != result.get('case_id'):
        problems.append('run-log.json case_id != result.case_id')
    if runlog.get('status') != result.get('status'):
        problems.append('run-log.json status != result.status')
    for flag in ('network', 'clock', 'random'):
        if runlog.get(flag) is not False:
            problems.append('run-log.json %s must be false' % flag)
    steps = runlog.get('steps') or []
    if [s.get('name') for s in steps] != ['prepare', 'compose', 'finalize']:
        problems.append('run-log.json steps are not prepare/compose/finalize')
    for key, val in expect.items():
        if (runlog.get('counts') or {}).get(key) != val:
            problems.append('run-log.json counts[%s]=%r != %r'
                            % (key, (runlog.get('counts') or {}).get(key), val))


def check_manifest(out_dir, manifest, problems):
    files = manifest.get('files') or []
    expect_paths = sorted(a for a in ARTIFACTS if a != 'manifest.json')
    got_paths = sorted(f.get('path') for f in files)
    if got_paths != expect_paths:
        problems.append('manifest.json paths != other nine artifacts')
    if manifest.get('count') != len(files):
        problems.append('manifest.json count != number of files')
    for row in files:
        path = os.path.join(out_dir, row.get('path', ''))
        if not os.path.isfile(path):
            problems.append('manifest lists missing file %s' % row.get('path'))
            continue
        raw = open(path, 'rb').read()
        if row.get('bytes') != len(raw):
            problems.append('manifest bytes for %s != %d' % (row.get('path'), len(raw)))
        if row.get('sha256') != hashlib.sha256(raw).hexdigest():
            problems.append('manifest sha256 for %s does not match' % row.get('path'))


def check_input_lines(out_dir, input_dir, result, evidence_doc, boundary_doc, problems):
    """Re-open the source material and confirm each cited line still holds its text."""
    cache = {}

    def lines_of(material):
        if material in cache:
            return cache[material]
        for cand in (os.path.join(input_dir, material),
                     os.path.join(input_dir, 'materials', material)):
            if os.path.isfile(cand):
                raw = open(cand, 'rb').read()
                text = None
                for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
                    try:
                        text = raw.decode(enc)
                        break
                    except UnicodeDecodeError:
                        continue
                cache[material] = text.split('\n') if text is not None else None
                return cache[material]
        cache[material] = None
        return None

    for row in evidence_doc.get('items') or []:
        if str(row.get('id', '')).startswith('claim:'):
            continue
        material = row.get('material') or ''
        if material.startswith('case.json'):
            continue
        lines = lines_of(material)
        if lines is None:
            problems.append('evidence %s cites unknown material %s' % (row.get('id'), material))
            continue
        ln = row.get('line') or 0
        if not (1 <= ln <= len(lines)):
            problems.append('evidence %s line %d out of range' % (row.get('id'), ln))
            continue
        src = LABEL.sub('', BULLET.sub('', lines[ln - 1].strip())).strip()
        if squash(src) != squash(row.get('record')):
            problems.append('evidence %s text differs from %s line %d'
                            % (row.get('id'), material, ln))
    for row in boundary_doc.get('items') or []:
        material = row.get('material') or ''
        if not material or material.startswith('case.json'):
            continue
        lines = lines_of(material)
        if lines is None:
            problems.append('boundary %s cites unknown material %s' % (row.get('id'), material))
            continue
        ln = row.get('line') or 0
        if not (1 <= ln <= len(lines)):
            problems.append('boundary %s line %d out of range' % (row.get('id'), ln))
            continue
        src = LABEL.sub('', BULLET.sub('', lines[ln - 1].strip())).strip()
        if squash(src) != squash(row.get('quote')):
            problems.append('boundary %s quote differs from %s line %d'
                            % (row.get('id'), material, ln))
    if input_dir:
        cj = os.path.join(input_dir, 'case.json')
        if os.path.isfile(cj):
            case = load_json(cj, problems)
            if isinstance(case, dict) and case.get('case_id') not in (None, ''):
                if str(case.get('case_id')) != str(result.get('case_id')):
                    problems.append('result.case_id %r != case.json case_id %r'
                                    % (result.get('case_id'), case.get('case_id')))


def check(out_dir, input_dir=None):
    problems = []
    for name in ARTIFACTS:
        if not os.path.isfile(os.path.join(out_dir, name)):
            problems.append('missing artifact %s' % name)
    if problems:
        return problems

    result = load_json(os.path.join(out_dir, 'result.json'), problems)
    ledger_doc = load_json(os.path.join(out_dir, 'claim_ledger.json'), problems)
    audit_doc = load_json(os.path.join(out_dir, 'audit.json'), problems)
    evidence_doc = load_json(os.path.join(out_dir, 'evidence.json'), problems)
    boundary_doc = load_json(os.path.join(out_dir, 'boundary.json'), problems)
    plan_doc = load_json(os.path.join(out_dir, 'plan.json'), problems)
    runlog = load_json(os.path.join(out_dir, 'run-log.json'), problems)
    manifest = load_json(os.path.join(out_dir, 'manifest.json'), problems)
    if any(x is None for x in (result, ledger_doc, audit_doc, evidence_doc,
                               boundary_doc, plan_doc, runlog, manifest)):
        return problems
    summary_text = open(os.path.join(out_dir, 'summary.md'), encoding='utf-8').read()

    for key in ('case_id', 'status', 'result', 'evidence', 'claim_ledger',
                'boundary', 'audit', 'uncertainties', 'reproducibility'):
        if key not in result:
            problems.append('result.json lacks key %s' % key)
    if problems:
        return problems

    chars, n_sents, wr, lang = check_text_metrics(result, problems)
    type_counts = check_ledger(result, ledger_doc, audit_doc, problems)
    check_audit(result, audit_doc, boundary_doc, type_counts, chars, n_sents, wr, lang, problems)
    record_ids = check_evidence(result, evidence_doc, plan_doc, problems)
    check_boundary(result, boundary_doc, problems)
    plan_counts = check_plan(result, plan_doc, record_ids, problems)
    check_manifest(out_dir, manifest, problems)

    expect_summary = {
        'case_id': result.get('case_id'), 'status': result.get('status'),
        'body_source': (result.get('audit') or {}).get('body_source'),
        'char_count': result['result']['char_count'],
        'word_range': '%s-%s' % (wr[0], wr[1]),
        'in_range': 'true' if result['result'].get('in_range') else 'false',
        'paragraphs': result['result']['paragraphs'],
        'sentences': result['result']['sentences'],
        'language': result['result'].get('language'),
        'outline_total': plan_doc.get('count'),
        'outline_fact': plan_counts.get('fact', 0),
        'outline_unverified': plan_counts.get('unverified', 0),
        'outline_recommendation': plan_counts.get('recommendation', 0),
        'boundary_covered': boundary_doc.get('covered'),
        'boundary_total': boundary_doc.get('total'),
        'evidence_rows': evidence_doc.get('count'),
        'claim_rows': len(result.get('claim_ledger') or []),
        'issues': len((result.get('audit') or {}).get('issues') or []),
        'uncertainties': len(result.get('uncertainties') or []),
    }
    check_summary(result, summary_text, expect_summary, problems)
    expect_runlog = {
        'outline': plan_doc.get('count'),
        'boundary': boundary_doc.get('total'),
        'boundary_covered': boundary_doc.get('covered'),
        'sentences': result['result']['sentences'],
        'chars': result['result']['char_count'],
        'issues': len((result.get('audit') or {}).get('issues') or []),
        'evidence': evidence_doc.get('count'),
    }
    check_runlog(result, runlog, expect_runlog, problems)
    if input_dir:
        check_input_lines(out_dir, input_dir, result, evidence_doc, boundary_doc, problems)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description='independently verify the ten deliverables')
    ap.add_argument('--out', default='/app/output')
    ap.add_argument('--input-dir', default=None)
    args = ap.parse_args(argv)
    problems = check(args.out, args.input_dir)
    for p in problems:
        print('problem: %s' % p)
    print('problems: %d' % len(problems))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
