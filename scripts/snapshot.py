"""Check frozen inputs using only the standalone copy."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V = ROOT / 'vendor/fdulang'
MANIFESTS = {'course': V / 'tests/labs/all.json', 'custom': ROOT / 'cases/manifest.json'}
CONFIGS = [(domain, k) for domain in ('interval','octagon') for k in range(3)]

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def validate_inputs():
    meta = read(ROOT / 'baseline/provenance.json')
    for name, sha in meta['files'].items():
        check(digest(V / name) == sha, 'changed lab file: ' + name)
    check(digest(ROOT / 'baseline/lab3-comparison.json') == meta['historical_sha256'], 'changed history')
    for name, sha in read(ROOT / 'baseline/design_hashes.json').items():
        check(digest(ROOT / name) == sha, 'changed design: ' + name)
    for path in MANIFESTS.values():
        for c in read(path)['cases']:
            check(digest(path.parent / c['source']) == c['source_sha256'], c['id'])
