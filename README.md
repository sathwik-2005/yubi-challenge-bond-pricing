# Deterministic Bond Pricing Engine

Yubi Engineering Campus Challenge, Problem 1: High-Precision Bond Pricing Engine.

## Run (one command)

```sh
make run
```

Builds the image, runs the tests, prices `data/sample.json` and prints benchmarks.
Without Docker (Python 3.13): `make local`. The engine itself has no third-party dependencies.

## What it does

- Day counts: 30/360 (US), 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA
- Schedules: annual to monthly, end-of-month rule, short front stub, following / modified following with supplied holidays
- Price <-> yield, accrued interest, Macaulay and modified duration, convexity, DV01
- Zero-curve pricing and Z-spread
- Price elasticity of demand (log-log least squares, with standard error and R²)

## Execution flow

```
JSON portfolio -> cli.py -> schedule.py -> daycount.py -> pricing.py (yield, risk)
                                                       -> market.py  (curve, Z-spread, elasticity)
```

Price your own file: `PYTHONPATH=src python3 -m bondengine.cli path/to/portfolio.json`
(same shape as `data/sample.json`; a bad bond is listed under `errors` and the rest still price).

## Verification

- `make test`: unit, edge-case and invariant tests (needs `pip install -r requirements-dev.txt`)
- `make parity`: cross-check against QuantLib (needs `pip install -r requirements-parity.txt`)
- `make bench`: latency and throughput

## Not supported

Callable/puttable, amortising and floating-rate bonds, long or back stubs, ex-dividend periods,
built-in holiday calendars.
