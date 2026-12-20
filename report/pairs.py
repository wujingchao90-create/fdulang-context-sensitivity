"""Parent / variant and strategy / strategy discordances at unreachable sites."""
from pathlib import Path
import sys, csv, io, json
root=Path(__file__).resolve().parents[1]
def matched(folder):
    variants=json.loads((root/'extension/manifest.json').read_text())
    with (folder/'sites.csv').open(encoding='utf8') as f:
        sites={(r['id'],r['site']):r for r in csv.DictReader(f)}
    out=io.StringIO()
    w=csv.writer(out,lineterminator='\n')
    w.writerow(['group','domain','from','to','paired_negative_sites','new_FP','removed_FP','new_ids','removed_ids'])
    def compare(group,d,src,dst,pairs):
        new=[];removed=[];n=0
        for a,b in pairs:
            x,y=sites[a],sites[b]
            if x['reachable']!=y['reachable']:
                raise ValueError('truth changed')
            if x['reachable']=='1':continue
            n+=1
            diff=int(y[d+'_'+dst])-int(x[d+'_'+src])
            if diff==1:new.append(':'.join(b))
            if diff==-1:removed.append(':'.join(b))
        w.writerow([group,d,src if src!=dst else 'parent-'+src,dst,n,len(new),len(removed),
                    ' '.join(new),' '.join(removed)])
    for d in ('I','O'):
        for g in ('temporary','dormant','deep'):
            for p in ('K0','K1','K2','K3','S1'):
                compare(g,d,p,p,[((c['parent'],'A1'),(c['id'],'A1')) for c in variants if c['group']==g])
        for g in ('course','custom','temporary','dormant','deep','fan02','fan04','fan08','fan16'):
            for src,dst in [('K2','K3'),('K1','S1'),('K2','S1'),('K3','S1')]:
                compare(g,d,src,dst,[(key,key) for key,r in sites.items() if r['group']==g])
    return out.getvalue()
if __name__=='__main__':
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else root/'results/extension'
    sys.stdout.write(matched(folder))
