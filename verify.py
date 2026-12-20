#!/usr/bin/env python3
"""Verify the archived data offline. An optional run directory checks a replay."""
import csv
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'scripts'))
from snapshot import check,digest,read,validate_inputs
from summarize import summarize

archive=ROOT/'results/measured'
tables=('summary.csv','cases.csv','sites.csv','timing_summary.csv','checks.json')

def verify_run(folder):
    (ROOT/'tmp').mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT/'tmp') as tmp:
        p=Path(tmp)
        for name in ('timing.csv','bench_audit.csv','executions.csv'):
            shutil.copyfile(folder/name,p/name)
        shutil.copytree(folder/'raw',p/'raw')
        summarize(p)
        for name in tables:
            check((p/name).read_bytes()==(folder/name).read_bytes(),f'table mismatch: {name}')

def main():
    if len(sys.argv)>2:
        sys.exit('Usage: python3 -B verify.py [runs/RUN_DIRECTORY]')
    validate_inputs()
    for file,expected in read(archive/'environment.json')['experiment_files'].items():
        check(digest(ROOT/file)==expected, 'archived driver differs: '+file)
    verify_run(archive)
    print('Archived tables and frozen inputs verified.')
    if len(sys.argv)==2:
        folder=Path(sys.argv[1]).resolve()
        verify_run(folder)
        for name in ('cases.csv','sites.csv','executions.csv','bench_audit.csv','checks.json'):
            check((folder/name).read_bytes()==(archive/name).read_bytes(),f'replay differs: {name}')
        print('Replay agrees on alarms, counts, checks and executions. Times may differ.')
        with (archive/'summary.csv').open() as a,(folder/'summary.csv').open() as b:
            for x,y in zip(csv.DictReader(a),csv.DictReader(b)):
                print("{:6} {}{}  archived {:8.2f} us   replay {:8.2f} us".format(
                    x['suite'],x['domain'][0].upper(),x['k'],float(x['median_us']),float(y['median_us'])))

if __name__=='__main__':
    main()
