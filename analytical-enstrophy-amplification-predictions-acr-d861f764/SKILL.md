---
name: shock-enstrophy-amplification
description: Compute enstrophy and solenoidal dissipation amplification ratios across a normal shock for a grid of upstream Mach numbers and velocity-temperature correlations, using Rankine-Hugoniot relations and the explicit scaling formulas.
---

# Enstrophy Amplification Across a Normal Shock

## Workflow

### 1. Rankine-Hugoniot means (gamma = 1.4)
- `u2/u1 = (2 + (g-1) M1^2)/((g+1) M1^2)`.
- `T2/T1 = [(2g M1^2 - (g-1))((g-1) M1^2 + 2)]/((g+1)^2 M1^2)`.

### 2. Mach-dependent correction
- `b' = (1/4) * 0.5 * (1 + exp(1 - M1))`.

### 3. Amplification ratios
- `enstrophy_ratio = (u1/u2)^(1.55 (1 + b' A_uT))`.
- `epsilon_s_ratio = (T2/T1)^0.76 * (u1/u2)^(1.55 (1 + b' A_uT) - 1)`.

### 4. Grid and output
- `M1` in 12 values from 1.1 to 5.0, `A_uT` in 6 values including -0.58;
  72 rows, header `M1,A_uT,enstrophy_ratio,epsilon_s_ratio`.

## Validation

- At `M1 -> 1` the ratios approach 1: `u2/u1 -> 1` and `T2/T1 -> 1`.
- Ratios decrease with `M1` for fixed `A_uT` and increase with `A_uT` for
  fixed `M1`.
- `epsilon_s_ratio < enstrophy_ratio` at every grid point, since the
  temperature factor is below one while the velocity exponent is smaller by 1.
- Row count is 73 lines including the header.

## Failure modes

- **Ratios inverted**: the exponent applies to `u1/u2`, not `u2/u1`.
- **Wrong temperature ratio**: using `T2/T1 = (u2/u1)^2` from Bernoulli instead
  of the Rankine-Hugoniot energy relation.
- **`exp(1-M1)` typo**: it is `exp(1 - M1)`, not `exp(1) - M1`.
- **Missing negative correlation case**: `A_uT = -0.58` must be included, which
  makes the exponent smaller than the base value.
