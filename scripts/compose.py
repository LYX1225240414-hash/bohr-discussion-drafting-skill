"""Step 2 (baseline) of the discussion-drafting skill: compose a compliant draft.

The agent may write its own prose between step 1 and step 3. This script exists
so a run always has a complete, rule-compliant body even when the agent's text
is unusable, and so step 3 has a known-good baseline to compare against.

Reads <work>/brief.json, writes <work>/draft_baseline.md and <work>/baseline.json
(the sentence table: id, text, claim type, anchors, boundary ids).

Exit codes: 0 draft written, 7 brief.json missing or without outline items.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import case_io

VERB_RE = re.compile(r'(?:测得|测定|检测|计算|观察|可见|显示|记录|降至|升至|保持|'
                     r'未|无|为|达|完成|共|分别)')
LEADS = ('此外，', '同一批实验中，', '进一步测定显示，')


def strip_tail(text):
    return text.strip().rstrip('。；;，,')


def lead_for(core, idx):
    """Add a connector only to a bare clause; never double the record's own verb."""
    if VERB_RE.search(core[:24]):
        return ''
    return LEADS[idx % len(LEADS)]


def fact_sentence(item, records, idx):
    by_id = {r['id']: r for r in records}
    anchor = item['anchors'][0] if item['anchors'] else None
    core = strip_tail(by_id[anchor]['text']) if anchor in by_id else strip_tail(item['text'])
    return lead_for(core, idx) + core + '。', ([anchor] if anchor else [])


def open_question_sentence(item):
    text = strip_tail(item['text']).rstrip('？?')
    return ('至于“%s”，现有记录尚不足以判断，本文不作结论，留待后续核实。'
            % text), []


def recommendation_sentence(item):
    text = strip_tail(item['text'])
    text = re.sub(r'^建议', '', text)
    text = text.replace('应当', '可在')
    if not re.search(r'(后续|未来|下一步|将来|可进一步)', text):
        text = '后续可' + text
    return text + '。', []


BOUNDARY_FORMS = {
    'limitation': ('本研究的限制在于，%s。',
                   '受限之处还在于，%s。',
                   '需要说明的是，%s，这构成对结论范围的限制。'),
    'design': ('上述结果的适用范围受实验设计限定：%s。',
               '在实验设计上，%s，这一点限定了结果的适用范围。'),
    'negative': ('需要指出，%s；这一阴性结果本身即为结论的一部分。',
                 '值得保留的是，%s；阴性结果同样属于本研究的结论。'),
}


def boundary_sentences(brief):
    """Design / negative / limitation, each quoting its record verbatim."""
    out, seen, used = [], set(), {}
    for row in brief['boundary']:
        quote = strip_tail(row['quote'])
        if quote in seen:
            continue
        seen.add(quote)
        forms = BOUNDARY_FORMS.get(row['kind'], ('%s。',))
        idx = used.get(row['kind'], 0)
        used[row['kind']] = idx + 1
        out.append((forms[idx % len(forms)] % quote, [row['record']], [row['id']]))
    return out


def synthesis_sentences(brief):
    """A closing scope sentence derived only from an existing design boundary."""
    design = [b for b in brief['boundary'] if b['kind'] == 'design']
    facts = [o for o in brief['outline'] if o['kind'] == 'fact']
    if not (design and facts):
        return []
    quote = strip_tail(design[0]['quote'])
    return [('因此，本节所陈述的观察均以“%s”为前提，超出该前提的推断不属于本文结论。'
             % quote, [design[0]['record']], [design[0]['id']])]


def assemble(brief):
    records = brief['records']
    facts = [o for o in brief['outline'] if o['kind'] == 'fact']
    unverified = [o for o in brief['outline'] if o['kind'] == 'unverified']
    recs = [o for o in brief['outline'] if o['kind'] == 'recommendation']
    table, paras = [], []

    def add(sent, ctype, anchors, bids, para):
        table.append({'id': 'S%02d' % (len(table) + 1), 'text': sent,
                      'claim_type': ctype, 'anchors': anchors,
                      'boundary': bids, 'paragraph': len(paras)})
        para.append(sent)

    for start in (0, 3):
        chunk = facts[start:start + 3]
        if not chunk:
            continue
        para = []
        for idx, item in enumerate(chunk):
            sent, anchors = fact_sentence(item, records, start + idx)
            add(sent, 'fact', anchors, [], para)
        paras.append(para)

    bnd = boundary_sentences(brief)
    if bnd:
        para = []
        for sent, anchors, bids in bnd:
            add(sent, 'boundary', anchors, bids, para)
        paras.append(para)

    if unverified:
        para = []
        for item in unverified:
            sent, anchors = open_question_sentence(item)
            add(sent, 'open_question', anchors, [], para)
        paras.append(para)

    if recs:
        para = []
        for item in recs:
            sent, anchors = recommendation_sentence(item)
            add(sent, 'recommendation', anchors, [], para)
        paras.append(para)

    return table, paras


CLAUSE_CUT = ('，', '；')


def clip(text, limit):
    """First clause when it is short enough, else a hard cut at a safe boundary."""
    text = strip_tail(text)
    parts = text.split('，')
    if len(parts) > 1 and 12 <= len(parts[0]) <= limit + 20:
        return parts[0]
    if len(text) <= limit:
        return text
    head = text[:limit]
    for mark in CLAUSE_CUT:
        if mark in head and head.rfind(mark) >= limit * 0.6:
            return head[:head.rfind(mark)]
    return head


def insert_after(paras, table, pidx, sent, ctype, anchors, bids):
    paras.insert(pidx + 1, [sent])
    for row in table:
        if row['paragraph'] >= pidx + 1:
            row['paragraph'] += 1
    table.append({'id': 'S%02d' % (len(table) + 1), 'text': sent,
                  'claim_type': ctype, 'anchors': anchors,
                  'boundary': bids, 'paragraph': pidx + 1})


def fit_range(table, paras, lo, hi, brief):
    """Trim the least load-bearing sentences, then pad with derived statements."""
    def text_of(pp):
        return '\n'.join(''.join(p) for p in pp)

    notes = []
    for ctype in ('synthesis', 'recommendation', 'fact'):
        while case_io.char_count(text_of(paras)) > hi:
            victim = None
            for pidx in range(len(paras) - 1, -1, -1):
                for sidx in range(len(paras[pidx]) - 1, -1, -1):
                    row = next((t for t in table if t['text'] == paras[pidx][sidx]), None)
                    if row and row['claim_type'] == ctype and len(paras[pidx]) > 1:
                        victim = (pidx, sidx, row)
                        break
                if victim:
                    break
            if not victim:
                break
            paras[victim[0]].pop(victim[1])
            table.remove(victim[2])
            notes.append('超出上限，删去 %s（%s）' % (victim[2]['id'], ctype))
        if case_io.char_count(text_of(paras)) <= hi:
            break

    # 1. A conclusion that restates the first two recorded observations, numbers
    #    untouched. Content-bearing, adds no claim and no value.
    facts = [o for o in brief['outline'] if o['kind'] == 'fact' and o['anchors']]
    by_id = {r['id']: r for r in brief['records']}
    cores = []
    for item in facts:
        rec = by_id.get(item['anchors'][0])
        if not rec:
            continue
        core = clip(rec['text'], 44)
        if core and core not in cores:
            cores.append(core)
        if len(cores) == 2:
            break
    if len(cores) == 2 and case_io.char_count(text_of(paras)) < lo:
        extra = '综合来看，%s；%s。' % (cores[0], cores[1])
        if case_io.char_count(text_of(paras)) + case_io.char_count(extra) <= hi \
                and extra not in (t['text'] for t in table):
            last_fact = max(i for i, par in enumerate(paras)
                            if any(t['text'] in par and t['claim_type'] == 'fact'
                                   for t in table))
            insert_after(paras, table, last_fact, extra, 'synthesis',
                         [o['anchors'][0] for o in facts[:2]], [])
            notes.append('低于下限，追加两项记录的重述句')

    # 2. Discourse sentences: they state how open questions are handled, which
    #    is the behaviour this skill exists for, and assert no new finding.
    closing = ['综上，本文只在记录覆盖的范围内陈述结论，尚未取得数据的部分已单列为待核实问题。',
               '上述待核实问题不改变已记录观察的表述力度，也不会被写成研究本身的缺陷。',
               '对没有记录支持的说法，本文保留为待核实问题，而不写成结论或缺陷。',
               '这两项观察各自对应不同的实验条件，本文按记录条件分别陈述。',
               '纳入讨论的每项观察都以对应记录的原值为准。',
               '记录中未给出的量，本文不作估计。']
    for extra in closing:
        if extra.startswith('这两项观察') and len(facts) < 2:
            continue
        if case_io.char_count(text_of(paras)) >= lo:
            break
        if extra in (t['text'] for t in table):
            continue
        paras[-1].append(extra)
        table.append({'id': 'S%02d' % (len(table) + 1), 'text': extra,
                      'claim_type': 'synthesis', 'anchors': [],
                      'boundary': [], 'paragraph': len(paras) - 1})
        notes.append('低于下限，追加范围说明句')

    paras = [p for p in paras if p]
    return text_of(paras), notes


def main(argv=None):
    ap = argparse.ArgumentParser(description='compose the baseline discussion draft')
    ap.add_argument('--work', default='/app/work')
    ap.add_argument('--out', default=None, help='also write discussion.md here')
    args = ap.parse_args(argv)

    path = os.path.join(args.work, 'brief.json')
    if not os.path.isfile(path):
        sys.stderr.write('brief.json missing: run prepare.py first\n')
        return 7
    brief = json.loads(case_io.read_text(path))
    if not brief.get('outline'):
        sys.stderr.write('brief has no outline items\n')
        return 7

    table, paras = assemble(brief)
    lo, hi = brief['word_range']
    text, notes = fit_range(table, paras, lo, hi, brief)
    chars = case_io.char_count(text)

    payload = {'case_id': brief['case_id'], 'chars': chars,
               'word_range': [lo, hi], 'in_range': lo <= chars <= hi,
               'sentences': table, 'adjustments': notes}
    with open(os.path.join(args.work, 'baseline.json'), 'w', encoding='utf-8',
              newline='\n') as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    with open(os.path.join(args.work, 'draft_baseline.md'), 'w', encoding='utf-8',
              newline='\n') as fh:
        fh.write(text.rstrip('\n') + '\n')
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, 'discussion.md'), 'w', encoding='utf-8',
                  newline='\n') as fh:
            fh.write(text.rstrip('\n') + '\n')
    print('baseline: %d chars (range %d-%d, in_range=%s) sentences=%d'
          % (chars, lo, hi, lo <= chars <= hi, len(table)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
