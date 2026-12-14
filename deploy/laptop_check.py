#!/usr/bin/env python3
"""Read-only preflight and optional live check for a single NewsMap host."""
import argparse
import json
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command):
    try:
        result = subprocess.run(command, cwd=ROOT, timeout=20, capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='also test the running loopback backend')
    args = parser.parse_args()
    print(platform.system(), platform.machine(), platform.processor())
    print('Project disk free: %.1f GiB' % (shutil.disk_usage(ROOT).free / 2**30))
    print('GPU (optional):', run('nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader') or 'not detected')
    info = run('docker', 'info', '--format', '{{json .MemTotal}}')
    compose = run('docker', 'compose', '-f', 'deploy/compose.yaml', 'config', '--quiet')
    print('Compose config:', 'valid' if compose is not None else 'unavailable or invalid')
    if not info:
        print('Docker engine unavailable. Check the service and Docker permissions.')
        return 1
    print('Docker RAM: %.1f GiB' % (int(info) / 2**30))
    print('Docker CPUs:', run('docker', 'info', '--format', '{{.NCPU}}'))
    if compose is None:
        return 1
    if not args.live:
        return 0
    try:
        for path in ('health', 'health/feed', 'events?status=ACTIVE&minArticles=1'):
            with urllib.request.urlopen('http://127.0.0.1:8080/api/' + path, timeout=10) as response:
                data = json.load(response)
            if path == 'health':
                if data.get('status') != 'UP':
                    raise ValueError('Backend is not UP')
            elif path == 'health/feed':
                print('Pipeline:', data['state'], 'last successful check:', data['lastCheck'])
                fresh = data['state'] == 'OK'
            else:
                if not isinstance(data['events'], list):
                    raise ValueError('Invalid event list')
                print('Active events:', len(data['events']))
                return 0 if fresh and data['events'] else 2
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as error:
        print('Backend check failed:', error)
        return 1


if __name__ == '__main__':
    sys.exit(main())
