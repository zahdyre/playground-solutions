---
name: forced-stuart-landau-multivalued-response
description: Compute the multivalued region and resonance curve of the forced Stuart-Landau amplitude equation for Landau constant c=-3, including the critical frequency, critical forcing and per-frequency turning points.
---

# Forced Stuart-Landau: Multivalued Region and Resonance Curve

## Workflow

### 1. Amplitude relation
- `g(x; c, w) = x[(1+x)^2 + (w + c x)^2] = A x^3 + B x^2 + C x`
  with `A = 1 + c^2`, `B = 2 + 2 c w`, `C = 1 + w^2`.
- Forcing enters as `F^2 = g(x)`.

### 2. Turning points
- `g'(x) = 3A x^2 + 2B x + C = 0` gives
  `x± = (-B ± sqrt(B^2 - 3AC))/(3A)`.
- Multivalued region: `B^2 > 3AC`.

### 3. Critical values
- Solve `B^2 = 3AC` for `w`: with `c = -3` this is `6w^2 - 24w - 26 = 0`,
  positive root `w_crit = 4.88675`.
- At criticality `x* = -B/(3A) = 0.91068` and `F_crit = sqrt(A x*^3) = 2.74822`
  (the `B` and `C` terms cancel exactly at the double root).

### 4. Per-frequency bounds
- `F_min = sqrt(g(x_+))`, `F_max = sqrt(g(x_-))` at each sampled `w > w_crit`.

### 5. Resonance curve
- At resonance `w = -c x = 3x` and `F^2 = x(1+x)^2`, so `F = (1+x) sqrt(x)`.
- Invert with Brent's method on `x` for a sweep of `F`.

## Validation

- `x_+ > x_- > 0` for every sampled frequency.
- `F_min < F_max`, and the band width grows with `w` away from criticality.
- At `w → w_crit` the two turning points merge and `F_min → F_max → F_crit`.
- Resonance points satisfy `w_res = 3 x_res` exactly.

## Failure modes

- **Negative turning point**: the sign of `c` in `(w + c x)` was flipped;
  with `c = -3` the correct branch gives `x* > 0` only for `w > 1/3`.
- **Wrong critical frequency**: taking the negative root of the discriminant
  equation instead of the positive one.
- **F_crit from a full evaluation at x***: the `B` and `C` terms cancel only
  up to rounding; use `A x*^3` or guard with `abs`.
- **Resonance curve inverted**: `x` must be solved from `F`, not the reverse.
