#!/usr/bin/env bash
# Alle tests van Harvey draaien met een nep-MT5 (geen echte MT5/Telegram nodig). Elke test in een lege tijdelijke map.
# Gebruik:  bash tests/run_all.sh        (Linux/macOS/Git Bash; Python 3.10+, pandas, numpy)
cd "$(dirname "$0")"; HERE=$(pwd); MOCK="$HERE/mock_mt5"; fail=0
for t in test_copier_be.py test_geen_be.py test_vip.py test_dagstop.py test_cmd.py test_instance.py test_listen.py test_beide.py test_status_beide.py test_een_proces.py test_tips.py test_tijdmachine.py test_run_groepen.py test_zelf.py test_schaduw.py test_kluis.py test_dag.py test_vijf.py test_handboek.py test_lab.py test_fase2.py test_fase3.py; do
  W=$(mktemp -d); ( cd "$W" && python3 "$HERE/$t" "$MOCK" > out.txt 2>&1 ); rc=$?
  ok=$(grep -c '\[OK\]\|^  \[OK' "$W/out.txt"); bad=$(grep -c 'FOUT' "$W/out.txt")
  printf "%-20s exit=%s OK=%s FOUT=%s\n" "$t" "$rc" "$ok" "$bad"; [ $rc -ne 0 ] && { cat "$W/out.txt"; fail=1; }; rm -rf "$W"
done
exit $fail
