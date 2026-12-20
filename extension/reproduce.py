"""Build with the archived course sources. Collect only the fixed inventory."""
import json, os, subprocess, sys
from pathlib import Path
from spec import ROOT, EXT, DOMAINS, ensure, inventory, sha
sys.path.insert(0,str(ROOT/'scripts'))
from run import env, shell

def save(path,x):
    path.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def call_json(cmd, stdin=None):
    p=subprocess.run(cmd, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     encoding='utf-8', timeout=30)
    try:
        return dict(rc=p.returncode,result=json.loads(p.stdout))
    except ValueError:
        raise RuntimeError((cmd,p.stderr,p.stdout))

def collect(out):
    cases=inventory()
    out.mkdir(parents=True,exist_ok=False)
    build=ROOT/'tmp/build'
    opts=['-DCMAKE_BUILD_TYPE=Release','-DPython3_EXECUTABLE='+sys.executable]
    if sys.platform=='darwin' and os.environ.get('SDKROOT'):
        opts.append('-DCMAKE_OSX_SYSROOT='+os.environ['SDKROOT'])
    log=out/'build.log'
    shell(['cmake','-S','.','-B',build,*opts],log)
    shell(['cmake','--build',build,'--target','extra_bench','fdulang','bench','--parallel','2'],log)
    binary=build/'vendor/fdulang/fdulang'
    bench=build/'extra_bench'
    conf=env(build)
    conf.update(rounds=20,positions=10,group_rotation='within group, +1 per round',
                selective_cpp_sha256=sha(build/'selective.cpp'),cmd='extra_bench inputs.tsv audit.csv > timing.csv')
    conf['executables_sha256']['extra_bench']=sha(bench)
    for path in sorted(list(EXT.glob('*'))+[ROOT/'CMakeLists.txt']):
        if path.is_file() and path.name not in ('README.md','audit.py'):
            conf['experiment_files'][str(path.relative_to(ROOT))]=sha(path)
    save(out/'environment.json',conf)
    (out/'inputs.tsv').write_text(''.join('{group}\t{id}\t{source}\n'.format(**c) for c in cases))
    print('Checking concrete executions and ordinary solver via CLI',flush=True)
    with (out/'concrete.jsonl').open('x') as concrete, (out/'cli.jsonl').open('x') as cli:
        for c in cases:
            for t,expected in c['tests']:
                x=call_json([binary,'run',c['source'],'--json'],t+'\n')
                print(json.dumps(dict(id=c['id'],input=t,**x)),file=concrete)
                ensure(x['rc']==int(bool(expected)) and x['result']['abort_id' if expected else 'status']==
                       (expected or 'normal'),(c['id'],x))
            for dom in DOMAINS:
                for k in range(4):
                    x=call_json([binary,'analyze',c['source'],'--domain',dom,'--mode','inter','--k',str(k),'--json'])
                    print(json.dumps(dict(id=c['id'],**x)),file=cli)
                    ensure(x['rc']==0 and x['result']['status']=='success',(c['id'],x))
    print('Serial timing. Each of 9 groups has 10 jobs and 20 rounds.',flush=True)
    with (out/'timing.csv').open('x') as f:
        subprocess.run([bench,out/'inputs.tsv',out/'audit.csv'],stdout=f,check=True)
    print('Raw extension data complete:',out,flush=True)

def main():
    os.chdir(ROOT)
    args=sys.argv[1:]
    if args==['--capture']:
        collect(ROOT/'results/extension')
        return
    ensure(not args,'Usage: sh run.sh')
    runs=ROOT/'runs'
    old=set(runs.glob('*'))
    subprocess.run([sys.executable,'-B','scripts/run.py'],check=True)
    created=set(runs.glob('*'))-old
    ensure(len(created)==1,'Could not identify unique new base run')
    base=created.pop()
    collect(base/'extension')
    from audit import analyze
    analyze(base/'extension',write=True)
    subprocess.run([sys.executable,'-B','verify_all.py',base],check=True)
    print('New baseline and extension verified:',base)

if __name__=='__main__':
    main()
