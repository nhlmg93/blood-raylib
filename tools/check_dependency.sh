#!/bin/sh
# Exercise Blood's stricter external FFI path using a disposable local tag.
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir "$d/raylib"
cp -r native *.blood package.lock tools examples RAYLIB-LICENSE "$d/raylib/"
cd "$d/raylib"
git init -q
git add .
git -c user.name=Test -c user.email=test@example.com commit -qm 'Local dependency fixture'
git tag v0.1.0
cd "$d"
blood new app
cp raylib/tools/consumer/main.blood app/main.blood
cd app
blood pkg add "file://$d/raylib" --tag v0.1.0 --name raylib --allow-ffi
blood run
