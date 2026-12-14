# NewsMap laptop pilot

Use one Linux x86-64 host with Docker Engine, Compose v2 and Python 3.10+.
This pilot uses CPU inference. The GPU can remain idle. Use a fresh checkout
of GitHub main at 29d9729 with the pilot changes applied. Keep the existing Mac
databases private and untouched. New Docker volumes start empty on a clean host.
Do not start a second worker on the same volumes. Leave deploy/openrouter.env.local
absent for a CPU-only test with no paid enrichment.

## First boot

Keep the laptop plugged in, ventilated and awake. Check lid-close behavior,
network reconnection and Docker startup after reboot. Run from the repo root.

```sh
python3 deploy/laptop_check.py
docker compose -f deploy/compose.yaml up -d --build backend
docker compose -f deploy/compose.yaml logs --tail 80 backend
python3 deploy/laptop_check.py --live
```

The first run downloads model weights. Allow it to finish before judging the
machine. Exit 1 means a dependency or request failed. Exit 2 from the live
check means there is no fresh check or no active event yet. The API stays on
127.0.0.1:8080. No router ports or public profiles are needed. Check disk free
on the Docker volume filesystem separately if it differs from the project disk.

## Reliability trial

Reboot once, verify the live check again, then keep the laptop awake for 72
hours. The scheduler runs at :00 and :30 UTC. Do not add a second cron job.
During a busy fetch, run `docker stats --no-stream` and record memory and CPU.
Run the following from the host. The script is streamed in and reads SQLite
in read-only mode.

```sh
docker compose -f deploy/compose.yaml exec -T backend python3 - < deploy/soak.py
```

The last 144 half-hour slots exclude the first ten minutes after a slot begins.
Require at least 143 successful scheduled slots, p95 under 600 seconds and some
new articles. Missing slots count against the laptop. Startup and manual runs
cannot replace them. Exit 2 means insufficient history or a missed target.
A quiet run counts as a check. This does not certify individual source quality.
Look for sustained memory pressure, overheating or network gaps before deciding
whether to move to a VPS.

## Before exposing the site

Run `./deploy/backup.sh` outside a fetch window. It briefly stops the API.
Keep an encrypted off-host copy and verify restoration on separate volumes.
Follow [live deployment](live-deployment.md) for HTTPS and Vercel proxy setup
only after selecting a reachable hostname. For home connections without public
inbound connectivity, use an outbound HTTPS tunnel to the loopback API instead.
Check /api/health for service availability and /api/health/feed for scheduler
freshness. WAITING means no completed success, STALE starts at 45 minutes and
OVERDUE at 65. Alert separately on service downtime and overdue checks.
Test the live feed on mobile data before inviting users.

To stop the pilot without removing data, run
`docker compose -f deploy/compose.yaml stop backend`.
