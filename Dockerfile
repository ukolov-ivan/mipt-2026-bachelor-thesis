# syntax=docker/dockerfile:1

ARG PYTHON_VERSION=3.12
ARG USER_UID=1000
ARG USER_GID=1000

# ============================================================
# tex-base: Python + TeX Live + make. No user packages.
# ============================================================
FROM python:${PYTHON_VERSION}-slim-bookworm AS tex-base

ARG TEXLIVE_MIRROR=https://mirror.ctan.org

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /workspace
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    # optional; for tlmgr verification
    gpg \
    # optional in theory, may drop the fmtutil-sys; for xelatex
    libfontconfig1 \
    make \
    perl \
    wget \
    xz-utils \
    && rm -rf /var/lib/apt/lists/*

RUN wget -qO- "https://yihui.org/tinytex/install-bin-unix.sh" | sh
ENV PATH="/root/.TinyTeX/bin/x86_64-linux:${PATH}"

COPY paper/tex-packages.txt /tmp/
RUN tlmgr option repository "$TEXLIVE_MIRROR/systems/texlive/tlnet" \
 && tlmgr update --self \
 && tlmgr update texlive-scripts \
    # See https://ns2.tug.org/pipermail/tex-live-commits/2026-September/039031.html#1
 && TEXLIVE_PREFETCH=0 tlmgr install --prefetch=0 $(grep -v '^\s*#' /tmp/tex-packages.txt) || ( \
        # debug  
        cat /root/.TinyTeX/texmf-var/web2c/tlmgr.log; \
        find /root/.TinyTeX/texmf-var/web2c -name "*.log" -exec tail -n 50 {} +; \
        exit 1 \
    ) \
 && tlmgr path add


FROM tex-base AS paper-toolchain
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils \
 && rm -rf /var/lib/apt/lists/*
COPY paper/requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt


# the editable install keeps pointing at live sources when a
# bind mount overlays the directory at runtime.
FROM tex-base AS python-toolchain
WORKDIR /workspace/src
COPY src/requirements.common.in src/requirements.local.in ./
COPY src/tikzplotlib/ tikzplotlib/
RUN pip install --no-cache-dir -r requirements.local.in


# Dev overlays: dev tools + non-root user.
FROM paper-toolchain AS paper-dev
ARG USER_UID USER_GID
COPY docker/dev-user.sh /tmp/
RUN USER_UID=$USER_UID USER_GID=$USER_GID /tmp/dev-user.sh
USER dev


FROM python-toolchain AS python-dev
ARG USER_UID USER_GID
COPY docker/dev-user.sh /tmp/
RUN USER_UID=$USER_UID USER_GID=$USER_GID /tmp/dev-user.sh
USER dev