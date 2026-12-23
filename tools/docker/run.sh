#!/usr/bin/env bash
# Run from the repository root. No host build products, sockets or devices.
set -euo pipefail
base=${1:-ubuntu:24.04}
image=blood-raylib:${base%:*}
docker build --build-arg BASE="$base" -t "$image" tools/docker
tar --exclude=__pycache__ -cf - Makefile *.blood *.json *.md package.lock RAYLIB-LICENSE native tools examples |
    docker run --init --rm -i -e LP_NUM_THREADS=2 --shm-size=512m "$image" sh -ec 'tar xf -; exec sh tools/docker/verify.sh'
