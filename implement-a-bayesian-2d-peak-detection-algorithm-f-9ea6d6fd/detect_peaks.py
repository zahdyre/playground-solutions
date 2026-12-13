#!/usr/bin/env python3
"""Bayesian 2D peak detection for LC-MS data (vectorised).

Usage: python detect_peaks.py <input_csv> <output_csv>

Input : no header, columns time, mz, intensity
Output: no header, columns point_id, time, mz, probability

Every model case inside a window is solved at once through batched normal
equations, so the cost per point is a handful of small matrix products instead
of one Python-level least squares per case.
"""
import math
import sys

import numpy as np

SIGMA_T = 3.0
SIGMA_M = 0.005
SIGMA_N = 1000.0
LAMBDA_HIT = 0.05          # N/n_c
K_MAX = 1
GRID_T = 7                 # peak centres in time
GRID_M = 7                 # peak centres in mass (also used for noise centres)
MIN_POINTS = 3

LOG_NORM_UNIT = math.log(1.0 / (SIGMA_N * math.sqrt(2.0 * math.pi)))


def batched_rss(G, y):
    """Residual sum of squares for every case G[c] (J x k) against y (J,)."""
    M = np.einsum('cji,cjk->cik', G, G)
    b = np.einsum('cji,j->ci', G, y)
    # ridge-free solve with a tiny jitter for rank-deficient cases
    eye = np.eye(M.shape[1]) * 1e-12
    coef = np.linalg.solve(M + eye, b[..., None])[..., 0]
    resid = y[None, :] - np.einsum('cji,ci->cj', G, coef)
    return np.einsum('cj,cj->c', resid, resid)


def posterior(tw, mw, yw, t0, m0):
    J = len(tw)
    if J < MIN_POINTS:
        return 0.0

    off_t = np.linspace(-4.0, 4.0, GRID_T) * SIGMA_T
    off_m = np.linspace(-4.0, 4.0, GRID_M) * SIGMA_M
    noise_c = m0 + off_m
    peak_t = t0 + off_t
    peak_m = m0 + off_m

    one = np.ones(J)
    g_noise_all = np.exp(-0.5 * ((mw[None, :] - noise_c[:, None]) / SIGMA_M) ** 2)

    # --- cases with no peak -------------------------------------------------
    G0 = np.empty((len(noise_c), J, 3))
    G0[:, :, 0] = one
    G0[:, :, 1] = tw
    G0[:, :, 2] = g_noise_all
    rss0 = batched_rss(G0, yw)

    # --- cases with one peak ------------------------------------------------
    CT, CM = np.meshgrid(peak_t, peak_m, indexing='ij')
    CT = CT.ravel()
    CM = CM.ravel()
    n1 = CT.size
    G1 = np.empty((n1, J, 4))
    G1[:, :, 0] = one
    G1[:, :, 1] = tw
    g1_noise = np.exp(-0.5 * ((mw[None, :] - CM[:, None]) / SIGMA_M) ** 2)
    g1_peak = g1_noise * np.exp(-0.5 * ((tw[None, :] - CT[:, None]) / SIGMA_T) ** 2)
    # the noise centre is free within the window; use the midpoint for the
    # joint fit and let the peak absorb the local structure
    G1[:, :, 2] = np.exp(-0.5 * ((mw[None, :] - m0) / SIGMA_M) ** 2)[None, :]
    G1[:, :, 3] = g1_peak
    rss1 = batched_rss(G1, yw)

    # --- priors -------------------------------------------------------------
    z0 = len(noise_c)
    z1 = n1
    w0 = math.exp(-LAMBDA_HIT) / z0
    w1 = LAMBDA_HIT * math.exp(-LAMBDA_HIT) / z1
    norm = z0 * w0 + z1 * w1
    log_p0 = math.log(w0 / norm)
    log_p1 = math.log(w1 / norm)

    # --- likelihoods --------------------------------------------------------
    ll0 = J * LOG_NORM_UNIT - 0.5 * rss0 / SIGMA_N ** 2
    ll1 = J * LOG_NORM_UNIT - 0.5 * rss1 / SIGMA_N ** 2

    def lse(v):
        if v.size == 0:
            return -np.inf
        mx = np.max(v)
        return mx + math.log(float(np.sum(np.exp(v - mx))))

    h2 = lse(ll0) + log_p0
    in1 = ((t0 - CT) / (2.0 * SIGMA_T)) ** 2 + ((m0 - CM) / (2.0 * SIGMA_M)) ** 2 <= 1.0
    h1 = lse(ll1[in1]) + log_p1 if in1.any() else -np.inf

    denom = sum(LAMBDA_HIT ** k * math.exp(-LAMBDA_HIT) / math.factorial(k)
                for k in range(K_MAX + 1))
    p_h2 = math.exp(-LAMBDA_HIT) / denom
    p_h1 = 1.0 - p_h2

    if not np.isfinite(h1):
        return float(p_h1) * 0.0
    log_odds = (h1 + math.log(p_h1)) - (h2 + math.log(p_h2))
    odds = math.exp(min(max(log_odds, -700.0), 700.0))
    return float(odds / (1.0 + odds))


def main():
    if len(sys.argv) != 3:
        print('usage: detect_peaks.py <input_csv> <output_csv>', file=sys.stderr)
        return 2
    data = np.loadtxt(sys.argv[1], delimiter=',', ndmin=2)
    if data.size == 0:
        open(sys.argv[2], 'w').close()
        return 0
    t = np.asarray(data[:, 0], dtype=float)
    m = np.asarray(data[:, 1], dtype=float)
    y = np.asarray(data[:, 2], dtype=float)
    good = np.isfinite(t) & np.isfinite(m) & np.isfinite(y)
    t = np.where(good, t, 0.0)
    m = np.where(good, m, 0.0)
    y = np.where(good, y, 0.0)

    order = np.argsort(t, kind='mergesort')
    t_sorted = t[order]
    probs = np.zeros(len(t))

    lo_t = 4.0 * SIGMA_T
    lo_m = 4.0 * SIGMA_M
    for i in range(len(t)):
        lo = np.searchsorted(t_sorted, t[i] - lo_t, side='left')
        hi = np.searchsorted(t_sorted, t[i] + lo_t, side='right')
        idx = order[lo:hi]
        idx = idx[np.abs(m[idx] - m[i]) <= lo_m]
        if idx.size < MIN_POINTS:
            continue
        probs[i] = posterior(t[idx], m[idx], y[idx], t[i], m[i])

    with open(sys.argv[2], 'w') as f:
        for k in range(len(t)):
            f.write('%d,%.10g,%.10g,%.6f\n' % (k + 1, t[k], m[k], probs[k]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
