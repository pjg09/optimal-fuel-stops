# Tool image for the OpenStreetMap extraction (ADR 0004, ADR 0023). Built by "make osm-extract".
# The base image and the osmium version come from the Makefile, like every other tool image.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG OSMIUM_VERSION
# osmium-tool is pinned because it shapes the output. curl only downloads the extract, whose MD5
# is checked, so it follows the Debian release.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ca-certificates curl "osmium-tool=${OSMIUM_VERSION}" \
    && rm -rf /var/lib/apt/lists/*
