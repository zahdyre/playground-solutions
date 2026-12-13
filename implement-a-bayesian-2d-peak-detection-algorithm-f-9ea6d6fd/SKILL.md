---
name: bayesian-2d-peak-detection
description: Implement the Bayesian two-dimensional peak detector for LC-MS data, writing per-point posterior probabilities of a chromatographic peak with the fixed parameters sigma_t=3, sigma_m=0.005, sigma_n=1000, N/nc=0.05, K=1.
---

# Bayesian 2D Peak Detection (LC-MS)

Per-point posterior probability that a peak is centred near that point, from
a local likelihood fit with Poisson-overlap priors.

## Workflow

### 1. Read the data
- Input CSV has no header: `time, mz, intensity`.
- Output CSV has no header: `point_id, time, mz, probability`, with `point_id`
  starting at 1 in input order.

### 2. Local window
- For each point take the window `|t-t0| <= 4 sigma_t`, `|m-m0| <= 4 sigma_m`.
- Fewer than 3 points in the window means an isolated spike: probability 0.
- Sort once by time and use `searchsorted` so each window costs O(log n + J).

### 3. Model cases
- Baseline `b0 + b1 t`; chemical noise `c exp(-((m-mu_w)/sigma_m)^2/2)` with
  `mu_w` on a 9-point grid across the mass window.
- One-peak case adds `d exp(-((m-mu_m)/sigma_m)^2/2) exp(-((t-mu_t)/sigma_t)^2/2)`
  with `(mu_t, mu_m)` on a 9x9 grid, **added to the point of interest**
  (grid offsets are relative, not absolute coordinates).
- Coefficients by linear least squares on the column-scaled design matrix.

### 4. Priors and marginalisation
- `lambda = (N/nc) * 4 = 0.20`; `P(w) ∝ lambda^nw exp(-lambda)/(nw! z_nw)`,
  normalised over all cases.
- `P(H2) = exp(-N/nc) / sum_{k=0}^{K} (N/nc)^k exp(-N/nc)/k!` = 1/1.05,
  `P(H1) = 1 - P(H2)`.
- A case belongs to H1 if any peak centre satisfies
  `((t0-mu_t)/(2 sigma_t))^2 + ((m0-mu_m)/(2 sigma_m))^2 <= 1`.
- Marginalise each hypothesis with log-sum-exp, form the odds, return
  `odds/(1+odds)`.

### 5. Write the output
- One line per input point, probability rounded to six decimals, in input order.

## Validation

- Runs as `python detect_peaks.py <in.csv> <out.csv>` and exits 0.
- On a synthetic 60x60 grid with two planted Gaussians, the recovered
  probabilities peak at the planted centres, the background mean stays near
  0.02, and every value lies in [0,1].
- An isolated single-point input returns probability 0.
- Output row count equals input row count and `point_id` is 1..n.
- Runtime scales linearly: about 8 ms per point on a laptop CPU.

## Failure modes

- **All probabilities zero**: the centre grids were built as offsets instead of
  absolute coordinates, so the fit never places a peak near the point.
- **All probabilities one**: the noise-only cases were dropped from the
  marginalisation, removing the H2 support.
- **Overflow in the odds**: work in log space and clip the exponent at 700.
- **Spikes scoring high**: the minimum-window rule is missing; keep it at 3
  points.
- **Very slow runs**: the peak-centre grid is being rebuilt per case; precompute
  the grid offsets once and reuse them.
