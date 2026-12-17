#!/bin/sh
# Fetches the results of the study, i.e., the runs that the paper reports, into results/ as a clone of the
# results repository (https://github.com/DanielLangr/ptstate-study-results, about 1.1 GB).
#
# Usage: tools/fetch-results.sh [TAG]
#
# TAG selects a tagged state of the results (the same tag as in this repository); without it, the newest
# state is fetched. PTSTATE_RESULTS_URL names another location of the results repository (e.g., a local
# clone). results/ must be absent or empty: it holds either the fetched results or one's own runs, never both
# (analysis/make.sh uses the newest complete run of every experiment that it finds there).

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
url=${PTSTATE_RESULTS_URL:-https://github.com/DanielLangr/ptstate-study-results.git}
dest="$root/results"

if [ -d "$dest" ] && [ -n "$(ls -A "$dest")" ]; then
    echo "error: $dest is not empty; move one's own runs elsewhere first" >&2
    exit 1
fi
[ ! -d "$dest" ] || rmdir "$dest"

if [ $# -gt 0 ]; then
    git clone --depth 1 --branch "$1" "$url" "$dest"
else
    git clone --depth 1 "$url" "$dest"
fi
