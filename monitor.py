#!/usr/bin/env python3
"""Непрерывные HTTP-запросы через Service во время всех этапов обновления."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import urllib.request
import urllib.error

base = Path(__file__).resolve().parent
url = (base/'.local/url.txt').read_text().strip()
stop = base/'.local/monitor.stop'
phase_file = base/'.local/phase.txt'
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
phase = 'initial-1.19'
print('Monitoring '+url, flush=True)
with (base/'evidence/http.jsonl').open('w', buffering=1) as stream:
    while not stop.exists():
        started = time.monotonic()
        phase = phase_file.read_text().strip() or phase
        record = {'time':datetime.now(timezone.utc).isoformat(), 'phase':phase}
        try:
            request = urllib.request.Request(url, headers={'Connection':'close'})
            with opener.open(request,timeout=1) as response:
                body = response.read()
                record.update(status=response.status, server=response.headers.get('Server',''),
                              valid_body=b'Welcome to nginx!' in body)
        except Exception as error:
            record.update(status=0, server='', valid_body=False, error=str(error))
        record['elapsed_ms'] = round((time.monotonic()-started)*1000,3)
        stream.write(json.dumps(record)+'\n')
        time.sleep(max(0, .2-(time.monotonic()-started)))
print('HTTP monitor stopped', flush=True)
