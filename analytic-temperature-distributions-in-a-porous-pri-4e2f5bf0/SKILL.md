---
name: porous-prism-temperature-analytic
description: Evaluate the exact M_n-function series solution for the solid and fluid temperature ratios in a porous prism on a 21x21 (y,z) grid and write the CSV.
---

# Analytic Temperature Distributions in a Porous Prism

## Workflow

### 1. The basis functions
- `M0(a) = sum_k a^k/(k!)^2 = J0(2i sqrt(a))`.
- `Mn(a) = d^n M0/da^n = sum_j a^j/(j! (j+n)!)` — derived term by term from
  the power series, no numerical differentiation needed.

### 2. Collapse the double series
- `S(y,z) = sum_{n>=0} y^n Mn(yz) = sum_m (y^m/m!) E_m(z)` with
  `E_m(z) = sum_{j<=m} z^j/j!`.
- Accumulate `E_m` and `y^m/m!` in the same loop, advancing
  `z^m/m!` by one multiply-divide step each iteration.

### 3. Temperature ratios
- `Ts/T0 = 1 - exp(-y-z) S(y,z)`.
- `Tg/T0 = 1 - exp(-y-z) (S(y,z) - M0(yz))`.

### 4. Grid and output
- `y, z = 0, 0.5, ..., 10` (441 rows), header `y,z,Ts_T0,Tg_T0`.

## Validation

- `Ts(0,0) = 0`, `Tg(0,0) = 1`, `Tg(0,z) = 1` for every z (fluid enters at T0).
- `Ts(0,z) = 1 - exp(-z)`: the inlet solid warms purely in time.
- `Ts + Tg = 1` at every grid point (the two series differ by exactly the n=0
  term).
- Series truncation stops when a term is below `1e-18` relative; 400 terms cap.
- Row count is 442 lines including the header.

## Failure modes

- **Overflow near y=z=10**: `M0(100)` is about 4e7; keep the `exp(-y-z)`
  factor outside the sum rather than dividing terms individually.
- **Numerical derivative noise**: computing `Mn` by finite differences of `M0`
  destroys the tail; use the closed coefficient form instead.
- **Off-by-one in the fluid series**: `Tg` starts at `n=1`, which is exactly
  `S - M0(yz)`; forgetting the subtraction gives `Tg = Ts`.
- **Truncating too early**: the term count must exceed `max(y,z)` noticeably;
  a fixed 30 terms is not enough at y=z=10.
