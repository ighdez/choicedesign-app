#!/bin/sh
# Run every test, in independent groups at the same time (about a minute instead of several).
# With names, only those groups: scripts/test_all.sh mirror1 mirror2
groups=${*:-local form1 form2 page1 page2 steps1 steps2 downloads mirror1 mirror2 ngene pack}
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d)
# On a Mac, keep the computer awake until this script ends: going to sleep makes tests time out
command -v caffeinate >/dev/null && caffeinate -i -w $$ &
run() {
  name=$1; shift
  case " $groups " in *" $name "*) ;; *) return ;; esac
  .venv/bin/python -m pytest -q -p no:cacheprovider "$@" > "$logs/$name" 2>&1 || touch "$logs/failed"
}
run local tests/test_model.py tests/test_results.py tests/test_files.py tests/test_vendor.py tests/test_i18n.py tests/test_publish.py tests/test_about.py & tests="$tests $!"
run form1 tests/test_form.py -k "problem or by_hand or html or condition or options" & tests="$tests $!"
run form2 tests/test_form.py -k "not (problem or by_hand or html or condition or options)" & tests="$tests $!"
run page1 tests/test_page.py -k "stop_keeps or failed" & tests="$tests $!"
run page2 tests/test_page.py -k "not stop_keeps and not failed" & tests="$tests $!"
run steps1 tests/test_steps.py -k "nothing" & tests="$tests $!"
run steps2 tests/test_steps.py -k "not nothing" & tests="$tests $!"
run downloads tests/test_downloads.py & tests="$tests $!"
run mirror1 tests/test_mirror.py -k "swap or rsc" & tests="$tests $!"
run mirror2 tests/test_mirror.py -k "not (swap or rsc)" & tests="$tests $!"
run ngene tests/test_ngene.py tests/test_hostile.py & tests="$tests $!"
run pack tests/test_pack.py & tests="$tests $!"
wait $tests
for name in $groups; do
  echo "== $name"
  tail -n 60 "$logs/$name" || touch "$logs/failed"   # no results: there is no such group
done
[ ! -e "$logs/failed" ]
