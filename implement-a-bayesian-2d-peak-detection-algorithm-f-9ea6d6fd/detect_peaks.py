#!/usr/bin/env python3
"""Bayesian 2D peak detection for LC-MS data.

Usage: python detect_peaks.py <input_csv> <output_csv>

Input : no header, columns time, mz, intensity
Output: no header, columns point_id, time, mz, probability

Model (per point, local 4 sigma_t x 4 sigma_m window):
    y = b0 + b1 t + c exp(-((m - mu_w)/sigma_m)^2/2)
          + d exp(-((m - mu_m)/sigma_m)^2/2) exp(-((t - mu_t)/sigma_t)^2/2)
Model cases enumerate mu_w on a grid and, for the one-peak case, (mu_t, mu_m)
on a grid. Likelihoods are Gaussian in the residuals with sd sigma_n; priors
follow the Poisson overlap theory of the task statement; the two hypotheses
are marginalised and combined into the posterior odds.
"""
import sys
import math

import numpy as np

SIGMA_T = 3.0
SIGMA_M = 0.005
SIGMA_N = 1000.0
LAMBDA_HIT = 0.05          # N/n_c
K_MAX = 1
GRID = 9                   # centres per axis inside the window
MIN_POINTS = 3             # fewer points in the window -> spike -> probability 0


def grid_axis(sigma, n=GRID):
    return np.linspace(-4.0 * sigma, 4.0 * sigma, n)


def fit_case(t, m, y, noise_centre, peak_centre=None):
    """Least squares for one model case; returns the residual sum of squares."""
    cols = [np.ones_like(t), t, np.exp(-0.5 * ((m - noise_centre) / SIGMA_M) ** 2)]
    if peak_centre is not None:
        mt, mm = peak_centre
        cols.append(np.exp(-0.5 * ((m - mm) / SIGMA_M) ** 2)
                    * np.exp(-0.5 * ((t - mt) / SIGMA_T) ** 2))
    A = np.column_stack(cols)
    # normal equations (small, well conditioned after column scaling)
    scale = np.linalg.norm(A, axis=0)
    scale[scale == 0] = 1.0
    As = A / scale
    coef, *_ = np.linalg.lstsq(As, y, rcond=None)
    resid = y - As @ coef
    return float(resid @ resid)


def posterior(t, m, y, t0, m0):
    """Posterior probability that a peak is centred near (t0, m0)."""
    dt = np.abs(t - t0) <= 4.0 * SIGMA_T
    dm = np.abs(m - m0) <= 4.0 * SIGMA_M
    sel = dt & dm
    J = int(sel.sum())
    if J < MIN_POINTS:
        return 0.0
    tw, mw, yw = t[sel], m[sel], y[sel]

    centres_noise = m0 + grid_axis(SIGMA_M)
    centres_t = t0 + grid_axis(SIGMA_T)
    centres_m = m0 + grid_axis(SIGMA_M)

    # --- priors -------------------------------------------------------------
    # n_w = 0 cases: z_0 = len(centres_noise); n_w = 1: z_1 = len(centres_t)*len(centres_m)
    z0 = len(centres_noise)
    z1 = len(centres_t) * len(centres_m)
    w0 = np.exp(-LAMBDA_HIT) / z0                      # lambda^0/0! = 1
    w1 = LAMBDA_HIT * np.exp(-LAMBDA_HIT) / z1
    norm = z0 * w0 + z1 * w1
    p0 = w0 / norm
    p1 = w1 / norm

    # --- likelihoods --------------------------------------------------------
    log_norm = J * np.log(1.0 / (SIGMA_N * np.sqrt(2.0 * np.pi)))
    rss0 = []
    for cw in centres_noise:
        rss0.append(fit_case(tw, mw, yw, cw, None))
    rss0 = np.array(rss0)

    in1 = np.zeros((len(centres_t), len(centres_m)), dtype=bool)
    rss1 = np.empty(in1.shape, dtype=float)
    for i, mt in enumerate(centres_t):
        for j, mm in enumerate(centres_m):
            rss1[i, j] = fit_case(tw, mw, yw, 0.0, (mt, mm))
            in1[i, j] = ((t0 - mt) / (2.0 * SIGMA_T)) ** 2 + \
                        ((m0 - mm) / (2.0 * SIGMA_M)) ** 2 <= 1.0

    ll0 = log_norm - 0.5 * rss0 / SIGMA_N ** 2
    ll1 = log_norm - 0.5 * rss1 / SIGMA_N ** 2

    # marginalise within each hypothesis (log-sum-exp for stability)
    def lse(v, w):
        if v.size == 0:
            return -np.inf
        mx = np.max(v)
        return mx + np.log(np.sum(np.exp(v - mx))) + np.log(w)

    h2 = lse(ll0, p0)                                  # no peak centre in the window
    if in1.any():
        h1 = lse(ll1[in1], p1)
    else:
        h1 = -np.inf

    # --- posterior ----------------------------------------------------------
    # P(H2) = e^{-lam} / sum_{k=0}^{K} lam^k e^{-lam}/k!
    denom = sum(LAMBDA_HIT ** k * np.exp(-LAMBDA_HIT) / math.factorial(k)
                for k in range(K_MAX + 1))
    p_h2 = np.exp(-LAMBDA_HIT) / denom
    p_h1 = 1.0 - p_h2

    log_odds = (h1 + np.log(p_h1)) - (h2 + np.log(p_h2))
    if not np.isfinite(log_odds):
        return float(p_h1) if np.isfinite(h1) else 0.0
    odds = np.exp(np.clip(log_odds, -700, 700))
    return float(odds / (1.0 + odds))


def main():
    if len(sys.argv) != 3:
        print('usage: detect_peaks.py <input_csv> <output_csv>', file=sys.stderr)
        return 2
    data = np.loadtxt(sys.argv[1], delimiter=',', ndmin=2)
    if data.size == 0:
        open(sys.argv[2], 'w').close()
        return 0
    t, m, y = data[:, 0], data[:, 1], data[:, 2]

    order = np.argsort(t, kind='mergesort')
    probs = np.zeros(len(t))
    # window lookup through the time-sorted index keeps each scan local
    t_sorted = t[order]
    for i in range(len(t)):
        lo = np.searchsorted(t_sorted, t[i] - 4.0 * SIGMA_T, side='left')
        hi = np.searchsorted(t_sorted, t[i] + 4.0 * SIGMA_T, side='right')
        idx = order[lo:hi]
        mm = np.abs(m[idx] - m[i]) <= 4.0 * SIGMA_M
        idx = idx[mm]
        if idx.size < MIN_POINTS:
            probs[i] = 0.0
            continue
        probs[i] = posterior(t[idx], m[idx], y[idx], t[i], m[i])

    with open(sys.argv[2], 'w') as f:
        for k in range(len(t)):
            f.write('%d,%.10g,%.10g,%.6f\n' % (k + 1, t[k], m[k], probs[k]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
