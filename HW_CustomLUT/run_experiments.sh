#!/bin/bash
# Redact every benchmark with the three variants, then check each one.
# Writes Redacted/*.bench, keys/*.key.json (bitstream kept separately) and results.csv.
set -e
cd "$(dirname "$0")"
rm -f results.csv
mkdir -p Redacted keys

for c in s27 c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c7552; do
  for v in traditional lutmux lutlut; do
    python3 lut_obf.py --in benchmarks/$c.bench --out Redacted/${c}_$v.bench \
        --key-out keys/${c}_$v.key.json --seed 7 --variant $v
    python3 tests/check.py --golden benchmarks/$c.bench --redacted Redacted/${c}_$v.bench \
        --key keys/${c}_$v.key.json --csv results.csv | tail -1
  done
done
echo "done -> results.csv"
