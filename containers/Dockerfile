FROM cgr.dev/chainguard/python:latest-dev@sha256:f6d6485f11a65ca81d8a2d01eae564fa88937e7d19c1cf216cdb1142980c51bd AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

USER root
WORKDIR /build

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY dbt ./dbt

RUN python -m pip wheel --no-cache-dir --wheel-dir=/wheels \
        "basalt-core @ git+https://github.com/kingsokafor777-droid/basalt-core@1b70c2c" \
        . \
    && python -m pip install --no-cache-dir --no-index --find-links=/wheels --prefix=/install \
        basalt-core basalt-warehouse

FROM cgr.dev/chainguard/python:latest@sha256:069011a0d23f43c1cb6fbee4e1d21f741107db4ba60c298258290b46ceefdcba

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY --from=builder --chown=65532:65532 /install /usr/local
COPY --from=builder --chown=65532:65532 /build/src ./src
COPY --from=builder --chown=65532:65532 /build/dbt ./dbt

USER 65532
ENTRYPOINT ["basalt-warehouse"]
CMD ["init"]
