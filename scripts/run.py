"""One-command offline experiment. No generated test inputs or analyzer changes."""
import csv
from datetime import datetime
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from types import SimpleNamespace

from snapshot import CONFIGS, MANIFESTS, ROOT, V, check, digest, read, validate_inputs
sys.path.insert(0, str(V / 'tools'))
import evaluate_labs as ev

def shell(cmd, log=None):
    print('+', ' '.join(map(str, cmd)), flush=True)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if log:
        with log.open('a', encoding='utf-8') as f:
            f.write('$ ' + ' '.join(map(str,cmd)).replace(str(ROOT), '.') + '\n' + proc.stdout.replace(str(ROOT), '.'))
    if proc.returncode:
        print(proc.stdout[-2600:])
        proc.check_returncode()
    return proc.stdout.strip()

def env(build):
    cache = {}
    for line in (build / 'CMakeCache.txt').read_text().splitlines():
        if '=' in line and not line.startswith(('#','/')):
            key, value = line.split('=',1)
            cache[key.split(':')[0]] = value
    data = dict(timestamp=datetime.now().astimezone().isoformat(timespec='seconds'),
                os=platform.system(),kernel=platform.release(),arch=platform.machine(),
                logical_cpus=os.cpu_count(),python=platform.python_version(),
                cmake=shell(['cmake','--version']).splitlines()[0],
                compiler=shell([cache['CMAKE_CXX_COMPILER'],'--version']).splitlines()[0],
                sdk=cache.get('CMAKE_OSX_SYSROOT'), build=cache['CMAKE_BUILD_TYPE'],
                flags=cache['CMAKE_CXX_FLAGS']+' '+cache['CMAKE_CXX_FLAGS_RELEASE'],
                cxx_standard=17,workers=1,clock='std::chrono::steady_clock',
                raw_unit='ns per batch',rounds=24,min_calibration_ms=5,
                manifests={k:digest(v) for k,v in MANIFESTS.items()})
    if sys.platform == 'darwin':
        data.update(macos=platform.mac_ver()[0],cpu=shell(['sysctl','-n','machdep.cpu.brand_string']),
                    memory_bytes=int(shell(['sysctl','-n','hw.memsize'])))
    elif Path('/proc/cpuinfo').exists():
        data['cpu'] = next((v.split(':',1)[1].strip() for v in Path('/proc/cpuinfo').read_text().splitlines()
                           if v.startswith('model name')), platform.processor())
    data['executables_sha256'] = {p.name:digest(p) for p in (build/'bench', build/'vendor/fdulang/fdulang')}
    data['experiment_files'] = {str(p.relative_to(ROOT)):digest(p)
        for p in sorted((ROOT/'scripts').glob('*')) if p.suffix in ('.py','.cpp')}
    return data

def witnesses(binary, out):
    rows = []
    for suite, path in MANIFESTS.items():
        for c in ev.load_manifest(path)['cases']:
            src = path.parent / c['source']
            if suite == 'custom':
                tests = [(str(t), 'A1' if c['S']==3 else '') for t in c['inputs']]
            else:
                tests = [(a['witness_input'].strip(), a['id']) for a in c['aborts'] if a['reachable']]
            for input_text, expected in tests:
                rc, res = ev.run_json([str(binary),'run',str(src),'--json'], 10,
                                      (input_text+'\n').encode('utf-8'))
                ev.check_inventory(res,c)
                ok = (rc == int(bool(expected)) and res.get('abort_id','') == expected and
                      res['status'] == ('abort' if expected else 'normal'))
                rows.append([suite,c['id'],input_text,expected,res.get('abort_id',''),rc,res['status'],res['steps'],ok])
    with (out/'executions.csv').open('w', newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['suite','id','input','expected','observed','exit','status','steps','match'])
        w.writerows(rows)
    check(all(r[-1] for r in rows), 'witness or concrete execution mismatch')

def evaluate(binary, out):
    for suite,path in MANIFESTS.items():
        for domain,k in CONFIGS:
            name=f'{domain}-inter-k{k}'
            opts=SimpleNamespace(mode='inter',domain=domain,k=k,widen_delay=2,
                                 max_contexts=10000,max_iterations=1000000)
            expected = path.parent/'expected'/(name+'.json') if suite=='course' else None
            rep=ev.evaluate(binary,path,ev.config_for(opts),expected)
            ev.write_json(out/'raw'/f'{suite}-{name}.json',rep)
            print(suite, name, rep['cases_completed'],rep['confusion'],flush=True)
            check(rep['complete'] and rep['implementations']==['student'], 'failed analysis, inspect raw JSON')

def benchmark(build, out):
    groups = {name:read(path)['cases'] for name,path in MANIFESTS.items()}
    for focus in ('u0_s2_d2','u2_s4_d2'):
        groups[focus]=[item for item in groups['custom'] if item['id']==focus]
    with (out/'bench_inputs.tsv').open('w',encoding='utf-8') as f:
        for name,cs in groups.items():
            base = MANIFESTS['course' if name=='course' else 'custom'].parent.relative_to(ROOT)
            for c in cs:
                f.write(f"{name}\t{c['id']}\t{base/c['source']}\n")
    print('Running serial benchmark, 24 rounds ...',flush=True)
    with (out/'timing.csv').open('w') as f:
        subprocess.run([build/'bench',out/'bench_inputs.tsv',out/'bench_audit.csv'],stdout=f,check=True)

def main():
    os.chdir(ROOT)
    if len(sys.argv)>2 or (len(sys.argv)==2 and sys.argv[1]!='--record'):
        sys.exit('Usage: ./run.sh  (a new directory in runs/)')
    validate_inputs()
    # --record is reserved for the initial, immutable capture. Never overwrite.
    if len(sys.argv)==2:
        out = ROOT/'results'/'measured'
    else:
        out = ROOT/'runs'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out.mkdir(parents=True,exist_ok=False)
    build=ROOT/'tmp'/'build'
    print('Results:',out)
    opts=['-DCMAKE_BUILD_TYPE=Release','-DPython3_EXECUTABLE='+sys.executable]
    if sys.platform=='darwin' and os.environ.get('SDKROOT'):
        opts.append('-DCMAKE_OSX_SYSROOT='+os.environ['SDKROOT'])
    shell(['cmake','-S','.','-B',build,*opts],out/'build.log')
    shell(['cmake','--build',build,'--target','fdulang','fdulang_interprocedural_tests',
           'bench','--parallel','2'],out/'build.log')
    lab=build/'vendor/fdulang'
    unit=shell([lab/'fdulang_interprocedural_tests'],out/'tests.log')
    check('passed: 85, failed: 0' in unit,'incomplete interprocedural tests')
    # -L selects only the Lab3 contracts, including the two CLI suites.
    test = subprocess.run(['ctest','-L','^lab3-','--output-on-failure'],cwd=build,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    with (out/'tests.log').open('a',encoding='utf-8') as f:
        f.write(test.stdout.replace(str(ROOT),'.'))
    check(test.returncode==0 and len(re.findall(r'labs[.]inter_.*Passed',test.stdout)) == 8,'check tests.log')
    ev.write_json(out/'environment.json',env(build))
    witnesses(lab/'fdulang',out)
    evaluate(lab/'fdulang',out)
    benchmark(build,out)
    from summarize import summarize
    summarize(out)
    print('Completed:',out/'summary.csv')

if __name__=='__main__':
    main()
