"""Reaggregate archived binary decisions, without invoking the analyzer."""
from pathlib import Path
from collections import Counter
import csv, sys

here = Path(__file__).resolve().parent
root = here.parent
out = Path(sys.argv[1]) if len(sys.argv)>1 else root/'tmp'/'rebuilt'
out.mkdir(exist_ok=True,parents=True)
types = {'000':'任一改进均有效','010':'单独改动中仅 I2 有效','100':'单独改动中仅 O0 有效',
         '110':'联合改进才有效','111':'联合改进后仍误报'}
records=[]
counts=Counter()
def read(path):
    with (root/path).open(encoding='utf-8') as f: return list(csv.DictReader(f))
def collect(src,second=False):
    result={}
    for r in read(src):
        g=r['group' if second else 'suite']
        if g not in ('course','custom'): continue
        vals=tuple(r[k[0]+'_K'+k[1] if second else k] for k in ('I0','I1','I2','O0','O1','O2'))
        idx=(g,r['id'],r['site'])
        assert idx not in result and set(vals)<={'0','1'}
        result[idx]=(r['reachable'],*vals)
    return result
sites=collect('results/measured/sites.csv')
assert sites==collect('results/replay/sites.csv')==collect('results/extension/sites.csv',True)==collect('results/extension_replay/sites.csv',True)
assert len(sites)==84
for (g,i,l), (truth,i0,i1,i2,o0,o1,o2) in sites.items():
    if truth=='1':
        assert all(v=='1' for v in (i0,i1,i2,o0,o1,o2))
        continue
    if i0=='0':
        assert not any(int(v) for v in (i1,i2,o0,o1,o2))
        continue
    sig=i2+o0+o2
    if sig not in types: raise RuntimeError(('unclassified response',g,i,l,sig))
    counts[g,sig]+=1
    records.append([g,i,l,i0,i2,o0,o2,types[sig],int(i0)-int(i2),int(o0)-int(o2)])
assert len(records)==22
with (out/'common_sites.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['suite','id','site','I0','I2','O0','O2','class','gain_I','gain_O'])
    w.writerows(records)
rows=[]
for sig,label in types.items():
    row=[label,*sig,counts['course',sig],counts['custom',sig]]
    print(*row)
    rows.append(' & '.join(map(str,row))+r' \\')
(out/'common_rows.tex').write_text('\\newcommand{\\commonrows}{%\n'+'\n'.join(rows)+'%\n}\n', encoding='utf-8')
for g in ['course','custom']:
    rs=[x for x in records if x[0]==g]
    print(g,'either strategy independently fixes:',[r[1] for r in rs if r[4]==r[5]=='0'],
          'both domains gain from k:',[r[1] for r in rs if r[-2:]==[1,1]])
