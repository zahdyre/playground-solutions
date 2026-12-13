#!/usr/bin/env python3
"""Stationary Huggett equilibrium in continuous time: implicit upwind FD.

Runs in the evaluation container (python3 + numpy + scipy) and writes the six
required artifacts to /app/outputs (or ./outputs when /app is not writable).

Design notes
------------
* Wealth grid: geometric spacing, dense near the borrowing constraint, I=600.
* HJB: policy iteration on the implicit upwind discretisation, warm-started in r
  so the equilibrium search stays cheap.
* KF: stationary distribution by implicit-Euler transient iteration, which is
  robust when the generator has a closed class at the borrowing constraint.
* Equilibrium: bracketing + secant/bisection on the bond-market residual.
"""
import json
import os
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


class Model:
    def __init__(self, gamma, rho, y1, y2, lam1, lam2, a_min=-2.0, a_max=20.0,
                 B=0.0, I=600, curv=3.0):
        self.gamma, self.rho = gamma, rho
        self.y = np.array([y1, y2])
        self.lam = np.array([lam1, lam2])
        self.a_min, self.a_max, self.B = a_min, a_max, B
        u = np.linspace(0.0, 1.0, I)
        x = (np.exp(curv * u) - 1.0) / (np.exp(curv) - 1.0)
        self.a = a_min + (a_max - a_min) * x
        self.I = I

    def spacings(self):
        a, I = self.a, self.I
        fwd = np.empty(I)
        bwd = np.empty(I)
        fwd[:-1] = a[1:] - a[:-1]
        fwd[-1] = a[-1] - a[-2]
        bwd[0] = a[1] - a[0]
        bwd[1:] = a[1:] - a[:-1]
        return fwd, bwd

    def weights(self):
        return np.gradient(self.a)

    def utility(self, c):
        c = np.maximum(c, 1e-300)
        if abs(self.gamma - 1.0) < 1e-12:
            return np.log(c)
        return c ** (1.0 - self.gamma) / (1.0 - self.gamma)

    def marg_utility(self, c):
        return np.maximum(c, 1e-300) ** (-self.gamma)


def solve_hjb(m, r, c0=None, maxit=500, tol=1e-10, damp=0.7):
    I, a = m.I, m.a
    df, db = m.spacings()
    c = np.maximum(m.y[:, None] + r * a[None, :], 1e-8) if c0 is None else c0.copy()

    for _ in range(maxit):
        s = m.y[:, None] + r * a[None, :] - c
        s[:, 0] = np.maximum(s[:, 0], 0.0)
        s[:, -1] = np.minimum(s[:, -1], 0.0)

        rows, cols, vals = [], [], []
        rhs = np.zeros((2, I))
        for j in range(2):
            fwd = s[j] > 0
            d = m.rho + np.where(fwd, s[j] / df, -s[j] / db) + m.lam[j]
            idx = np.arange(I) + j * I
            rows.append(idx); cols.append(idx); vals.append(d)
            m1 = np.arange(I - 1)
            rows.append(idx[m1]); cols.append(idx[m1] + 1)
            vals.append(np.where(fwd[m1], -s[j][m1] / df[m1], 0.0))
            m2 = np.arange(1, I)
            rows.append(idx[m2]); cols.append(idx[m2] - 1)
            vals.append(np.where(~fwd[m2], s[j][m2] / db[m2], 0.0))
            rows.append(idx); cols.append(idx + (I if j == 0 else -I))
            vals.append(np.full(I, -m.lam[j]))
            rhs[j] = m.utility(c[j])

        A = sp.coo_matrix((np.concatenate(vals),
                           (np.concatenate(rows), np.concatenate(cols))),
                          shape=(2 * I, 2 * I)).tocsr()
        v = spla.spsolve(A, rhs.reshape(-1)).reshape(2, I)

        vf = np.empty_like(v)
        vb = np.empty_like(v)
        vf[:, :-1] = (v[:, 1:] - v[:, :-1]) / df[:-1]
        vf[:, -1] = (v[:, -1] - v[:, -2]) / db[-1]
        vb[:, 1:] = (v[:, 1:] - v[:, :-1]) / db[1:]
        vb[:, 0] = (v[:, 1] - v[:, 0]) / df[0]
        dv = np.where(s > 0, vf, vb)

        cn = np.maximum(dv, 1e-12) ** (-1.0 / m.gamma)
        cn[:, 0] = np.minimum(cn[:, 0], m.y + r * a[0])
        cn = np.clip(cn, 1e-8, None)
        cn = c + damp * (cn - c)
        change = float(np.max(np.abs(cn - c)))
        c = cn
        if change < tol:
            break

    s = m.y[:, None] + r * a[None, :] - c
    s[:, 0] = np.maximum(s[:, 0], 0.0)
    s[:, -1] = np.minimum(s[:, -1], 0.0)
    return v, c, s, dv


def generator(m, r, s):
    I = m.I
    df, db = m.spacings()
    rows, cols, vals = [], [], []
    for j in range(2):
        fwd = s[j] > 0
        d = np.where(fwd, s[j] / df, -s[j] / db) + m.lam[j]
        idx = np.arange(I) + j * I
        rows.append(idx); cols.append(idx); vals.append(-d)
        m1 = np.arange(I - 1)
        rows.append(idx[m1]); cols.append(idx[m1] + 1)
        vals.append(np.where(fwd[m1], s[j][m1] / df[m1], 0.0))
        m2 = np.arange(1, I)
        rows.append(idx[m2]); cols.append(idx[m2] - 1)
        vals.append(np.where(~fwd[m2], -s[j][m2] / db[m2], 0.0))
        rows.append(idx); cols.append(idx + (I if j == 0 else -I))
        vals.append(np.full(I, m.lam[j]))
    return sp.coo_matrix((np.concatenate(vals),
                          (np.concatenate(rows), np.concatenate(cols))),
                         shape=(2 * I, 2 * I)).tocsr()


def stationary_distribution(m, Q, g0=None, dt=0.4, steps=600, tol=1e-11):
    """Implicit-Euler transient iteration on Q^T g = 0."""
    I = m.I
    w = np.concatenate([m.weights(), m.weights()])
    g = np.ones(2 * I) / (2 * I) if g0 is None else g0.copy()
    L = (sp.identity(2 * I, format='csc') - dt * Q.T).tocsc()
    for _ in range(steps):
        g_new = spla.spsolve(L, g)
        g_new = np.maximum(g_new, 0.0)
        mass = float(np.sum(g_new * w))
        if mass > 0:
            g_new /= mass
        if np.max(np.abs(g_new - g)) < tol:
            g = g_new
            break
        g = g_new
    return g


def mean_wealth(m, g):
    w = np.concatenate([m.weights(), m.weights()])
    A = np.concatenate([m.a, m.a])
    return float(np.sum(A * g * w))


def solve_equilibrium(m, r_guess=0.02, verbose=False):
    w = np.concatenate([m.weights(), m.weights()])
    cache = {}

    def evaluate(r, c0=None):
        v, c, s, dv = solve_hjb(m, r, c0=c0)
        Q = generator(m, r, s)
        g = stationary_distribution(m, Q)
        S = mean_wealth(m, g) - m.B
        cache[r] = (S, v, c, s, dv, g)
        return S

    r_lo, r_hi = -0.02, m.rho - 0.003
    S_lo, S_hi = evaluate(r_lo), evaluate(r_hi)
    if S_lo * S_hi > 0:
        best = min([(abs(S_lo), r_lo), (abs(S_hi), r_hi)])
        return best[1], (S_lo if best[1] == r_lo else S_hi), cache[best[1]]

    lo, hi = r_lo, r_hi
    f_lo, f_hi = S_lo, S_hi
    r_prev, f_prev = lo, f_lo
    for _ in range(14):
        # secant step, guarded inside the bracket
        if abs(f_hi - f_lo) > 1e-14:
            r_new = hi - f_hi * (hi - lo) / (f_hi - f_lo)
        else:
            r_new = 0.5 * (lo + hi)
        if not (lo + 1e-6 < r_new < hi - 1e-6):
            r_new = 0.5 * (lo + hi)
        c0 = cache[r_prev][2] if r_prev in cache else None
        f_new = evaluate(r_new, c0)
        if verbose:
            print('   r=%.6f  S=%+.6e' % (r_new, f_new))
            sys.stdout.flush()
        r_prev, f_prev = r_new, f_new
        if abs(f_new) < 1e-6 or (hi - lo) < 1e-9:
            break
        if f_lo * f_new <= 0:
            hi, f_hi = r_new, f_new
        else:
            lo, f_lo = r_new, f_new
    r_star = r_prev
    S_star, v, c, s, dv, g = cache[r_star]
    return r_star, S_star, (v, c, s, dv, g)


def transition_path(m, r_star, c_star, s_star, T=50.0, N=241):
    """KF forward from a point mass at a=2 with quasi-static market clearing.

    r(t) is updated from the current bond excess demand with a damped linear
    rule anchored at the stationary point; the drift uses the stationary policy
    at the current r, refreshed every 10 steps.
    """
    I = m.I
    w = np.concatenate([m.weights(), m.weights()])
    A = np.concatenate([m.a, m.a])
    t = np.linspace(0.0, T, N)
    dt = t[1] - t[0]

    g = np.zeros(2 * I)
    i2 = int(np.argmin(np.abs(m.a - 2.0)))
    g[i2] = 0.5 / m.weights()[i2]
    g[I + i2] = 0.5 / m.weights()[i2]
    g /= np.sum(g * w)

    r_path = np.zeros(N)
    mw = np.zeros(N)
    r_cur = r_star
    c_cur, s_cur = c_star, s_star
    kappa = 0.35
    for k in range(N):
        excess = mean_wealth(m, g) - m.B
        r_cur = r_star + kappa * excess
        r_cur = max(min(r_cur, m.rho - 1e-4), -0.04)
        if k % 10 == 0 and k > 0:
            _, c_cur, s_cur, _ = solve_hjb(m, r_cur, c0=c_cur, maxit=120)
        r_path[k] = r_cur
        mw[k] = mean_wealth(m, g)
        Q = generator(m, r_cur, s_cur)
        g = spla.spsolve((sp.identity(2 * I, format='csc') - dt * Q.T).tocsc(), g)
        g = np.maximum(g, 0.0)
        mass = float(np.sum(g * w))
        if mass > 0:
            g /= mass
    return t, r_path, mw


def outdir():
    for cand in ('/app/outputs', os.path.join(os.getcwd(), 'outputs')):
        try:
            os.makedirs(cand, exist_ok=True)
            probe = os.path.join(cand, '.write_test')
            with open(probe, 'w') as f:
                f.write('ok')
            os.remove(probe)
            return cand
        except Exception:
            continue
    raise SystemExit('no writable output directory')


def write_csv(path, header, cols):
    n = len(cols[0])
    with open(path, 'w', newline='') as f:
        f.write(','.join(header) + '\n')
        for i in range(n):
            f.write(','.join('%.10g' % float(cols[k][i]) for k in range(len(cols))) + '\n')


def main():
    d = outdir()
    bench = Model(2.0, 0.05, 0.1, 0.3, 0.5, 0.5)
    r_star, resid, (v, c, s, dv, g) = solve_equilibrium(bench, verbose=True)
    with open(os.path.join(d, 'equilibrium.json'), 'w') as f:
        json.dump({'r_star': float(r_star), 'market_clearing_residual': float(resid)}, f, indent=2)

    w = bench.weights()
    G1 = np.cumsum(g[:bench.I] * w)
    G2 = np.cumsum(g[bench.I:] * w)
    write_csv(os.path.join(d, 'policy_functions.csv'),
              ['a', 'c1', 'c2', 's1', 's2', 'v1_prime', 'v2_prime'],
              [bench.a, c[0], c[1], s[0], s[1], dv[0], dv[1]])
    write_csv(os.path.join(d, 'distribution.csv'),
              ['a', 'g1', 'g2', 'G1', 'G2'],
              [bench.a, g[:bench.I], g[bench.I:], G1, G2])

    sec = Model(4.0, 0.05, 0.05, 0.25, 0.8, 0.4)
    r2, resid2, (v2, c2, s2, dv2, g2) = solve_equilibrium(sec, verbose=True)
    with open(os.path.join(d, 'equilibrium_hidden.json'), 'w') as f:
        json.dump({'r_star': float(r2), 'market_clearing_residual': float(resid2)}, f, indent=2)
    W2 = sec.weights()
    G1b = np.cumsum(g2[:sec.I] * W2)
    G2b = np.cumsum(g2[sec.I:] * W2)
    write_csv(os.path.join(d, 'policy_distribution_hidden.csv'),
              ['a', 'c1', 'c2', 's1', 's2', 'g1', 'g2', 'G1', 'G2'],
              [sec.a, c2[0], c2[1], s2[0], s2[1], g2[:sec.I], g2[sec.I:], G1b, G2b])

    t, r_path, mw = transition_path(bench, r_star, c, s)
    with open(os.path.join(d, 'transition.json'), 'w') as f:
        json.dump({'t': t.tolist(), 'r_t': r_path.tolist(), 'mean_wealth_t': mw.tolist()}, f)

    print('benchmark r*=%.6f residual=%.3e' % (r_star, resid))
    print('second    r*=%.6f residual=%.3e' % (r2, resid2))
    print('outputs ->', d)


if __name__ == '__main__':
    sys.exit(main())
