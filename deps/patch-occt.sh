#!/bin/bash
# Apply nanocct's own patches to the OCCT sources in deps/occt-src (branch patch-eval): every deps/occt-patches/*.patch,
# in the order of their names, each fixing an OCCT defect found with build123d (most are shown by its tests,
# tests/test_occt_defects.py and tests/test_direct_api/test_shape.py there); deps/occt-patches/PATCHES.md describes them.
# Called by deps/fetch-occt-src.sh.
#
# The patch set is stamped into the checkout's .git (the hash of the patches' contents): a tree patched with the same
# set is left as it is, one patched with another set stops the script, so that an old tree cannot pass for the new
# patches. The patches are under OCCT's licence (LGPL-2.1-only WITH OCCT-exception-1.0).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/occt-src"
PATCHES="$HERE/occt-patches"
STAMP="$SRC/.git/nanocct-patches"            # inside .git: not part of the sources

test -f "$SRC/CMakeLists.txt" || { echo "no OCCT sources in $SRC -- run deps/fetch-occt-src.sh" >&2; exit 1; }
shopt -s nullglob
list=("$PATCHES"/*.patch)
[ "${#list[@]}" -gt 0 ] || { echo "no patches in $PATCHES" >&2; exit 1; }
# The manylinux container and Git Bash have sha256sum but no shasum; on macOS it can be the other way round
if command -v sha256sum > /dev/null; then sha=(sha256sum); else sha=(shasum -a 256); fi
want="$(cat "${list[@]}" | "${sha[@]}" | cut -d' ' -f1)"

if [ -f "$STAMP" ]; then
    have="$(cat "$STAMP")"
    [ "$have" = "$want" ] || { echo "$SRC is patched with another patch set ($have) -- move it aside" >&2; exit 1; }
    echo "OCCT sources already patched (${#list[@]} patches)"
    exit 0
fi
[ -z "$(git -C "$SRC" status --porcelain)" ] || { echo "$SRC is modified but not stamped: a run was cut short; move it aside" >&2; exit 1; }

for patch in "${list[@]}"; do
    git -C "$SRC" apply --whitespace=nowarn "$patch" || { echo "failed: $(basename "$patch")" >&2; exit 1; }
    echo "applied $(basename "$patch")"
done
echo "$want" > "$STAMP"
echo "${#list[@]} patches applied to $SRC"
