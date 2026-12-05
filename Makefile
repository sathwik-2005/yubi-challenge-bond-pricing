run:
	docker build -t bondengine . && docker run --rm bondengine

local:
	PYTHONPATH=src python3 -m bondengine.cli data/sample.json

test:
	PYTHONPATH=src python3 -m pytest -q

parity:
	PYTHONPATH=src python3 scripts/parity_quantlib.py

bench:
	PYTHONPATH=src python3 scripts/benchmark.py
