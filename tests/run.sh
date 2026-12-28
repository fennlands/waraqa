#!/bin/sh
# Every test, offline, with sample feeds: sh tests/run.sh
set -e
cd "$(dirname "$0")/.."
T=$(mktemp -d)
python3 tests/make_fixtures.py "$T/fixtures" >/dev/null
for t in arabic names choosing in_brief repeats settings schedule first_visit issues same_name login early collect readeck shortlist pages order update start trouble launch shares refused introduce left home_order topics junk; do
  python3 "tests/test_$t.py" "$T/$t" >"$T/log" 2>&1 && echo "ok    $t" || { cat "$T/log"; echo "FAIL  $t"; exit 1; }
done
python3 tests/test_reprint.py "$T/fixtures" >"$T/log" 2>&1 && echo "ok    reprint" || { cat "$T/log"; echo "FAIL  reprint"; exit 1; }
python3 tests/check_epub.py "$T"/fixtures/data-reprint/editions/*.epub
rm -rf "$T"
