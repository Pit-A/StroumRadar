# Methodology

Status: MVP with **placeholder parameters**. The open decisions are listed in
[decisions.md](decisions.md) — settle them before publishing numbers.

## 1. Per-country generation-mix intensity

For control area A and hour t:

```
intensity(A, t) = Σ_fuel gen(A, fuel, t) × EF(fuel) / Σ_fuel gen(A, fuel, t)
```

EF = lifecycle emission factors, `config/emission_factors.json` (gCO2eq/kWh).

Placeholder EF source: IPCC AR5 (2014) WGIII Annex III Table A.III.2 medians —
coal 820, gas 490, biomass 230, solar PV 48, hydro 24, nuclear 12, wind onshore 11.
Approximations: lignite 1000, oil 650, peat 900, waste 300, geothermal 38,
wind offshore 12, other 500.
**Open decision:** confirm the source (IPCC vs electricityMap's open methodology
vs national factors) — they differ materially.

## 2. Luxembourg blended intensity (the headline number)

```
blended(LU, t) = [ gen(LU,t) × intensity(LU,t) + Σ_src import(src→LU,t) × intensity(src,t) ]
                 / [ gen(LU,t) + Σ_src import(src→LU,t) ]
```

- imports: physical cross-border flows (ENTSO-E `A11`), DE/FR/BE → LU.
- MVP simplifications (**open decisions**):
  - gross imports; exports (e.g. Vianden generating at peak) are not netted out
  - Vianden pumped storage (psrType `B10`) counts with the hydro factor (24)
    when generating; alternative: attribute the pumping mix to it
  - hours with a missing component are kept and flagged `partial`
    (flags: `no-domestic-data`, `no-DE-data`, `no-flow-data`, …)
- Honest uncertainty: **±20–30 %** (project notes §3). "Real-time" = recent
  estimate; 15-min data can arrive hours late.

## 3. Price

DE-LU day-ahead price (ENTSO-E `A44`), EUR/MWh. One bidding zone → one price for
Luxembourg; **price ≠ mix** (project notes §2). The map also collects FR/BE/NL
bidding-zone prices for comparison.

**Market coupling (verified against real data 2026-12-22):** FR/BE/NL/DE-LU belong
to the same coupled region — when interconnectors are unconstrained, their
day-ahead prices are *identical* (observed: all four equal in 57 of 282 shared
quarter-hours; clearly distinct otherwise, e.g. DE-LU 160.00 vs FR 51.25 €/MWh).
Identical prices on the map are therefore correct behavior, not a data bug.

## 4. Traffic-light verdict (placeholder thresholds, `config/thresholds.json`)

- cleanliness: clean ≤ 100, moderate ≤ 300, else dirty (gCO2eq/kWh).
  *Open decision:* anchor (the NZZ uses EU taxonomy boundaries).
- price level: cheap/expensive = below/above the p33/p67 percentiles of the
  trailing DE-LU day-ahead distribution (needs ≥ 30 days of history), else
  fallback bands 60/120 EUR/MWh. *Open decision:* percentile window & bands.

## 5. Best hours

Next 24 h day-ahead prices at or below the cheap threshold, max 6 shown.
Forward prices exist day-ahead; intensity forecasts are out of scope for the MVP.

## 6. Validation plan

Cross-check blended intensity against electricityMap's free historical dataset
(GitHub) for overlapping hours; define an acceptable deviation before trusting
outputs. Also cross-check DE generation against SMARD.
