# NM-014 location lab

Run from the repository root on Linux or macOS with Python 3.11 or 3.12. Uses CPU. No API keys, live crawling or production writes. Keep private inputs and results under ignored data/. The label fixture comes from NM-011. The local GeoNames cities500.zip is required. Transfer the same archive privately between machines to preserve its checksum. Credit GeoNames (CC BY 4.0, https://www.geonames.org/). Country labels use the existing world.json.

    python3 -m venv data/geo-lab/venv
    source data/geo-lab/venv/bin/activate
    python -m pip install spacy==3.8.21 https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
    python -m unittest discover -s experiments/geo
    bash experiments/geo/run.sh

Set GEO_FEED=data/experiment-1000/snapshot-447/events-0.82.json to add the private, unlabeled replay. Copy only this feed and the GeoNames zip for the laptop, never account databases, credentials or virtual environments. Set GEO_OUT to a new directory per run. Optional GEO_FIXTURE overrides the label path. Do not mix runs with different input hashes.

## Optional Mordecai 3 comparison on the laptop

Use a separate environment with sufficient free RAM and disk. Start Docker first. Check that port 9200 is free. Commands assume Linux, bash and a compatible PyTorch installation. Check the installed Torch CUDA build against the laptop driver before claiming GPU results.

    python3 -m venv data/geo-lab/mordecai
    source data/geo-lab/mordecai/bin/activate
    pip install mordecai3==3.5.0
    python -m spacy download en_core_web_trf
    (cd data/geo-lab && mordecai3 index fetch)
    docker run --rm -d --name newsmap-geo-es -p 127.0.0.1:9200:9200 -e discovery.type=single-node -v "$PWD/data/geo-lab/geonames_index:/usr/share/elasticsearch/data" elasticsearch:7.10.1
    mordecai3 check
    python -c "import torch; print(torch.cuda.is_available(),torch.version.cuda)"
    MORDECAI=1 MORDECAI_PYTHON="$VIRTUAL_ENV/bin/python" GEO_OUT=data/geo-lab/rtx bash experiments/geo/run.sh
    docker stop newsmap-geo-es

Wait for the index before running check. The optional adapter uses batch size 4, a candidate score cutoff of 0.7 and the same cluster voting rules. Run model jobs sequentially on a 6 GB GPU. Record wall time and peak GPU memory externally with time and nvidia-smi. Do not compare CPU results to GPU runs as equivalent hardware.

## Interpretation

Each event contributes up to four recent reports from different publishers. Mention voting counts each publisher once per place. Context adds headline, event cue and specificity weights and abstains on low scores or close ties. Agreement requires both contextual variants to pick identical coordinates. Scores are heuristic points, not probabilities. Only the fixture has known answers. Evaluate correct, coarse, wrong, missed, spurious and correctly unresolved separately. Never treat coverage as accuracy. Times include model loading and extraction separately from lookup and voting, excluding index setup.

Mac pilot on 25 frozen examples and 371 unlabeled events, 447 articles. Every method correctly abstained on the single unlocated example.

| Method | Correct | Coarse | Wrong | Missed | Real pins |
|---|---:|---:|---:|---:|---:|
| Gazetteer mentions |18|0|4|2|315|
| Gazetteer context |15|0|4|5|159|
| spaCy mentions |13|4|3|4|309|
| spaCy context |13|1|2|8|159|
| Agreement |12|0|2|10|130|

The two contextual methods can agree on the same wrong place. Paris, Texas and Camden, London require regional disambiguation. Freeze these results and validate changes on fresh labels before deployment. No production defaults changed.
