.PHONY: all data analysis charts dashboard findings test clean

PY ?= python3

all: data analysis charts findings dashboard

data:
	$(PY) -m src.load

analysis:
	$(PY) -m src.build

charts:
	$(PY) -m src.charts

findings:
	$(PY) -m src.narrate

dashboard:
	$(PY) -m src.dashboard

test:
	$(PY) -m pytest

clean:
	rm -rf data/staged data/analytics.duckdb reports/figures/*.png reports/tables/*.csv
