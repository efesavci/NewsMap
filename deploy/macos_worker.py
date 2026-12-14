#!/usr/bin/env python3
"""Install or control the NewsMap launch agent for the current Mac user."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[1]
label = 'com.newsmap.local-worker'
plist = Path.home() / 'Library/LaunchAgents' / f'{label}.plist'
domain = f'gui/{os.getuid()}'
service = f'{domain}/{label}'


def launchctl(*args, check=True):
    return subprocess.run(['/bin/launchctl', *args], check=check)


def install():
    java = shutil.which('java')
    python = root / 'embeddings-service/venv/bin/python'
    if not java or not python.is_file():
        sys.exit('Java 21 and embeddings-service/venv/bin/python are required.')
    if not (root / 'target/newsmap-1.0-SNAPSHOT.jar').exists() or not (root / 'frontend/dist/index.html').exists():
        sys.exit('Build the Java backend and frontend first.')
    env = {'PATH': f'{Path(java).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',
           'NEWSMAP_PIPELINE_CRON': '0 */30 * * * *'}
    logs = root / 'data'
    logs.mkdir(exist_ok=True)
    plist.parent.mkdir(parents=True, exist_ok=True)
    entry = {'Label': label, 'ProgramArguments': [str(python), str(root / 'deploy/local_worker.py'), java],
             'WorkingDirectory': str(root), 'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 60,
             'EnvironmentVariables': env, 'StandardOutPath': str(logs / 'macos-worker.log'),
             'StandardErrorPath': str(logs / 'macos-worker.log')}
    contents = plistlib.dumps(entry)
    unchanged = plist.is_file() and plist.read_bytes() == contents
    loaded = subprocess.run(['/bin/launchctl', 'print', service], capture_output=True)
    launchctl('enable', service)
    if loaded.returncode == 0 and unchanged:
        launchctl('kickstart', '-k', service)
        print('NewsMap worker restarted. Fetch progress is in data/macos-worker.log.')
        return
    if not unchanged:
        temporary = plist.with_suffix('.tmp')
        temporary.write_bytes(contents)
        temporary.replace(plist)
    if loaded.returncode == 0:
        launchctl('bootout', service)
    # launchd can still be tearing down the old job when bootout returns.
    for attempt in range(4):
        result = subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(plist)],
                                capture_output=True, text=True)
        if result.returncode == 0:
            break
        if result.returncode != 5 or attempt == 3:
            sys.exit(f'NewsMap registration failed in {domain}: {result.stderr.strip()}')
        time.sleep(1 << attempt)
    print('NewsMap worker registered. Fetch progress is in data/macos-worker.log.')


if __name__ == '__main__':
    action = sys.argv[1] if len(sys.argv) == 2 else ''
    if action == 'install':
        install()
    elif action == 'status':
        launchctl('print', service)
    elif action == 'stop':
        launchctl('disable', service)
        launchctl('bootout', service)
    else:
        sys.exit('Usage: python3 deploy/macos_worker.py install|status|stop')
