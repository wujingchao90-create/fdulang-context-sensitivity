"""Finite, transparent pairs. No search or analyzer feedback. Validate frozen files only."""
from pathlib import Path
import hashlib
import json
from itertools import product

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / 'extension'
DOMAINS = ('interval', 'octagon')
POLICIES = ('K0', 'K1', 'K2', 'K3', 'S1')
GROUPS = ('course','custom','temporary','dormant','deep','fan02','fan04','fan08','fan16')
STATS = ('contexts','iterations','joins','widenings','summary_updates','dependency_notifications')

def ensure(test, msg):
    if not test:
        raise ValueError(str(msg))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def changed(text, before, after):
    ensure(text.count(before)==1, before)
    return text.replace(before, after)

def variants():
    """Define the exact source delta of every treatment against a frozen parent."""
    for g in ('temporary','dormant','deep'):
        for u,s,d in product((0,2),(2,3,4),(1,2,3)):
            if (g=='deep' and d!=3) or (g=='dormant' and d<2):
                continue
            parent = f'u{u}_s{s}_d{d}'
            src = (ROOT/'cases'/(parent+'.fdulang')).read_text()
            if g=='temporary':
                src = changed(src,'if (x + y == 3)', 'let z = x + y;\n    if (z == 3)')
            elif g=='dormant':
                src = changed(src,'    return probe(x, y);',
                    '    if (x < 0) { return probe(x, y); }\n    return probe(x, y);')
            else:
                front,tail=src.split('fn main()')
                src = front + ('fn relay3(x, y) {\n    return relay2(x, y);\n}\n\n'
                               'fn relay4(x, y) {\n    return relay3(x, y);\n}\n\n'
                               'fn main()') + tail.replace('relay2(', 'relay4(')
                d=5
            yield (g, f'{g}_u{u}_s{s}_d{d}', parent, u,s,d,2,src)
    header=(ROOT/'cases/u0_s4_d3.fdulang').read_text().split('fn main()')[0]
    for b in (2,4,8,16):
        g=f'fan{b:02d}'
        src=header+'fn main() {\n'+('    relay2(0, 2);\n    relay2(2, 2);\n'*(b//2))+'    halt;\n}\n'
        yield (g,g,'',0,4,3,b,src)

def expected_manifest():
    return [dict(group=g,id=i,source=f'extension/cases/{i}.fdulang',parent=p,u=u,S=s,d=d,B=b,
                 source_sha256=hashlib.sha256(src.encode()).hexdigest(),
                 inputs=[''] if g.startswith('fan') else list(map(str,range(u+1))),
                 reachable=(s==3))
            for g,i,p,u,s,d,b,src in variants()]

def inventory():
    import sys
    sys.path.insert(0,str(ROOT/'scripts'))
    from snapshot import validate_inputs, MANIFESTS, read
    validate_inputs()
    cases=[]
    for g,path in MANIFESTS.items():
        for c in read(path)['cases']:
            record=dict(group=g,id=c['id'],source=str((path.parent/c['source']).relative_to(ROOT)),
                        sites=[x['id'] for x in c['aborts']],
                        truth=[x['id'] for x in c['aborts'] if x['reachable']])
            if g=='course':
                record['tests']=[(x['witness_input'].strip(),x['id']) for x in c['aborts'] if x['reachable']]
            else:
                ensure(bool(record['truth'])==(c['S']==3), c['id'])
                record.update(u=c['u'],S=c['S'],d=c['d'],B=2,
                        tests=[(str(t),'A1' if c['S']==3 else '') for t in c['inputs']])
            cases.append(record)
    ext=read(EXT/'manifest.json')
    ensure(ext==expected_manifest(), 'variant design mismatch')
    for c in ext:
        ensure(sha(ROOT/c['source'])==c['source_sha256'], c['id'])
        cases.append(dict(c, sites=['A1'],truth=['A1'] if c['reachable'] else [],
                tests=[(t,'A1' if c['reachable'] else '') for t in c['inputs']]))
    ensure(len(cases)==len({c['id'] for c in cases})==104,'incomplete case set')
    ensure(tuple(dict.fromkeys(c['group'] for c in cases))==GROUPS,'groups')
    return cases

def predict(c,domain,policy):
    if c['group']=='course': return None
    if c['S']==3: return True
    merged=(c['group']=='dormant') if policy=='S1' else int(policy[1])<c['d']
    if domain=='interval' or c['group']=='temporary':
        return c['u']==2 or merged
    return c['S']==4 and merged
