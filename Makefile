.PHONY: install lint test benchmark-data yahoo-data evaluate evaluate-yahoo demo demo-yahoo run
install:
	pip install -e ".[dev,ui]"
lint:
	black --check src tests scripts streamlit_app
	pylint src scripts streamlit_app
	bandit -q -r src scripts
test:
	pytest --cov --cov-report=term --cov-fail-under=80
benchmark-data:
	python3 scripts/fetch_benchmark_data.py
yahoo-data:
	python3 scripts/fetch_yahoo_data.py
evaluate-yahoo: yahoo-data
	python3 -m communitylens.evaluation.forecast_eval data/yahoo.parquet --output results/forecast_eval_yahoo.json
	python3 scripts/diagnose_qlike.py data/yahoo.parquet
evaluate: benchmark-data
	python3 -m communitylens.evaluation.forecast_eval data/benchmark_dow30.parquet
	python3 -m communitylens.evaluation.injection_eval
demo: benchmark-data
	python3 scripts/build_demo_data.py
demo-yahoo: yahoo-data
	python3 -m communitylens.jobs.daily --prices-file data/yahoo.parquet
	mkdir -p data/runtime/serving
	cp results/forecast_eval_yahoo.json data/runtime/serving/metrics.json
run:
	CL_STATIC_DIR=frontend uvicorn --factory communitylens.api.main:build_app --port 8000
