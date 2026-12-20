"""Recompute and cross-check tables from saved CLI and clock outputs."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import statistics
import sys
from snapshot import CONFIGS, MANIFESTS, ROOT, V, check, digest, read, validate_inputs
sys.path.insert(0,str(V/'tools'))
import evaluate_labs as ev

def rows(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))

def table(out, name, records):
    with (out/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f, fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(records)

def predict(c, domain, k):
    if c['S']==3:
        return True
    if domain=='interval':
        return c['u']==2 or k<c['d']
    return c['S']==4 and k<c['d']

def timings(out, cases):
    sizes={'course':46,'custom':18,'u0_s2_d2':1,'u2_s4_d2':1}
    audit=set()
    for r in rows(out/'bench_audit.csv'):
        g, dom, k, cid=r['group'],r['domain'],int(r['k']),r['id']
        check(g in MANIFESTS or g==cid,'wrong focus case')
        item=cases['course' if g=='course' else 'custom',dom,k,cid]
        key=(g,dom,k,cid)
        check(key not in audit and set(r['may_abort'].split())==set(item['may_abort'].split()) and
              all(int(r[n])==item[n] for n in ('contexts','iterations')),str(key))
        audit.add(key)
    check(len(audit)==396,'incomplete C++ audit')
    groups=defaultdict(list)
    for r in rows(out/'timing.csv'):
        key=(r['group'],r['domain'],int(r['k']))
        check(int(r['programs'])==sizes[key[0]], 'wrong suite size')
        groups[key].append(r)
    stats={}
    order=set(range(1,25))
    for g,n in sizes.items():
        for domain,k in CONFIGS:
            block=groups[g,domain,k]
            check(len(block)==24 and len({r['repeats'] for r in block})==1,'incomplete timing')
            for field in ('round','position'):
                check({int(r[field]) for r in block}==order, 'unbalanced order')
            vals=[int(r['elapsed_ns'])/int(r['repeats'])/1000 for r in block]
            check(min(vals)>0,'invalid elapsed time')
            q1,med,q3=statistics.quantiles(vals,method='inclusive')
            stats[g,domain,k]=dict(group=g,domain=domain,k=k,programs=n,rounds=len(vals),
                repeats=int(block[0]['repeats']),median_us=round(med,4),q1_us=round(q1,4),q3_us=round(q3,4))
    check(len(groups)==24,'unexpected batch')
    table(out,'timing_summary.csv',list(stats.values()))
    return stats

def summarize(out):
    validate_inputs()
    history=read(ROOT/'baseline/lab3-comparison.json')
    verification=Counter(history_differences=0,reference_differences=0,custom_prediction_differences=0,
                         history_compared=0,reference_compared=0,custom_predictions=0)
    concrete=rows(out/'executions.csv')
    check(all(r['match']=='True' and r['expected']==r['observed'] for r in concrete),'execution discrepancy')
    check(Counter(r['suite'] for r in concrete)=={'course':23,'custom':36},'execution count')
    cases, summary, sites = {}, [], []
    for suite,path in MANIFESTS.items():
        manifest=ev.load_manifest(path)
        for domain,k in CONFIGS:
            name=f'{domain}-inter-k{k}'
            rep=read(out/'raw'/f'{suite}-{name}.json')
            check(rep['complete'] and rep['manifest_sha256']==digest(path) and
                  rep['cases_completed']==len(manifest['cases'])==len(rep['cases']),name)
            if suite=='course':
                hist=history['configurations'][name]
                check(hist['manifest_sha256']==rep['manifest_sha256'] and hist['complete'],'history')
                old={i['id']:i for i in hist['cases']}
                ref=ev.load_expected(path.parent/'expected'/(name+'.json'),manifest,digest(path),rep['config'])
            totals,work=Counter(),Counter()
            for c,item in zip(manifest['cases'],rep['cases']):
                cid=c['id']
                check(item['id']==cid and item['status']=='success',cid)
                pred=ev.validate_prediction(item['analysis'],0,c,rep['config'])
                truth={a['id'] for a in c['aborts'] if a['reachable']}
                counts=ev.confusion(c,pred)
                check(pred==set(item['may_abort']) and truth==set(item['truth']) and counts==item['confusion'],cid)
                historic=reference=model=''
                if suite=='course':
                    check(old[cid]['source_sha256']==c['source_sha256'],cid)
                    historic=pred==set(old[cid]['may_abort'])
                    reference=pred==ref[cid]
                    verification.update(history_compared=1,reference_compared=1,
                                        history_differences=int(not historic),reference_differences=int(not reference))
                else:
                    model=predict(c,domain,k)
                    verification.update(custom_predictions=1,custom_prediction_differences=int(model!=bool(pred)))
                raw=item['analysis']['stats']
                cases[suite,domain,k,cid]=dict(suite=suite,domain=domain,k=k,id=cid,
                    truth=' '.join(sorted(truth)),may_abort=' '.join(sorted(pred)),**counts,**raw,
                    old_match=historic,reference_match=reference,hypothesized_alarm=model)
                work.update(raw)
                totals.update(counts)
            check(dict(totals)==rep['confusion'],name)
            summary.append(dict(suite=suite,domain=domain,k=k,programs=len(rep['cases']),sites=sum(totals.values()),
                                **totals,**{x:round(v,8) for x,v in ev.metrics(totals).items()},
                                **{x:work[x] for x in ('contexts','iterations','joins','widenings','summary_updates',
                                                       'dependency_notifications')}))
        for c in manifest['cases']:
            for a in c['aborts']:
                alarms={d[0].upper()+str(k):int(a['id'] in cases[suite,d,k,c['id']]['may_abort'].split())
                        for d,k in CONFIGS}
                gi=go=delta=''
                if not a['reachable']:
                    gi=alarms['I0']-alarms['I2']
                    go=alarms['O0']-alarms['O2']
                    delta=gi-go
                sites.append(dict(suite=suite,id=c['id'],site=a['id'],reachable=int(a['reachable']),
                                  **alarms,gain_I=gi,gain_O=go,interaction=delta))
    stats=timings(out,cases)
    for row in summary:
        stat=stats[row['suite'],row['domain'],row['k']]
        row.update({key:stat[key] for key in ('median_us','q1_us','q3_us')})
    table(out,'summary.csv',summary)
    table(out,'cases.csv',list(cases.values()))
    table(out,'sites.csv',sites)
    audit=dict(verification,concrete_course=23,concrete_custom=36,cpp_cli_agreements=396,
               distinct_sites=len(sites),completed_program_configurations=len(cases),timed_batches=24*24)
    print(audit)
    (out/'checks.json').write_text(json.dumps(audit,indent=2)+'\n')
    check(not verification['history_differences'] and not verification['reference_differences'],
          'course mismatch, see cases.csv')

if __name__=='__main__':
    summarize(Path(sys.argv[1]))
