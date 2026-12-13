---
name: bethe-lattice-bond-percolation
description: Compute exact Bethe-lattice bond-percolation quantities for coordination z=5 — threshold, accessible and backbone fractions, conductivity factor, and the isolated-cluster size distribution.
---

# Bethe Lattice Bond Percolation (z = 5)

## Workflow

### 1. Threshold
- `phi_c = 1/(z-1) = 0.25`; write it as plain text.

### 2. Fixed point and fractions
- For `phi > phi_c` solve `phi* = phi (1-phi*)^(z-2)` on `[0, phi)` by
  Brent's method; below threshold set `phi* = phi`.
- `phi_A = phi (1 - (phi*/phi)^((2z-2)/(z-2)))`.
- `phi_B = 2 phi - phi_A - 2 sqrt(phi (phi - phi_A))`.
- `phi_E = 1.522 (z-1)^3/(z-2)^2 (phi - phi_c)^2`.
- Below threshold all three are exactly zero.

### 3. Cluster distribution
- `f(n) = 2(z-1) ((n+1)(z-1)-1)! / ((n-1)! ((n+1)(z-1)-n+1)!) phi^n (1-phi)^((z-2)n+2)`
  with integer factorials, `n = 1..20`, `phi = 0.3`.

## Validation

- `phi_c = 0.25` exactly.
- `phi_A` and `phi_B` vanish at `0.1` and `0.2`, and both increase with `phi`.
- `0 < phi_B < phi_A` at every supercritical point.
- `f(n)` is positive and decreasing over `n = 1..20` at `phi = 0.3`.
- CSV headers match the contract exactly.

## Failure modes

- **Root finder reports no sign change**: the statement's printed relation
  `phi*(1-phi*)^z = phi(1-phi)^(z-2)` has no solution for `z = 5` (its left
  side peaks at 0.0669 while the right side is 0.1029 at `phi = 0.3`); use the
  standard Flory–Stockmayer fixed point `phi* = phi(1-phi*)^(z-2)` that the
  closed forms are built on.
- **Backbone above accessible fraction**: the square-root term was dropped or
  `phi_A` was recomputed from the wrong branch.
- **Factorials overflow**: use `math.factorial` on integers before converting
  to float.
- **Files land outside `/app/outputs`**: the script falls back to `./outputs`;
  check the printed path.
