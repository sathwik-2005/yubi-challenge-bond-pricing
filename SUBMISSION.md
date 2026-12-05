# Submission: Problem 1, High-Precision Bond Pricing Engine

* **Candidate Name:** Sathwik Yeturu
* **Institution \& Roll Identifier:** VIT Vellore | 23BCE0229
* **GitHub Repository Link:** https://github.com/sathwik-2005/yubi-challenge-bond-pricing
* **Target Commit Hash:** the frozen SHA sent to the campus coordinator

## 1\. Problem Definition

Turn bond term sheets and market data into prices and risk numbers that are reproducible, follow market conventions exactly, and fail loudly on bad input.

## 2\. Solution Approach with Use Case

1. A user supplies a JSON file: settlement date, zero curve, bonds with clean prices, optional price/quantity observations.
2. The engine builds each schedule, computes accrued interest and solves yield.
3. It reports duration, convexity, DV01, curve price and Z-spread, plus demand elasticity.
4. Invalid bonds are listed with a reason; the batch continues.

**Trade-off:** `Decimal` at 28 digits instead of floats. It is slower, but gives decimal-exact cash flows and identical output across runs.

## 3\. User Interface

Command line, JSON in and JSON out, so it can be scripted and diffed.

## 4\. Architecture and Technical Approach

Dirty price = Σ CF\_i × (1 + y/f)^-(w+i), where w is the fraction of a coupon period to the next payment. Clean = dirty − accrued. Curve price = Σ CF\_i × exp(−(z(t\_i)+s) t\_i).

* Immutable dataclasses; pure functions with no shared state.
* Schedules roll backward from maturity, offsetting from maturity each time to avoid date drift.
* One fractional power per pricing, then one multiplication per later cash flow.
* Yield: Newton with a maintained bracket and bisection fallback.
* Curve: linear in rate × time (piecewise-flat forwards), flat extrapolation of zero rates.
* Z-spread: 60-step bisection.
* Elasticity: slope of ln(quantity) on ln(price), assuming constant elasticity. It is descriptive and does not correct for price and demand being jointly determined.

## 5\. Invariants and Edge Conditions

Tested invariants: price/yield round trip (error < 1e-12); price falls and is convex in yield; duration and convexity match finite differences; 0 ≤ accrued ≤ next coupon; identical output on repeated runs.

Edge cases: February and month-end dates, leap years, short stubs, zero coupon, distressed and negative yields, settlement outside the bond's life, NaN or non-positive inputs, unidentifiable elasticity.

Concurrency: the engine is single-threaded and holds no mutable state.

## 6\. Benchmarks

Python 3.13, 2-vCPU Intel Xeon cloud container, single thread, 10-year semi-annual bond issued March 2024, settlement December 2026.

|Operation|p50|p99|Per second|
|-|-|-|-|
|Value from yield|0.11 ms|0.15 ms|\~8,700|
|Yield from price|0.27 ms|0.37 ms|\~3,600|
|Curve price|0.16 ms|0.22 ms|\~6,000|
|Z-spread|9.9 ms|14.8 ms|\~100|

**QuantLib 1.44 parity** (yield to dirty price, random regular schedules): ACT/ACT ICMA, 500 bonds, max difference 5.1e-13. 30/360 US, 497 bonds, max 4.8e-13. The other 3 have February month-end coupon dates and differ by up to 0.037 per 100: QuantLib applies the February day-count rule to each discount period, while this engine treats each regular period as exactly one. Parity does not cover stubs or the other four day counts.

## 7\. Trade-offs and Scalability Limits

* Schedules are rebuilt on every call: simple and stateless, but repeated work.
* Z-spread is the bottleneck (60 full repricings). Next step: cache cash flows once per solve and use Newton.
* At 10× scale: shard bonds across processes, since they are independent; cache schedules by term sheet; for screening workloads, add a vectorised float path checked against the Decimal path.
* Not supported: callable, amortising or floating bonds, long or back stubs, ex-dividend periods.

## 8\. AI Assistance Audit Log

**Tool:** Claude (Anthropic) generated the initial code, tests, benchmarks and the draft of this write-up.

**Flaw found:** the AI's first QuantLib comparison built schedules with the end-of-month flag off, while the engine applies the month-end rule. A bond maturing 28 February therefore had different coupon dates in the two systems, showing accrued differences of about 0.01. Diagnosis: printing the mismatched cases showed they involved February dates. Fix: set QuantLib's flag from the maturity date. The remaining differences are the discounting convention described in section 6, reported rather than hidden.

