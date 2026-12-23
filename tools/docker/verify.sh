#!/bin/sh
set -eu
. /etc/os-release
echo "$PRETTY_NAME"
clang --version | head -1
cc --version | head -1
ldd --version | head -1
ld --version | head -1
python3 --version
blood --version
sha256sum package.blood raw.blood raymath.blood raymath_tests.blood api.json abi_tests.blood COVERAGE.md package.lock > /tmp/baseline
pulseaudio --start --exit-idle-time=-1
pactl load-module module-null-sink sink_name=ci
pactl set-default-sink ci
xvfb-run -a -s '-screen 0 1600x1000x24' make verify gallery-verify
sha256sum -c /tmp/baseline
