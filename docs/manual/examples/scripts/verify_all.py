"""Independent check of scrapLog on the synthetic Lumen logs of the ScrapLogGit2Net manual.

Runs scrapLog for each scenario and compares its edge list with an expected edge list
computed here from the documented co-edit definition (written without importing scraplog).

Usage (from the repository root, with scrapLog installed):
    python3 docs/manual/examples/scripts/verify_all.py [--out DIR] [--tool PATH]

DIR (default: ./lumen-verify-out) must be new or a folder this script made before;
it is emptied and refilled. The logs and configuration files are read from
docs/manual/examples/logs and docs/manual/examples/cfg.
"""
import argparse, csv, datetime as dt, fnmatch, json, os, re, shutil, subprocess, sys
from collections import defaultdict
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1]
LOGS, CFG = str(EXAMPLES / 'logs'), str(EXAMPLES / 'cfg')
MARKER = '.lumen-verify-output'
OUT = TOOL = None  # set in main()
BOT = '49699333+dependabot[bot]@users.noreply.github.com'

HDR = re.compile(r'^==(.*?);(.*?);(.*)==$')


def when(s):
    return dt.datetime.strptime(s.strip(), '%a %b %d %H:%M:%S %Y %z')


def parse(path):
    commits, cur = [], None
    for raw in open(path, encoding='utf-8'):
        line = raw.rstrip('\n')
        m = HDR.match(line)
        if m:
            cur = dict(name=m.group(1), email=m.group(2).lower(), when=when(m.group(3)), files=[], co=[])
            commits.append(cur)
            continue
        if cur is None or not line.strip() or line.startswith(' '):
            continue
        if line.startswith('Co-authored-by:'):
            e = re.search(r'<([^>]+)>', line)
            if e:
                cur['co'].append(e.group(1).lower())
            continue
        p = line.split('\t')
        if len(p) == 1:
            cur['files'].append(dict(path=p[0], lines=None, old=None))
        elif re.fullmatch(r'[AMDTUX]', p[0]):
            cur['files'].append(dict(path=p[1], lines=None, old=None))
        elif re.fullmatch(r'R\d+', p[0]):
            cur['files'].append(dict(path=p[2], lines=None, old=p[1] if int(p[0][1:]) == 100 else None))
        else:  # numstat
            n = None if p[0] == '-' else int(p[0]) + int(p[1])
            path, old = p[2], None
            m2 = re.fullmatch(r'(.*)\{(.*) => (.*)\}(.*)', path)
            if m2:  # git's compact rename form: pre{old => new}post
                pre, o, nw, post = m2.groups()
                old = re.sub('/+', '/', pre + o + post)
                path = re.sub('/+', '/', pre + nw + post)
            cur['files'].append(dict(path=path, lines=n, old=old))
    return commits


def expected(commits, *, drop_emails=(), patterns=(), inc=None, exc=None, window=None, min_c=1, max_c=None,
             weight='commits', top=0, gt=None, follow=False, coauth=False, mailmap=None, emap=None):
    mailmap, emap = mailmap or {}, emap or {}
    dropped = {e.lower() for e in drop_emails}
    commits = sorted(commits, key=lambda c: c['when'])
    # renames (taken from every commit)
    key_of = {}
    for c in commits:
        for f in c['files']:
            if follow and f['old']:
                k = key_of.pop(f['old'], f['old'])
                key_of[f['path']] = k
    key_of2 = {}  # replay in order to give each edit the key valid at that time
    seq = []
    for c in commits:
        files = []
        for f in c['files']:
            path = f['path']
            if follow and f['old']:
                k = key_of2.pop(f['old'], f['old'])
                key_of2[path] = k
            files.append(dict(f, key=key_of2.get(path, path) if follow else path))
        seq.append((c, files))

    def keep(f):
        p = f['path']
        if any(fnmatch.fnmatchcase(p, pat) for pat in patterns):
            return False
        ext = os.path.splitext(p)[1]
        if inc is not None and ext not in inc:
            return False
        if exc is not None and ext in exc:
            return False
        return True

    prepared = []
    for c, files in seq:
        a = c['email']
        a2 = mailmap.get(a, a)
        persons = [] if (a in dropped or a2 in dropped) else [emap.get(a2, a2)]
        if coauth:
            for co in c['co']:
                co2 = mailmap.get(co, co)
                if co in dropped or co2 in dropped:
                    continue
                co3 = emap.get(co2, co2)
                if co3 is not None and co3 not in persons:
                    persons.append(co3)
        files = [f for f in files if keep(f)]
        persons = [p for p in persons if p is not None]
        if persons and files:
            prepared.append((c['when'], persons, files))

    devs = defaultdict(set)
    for _, persons, files in prepared:
        for f in files:
            devs[f['key']].update(persons)
    ignored = set()
    if top:
        ranked = sorted(devs, key=lambda k: (-len(devs[k]), k))
        ignored.update(ranked[:top])
    if gt is not None:
        ignored.update(k for k in devs if len(devs[k]) > gt)

    last = defaultdict(dict)
    wsum, cnt = defaultdict(int), defaultdict(int)
    for t, persons, files in prepared:
        files = [f for f in files if f['key'] not in ignored]
        pairs = defaultdict(list)
        for p in persons:
            for f in files:
                for e, te in last[f['key']].items():
                    if e == p:
                        continue
                    if window is not None and (t - te) > window:
                        continue
                    pairs[tuple(sorted((p, e)))].append(f)
        for i, p in enumerate(persons):
            for q in persons[i + 1:]:
                pairs.setdefault(tuple(sorted((p, q))), [])
        for pr, fl in pairs.items():
            cnt[pr] += 1
            if weight == 'commits':
                w = 1
            else:
                uniq = {f['key']: f for f in fl}
                w = len(uniq) if weight == 'file-commits' else sum(max(1, f['lines'] or 0) for f in uniq.values())
            wsum[pr] += w
        for p in persons:
            for f in files:
                last[f['key']][p] = t
    return {pr: (wsum[pr], cnt[pr]) for pr in cnt if cnt[pr] >= min_c and (max_c is None or cnt[pr] <= max_c)}


def read_edges(path):
    rows = {}
    with open(path, newline='') as fh:
        r = csv.DictReader(l for l in fh if not l.startswith('#'))
        for row in r:
            rows[tuple(sorted((row['source'].lower(), row['target'].lower())))] = (int(float(row['weight'])), int(row['coedits']))
    return rows


C = lambda n: f'{CFG}/{n}'
L = lambda n: f'{LOGS}/{n}'
D30 = dt.timedelta(days=30)
NIGHTLY = 'nightly@acme.example'
CLAUDE = 'noreply@anthropic.com'

# id, log, tool args, expected kwargs (None = do not compare edges), expected exit code
S = [
    ('S01-default', 'lumen.IN', [], {}, 0),
    ('S02-weighted', 'lumen.IN', ['-t', 'inter_individual_graph_weighted'], {}, 0),
    ('S03-temporal', 'lumen.IN', ['-t', 'inter_individual_graph_temporal'], {}, 0),
    ('S04-fe', 'lumen.IN', ['-fe', C('emails-bots.txt')], dict(drop_emails=[BOT]), 0),
    ('S05-ff', 'lumen.IN', ['-ff', C('ignore-files.txt')], dict(patterns=['*.md']), 0),
    ('S06-ie', 'lumen.IN', ['-ie', '.py'], dict(inc={'.py'}), 0),
    ('S07-xe', 'lumen.IN', ['-xe', '.md', '.txt'], dict(exc={'.md', '.txt'}), 0),
    ('S08-hub', 'lumen.IN', ['--exclude-hub-files'], dict(patterns=['README*', 'CHANGELOG*', 'requirements*.txt']), 0),
    ('S09-codeonly', 'lumen.IN', ['--code-only'], dict(inc={'.py'}), 0),
    ('S10-aggregate', 'lumen.IN', ['-a', C('aggregate.json')], {}, 0),
    ('S11-window', 'lumen.IN', ['--coedit-window', '30d'], dict(window=D30), 0),
    ('S12-min2', 'lumen.IN', ['--min-coedits', '2'], dict(min_c=2), 0),
    ('S13-max1', 'lumen.IN', ['--max-coedits', '1'], dict(max_c=1), 0),
    ('S14-min2max3', 'lumen.IN', ['--min-coedits', '2', '--max-coedits', '3'], dict(min_c=2, max_c=3), 0),
    ('S15-fcommits', 'lumen.IN', ['-t', 'inter_individual_graph_weighted', '--weight-by', 'file-commits'], dict(weight='file-commits'), 0),
    ('S16-lines', 'lumen-numstat.IN', ['-t', 'inter_individual_graph_weighted', '--weight-by', 'lines'], dict(weight='lines'), 0),
    ('S17-hotspot1', 'lumen.IN', ['--ignore-top-hotspot-files', '1'], dict(top=1), 0),
    ('S18-hotspotgt4', 'lumen.IN', ['--ignore-files-with-more-than-developers', '4'], dict(gt=4), 0),
    ('S19-coauthors', 'lumen-trailers.IN', ['--co-authors'], dict(coauth=True), 0),
    ('S20-coauth-noai', 'lumen-trailers.IN', ['--co-authors', '--exclude-ai-agents'], dict(coauth=True, emap={CLAUDE: None}), 0),
    ('S21-coauth-ainodes', 'lumen-trailers.IN', ['--co-authors', '--ai-agent-nodes'], dict(coauth=True, emap={CLAUDE: 'claude@ai-agent'}), 0),
    ('S22-norename', 'lumen-renames.IN', [], dict(), 0),
    ('S23-follow', 'lumen-renames.IN', ['--follow-renames'], dict(follow=True), 0),
    ('S24-excl-bots', 'lumen.IN', ['--exclude-bots'], dict(drop_emails=[BOT]), 0),
    ('S25-bots-file', 'lumen.IN', ['--exclude-bots', '--bots', C('bots-extra.txt')], dict(drop_emails=[BOT, NIGHTLY]), 0),
    ('S26-mailmap', 'lumen.IN', ['--mailmap', C('mailmap')], dict(mailmap={'alice.archer@gmail.com': 'alice@acme.example'}), 0),
    ('S27-output', 'lumen.IN', ['-o', 'my-network.graphml'], {}, 0),
    ('S28-save', 'lumen.IN', ['-s', 'saved/changelog.pkl'], {}, 0),
    ('S29-combo', 'lumen.IN', ['--exclude-bots', '--bots', C('bots-extra.txt'), '--exclude-hub-files', '--coedit-window', '30d', '--mailmap', C('mailmap')],
     dict(drop_emails=[BOT, NIGHTLY], patterns=['README*', 'CHANGELOG*', 'requirements*.txt'], window=D30,
          mailmap={'alice.archer@gmail.com': 'alice@acme.example'}), 0),
    ('S30-malformed-keep', C('malformed.IN'), ['--keep-malformed-emails'], None, 0),
    ('E01-load', 'lumen.IN', ['-l', 'saved.pkl'], None, 1),
    ('E02-tntr', 'lumen.IN', ['-tntr', '5', '-t', 'inter_individual_graph_temporal'], None, 1),
    ('E03-loc-type', 'lumen.IN', ['-t', 'inter_individual_weighted_LOC_temporal'], None, 1),
    ('E04-no-coedits', C('no-coedits.IN'), [], None, 3),
    ('E05-bad-output', 'lumen.IN', ['-o', 'network.txt'], None, 1),
    ('E06-malformed-drop', C('malformed.IN'), [], None, 3),
    ('E07-lines-no-numstat', 'lumen.IN', ['--weight-by', 'lines'], None, 1),
    ('E08-ie-xe-conflict', 'lumen.IN', ['-ie', '.py', '-xe', '.py'], None, 1),
    ('E09-window-zero', 'lumen.IN', ['--coedit-window', '0'], None, 1),
    ('E10-ai-conflict', 'lumen.IN', ['--exclude-ai-agents', '--ai-agent-nodes'], None, 1),
    ('E11-missing-fe', 'lumen.IN', ['-fe', '/nonexistent/emails.txt'], None, 1),
    ('E12-missing-a', 'lumen.IN', ['-a', '/nonexistent/agg.json'], None, 1),
    ('E13-code-only-no-code', C('no-coedits.IN'), ['--code-only', '-xe', '.py'], None, 1),
]


def main():
    global OUT, TOOL
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', default='lumen-verify-out', help='output folder (default: %(default)s)')
    ap.add_argument('--tool', default=shutil.which('scrapLog'), help='scrapLog executable (default: from PATH)')
    args = ap.parse_args()
    if not args.tool:
        sys.exit('scrapLog not found: install ScrapLogGit2Net (pip install -e .) or pass --tool')
    OUT, TOOL = os.path.abspath(args.out), args.tool
    if os.path.exists(OUT):
        if os.listdir(OUT) and not os.path.exists(os.path.join(OUT, MARKER)):
            sys.exit(f'{OUT} is not empty and was not made by this script; choose another --out')
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    open(os.path.join(OUT, MARKER), 'w').close()
    results = []
    for sid, log, args, kw, want_exit in S:
        d = f'{OUT}/{sid}'
        os.makedirs(d)
        logp = log if log.startswith('/') else L(log)
        env = dict(os.environ, COLUMNS='120')
        p = subprocess.run([TOOL, '-r', logp, *args], cwd=d, capture_output=True, text=True, env=env, timeout=300)
        open(f'{d}/console.txt', 'w').write(p.stdout + p.stderr)
        files = sorted(os.listdir(d))
        res = dict(id=sid, args=' '.join(args), exit=p.returncode, want_exit=want_exit, files=files)
        gm = [f for f in files if f.lower().endswith('.graphml')]
        if gm:
            txt = open(f'{d}/{gm[0]}', encoding='utf-8').read()
            res['nodes'] = len(re.findall(r'<node ', txt))
            res['edges'] = len(re.findall(r'<edge ', txt))
            res['affiliations'] = sorted(set(re.findall(r'<data key="d2">([^<]*)</data>', txt)))
        ok = p.returncode == want_exit
        if kw is not None and want_exit == 0:
            ec = [f for f in files if f.endswith('.edges.csv')]
            if not ec:
                ok = False
                res['note'] = 'no edge list'
            else:
                got = read_edges(f'{d}/{ec[0]}')
                exp = expected(parse(logp), **kw)
                res['pairs'] = len(got)
                if got != exp:
                    ok = False
                    res['diff'] = {'only_tool': sorted(map(str, set(got) - set(exp))), 'only_expected': sorted(map(str, set(exp) - set(got))),
                                   'weights_differ': [f'{k}: tool={got[k]} exp={exp[k]}' for k in got if k in exp and got[k] != exp[k]]}
        res['ok'] = ok
        results.append(res)
        mark = 'OK ' if ok else 'BAD'
        print(f"{mark} {sid:22s} exit={p.returncode} (want {want_exit}) nodes={res.get('nodes','-')} edges={res.get('edges','-')} {res.get('note','')}")
        if 'diff' in res:
            print('    ', json.dumps(res['diff'])[:600])
    json.dump(results, open(f'{OUT}/results.json', 'w'), indent=1)
    bad = [r for r in results if not r['ok']]
    print(f'\n{len(results) - len(bad)} of {len(results)} scenarios agree with the independent check')
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
