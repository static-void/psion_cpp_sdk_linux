#!/bin/sh
set -eu

sources=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
if [ "$#" -gt 1 ]; then
    echo "Usage: $0 [installation-directory]" >&2
    exit 2
fi
destination=$(CDPATH='' cd -- "${1:-"$sources/.."}" && pwd -P)
rm -rf -- "$destination/.epoc-build" "$destination/epoc_cpp_sdk" \
    "$destination/gcc-3.0-psion-98r2-9" "$destination/start_epoc_sdk.sh"
