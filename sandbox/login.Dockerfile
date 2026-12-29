FROM patchwork-checks:0.3
USER root
RUN python -m pip install --only-binary=:all: --disable-pip-version-check --no-cache-dir --no-deps \
    fastapi==0.169.1 starlette==1.11.2 anyio==4.16.0 annotated-doc==0.0.7 \
    annotated-types==0.9.0 pydantic==2.14.4 pydantic-core==2.50.5 typing-inspection==0.4.5 \
    opentelemetry-api==1.46.2 \
    httpx2==2.18.3 httpcore2==2.18.3 h11==0.16.0 truststore==0.10.5 idna==3.22 \
    && python -m pip check
USER 65534:65534
