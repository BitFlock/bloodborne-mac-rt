#!/usr/bin/env bash
# Clones bloodborne-runtime at the commit bloodborne-mac v0.10.3 ships, applies the patches in
# patches/ and builds it into runtime/out/. The first build also builds runtime/deps/ (about an hour
# on smaller Macs, minutes on an M5 Max). Needs Xcode's command line tools and:
#   brew install bash pkgconf glslang nasm cmake ninja spirv-tools clang-format
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
RUNTIME_COMMIT=c61d264e0e7032cd095adca56985223af973410e  # bloodborne-mac v0.10.3
PATCHES=$PWD/patches
if [[ ! -d runtime/.git ]]; then
    git clone --recursive https://github.com/bloodborne-native/bloodborne-runtime.git runtime
fi
cd runtime
if [[ $(git rev-parse HEAD) != "$RUNTIME_COMMIT" ]]; then
    if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
        echo "runtime/ has local changes and is not at $RUNTIME_COMMIT: move it away first." >&2; exit 1
    fi
    git checkout -q "$RUNTIME_COMMIT"
    git submodule update --init --recursive
fi
# Every patch in patches/, in order. The ones applied are listed in runtime/.git/bb-mac-rt-patches,
# so running this again applies only new ones.
APPLIED=$(git rev-parse --git-dir)/bb-mac-rt-patches
for PATCH in "$PATCHES"/[0-9][0-9][0-9][0-9]-*.patch; do
    NAME=$(basename "$PATCH")
    if grep -qxF "$NAME" "$APPLIED" 2>/dev/null; then
        echo "already applied $NAME"
    elif git apply --check "$PATCH" 2>/dev/null; then
        git apply "$PATCH" && echo "$NAME" >> "$APPLIED" && echo "applied $NAME"
    elif git apply --reverse --check "$PATCH" 2>/dev/null; then
        echo "$NAME" >> "$APPLIED" && echo "already applied $NAME"
    else
        echo "cannot apply $NAME (runtime/ has other changes?)" >&2; exit 1
    fi
done
for bash in /opt/homebrew/bin/bash /usr/local/bin/bash bash; do
    if command -v "$bash" >/dev/null; then exec "$bash" build.sh "$@"; fi
done
