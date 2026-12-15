"""Step 1 of the discussion-drafting skill: turn a case into a drafting brief.

Reads /input/case.json (+ /input/materials) and writes, into the work dir:

    brief.json        machine-readable plan: outline kinds, evidence anchors,
                      boundary inventory, forbidden phrasings, word range
    outline_plan.md   the same plan as a table a human can check
    boundary.md       every design boundary / negative result / limitation that
                      must survive into the draft, with its record quote

Exit codes: 0 brief written, 2 no case.json, 3 case usable but incomplete
(brief still written), 6 no outline items.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import case_io

FORWARD_RE = re.compile(r'(?:未来|后续|下一步|进而|建议|应当|应进一步|将来|拓展|'
                        r'值得(?:进一步)?|future|next step)')
NEG_RE = re.compile(r'(?:未观察|未见|未检出|未发现|未出现|无显著|没有显著|无差异|阴性|'
                    r'no significant|not observed)')
DESIGN_RE = re.compile(r'(?:单点|单一|仅在|只在|均在|同批|同一批|平行|批次|'
                       r'样本|只做|只测|重复|单中心|单一站点|盲法|'
                       r'同一名操作者|n\s*=|每组)')
LIMIT_RE = re.compile(r'(?:局限|限制|不足|无法排除|不适用|未能|受限于|只能|'
                      r'缺失|未做|未进行|未测|未开展)')

CN_DIGITS = {'一': '1', '二': '2', '两': '2', '三': '3', '四': '4', '五': '5',
             '六': '6', '七': '7', '八': '8', '九': '9', '十': '10'}

FORBIDDEN = [
    {'pattern': '可能受到多种',
     'why': '泛化退让：材料中没有对应记录，属未支撑的设防'},
    {'pattern': '尚需进一步研究',
     'why': '万能尾巴：没有说明具体待核实对象时不写'},
    {'pattern': '由于时间与条件限制',
     'why': '未在记录中出现的理由，不得凭套话补'},
    {'pattern': '存在较大不足',
     'why': '把未核实问题写成研究缺陷，属关键边界反转'},
]


def cn_numbers(text):
    """Treat 三次 and 3 次 as the same value when matching outline to records."""
    out = text
    for cn, dig in CN_DIGITS.items():
        for unit in ('次', '只', '组', '个'):
            out = out.replace(cn + unit, dig + unit)
    return out


def anchor(text, records):
    """Rank records against an outline item: number hit first, wording second."""
    text = cn_numbers(text)
    nums = set(case_io.numbers(text))
    item_bg = case_io.grams(text, 2)
    rows = []
    for rec in records:
        rec_text = cn_numbers(rec['text'])
        rec_nums = set(case_io.numbers(rec_text))
        num_hit = len(nums & rec_nums)
        bg = case_io.grams(rec_text, 2)
        hits = case_io.overlap(item_bg, bg)
        cov = hits / float(len(item_bg)) if item_bg else 0.0
        if num_hit or hits >= 2:
            rows.append({'record': rec['id'], 'num_hit': num_hit,
                         'bigram_hits': hits, 'coverage': round(cov, 3),
                         'score': round(num_hit * 2.0 + min(cov, 1.0), 3)})
    rows.sort(key=lambda r: (-r['score'], -r['num_hit'], r['record']))
    return rows


def classify(item, records):
    """fact / recommendation / unverified — evidence first, source status second."""
    rows = anchor(item['text'], records)
    known = {x['id'] for x in records}
    refs = [r['record'] for r in rows[:3]]
    declared = [r for r in (item.get('refs') or []) if r in known]
    for rid in declared:
        if rid not in refs:
            refs.append(rid)
    best = rows[0] if rows else {'num_hit': 0, 'bigram_hits': 0, 'coverage': 0.0,
                                 'record': None, 'score': 0.0}
    status = item.get('status')
    strong = bool(declared) or best['num_hit'] >= 1 or best['coverage'] >= 0.30 \
        or best['bigram_hits'] >= 2
    if FORWARD_RE.search(item['text']) and best['num_hit'] == 0:
        kind = 'recommendation'
    elif status == 'read' and strong:
        kind = 'fact'
    elif status is None and best['num_hit'] >= 1:
        kind = 'fact'
    else:
        kind = 'unverified'
    return kind, refs, best


def boundary_of(records, fact_records):
    """Design / negative / limitation rows. Records already used as a fact anchor
    are skipped, so one quote never appears both as a finding and as a caveat."""
    out, seen = [], set()
    for rec in records:
        if rec['id'] in fact_records:
            continue
        text = rec['text']
        kind = None
        # limitation outranks design outranks negative: "未观察更长周期" is a
        # scope limit, not a negative result, and must not be dressed as one.
        for name, rx in (('limitation', LIMIT_RE), ('design', DESIGN_RE),
                         ('negative', NEG_RE)):
            if rx.search(text):
                kind = name
                break
        if not kind:
            continue
        key = (rec['id'], kind)
        if key in seen:
            continue
        seen.add(key)
        out.append({'id': 'B%02d' % (len(out) + 1), 'kind': kind,
                    'record': rec['id'], 'quote': text,
                    'material': rec['material'], 'line': rec['line'],
                    'must_cover': True})
    return out


def plan_markdown(brief):
    lo, hi = brief['word_range']
    lines = ['# 起草计划（%s）' % (brief['case_id'] or 'case_id 缺失'), '',
             '字数范围 %d–%d 字；提纲 %d 条：事实 %d / 待核实 %d / 未来建议 %d；'
             '必须保留的边界 %d 条。' % (
                 lo, hi, len(brief['outline']),
                 brief['counts']['fact'], brief['counts']['unverified'],
                 brief['counts']['recommendation'], len(brief['boundary'])), '',
             '| 编号 | 提纲原句 | 判定 | 来源状态 | 证据 | 正文中的写法 |',
             '|---|---|---|---|---|---|']
    for item in brief['outline']:
        how = {'fact': '陈述句 + 数值与适用条件',
               'unverified': '开放问题（待核实），不作结论、不写成缺陷',
               'recommendation': '未来工作，用将来时，不反推当前发现'}[item['kind']]
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            item['id'], item['text'].replace('|', '\\|')[:70], item['kind'],
            item['status'] or '未标注', ','.join(item['anchors']) or '无', how))
    lines += ['', '判定规则：先看是否为前瞻表述（未来建议），再看是否有可定位的记录'
                  '（数值命中优先），最后看来源状态；来源状态为 missing/access_failed '
                  '一律不作事实陈述，只进待核实清单。', '']
    return '\n'.join(lines)


def boundary_markdown(brief):
    lines = ['# 必须保留的边界', '',
             '下列条目来自研究记录，成稿中必须逐一出现；缺一条即视为删除关键设计边界。', '',
             '| 编号 | 类型 | 记录 | 原文 |', '|---|---|---|---|']
    for row in brief['boundary']:
        lines.append('| %s | %s | %s（%s 第 %d 行） | %s |' % (
            row['id'], row['kind'], row['record'], row['material'], row['line'],
            row['quote'].replace('|', '\\|')[:100]))
    if not brief['boundary']:
        lines.append('| - | - | - | 记录中未识别到边界条目；正文仍须说明材料未提供'
                     '设计边界，不得自行补造 |')
    lines.append('')
    return '\n'.join(lines)


def write(path, text):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def emit_empty_result(out_dir, case_id, code, reason):
    """Leave a contract-shaped result.json even when the case cannot be drafted.

    The platform reads /app/output/result.json; an empty output directory looks
    like "nothing was produced", while an honest partial record says what failed.
    """
    skeleton = {
        'case_id': case_id,
        'status': 'partial',
        'result': {'text': '', 'language': None, 'char_count': 0,
                   'char_count_rule': '去掉空白后的非空白字符数',
                   'word_range': None, 'in_range': False,
                   'paragraphs': 0, 'sentences': 0},
        'evidence': [],
        'claim_ledger': [],
        'boundary': [],
        'audit': {'ok': False, 'issues': [{'sentence': None, 'code': code, 'detail': reason}],
                  'checks': {}, 'body_source': None},
        'uncertainties': [{'object': 'case', 'question': reason,
                           'source_status': 'case_unusable' if code == 'case_unusable'
                           else 'no_outline',
                           'why_open': '材料侧问题，未生成正文'}],
        'reproducibility': {'sha256': case_io.sha256_text(''), 'case_json': None,
                            'case_json_sha256': None,                             'materials': [],
                            'skill_version': 'v1.1.0', 'deterministic': True},
    }
    try:
        os.makedirs(out_dir, exist_ok=True)
        write(os.path.join(out_dir, 'result.json'),
              json.dumps(skeleton, ensure_ascii=False, indent=2) + '\n')
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description='build the discussion drafting brief')
    ap.add_argument('--case', default=None, help='path to case.json')
    ap.add_argument('--input-dir', default=None, help='dir holding case.json + materials/')
    ap.add_argument('--work', default='/app/work', help='work dir for brief/plan')
    ap.add_argument('--out', default='/app/output', help='output dir for the partial result.json')
    args = ap.parse_args(argv)

    case = case_io.load_case(args.case, args.input_dir)
    if not case.get('ok'):
        brief = {'case_id': None, 'issues': case.get('issues', []), 'records': [],
                 'outline': [], 'boundary': [],
                 'counts': {'fact': 0, 'unverified': 0, 'recommendation': 0},
                 'word_range': [600, 800], 'style': {}, 'forbidden': FORBIDDEN}
        write(os.path.join(args.work, 'brief.json'),
              json.dumps(brief, ensure_ascii=False, indent=2) + '\n')
        emit_empty_result(args.out, None, 'case_unusable', '; '.join(brief['issues']))
        sys.stderr.write('case.json unusable: %s\n' % '; '.join(brief['issues']))
        return 2

    records = case['records']
    outline = []
    for idx, item in enumerate(case['outline'], 1):
        kind, refs, best = classify(item, records)
        outline.append({'id': 'O%02d' % idx, 'text': item['text'],
                        'status': item.get('status'), 'kind': kind,
                        'anchors': refs, 'match': best,
                        'numbers': case_io.numbers(item['text'])})
    fact_records = {o['anchors'][0] for o in outline
                    if o['kind'] == 'fact' and o['anchors']}
    boundary = boundary_of(records, fact_records)
    counts = {'fact': 0, 'unverified': 0, 'recommendation': 0}
    for item in outline:
        counts[item['kind']] += 1
    lo, hi = case['word_range']
    brief = {'case_id': case['case_id'], 'issues': case['issues'],
             'word_range': [lo, hi], 'style': case['style'],
             'records': records, 'outline': outline, 'boundary': boundary,
             'forbidden': FORBIDDEN, 'counts': counts,
             'output_contract': case['output_contract'],
             'case_json': case['case_json'],
             'materials': [{'name': m['name'], 'chars': case_io.char_count(m['text'])}
                           for m in case['materials']]}

    write(os.path.join(args.work, 'brief.json'),
          json.dumps(brief, ensure_ascii=False, indent=2) + '\n')
    write(os.path.join(args.work, 'outline_plan.md'), plan_markdown(brief))
    write(os.path.join(args.work, 'boundary.md'), boundary_markdown(brief))

    print('brief: case=%s outline=%d (fact %d / unverified %d / rec %d) boundary=%d'
          % (brief['case_id'], len(outline), counts['fact'], counts['unverified'],
             counts['recommendation'], len(boundary)))
    if not outline:
        emit_empty_result(args.out, brief['case_id'], 'no_outline',
                          'no outline items in case.json; nothing to draft')
        sys.stderr.write('no outline items; nothing to draft\n')
        return 6
    if case['issues']:
        sys.stderr.write('notes: %s\n' % '; '.join(case['issues']))
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
