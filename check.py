"""Offline integrity and data checks; no compiler, network or upstream checkout needed."""
import csv
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


def require(test, description):
    if not test:
        raise SystemExit('Check failed: ' + description)


def read(folder, name):
    with (RESULTS / folder / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def check_files():
    names = set()
    for line in (ROOT / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected, name = line.split('  ', 1)
        path = ROOT / name
        require(name not in names and path.resolve().is_relative_to(ROOT), name)
        require(path.is_file() and sha256(path.read_bytes()).hexdigest() == expected, name)
        names.add(name)
    print(f'{len(names)} archived files match SHA256SUMS.')


def check_runs(primary, replay, extended):
    for name in ['cases.csv', 'sites.csv', 'checks.json',
                 *(['audit.csv', 'inputs.tsv'] if extended else ['bench_audit.csv', 'executions.csv'])]:
        require((RESULTS / primary / name).read_bytes() == (RESULTS / replay / name).read_bytes(),
                f'{name} differs between {primary} and {replay}')
    for group in (primary, replay):
        timings = read(group, 'timing.csv')
        require(len(timings) == (1800 if extended else 576), 'batch count ' + group)
        require(all(int(r['elapsed_ns']) > 0 and int(r['repeats']) > 0 for r in timings), group)
    cases = read(primary, 'cases.csv')
    ids = {r['id'] for r in cases}
    require(len(ids) == (104 if extended else 64), 'program count ' + primary)
    sites = read(primary, 'sites.csv')
    require(len(sites) == (124 if extended else 84), 'site count ' + primary)
    positive = sum(int(s['reachable']) for s in sites)
    require(positive == (41 if extended else 29), 'reachable count ' + primary)
    runs = {}
    for r in cases:
        key = (r['group'] if extended else r['suite'], r['id'], r['domain'],
               r['policy'] if extended else 'K' + r['k'])
        require(key not in runs and int(r['FN']) == 0, repr(key))
        runs[key] = (tuple(sorted(r['may_abort'].split())), int(r['contexts']), int(r['iterations']))
    require(len(runs) == (1040 if extended else 384), 'configuration count ' + primary)
    print(f'{primary}: {len(ids)} programs, {len(sites)} sites, {positive} reachable, '
          f'{len(runs)} program/configuration pairs, zero observed false negatives.')
    return runs


def main():
    require(sys.version_info >= (3, 9), 'Python 3.9+ required')
    check_files()
    first = check_runs('measured', 'replay', False)
    second = check_runs('extension', 'extension_replay', True)
    require(all(second.get(k) == v for k, v in first.items()), 'common alarms or counters differ')
    print('All 384 overlapping configurations agree on alarms, contexts and dequeue counts.')
    report = ROOT / 'report_v4'
    work = ROOT / 'tmp'
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work) as d:
        subprocess.run([sys.executable, '-E', '-B', report / 'common.py', d],
                       check=True, stdout=subprocess.PIPE)
        for name in ('common_sites.csv', 'common_rows.tex'):
            require((Path(d) / name).read_bytes() == (report / name).read_bytes(), name)
    print('Table 2 and its 22 baseline false-positive sites match the archived decisions.')


if __name__ == '__main__':
    main()
