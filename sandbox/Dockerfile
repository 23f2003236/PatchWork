FROM python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/tmp RAYON_NUM_THREADS=1
COPY requirements.txt /opt/requirements.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: --no-deps -r /opt/requirements.txt && python -m pip check
COPY runner.py /opt/runner.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "-I", "-B", "/opt/runner.py"]
