"""Offline cross-checks and deterministic exports from the new raw measurements."""
from collections import defaultdict, Counter
import csv, io, json, statistics
from itertools import product
from spec import ROOT, GROUPS, POLICIES, DOMAINS, STATS, inventory, predict, ensure, sha

def readcsv(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))

def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

def render(records):
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(records[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(records)
    return buf.getvalue()

def quantiles(values):
    return ['%.6f'%q for q in statistics.quantiles(values,method='inclusive')]

def signature(r):
    return (tuple(sorted(r['may_abort'].split())),)+tuple(int(r[s]) for s in STATS)

def analyze(folder,write=False):
    inputs=inventory()
    cases={c['id']:c for c in inputs}
    sizes=Counter(c['group'] for c in inputs)
    meta=json.loads((folder/'environment.json').read_text())
    for rel,digest in meta['experiment_files'].items():
        ensure(sha(ROOT/rel)==digest,'source differs: '+rel)
    ensure(meta['rounds']==20 and meta['positions']==10,'wrong timing parameters')
    ensure((folder/'inputs.tsv').read_text()==''.join('{group}\t{id}\t{source}\n'.format(**c)
            for c in inputs),'unexpected inputs or order')
    concrete=jsonl(folder/'concrete.jsonl')
    tests=[(c,t,answer) for c in inputs for t,answer in c['tests']]
    ensure(len(concrete)==len(tests),'incomplete executions')
    for (c,t,answer),x in zip(tests,concrete):
        r=x['result']
        ensure((x['id'],x['input'],x['rc'],r['source'],r.get('abort_id',''),r['status'])==
               (c['id'],t,int(bool(answer)),c['source'],answer,'abort' if answer else 'normal'),x)
        ensure([s['id'] for s in r['abort_sites']]==c['sites'],c['id'])
    cli={}
    for x in jsonl(folder/'cli.jsonl'):
        c=cases[x['id']]
        r=x['result']
        cfg=r['config']
        key=(c['id'],cfg['domain'],'K'+str(cfg['k']))
        ensure(key not in cli and r['source']==c['source'] and x['rc']==0 and
               r['status']=='success' and cfg['mode']=='inter' and cfg['implementation']=='student'
               and cfg['widen_delay']==2 and cfg['max_contexts']==10000 and cfg['max_iterations']==1000000,key)
        ensure([s['id'] for s in r['abort_sites']]==c['sites'],key)
        cli[key]=(tuple(sorted(r['may_abort'])),)+tuple(r['stats'][s] for s in STATS)
    ensure(set(cli)==set(product(cases,DOMAINS,POLICIES[:4])),'CLI matrix')
    old={(r['id'],r['domain'],'K'+r['k']):signature(r)
         for r in readcsv(ROOT/'results/measured/cases.csv')}
    rows, jobs={},defaultdict(list)
    predicted=mismatches=base_matches=fan=0
    for x in readcsv(folder/'audit.csv'):
        g,i,d,p=(x[n] for n in ('group','id','domain','policy'))
        key=(i,d,p)
        c=cases[i]
        ensure(key not in rows and g==c['group'],key)
        expected=set(c['truth'])
        labels=set(c['sites'])
        actual=set(x['may_abort'].split())
        ensure(actual<=labels and expected<=labels and len(actual)==len(x['may_abort'].split()),key)
        if p!='S1': ensure(signature(x)==cli[key],('CLI discrepancy',key))
        if key in old:
            ensure(signature(x)==old[key],('phase 1 discrepancy',key))
            base_matches+=1
        if g.startswith('fan'):
            b=c['B']
            target=1+3*b if p=='S1' else 4+(b-1)*int(p[1])
            ensure(int(x['contexts'])==target,('context formula',key))
            fan+=1
        hypothesis=predict(c,d,p)
        if hypothesis is not None:
            predicted+=1
            mismatches+=int(hypothesis!=bool(actual))
        row=dict(**x,truth=' '.join(c['truth']),TP=len(actual&expected),FP=len(actual-expected),
                 TN=len(labels-actual-expected),FN=len(expected-actual),
                 prediction='' if hypothesis is None else int(hypothesis))
        rows[key]=row
        jobs[g,d,p].append(row)
    ensure(set(rows)==set(product(cases,DOMAINS,POLICIES)) and base_matches==384,'audit matrix')
    times=defaultdict(dict)
    batches=defaultdict(set)
    order=list(product(POLICIES,DOMAINS))
    for x in readcsv(folder/'timing.csv'):
        g,d,p=(x[n] for n in ('group','domain','policy'))
        j=(g,d,p)
        r,pos,n,ns=(int(x[n]) for n in ('round','position','repeats','elapsed_ns'))
        ensure(j in jobs and int(x['programs'])==sizes[g] and 1<=pos<=10 and 1<=r<=20 and
               order[(pos+r-2)%10]==(p,d) and n>0 and n&(n-1)==0 and ns>0 and r not in times[j],x)
        times[j][r]=ns/n/1000
        batches[j].add(n)
    summary,paired,changes=[],[],[]
    for g,d,p in product(GROUPS,DOMAINS,POLICIES):
        j=g,d,p
        rr=jobs[j]
        ensure(len(rr)==sizes[g] and len(times[j])==20 and len(batches[j])==1,j)
        total={s:sum(int(x[s]) for x in rr) for s in ('TP','FP','TN','FN')+STATS}
        lo,med,hi=quantiles(times[j].values())
        summary.append(dict(group=g,domain=d,policy=p,programs=len(rr),**total,
                            q1_us=lo,median_us=med,q3_us=hi))
        if p=='S1': continue
        diff=[times[g,d,'S1'][r]-times[j][r] for r in range(1,21)]
        lo,med,hi=quantiles(diff)
        paired.append(dict(group=g,domain=d,comparison='S1-'+p,slower_rounds=sum(x>0 for x in diff),
                           q1_us=lo,median_us=med,q3_us=hi))
    for i,c in cases.items():
        for a in c['sites']:
            output=dict(group=c['group'],id=i,site=a,reachable=int(a in c['truth']))
            for d,p in product(DOMAINS,POLICIES):
                output[d[0].upper()+'_'+p]=int(a in rows[i,d,p]['may_abort'].split())
            changes.append(output)
    info=dict(programs=len(cases),sites=len(changes),reachable=sum(x['reachable'] for x in changes),
              concrete_executions=len(concrete),program_configurations=len(rows),
              standard_cli_agreements=len(cli),phase1_agreements=base_matches,
              predictions=predicted,prediction_differences=mismatches,
              fanout_context_checks=fan,batches=sum(map(len,times.values())),
              false_negatives_across_configurations=sum(x['FN'] for x in rows.values()))
    outputs={k+'.csv':render(v) for k,v in [
        ('cases',list(rows.values())),('sites',changes),('summary',summary),('paired',paired)]}
    outputs['checks.json']=json.dumps(info,indent=2)+'\n'
    for name,text in outputs.items():
        path=folder/name
        if write:
            with path.open('x',encoding='utf-8',newline='') as f: f.write(text)
        else:
            ensure(path.read_text()==text,'archived summary differs: '+name)
    print(folder.name, info,flush=True)
