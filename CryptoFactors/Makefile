PY ?= python3
export PYTHONPATH := src:../packages/oeq-core/src

.PHONY: setup test reproduce-sample report dashboard check rerun-corrected-costs

setup:
	$(PY) -m pip install -e ".[dev]"

test:
	$(PY) -m pytest -q

reproduce-sample:
	$(PY) -m crypto_factors.cli reproduce-sample

report:
	$(PY) src/crypto_factors/report_postpub.py && $(PY) src/crypto_factors/make_charts_postpub.py

dashboard:
	$(PY) src/crypto_factors/live_monitor.py

check: test reproduce-sample

# Rebuild reports/corrected_cost/*.csv from the gitignored panel cache.
# The cache is a snapshot of the private dataset and is not committed.
rerun-corrected-costs:
	$(PY) -m crypto_factors.rerun_corrected_costs
