#!/usr/bin/env python3
"""Three-band electron-phonon coupling and reduced transition temperature.

Reports lambda_i, Q_i and the reporting coordinate n_s on a stratified x-grid,
plus the maxima of Q_i for each band.

Model conventions follow the task statement:
  * m1 = 1.8 me, m2 = 3.5 me, m3 = 6.0 me, a_B = 0.58e-6 cm
  * x = pi p_F1 a_B / hbar, common chemical potential, band bottoms fixed so
    that p_F2 (p_F3) switches on at x_c1 = 6.1 (x_c2 = 20.0)
  * Thomas-Fermi screening with cumulative contributors 1, 1+2, 1+2+3
  * static single-denominator Yukawa kernel, s-wave projection, total
    two-spin density of states
  * Q_i = (x^2 / m_i) exp(-1/lambda_i) with the numerical masses 1.8/3.5/6.0
  * n_s reporting: A = 5.74, B = 195.0, three branches
"""
import os
import sys

import numpy as np

# cgs constants
E2 = (4.803204712570263e-10) ** 2      # e^2 in erg cm
HBAR = 1.054571817e-27                 # erg s
ME = 9.1093837015e-28                  # g

M1, M2, M3 = 1.8 * ME, 3.5 * ME, 6.0 * ME
A_B = 0.58e-6                          # cm
XC1, XC2 = 6.1, 20.0
A_COEF, B_COEF = 5.74, 195.0
ALPHA = 3.5 / 1.8                      # m2/m1
GAMMA = 6.0 / 1.8                      # m3/m1


def p_f1_from_x(x):
    return x * HBAR / (np.pi * A_B)


def mu_from_x(x):
    p = p_f1_from_x(x)
    return p ** 2 / (2.0 * M1)


def kappa_bar():
    # a_B = kappa hbar^2 / (m1 e^2)
    return A_B * M1 * E2 / HBAR ** 2


def fermi_momenta(x):
    """Common chemical potential construction; inactive bands give zero."""
    x = np.atleast_1d(np.asarray(x, dtype=float))
    mu = mu_from_x(x)
    e2_off = mu_from_x(XC1)
    e3_off = mu_from_x(XC2)
    p1 = p_f1_from_x(x)
    p2 = np.sqrt(np.maximum(2.0 * M2 * (mu - e2_off), 0.0)) / HBAR
    p3 = np.sqrt(np.maximum(2.0 * M3 * (mu - e3_off), 0.0)) / HBAR
    return p1, p2, p3


def lambdas(p1, p2, p3):
    kb = kappa_bar()
    masses = (M1, M2, M3)
    ps = (p1, p2, p3)
    out = []
    for i in range(3):
        pf = ps[i]
        acc = np.zeros_like(pf)
        for j in range(i + 1):
            acc = acc + masses[j] * ps[j]
        q2 = (4.0 * E2 / (np.pi * kb * HBAR ** 3)) * acc
        active = pf > 0
        lam = np.zeros_like(pf)
        with np.errstate(divide='ignore', invalid='ignore'):
            dos = masses[i] * pf / (np.pi ** 2 * HBAR ** 3)
            # 4 p^2 / q_TF^2 is far below machine epsilon here, so log1p is
            # mandatory: log(1 + eps) would evaluate to exactly zero.
            log_term = np.log1p(4.0 * pf ** 2 / q2)
            val = dos * (np.pi * E2 / (kb * pf ** 2)) * log_term
        lam = np.where(active & (q2 > 0), val, 0.0)
        out.append(np.maximum(lam, 0.0))
    return out


def q_values(x, lam):
    out = []
    for i, mnum in enumerate((1.8, 3.5, 6.0)):
        with np.errstate(divide='ignore', over='ignore', invalid='ignore'):
            q = (x ** 2 / mnum) * np.exp(-1.0 / lam[i])
        out.append(np.where(lam[i] > 0, q, 0.0))
    return out


def carrier_density(x):
    x = np.asarray(x, dtype=float)
    ns = np.empty_like(x)
    b1 = x <= XC1
    b2 = (x > XC1) & (x <= XC2)
    b3 = x > XC2
    ns[b1] = (x[b1] / A_COEF) ** 3 * 1e18
    ns[b2] = (x[b2] ** 3 + ALPHA ** 1.5 * (x[b2] ** 2 - XC1 ** 2) ** 1.5) / B_COEF * 1e18
    ns[b3] = (x[b3] ** 3
              + ALPHA ** 1.5 * (x[b3] ** 2 - XC1 ** 2) ** 1.5
              + GAMMA ** 1.5 * (x[b3] ** 2 - XC2 ** 2) ** 1.5) / B_COEF * 1e18
    return ns


def build_grid(n_per_branch=450):
    g1 = np.linspace(0.5, XC1, n_per_branch, endpoint=False)
    g2 = np.linspace(XC1, XC2, n_per_branch, endpoint=False)
    g3 = np.linspace(XC2, 35.0, n_per_branch)
    return np.unique(np.concatenate([g1, g2, g3]))


def main():
    out = '/app/outputs'
    if not os.path.isdir('/app'):
        out = os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)

    x = build_grid()
    p1, p2, p3 = fermi_momenta(x)
    lam = lambdas(p1, p2, p3)
    qs = q_values(x, lam)
    ns = carrier_density(x)

    with open(os.path.join(out, 'lambda_and_Tc.csv'), 'w') as f:
        f.write('x,n_s,lambda1,lambda2,lambda3,Q1,Q2,Q3\n')
        for i in range(len(x)):
            f.write('%.8g,%.8g,%.10g,%.10g,%.10g,%.10g,%.10g,%.10g\n' % (
                x[i], ns[i], lam[0][i], lam[1][i], lam[2][i],
                qs[0][i], qs[1][i], qs[2][i]))

    rows = []
    bounds = [(x <= XC1), (x > XC1) & (x <= XC2), (x > XC2)]
    for i in range(3):
        mask = bounds[i] & (qs[i] > 0)
        if not mask.any():
            rows.append((i + 1, float('nan'), float('nan'), 0.0))
            continue
        k = np.argmax(qs[i][mask])
        xs = x[mask][k]
        rows.append((i + 1, xs, carrier_density(np.array([xs]))[0], qs[i][mask][k]))

    with open(os.path.join(out, 'maxima.csv'), 'w') as f:
        f.write('band,x_max,n_s_max,Q_max\n')
        for b, xm, nsm, qm in rows:
            f.write('%d,%.8g,%.8g,%.8g\n' % (b, xm, nsm, qm))

    print('grid points:', len(x))
    print('maxima:', rows)
    print('monotone n_s:', rows[0][2] < rows[1][2] < rows[2][2])
    return 0


if __name__ == '__main__':
    sys.exit(main())
