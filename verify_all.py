"""Check both stages and optionally a new run; wall times are never compared for equality."""
from pathlib import Path
import subprocess, sys, json
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'extension'))
from audit import analyze
from spec import ensure

def base(folder):
    subprocess.run([sys.executable,'-B',ROOT/'verify.py',folder],check=True)

def compare(archive,folder):
    analyze(folder)
    for name in ('inputs.tsv','audit.csv','cases.csv','sites.csv','checks.json'):
        ensure((archive/name).read_bytes()==(folder/name).read_bytes(),'replay mismatch in '+name)
    a,b=[json.loads((p/'environment.json').read_text()) for p in (archive,folder)]
    ensure(a['selective_cpp_sha256']==b['selective_cpp_sha256'],'variant source mismatch')
    print('Extension replay agrees on program-level results. Times are kept separate.')

if __name__=='__main__':
    if len(sys.argv)>2: sys.exit('Usage: python3 -B verify_all.py [runs/DIRECTORY]')
    from prepare import ensure_sources
    ensure_sources()
    base(ROOT/'results/replay')
    archive=ROOT/'results/extension'
    analyze(archive)
    sys.path.insert(0,str(ROOT/'report'))
    from pairs import matched
    ensure(matched(archive)==(ROOT/'report/matched.csv').read_text(),'paired changes differ')
    print('Parent and strategy comparisons verified.')
    if (ROOT/'results/extension_replay').is_dir():
        compare(archive,ROOT/'results/extension_replay')
    if len(sys.argv)==2:
        folder=Path(sys.argv[1]).resolve()
        base(folder)
        compare(archive,folder/'extension')
