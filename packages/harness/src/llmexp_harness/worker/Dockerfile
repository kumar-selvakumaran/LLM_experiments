# E002 restricted execution worker. Base pinned by the digest acquired on 2026-12-19.
FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf
COPY requirements.lock /opt/worker/requirements.lock
RUN pip install --no-cache-dir --no-deps --require-hashes -r /opt/worker/requirements.lock
COPY worker.py selftest.py /opt/worker/
USER 65534:65534
ENTRYPOINT ["python", "-I", "/opt/worker/worker.py"]
