# NewsMap on the Mac

The Mac test runs a login agent with the Java worker and the live web app at
http://127.0.0.1:8080/. Spring runs a fetch at startup and every 30 minutes on
the hour and half-hour. macOS keeps the process running after you close the
terminal. The Mac needs to be awake and logged in for the schedule to run.
Runs missed during sleep are caught up with one run a few seconds after the next
wake, including the short wakes macOS makes by itself on power.

```sh
python3 deploy/macos_worker.py status
python3 deploy/macos_worker.py stop
python3 deploy/macos_worker.py install
```

The last command starts or restarts the agent and reenables it after stopping.
It uses the existing local databases and logs to `data/macos-worker.log`. Run
only one worker against that data. The agent uses the packaged Java backend and
web build. Rebuild those before restarting after code changes.

In the local web app, sign in and open **Engine → Health** for recent fetch runs.
You can also watch the log from the project directory with
`tail -f data/macos-worker.log`. IntelliJ is optional. To debug there, stop the
agent first and run `main.newsmap.web.NewsMapWebApp` with Java 21 and the project
directory as its working directory. Set `NEWSMAP_PIPELINE_CRON` to `0 */30 * * * *`
for the same schedule. To serve the built web app on the Mac, use program
arguments `--server.address=127.0.0.1 --spring.web.resources.static-locations=file:frontend/dist/`.
Stop the IntelliJ process before starting the agent again.

```sh
./mvnw package spring-boot:repackage
VITE_PREVIEW_MODE=false npm --prefix frontend run build
python3 deploy/macos_worker.py install
```

The worker runs locally and the site on Vercel is a static snapshot. To move
fetching to the old laptop, use the [backend hosting setup](live-deployment.md)
with a persistent disk, stop the Mac agent before copying the databases, and
point the public frontend at the new backend over HTTPS if you want remote
access. The laptop needs power, internet access, and a sleep configuration
that lets the worker run. Keep the 30-minute cadence if the laptop handles the
workload, or set the server cron to `0 0 * * * *` for hourly runs.

## Locations

For local inference, run a model server on the Mac at
`http://127.0.0.1:11434/api/chat` that supports JSON-schema responses.
Set `NEWSMAP_LOCAL_MODEL` to its installed model name in `deploy/openrouter.env.local`
and restart the worker. This setting takes precedence over OpenRouter. The same
event limit and evidence checks apply to both providers. Local responses are
cached and incur no API charges.

A run without new articles loads neither the embedding model nor the location
model. Events still waiting for a model placement are picked up by the next run
that has new articles, up to the event limit.

Every fetch places events from the headline and opening text of up to four recent
reports. spaCy finds the place names and GeoNames supplies the coordinates. Unclear
events stay off the map. Install the Python requirements again after updating, because
the lookup needs spaCy and its English model:

```sh
embeddings-service/venv/bin/pip install -r embeddings-service/requirements.txt
```

If spaCy is missing, a less accurate name match is used and the log says so.
[The OpenRouter pilot](openrouter-enrichment.md) adds evidence-based city and
country proposals when a private key is configured. Model placements replace the
lookup's answer and are kept when the model is offline.
Coordinates come from local records. Without the city database, only countries can
be placed. It is sourced
from [GeoNames](https://www.geonames.org/export/) under CC BY 4.0. To install it
on a native worker, copy the archive to `data/geonames-cities500.zip` and restart.
For a Docker installation, place it at the same relative path in the persisted
backend data volume.

```sh
mkdir -p data
curl -fLsS https://download.geonames.org/export/dump/cities500.zip -o data/geonames-cities500.zip
```

The model uses articles in each cluster to propose the event location and quotes
the reporting that supports it. The city catalog resolves the proposed city and
country code to coordinates. Ambiguous city names fall back to the country level.
Confirm location accuracy against actual reporting after enabling model enrichment.

## Busy news windows

The live map uses a rolling 48-hour article window. The crawler skips known
URLs and matches reports to persistent events. At wide zooms, nearby pins form
clusters. At close zooms, events at the same coordinates share a marker and
its details reveal 20 events at a time. Saved news is independent of the live
window. For a larger workload, measure the feed size and mobile rendering time
before deciding whether to move map aggregation to the backend.
