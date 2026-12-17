PY ?= python3
export PYTHONPATH := src:../packages/oeq-core/src

.PHONY: setup test reproduce-sample report dashboard check rerun-corrected-costs \
	extend-panel rerun-corrected-overlays rerun-corrected-okx rerun-corrected-postpub \
	rerun-corrected-baskets rerun-corrected-funding rerun-corrected-sweep \
	rerun-corrected-figures rerun-corrected-extensions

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
# The cache is not committed. extend-panel reads only public archives.
rerun-corrected-costs:
	$(PY) -m crypto_factors.rerun_corrected_costs

extend-panel:
	$(PY) -m crypto_factors.extend_panel

rerun-corrected-overlays:
	$(PY) -m crypto_factors.rerun_corrected_extensions overlays

rerun-corrected-okx:
	$(PY) -m crypto_factors.rerun_corrected_extensions okx

rerun-corrected-postpub:
	$(PY) -m crypto_factors.rerun_corrected_extensions postpub

rerun-corrected-baskets:
	$(PY) -m crypto_factors.rerun_corrected_extensions baskets

rerun-corrected-funding:
	$(PY) -m crypto_factors.rerun_corrected_extensions funding

rerun-corrected-sweep:
	$(PY) -m crypto_factors.rerun_corrected_extensions sweep

rerun-corrected-figures:
	$(PY) -m crypto_factors.rerun_corrected_extensions figures

rerun-corrected-extensions:
	$(PY) -m crypto_factors.rerun_corrected_extensions all
