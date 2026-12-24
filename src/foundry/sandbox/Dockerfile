ARG BASE_IMAGE
FROM ${BASE_IMAGE}

COPY requirements.lock /tmp/foundry-requirements.lock

RUN python -m pip install \
        --no-cache-dir \
        --require-hashes \
        --only-binary=:all: \
        -r /tmp/foundry-requirements.lock \
    && python -m pip check \
    && rm /tmp/foundry-requirements.lock

ENV PYTHONDONTWRITEBYTECODE=1
USER 65534:65534