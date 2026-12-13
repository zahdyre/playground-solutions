---
name: three-band-electron-phonon-coupling
description: Compute the three-band electron-phonon coupling lambda_i and the reduced scale Q_i for a common-chemical-potential three-parabolic-band model, scan a dense x grid, and report the maxima of Q_i with the reporting-coordinate carrier density.
---

# Three-Band Electron-Phonon Coupling and Q_i

## Workflow

### 1. Fix the conventions
- Masses `m1=1.8 me`, `m2=3.5 me`, `m3=6.0 me`; `a_B = 0.58e-6 cm`.
- `x = pi p_F1 a_B / hbar`, so `p_F1 = x hbar/(pi a_B)` and
  `mu(x) = p_F1^2/(2 m1)`.
- Band bottoms: `E2 = mu(6.1)`, `E3 = mu(20.0)`; a band with
  `2 m_i (mu - E_i) <= 0` is inactive and contributes exactly zero.

### 2. Thomas-Fermi screening
- `q_TF,i^2 = (4 e^2/(pi kappa_bar hbar^3)) * sum_{j<=i} m_j p_Fj`
  with `kappa_bar = a_B m1 e^2 / hbar^2`.
- Curve 1 uses band 1 only, curve 2 uses 1+2, curve 3 uses 1+2+3.

### 3. Coupling
- Yukawa kernel `V_i(q) = -4 pi e^2/(kappa_bar (q^2 + q_TF,i^2))`,
  `q^2 = 2 p_Fi^2 (1 - cos theta)`.
- s-wave projection and total two-spin DOS give
  `lambda_i = N_i(0) * (pi e^2/(kappa_bar p_Fi^2)) * log1p(4 p_Fi^2/q_TF,i^2)`
  with `N_i(0) = m_i p_Fi/(pi^2 hbar^3)`.
- The log term is O(1e-53); **use `log1p`**, plain `log(1+eps)` returns zero.

### 4. Reduced scale
- `Q_i = (x^2/m_i) * exp(-1/lambda_i)` with the numerical masses 1.8/3.5/6.0;
  inactive bands give `Q_i = 0`.

### 5. Carrier density
- Three branches: `(x/A)^3`; then add `alpha^{3/2}(x^2-6.1^2)^{3/2}`;
  then add `gamma^{3/2}(x^2-20^2)^{3/2}`; divide by `B=195`, scale `1e18`,
  `A=5.74`, `alpha=m2/m1`, `gamma=m3/m1`.

### 6. Grid and maxima
- 450 points per branch (1350 total), `0.5 <= x <= 35`.
- Maximum of `Q_i` restricted to that band's own branch and to `Q_i > 0`.

## Validation

- Grid covers each branch with at least 200 distinct points.
- `lambda_1` is exactly 1 for all active points (the TF term cancels the
  coupling), `lambda_2 = m2 p2/(m1 p1 + m2 p2)` once band 2 is on.
- Inactive bands report exactly zero lambda and Q.
- `n_s` is strictly increasing in `x` and the reported maxima satisfy
  `n_s_max1 < n_s_max2 < n_s_max3`.
- CSV headers match the contract exactly.

## Failure modes

- **All lambdas zero**: `log(1+eps)` underflow; switch to `log1p`.
- **Band 2 switches on at the wrong x**: the offset must be `mu(6.1)`, not a
  rounded decimal.
- **Q non-monotone or maxima at an inactive point**: the branch mask was not
  applied before the argmax.
- **n_s not monotone**: the wrong branch formula was used at a boundary; the
  first branch applies at `x = 6.1`, the second at `x = 20.0`.
