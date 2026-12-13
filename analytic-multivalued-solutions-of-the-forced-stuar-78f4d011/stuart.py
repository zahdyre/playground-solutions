#!/usr/bin/env python3
"""Multivalued response and resonance curve of the forced Stuart-Landau model.

g(x; c, omega) = x[(1+x)^2 + (omega + c x)^2] = A x^3 + B x^2 + C x with
A = 1 + c^2, B = 2 + 2 c omega, C = 1 + omega^2. Turning points solve
3A x^2 + 2B x + C = 0, so the response is multivalued when B^2 > 3 A C.
"""
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import brentq

C_LANDAU = -3.0
A_C = 1.0 + C_LANDAU ** 2
OMEGA_CRIT = (2.0 * C_LANDAU - 2.0 * math.sqrt(3.0 * (1.0 + C_LANDAU ** 2))) / (2.0 * (1.0 + C_LANDAU ** 2) * (C_LANDAU ** 2) / (C_LANDAU ** 2)) if False else None


def coeffs(omega):
    A = 1.0 + C_LANDAU ** 2
    B = 2.0 + 2.0 * C_LANDAU * omega
    C = 1.0 + omega ** 2
    return A, B, C


def g(x, omega):
    A, B, C = coeffs(omega)
    return A * x ** 3 + B * x ** 2 + C * x


def critical():
    """B^2 = 3 A C  ->  (2 + 2 c w)^2 = 3 (1 + c^2)(1 + w^2)."""
    c = C_LANDAU
    # quadratic in w: (4c^2 - 3(1+c^2)) w^2 + 8c w + (4 - 3(1+c^2)) = 0
    qa = 4.0 * c ** 2 - 3.0 * (1.0 + c ** 2)
    qb = 8.0 * c
    qc = 4.0 - 3.0 * (1.0 + c ** 2)
    roots = np.roots([qa, qb, qc])
    w = float(np.max(roots.real))
    A, B, C = coeffs(w)
    x_star = -B / (3.0 * A)
    f_crit = math.sqrt(abs(g(x_star, w)))
    return w, f_crit, x_star


def turning_points(omega):
    A, B, C = coeffs(omega)
    disc = B ** 2 - 3.0 * A * C
    if disc <= 0:
        return None
    s = math.sqrt(disc)
    x_minus = (-B - s) / (3.0 * A)
    x_plus = (-B + s) / (3.0 * A)
    return x_minus, x_plus


def main():
    out = '/app/outputs' if os.path.isdir('/app') else os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)

    w_crit, f_crit, x_star = critical()
    omegas = [round(w_crit + k * (0.5 if k <= 4 else 1.0), 6) for k in range(1, 9)]
    points = []
    for w in omegas:
        tp = turning_points(w)
        if tp is None:
            continue
        x_minus, x_plus = tp
        points.append({
            'omega': w,
            'x_minus': x_minus,
            'x_plus': x_plus,
            'F_min': math.sqrt(abs(g(x_plus, w))),
            'F_max': math.sqrt(abs(g(x_minus, w))),
        })

    crit = {
        'c_value': C_LANDAU,
        'omega_crit': w_crit,
        'F_crit': f_crit,
        'omega_points': points,
    }
    with open(os.path.join(out, 'criterion_data.json'), 'w') as f:
        json.dump(crit, f, indent=2)

    # resonance: omega = -c x, and at resonance F = sqrt(x (1+x)^2)
    Fs = [0.2 * k for k in range(1, 26)]
    res = []
    for F in Fs:
        target = F
        f = lambda x: (1.0 + x) * math.sqrt(max(x, 0.0)) - target
        try:
            x_res = brentq(f, 0.0, 1e4, xtol=1e-14, rtol=1e-14, maxiter=300)
        except ValueError:
            continue
        res.append({'F': F, 'omega_res': -C_LANDAU * x_res, 'x_res': x_res})
    with open(os.path.join(out, 'resonance_curve.json'), 'w') as f:
        json.dump({'c_value': C_LANDAU, 'resonance_points': res}, f, indent=2)

    print('omega_crit', w_crit, 'F_crit', f_crit, 'x_star', x_star)
    print('first points', points[:2])
    print('resonance', res[:2])
    return 0


if __name__ == '__main__':
    sys.exit(main())
