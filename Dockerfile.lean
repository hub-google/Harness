FROM ubuntu:24.04
ARG LEAN_VERSION=4.19.0
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl zstd && rm -rf /var/lib/apt/lists/*
RUN mkdir /opt/lean && curl -fSL --retry 3 "https://github.com/leanprover/lean4/releases/download/v${LEAN_VERSION}/lean-${LEAN_VERSION}-linux.tar.zst" | tar --zstd -xf - --strip-components=1 -C /opt/lean
ENV PATH="/opt/lean/bin:${PATH}"
RUN lean --version
