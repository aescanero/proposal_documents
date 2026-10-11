#!/usr/bin/env bash
# Rebuilds every deck in talks/ and talks/es/ from talks/src/{en,es}/NN.body.html.
# usage: talks/tools/build-all.sh [NN ...]   (no argument: all decks listed in decks.tsv)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
talks="$(dirname "$here")"
built=0
while IFS=$'\t' read -r nn file accent soft title_en title_es; do
  [[ -z "$nn" || "$nn" == \#* ]] && continue
  if [[ $# -gt 0 && ! " $* " == *" $nn "* ]]; then continue; fi
  python3 "$here/build.py" "$talks/src/en/$nn.body.html" "$talks/$file.html" "$title_en" "$accent" "$soft" en
  python3 "$here/build.py" "$talks/src/es/$nn.body.html" "$talks/es/$file.html" "$title_es" "$accent" "$soft" es
  echo "built $file (en, es)"
  built=$((built + 1))
done < "$here/decks.tsv"
# A build that built nothing reports success and proves nothing.
[[ $built -gt 0 ]] || { echo "no deck matched: $*" >&2; exit 1; }
