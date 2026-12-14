#!/usr/bin/env python3
"""Выполненные переходы версий с записью команд, результата и времени."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

base = Path(__file__).resolve().parent
kubectl = str(base.parent/'12-kubernetes-03-run-applications/bin/kubectl')
os.environ['KUBECONFIG'] = str(base/'.kubeconfig')
mode = sys.argv[1]
assert mode in ('update', 'bad', 'rollback')
phase={'update':'upgrade-1.20','bad':'failed-1.50','rollback':'rollback-1.20'}[mode]
(base/'.local/phase.txt').write_text(phase)
started=time.monotonic()
output=[]


def run(args, expected=0):
    command=[kubectl,'-n','homework-34',*args]
    prompt='$ '+shlex.join(['kubectl']+command[1:])
    print(prompt,flush=True)
    r=subprocess.run(command,cwd=base,capture_output=True,text=True,timeout=60)
    text=r.stdout+r.stderr
    print(text,flush=True)
    output.append(prompt+'\n'+text)
    assert r.returncode==expected,(r.returncode,text)
    return text


if mode in ('update','bad'):
    tag='1.20' if mode=='update' else '1.50'
    run(['apply','-f','manifests/deployment-'+tag+'.yaml'])
    result=run(['rollout','status','deployment/web','--timeout=45s'],expected=1 if mode=='bad' else 0)
    if mode=='bad':
        assert 'progress deadline' in result.lower(),result
        output.append('[exit=1, expected=1: ProgressDeadlineExceeded]\n')
    filename='update-'+tag+'.txt'
else:
    run(['rollout','undo','deployment/web','--to-revision=2'])
    run(['rollout','status','deployment/web','--timeout=45s'])
    filename='rollback.txt'

if mode!='bad':
    # Дождаться удаления предыдущих Pod; их preStop завершает активные запросы.
    for _ in range(30):
        pods=json.loads(subprocess.check_output([kubectl,'-n','homework-34','get','pods','-l','app=web','-o','json'],text=True))['items']
        if len(pods)==5 and all(p['spec']['containers'][0]['image']=='nginx:1.20' and not p['metadata'].get('deletionTimestamp') for p in pods):
            break
        time.sleep(1)
    else:
        raise SystemExit('Old pods did not terminate')
elapsed=round(time.monotonic()-started,3)
timing_path=base/'evidence/timing.json'
timing=json.loads(timing_path.read_text()) if timing_path.exists() else {}
timing[mode]=elapsed
timing_path.write_text(json.dumps(timing,indent=2)+'\n')
output.append(f'Elapsed: {elapsed} s\n')
(base/'evidence'/filename).write_text('\n'.join(output))
print(f'Elapsed: {elapsed} s',flush=True)
