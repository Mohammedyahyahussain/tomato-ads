#!/usr/bin/env bash
# Rebuild everything from data/parquet: warehouse + tests, 15 answers, analyses, docs, report, eval.
set -e
cd "$(dirname "$0")/.."
python build.py
python analysis/run_questions.py > /dev/null
python analysis/incrementality.py > /dev/null
python analysis/root_cause.py > /dev/null
python analysis/segments_and_alerts.py > /dev/null
python eval/run_eval.py
python scripts/make_docs.py
python scripts/make_report.py
echo "All done."
