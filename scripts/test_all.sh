#!/bin/sh
# Run every test, in independent groups at the same time (about a minute instead of several).
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d)
# On a Mac, keep the computer awake until this script ends: going to sleep makes tests time out
command -v caffeinate >/dev/null && caffeinate -i -w $$ &
run() { name=$1; shift; .venv/bin/python -m pytest -q -p no:cacheprovider "$@" > "$logs/$name" 2>&1 || touch "$logs/failed"; }
run local tests/test_model.py tests/test_vendor.py tests/test_i18n.py & tests="$tests $!"
run form tests/test_form.py & tests="$tests $!"
run page tests/test_page.py & tests="$tests $!"
run mirror1 tests/test_mirror.py -k "swap or rsc" & tests="$tests $!"
run mirror2 tests/test_mirror.py -k federov & tests="$tests $!"
wait $tests
for name in local form page mirror1 mirror2; do echo "== $name"; tail -n 25 "$logs/$name"; done
[ ! -e "$logs/failed" ]
