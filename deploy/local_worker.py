#!/usr/bin/env python3
"""Run NewsMap on loopback with the Mac test schedule."""
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
if len(sys.argv) != 2:
    sys.exit('Supply the absolute path to Java 21.')
java = sys.argv[1]
jar = root / 'target/newsmap-1.0-SNAPSHOT.jar'
frontend = root / 'frontend/dist'
if not jar.is_file() or not (frontend / 'index.html').is_file():
    sys.exit('Build the Java backend and frontend before starting the worker.')

environment = dict(os.environ)
config = root / 'deploy/openrouter.env.local'
allowed = {'NEWSMAP_LOCAL_MODEL', 'OPENROUTER_API_KEY', 'NEWSMAP_ENRICHMENT_MODEL', 'NEWSMAP_ENRICHMENT_BUDGET_USD', 'NEWSMAP_ENRICHMENT_MAX_EVENTS_PER_RUN'}
if config.exists():
    for line in config.read_text().splitlines():
        name, separator, value = line.partition('=')
        if separator and name.strip() in allowed:
            environment[name.strip()] = value.strip()
environment.setdefault('NEWSMAP_PIPELINE_CRON', '0 */30 * * * *')
# Limit parallelism only in this worker and its embedding subprocesses.
for key in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
            'VECLIB_MAXIMUM_THREADS', 'RAYON_NUM_THREADS'):
    environment.setdefault(key, '2')
environment.setdefault('TOKENIZERS_PARALLELISM', 'false')
try:
    os.nice(8)
except OSError as error:
    print(f'Could not lower worker priority: {error}', file=sys.stderr)
os.chdir(root)
os.execve(java, [java, '-XX:ActiveProcessorCount=2', '-jar', str(jar), '--server.address=127.0.0.1',
               '--server.port=8080', '--newsmap.pipeline.enabled=true',
               f'--spring.web.resources.static-locations={frontend.as_uri()}/'], environment)
