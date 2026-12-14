#!/usr/bin/env python3
"""Снимки живого стенда: начальная версия, обновление, ошибка и откат."""
from collections import Counter
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

base = Path(__file__).resolve().parent
kubectl = str(base.parent/'12-kubernetes-03-run-applications/bin/kubectl')
os.environ['KUBECONFIG'] = str(base/'.kubeconfig')
stage = sys.argv[1]
output = []


def run(command, shown=None):
    prompt='$ '+(shown or shlex.join(['kubectl' if x==kubectl else x for x in command]))
    print(prompt,flush=True)
    result=subprocess.run(command,cwd=base,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=30)
    print(result.stdout,flush=True)
    output.append(prompt+'\n'+result.stdout)
    if result.returncode:
        raise SystemExit(result.returncode)
    return result.stdout


def k(*args):
    return run([kubectl,'-n','homework-34',*args])


def curl():
    url=(base/'.local/url.txt').read_text().strip()
    return run(['curl','--noproxy','*','-fsSI',url])


if stage=='01-initial':
    k('get','deployment,pods,service','-o','wide')
    k('exec','deployment/web','-c','nginx','--','nginx','-v')
    k('exec','deployment/web','-c','multitool','--','printenv','HTTP_PORT','HTTPS_PORT')
    curl()
elif stage=='02-updated':
    k('get','deployment,pods','-o','wide')
    k('get','deployment','web','-o','jsonpath={.spec.strategy}')
    k('rollout','history','deployment/web')
    k('exec','deployment/web','-c','nginx','--','nginx','-v')
    curl()
elif stage=='03-failed':
    run(['cat','evidence/update-1.50.txt'])
    k('get','deployment,pods','-o','wide')
    k('get','deployment','web','-o','jsonpath={.status.conditions}')
    curl()
elif stage=='04-image-error':
    pods=json.loads(subprocess.check_output([kubectl,'-n','homework-34','get','pods','-o','json'],text=True))['items']
    pod=next(p['metadata']['name'] for p in pods if p['spec']['containers'][0]['image']=='nginx:1.50')
    command=shlex.join([kubectl,'-n','homework-34','describe','pod',pod])+' | tail -18'
    run(['bash','-o','pipefail','-c',command],shown=command.replace(kubectl,'kubectl'))
    k('get','endpointslices','-l','kubernetes.io/service-name=web')
    curl()
elif stage=='05-rollback':
    run(['cat','evidence/rollback.txt'])
    k('get','deployment,pods','-o','wide')
    k('rollout','history','deployment/web')
    k('get','replicasets','-o','custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas,IMAGES:.spec.template.spec.containers[*].image')
    url=(base/'.local/url.txt').read_text().strip()
    run(['curl','--noproxy','*','-fsS','-o','/dev/null','-w','HTTP %{http_code}',url])
elif stage=='06-availability':
    records=[json.loads(line) for line in (base/'evidence/http.jsonl').read_text().splitlines() if line.strip()]
    summary=[]
    for phase in dict.fromkeys(r['phase'] for r in records):
        rows=[r for r in records if r['phase']==phase]
        bad=[r for r in rows if r['status']!=200 or not r['valid_body']]
        servers=Counter(r['server'] for r in rows)
        summary.append({'phase':phase,'requests':len(rows),'errors':len(bad),'servers':dict(servers),
                        'first':rows[0]['time'],'last':rows[-1]['time']})
    lines=['HTTP probe interval: 0.2 s, timeout: 1 s; NodePort Service',
           'Phase                 Requests   HTTP/body errors   nginx responses']
    for row in summary:
        lines.append(f'{row["phase"]:21} {row["requests"]:8} {row["errors"]:18}   {row["servers"]}')
    lines += [f'TOTAL: {len(records)} requests; errors: {sum(x["errors"] for x in summary)}',
              'Started: '+records[0]['time'], 'Finished: '+records[-1]['time']]
    timing=json.loads((base/'evidence/timing.json').read_text())
    lines.append('Rollout timing, seconds: '+str(timing))
    report='\n'.join(lines)+'\n'
    print(report,flush=True)
    output.append(report)
    (base/'evidence/availability.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    assert all(r['errors']==0 for r in summary), 'HTTP failures occurred'
else:
    raise SystemExit('Unknown stage')
(base/'evidence'/(stage+'.txt')).write_text('\n'.join(output))
