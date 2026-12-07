#!/bin/bash
# Reproduce MERO on the available ISCAS-85 benchmarks.
# Main sweep: generate a MERO test set per circuit, measure trigger/Trojan
# coverage, and compare to a random test set of the same length -> results.csv
# N-sweep: show coverage rising with the N-detect target -> results_Nsweep.csv
set -e
cd "$(dirname "$0")"
rm -f results.csv results_Nsweep.csv
mkdir -p mero_tests

BENCHES="c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c7552"

# --- main sweep (uniform parameters; N=100 is in MERO's saturation regime) ---
for c in $BENCHES; do
  python3 mero.py --in benchmarks/$c.bench --N 100 --theta 0.2 \
      --random-pool 2000 --prob-vectors 50000 --seed 7 \
      --out mero_tests/$c.txt >/dev/null
  python3 trojan_eval.py --in benchmarks/$c.bench --N 100 --theta 0.2 \
      --random-pool 2000 --prob-vectors 50000 --trojans 1000 \
      --trigger-size 4 --seed 7 --csv results.csv --label $c
done

# --- N-sweep: paper reports coverage grows with N (saturates ~200) ---
for c in c432 c880; do
  for n in 1 10 50 100; do
    python3 trojan_eval.py --in benchmarks/$c.bench --N $n --theta 0.2 \
        --random-pool 2000 --prob-vectors 50000 --trojans 1000 \
        --trigger-size 4 --seed 7 --csv results_Nsweep.csv --label ${c}_N${n}
  done
done

echo "done -> results.csv, results_Nsweep.csv"
