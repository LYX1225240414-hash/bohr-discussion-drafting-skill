"""Case loading and text helpers for the discussion-drafting skill.

Standard library only. Deterministic: no clock, no randomness, no network,
no third-party import. Functions that may meet a broken case return an
``issues`` list instead of raising.
"""
import hashlib
import json
import os
import re

TEXT_EXT = {'.md', '.txt', '.json', '.csv', '.tsv', '.yaml', '.yml', '.tex',
            '.jsonl', '.html', '.rst', '.bib'}
READ_LIMIT = 400 * 1024

CASE_ID_KEYS = ('case_id', 'caseid', 'id', 'case', 'task_id', 'taskid')

# keys whose value is the outline / talking points
OUTLINE_KEYS = ('outline', 'outlines', 'talkingpoints', 'talking_points', 'points',
                'bulletpoints', 'topics', '提纲', '要点', '讨论提纲', '思路')
# keys whose value is the research record
RECORD_KEYS = ('records', 'record', 'notes', 'researchnotes', 'research_notes',
               'observations', 'results', 'measurements', 'data', 'log',
               '研究记录', '记录', '实验记录', '观察', '结果')
# keys carrying the source status of one outline item
STATUS_KEYS = ('sourcestatus', 'sourcestate', 'status', 'source', 'evidence',
               'support', 'sourceread', 'access', 'availability',
               '来源状态', '来源', '状态', '证据', '支撑')
TEXT_KEYS = ('item', 'text', 'content', 'point', 'claim', 'sentence',
             'statement', 'description', '内容', '句子', '要点', '描述')
REQ_KEYS = ('requirements', 'requirement', 'instructions', 'instruction',
            'style', 'styleguide', 'register', 'tone', 'brief', 'brief2',
            'wordrange', 'wordcount', 'length', 'range', 'scope', 'audience',
            '要求', '规范', '风格', '文体', '字数', '范围', '读者')

READ_TOKENS = ('read', 'read_ok', 'available', 'ok', 'true', 'yes', 'verified',
               'supported', '已读', '已阅读', '可读', '已核对', 'true')
UNREAD_TOKENS = ('unread', 'pending', 'unverified', 'toconfirm', 'tocheck',
                 '待核实', '未读', '待确认', '待查', '待补证', 'unknown')
MISSING_TOKENS = ('missing', 'absent', 'notfound', 'not_found', '缺失', '未见',
                  '不存在', '无')
FAILED_TOKENS = ('access_failed', 'failed', 'denied', 'error', 'timeout',
                 '无法访问', '访问失败', '打不开', '失败')


def read_text(path, limit=READ_LIMIT):
    """Decode a text file (utf-8, then gb18030). Never raises on bad bytes."""
    with open(path, 'rb') as fh:
        raw = fh.read(limit)
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def norm_key(key):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]', '', str(key).lower())


def walk(obj, path='case'):
    """Yield (json_path, value) for every leaf, in stable sorted order."""
    out = []
    if isinstance(obj, dict):
        for key in sorted(obj, key=str):
            out.extend(walk(obj[key], '%s.%s' % (path, key)))
    elif isinstance(obj, list):
        for idx, val in enumerate(obj):
            out.extend(walk(val, '%s[%d]' % (path, idx)))
    elif isinstance(obj, str):
        out.append((path, obj))
    return out


def strings_of(obj):
    """All non-empty strings inside a value, longest first, deduplicated."""
    if isinstance(obj, str):
        vals = [obj]
    else:
        vals = [v for _, v in walk(obj, 'v')]
    seen, out = set(), []
    for val in sorted(vals, key=lambda s: (-len(s), s)):
        key = squash(val)
        if key and key not in seen:
            seen.add(key)
            out.append(val)
    return out


def _leaf(jpath):
    return norm_key(jpath.rsplit('.', 1)[-1].split('[')[0])


def _match(jpath, words, strong=6, weak=3):
    """Score how strongly the leaf key of jpath names one of words."""
    leaf = _leaf(jpath)
    best = 0
    for word in words:
        if leaf == word:
            best = max(best, strong)
        elif leaf.startswith(word) or leaf.endswith(word):
            best = max(best, weak + 1)
        elif len(word) > 3 and word in leaf:
            best = max(best, weak)
    return best


def find_case_json(explicit=None, input_dir=None):
    cands = []
    if explicit:
        cands.append(explicit)
    env = os.environ.get('CASE_JSON')
    if env:
        cands.append(env)
    cands.append('/input/case.json')
    if input_dir:
        cands.append(os.path.join(input_dir, 'case.json'))
    cands.extend([os.path.join('input', 'case.json'), 'case.json',
                  '/app/work/case.json'])
    for path in cands:
        if path and os.path.isfile(path):
            return os.path.abspath(path)
    return None


def read_material_files(mdir, skip=()):
    """Read text files under mdir. Returns list of {path,name,text}, sorted."""
    if not mdir or not os.path.isdir(mdir):
        return []
    skip = {os.path.abspath(p) for p in skip if p}
    found = []
    for root, dirs, names in os.walk(mdir):
        dirs[:] = sorted(d for d in dirs if d not in
                         ('__pycache__', '.git', 'work', 'output', 'outputs'))
        for name in sorted(names):
            path = os.path.abspath(os.path.join(root, name))
            if path in skip or not os.path.isfile(path):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext and ext not in TEXT_EXT:
                continue
            try:
                text = read_text(path)
            except OSError:
                continue
            found.append({'path': path.replace('\\', '/'),
                          'name': os.path.relpath(path, mdir).replace('\\', '/'),
                          'text': text})
    return sorted(found, key=lambda m: m['name'])


# ------------------------------------------------------------------ records
BULLET = re.compile(r'^\s*(?:[-*+•]|\d+[.)])\s*')
LABEL = re.compile(r'^\s*(?:R\d+[::]?|【[^】]*】|\[[^\]]*\])\s*')


def record_lines(text):
    """Split a material file into record statements, keeping source lines."""
    out = []
    for idx, raw in enumerate(text.replace('\r\n', '\n').split('\n'), 1):
        line = BULLET.sub('', raw.strip())
        line = LABEL.sub('', line).strip()
        if len(squash(line)) < 6:
            continue
        if line.startswith('#'):
            continue
        out.append({'line': idx, 'text': line})
    return out


def load_records(case_dir, case_raw, issues):
    """Records come from the materials first; case.json is the fallback."""
    records = []
    mdirs = ['/input/materials', os.path.join(case_dir, 'materials'), 'materials']
    for mdir in mdirs:
        for mat in read_material_files(mdir):
            if 'outline' in mat['name'].lower() or '提纲' in mat['name']:
                continue
            for row in record_lines(mat['text']):
                records.append({'id': 'R%02d' % (len(records) + 1),
                                'text': row['text'],
                                'material': mat['name'],
                                'line': row['line']})
        if records:
            return records
    for jpath, val in walk(case_raw):
        if _match(jpath, RECORD_KEYS) >= 3 and len(val.strip()) >= 8:
            for row in record_lines(val):
                records.append({'id': 'R%02d' % (len(records) + 1),
                                'text': row['text'],
                                'material': 'case.json:' + jpath,
                                'line': row['line']})
    if not records:
        issues.append('no research records found (materials and case.json empty)')
    return records


# ------------------------------------------------------------------ outline
def status_of(value):
    """Map a source-status value onto read/unread/missing/access_failed."""
    token = norm_key(' '.join(strings_of(value)) if not isinstance(value, str) else value)
    if not token:
        return None
    for key, toks in (('access_failed', FAILED_TOKENS), ('missing', MISSING_TOKENS),
                      ('unread', UNREAD_TOKENS), ('read', READ_TOKENS)):
        for tok in toks:
            if token == norm_key(tok) or norm_key(tok) in token:
                return key
    return None


def outline_from_json(case_raw, issues):
    """Outline = the first list whose values look like talking points."""
    def collect(obj, path):
        out = []
        if isinstance(obj, dict):
            for k in sorted(obj, key=str):
                out.extend(collect(obj[k], '%s.%s' % (path, k)))
        elif isinstance(obj, list) and obj and any(
                isinstance(x, (dict, str)) for x in obj):
            if _match(path, OUTLINE_KEYS) >= 3:
                out.append((path, obj))
        return out
    cands = collect(case_raw, 'case')
    if not cands:
        # last resort: any list of >=2 dicts that carries status-like keys
        def deep(obj, path):
            hits = []
            if isinstance(obj, dict):
                for k in sorted(obj, key=str):
                    hits.extend(deep(obj[k], '%s.%s' % (path, k)))
            elif isinstance(obj, list) and len(obj) >= 2:
                if all(isinstance(x, dict) for x in obj):
                    keys = [norm_key(k) for x in obj for k in x]
                    if any(any(sk in key for sk in ('status', 'source')) for key in keys):
                        hits.append((path, obj))
            return hits
        cands = deep(case_raw, 'case')
    if not cands:
        issues.append('outline list not found in case.json')
        return []
    path, rows = sorted(cands, key=lambda c: (-len(c[1]), c[0]))[0]
    items = []
    for idx, row in enumerate(rows):
        if isinstance(row, str):
            items.append({'text': row, 'status': None, 'refs': []})
            continue
        if not isinstance(row, dict):
            continue
        # Text preference: an item/text/content-like key first, then the longest
        # string. A one-key row like {"item": "x", "source_status": "read"} must
        # not yield "read" as the talking point.
        keyed = []
        for key in sorted(row, key=str):
            score = _match('k.' + str(key), TEXT_KEYS)
            for val in strings_of(row[key]):
                keyed.append((score, len(val), val))
        keyed.sort(key=lambda k: (-k[0], -k[1], k[2]))
        text = keyed[0][2] if keyed else ''
        status = None
        refs = []
        for key in sorted(row, key=str):
            nk = norm_key(key)
            val = row[key]
            if any(sk in nk for sk in ('ref', 'record', 'evidenceid', 'last', 'cite')):
                refs.extend(strings_of(val))
            if not status and any(sk in nk for sk in STATUS_KEYS):
                status = status_of(val)
        items.append({'text': text, 'status': status, 'refs': refs,
                      'raw_path': '%s[%d]' % (path, idx)})
    return [it for it in items if it['text'].strip()]


OUTLINE_LINE = re.compile(r'^\s*(?:[-*+•]|\d+[.)])\s*(.+)$')


def outline_from_materials(case_dir):
    """Parse a markdown outline file: one bullet per talking point."""
    for mdir in ['/input/materials', os.path.join(case_dir, 'materials'), 'materials']:
        for mat in read_material_files(mdir):
            low = mat['name'].lower()
            if 'outline' not in low and '提纲' not in mat['name']:
                continue
            items = []
            for raw in mat['text'].split('\n'):
                m = OUTLINE_LINE.match(raw)
                if not m:
                    continue
                text = m.group(1).strip()
                status = None
                tag = re.search(r'[（(\[]\s*(?:来源|source)\s*[:：]?\s*([a-z_]+)\s*[)）\]]',
                                text, re.I)
                if tag:
                    status = status_of(tag.group(1))
                    text = (text[:tag.start()] + text[tag.end():]).strip()
                if len(squash(text)) >= 6:
                    items.append({'text': text, 'status': status, 'refs': []})
            if items:
                return items
    return []


# ---------------------------------------------------------------- case load
def word_range(case_raw, reqs):
    """Return (lo, hi) in characters; defaults match the common 600-800 range."""
    pats = [r'(\d{2,5})\s*[–\-~至到]\s*(\d{2,5})\s*(?:字|词|chars|words)',
            r'(?:字数|长度|词数)[^0-9]{0,8}(\d{2,5})\s*[–\-~至到]\s*(\d{2,5})',
            r'(\d{2,5})\s*(?:字|词|chars|words)\s*[–\-~至到]\s*(\d{2,5})']
    texts = [v for _, v in walk(case_raw)]
    texts.extend(r['text'] for r in reqs)
    for text in texts:
        for pat in pats:
            m = re.search(pat, text)
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                if 100 <= lo < hi <= 20000:
                    return lo, hi
    return 600, 800


def load_case(case_path=None, input_dir=None):
    """Return a normalized case dict plus an issues list."""
    issues = []
    path = find_case_json(case_path, input_dir)
    if not path:
        return {'ok': False, 'issues': ['no case.json found at /input/case.json'],
                'case_id': None, 'records': [], 'outline': [], 'materials': [],
                'requirements': [], 'style': {}, 'word_range': (600, 800),
                'case_json': None, 'output_contract': {}, 'raw': None}
    try:
        raw = json.loads(read_text(path))
    except (ValueError, OSError) as exc:
        return {'ok': False, 'issues': ['case.json is not valid JSON: %s' % exc],
                'case_id': None, 'records': [], 'outline': [], 'materials': [],
                'requirements': [], 'style': {}, 'word_range': (600, 800),
                'case_json': path, 'output_contract': {}, 'raw': None}

    case_dir = os.path.dirname(path)
    case_id = None
    for jpath, val in walk(raw):
        if _leaf(jpath) in [norm_key(k) for k in CASE_ID_KEYS] and 0 < len(val.strip()) <= 120:
            case_id = val.strip()
            break
    if not case_id:
        issues.append('case_id not found in case.json (kept null, not guessed)')

    reqs = []
    for jpath, val in walk(raw):
        if 0 < len(val) < 20000 and _match(jpath, REQ_KEYS) >= 4:
            reqs.append({'path': jpath, 'text': val})
    reqs.sort(key=lambda r: (-len(r['text']), r['path']))

    materials = []
    for mdir in ('/input/materials', os.path.join(case_dir, 'materials'), 'materials'):
        materials = read_material_files(mdir, skip=[path])
        if materials:
            break
    if not materials:
        issues.append('no material files under /input/materials')

    records = load_records(case_dir, raw, issues)
    outline = outline_from_json(raw, [])
    if not outline:
        outline = outline_from_materials(case_dir)
    if not outline:
        issues.append('outline not found (neither case.json list nor outline file)')

    style = {}
    for jpath, val in walk(raw):
        leaf = _leaf(jpath)
        for word in ('style', 'register', 'tone', 'language', '文体', '风格', '语种'):
            if word in leaf and len(val) <= 200:
                style.setdefault(word, val)
    contract = {}
    for key in ('output_contract', 'outputContract', 'outputs_contract'):
        if isinstance(raw, dict) and isinstance(raw.get(key), dict):
            contract = raw[key]
            break

    return {'ok': True, 'issues': issues, 'case_id': case_id, 'records': records,
            'outline': outline, 'materials': materials, 'requirements': reqs,
            'style': style, 'word_range': word_range(raw, reqs),
            'case_json': path, 'output_contract': contract, 'raw': raw}


# ---------------------------------------------------------------- text utils
SENT_SPLIT = re.compile(r'(?<=[。！？!?；;])')
NUM_RE = re.compile(r'(?<![A-Za-z0-9.])\d+(?:[.,]\d+)*(?![A-Za-z])')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')
HEDGE_RE = re.compile(r'(?:可能|或许|也许|大概|似乎|有待|尚需|尚不清楚|'
                      r'难以确定|不一定|推测|或可|恐怕|不足以判断)')
DEFECT_RE = re.compile(r'(?:缺陷|缺陷性|失败|不足(?!以)|无法解释|未能解释|'
                      r'设计不当|较大不足)')


def paragraphs(text):
    out = []
    for raw in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if raw.strip():
            out.append(raw.strip())
    return out


def sentences(text):
    out = []
    for par in paragraphs(text):
        out.extend(s for s in (p.strip() for p in SENT_SPLIT.split(par)) if s)
    return out


def squash(text):
    text = (text or '').replace('\u3000', ' ').replace('\r', '')
    text = re.sub(r'[“”]', '"', text)
    text = re.sub(r'[‘’]', "'", text)
    return re.sub(r'\s+', '', text)


def numbers(text):
    seen, out = set(), []
    for tok in NUM_RE.findall(text or ''):
        tok = tok.replace(',', '')
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def grams(text, size=3):
    body = squash(text)
    if len(body) <= size:
        return {body} if body else set()
    return {body[i:i + size] for i in range(len(body) - size + 1)}


def overlap(left, right):
    return len(left & right)


def ratio(items, pool):
    """Share of items covered by the pool, 0.0 when there is nothing to cover."""
    if not items:
        return 1.0
    hit = 0
    for item in items:
        item_g = grams(item, 3)
        if not item_g:
            continue
        cov = overlap(item_g, pool) / float(len(item_g))
        if cov >= 0.5:
            hit += 1
    return hit / float(len(items))


def char_count(text):
    return len(squash(text or ''))


def sha256_text(text):
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


def sha256_file(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()
