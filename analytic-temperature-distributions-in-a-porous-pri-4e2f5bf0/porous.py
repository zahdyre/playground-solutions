#!/usr/bin/env python3
"""Analytic temperature distributions in a porous prism.

M0(a) = sum_k a^k/(k!)^2 = J0(2i sqrt(a)),  Mn(a) = d^n M0/da^n.
Using  Mn(a) = sum_j a^j/(j! (j+n)!)  the double series collapses to

    S(y,z) = sum_{n>=0} y^n Mn(yz) = sum_m (y^m/m!) E_m(z),
    E_m(z) = sum_{j<=m} z^j/j!,

so that

    Ts/T0 = 1 - exp(-y-z) S(y,z)
    Tg/T0 = 1 - exp(-y-z) [S(y,z) - M0(yz)].
"""
import math
import os
import sys

GRID = [0.5 * k for k in range(21)]
NTERM = 400


def series_S(y, z):
    total = 0.0
    term = 1.0          # y^m / m!
    e_m = 1.0           # E_m(z)
    zpow = 1.0          # z^m / m!
    for m in range(NTERM):
        total += term * e_m
        # advance to m+1
        zpow *= z / (m + 1.0)
        e_m += zpow
        term *= y / (m + 1.0)
        if m > 20 and abs(term * e_m) < 1e-18 * max(1.0, abs(total)):
            break
    return total


def m0(yz):
    total = 0.0
    t = 1.0
    for k in range(NTERM):
        total += t
        t *= yz / ((k + 1.0) ** 2)
        if k > 20 and abs(t) < 1e-18 * max(1.0, abs(total)):
            break
    return total


def temperatures(y, z):
    decay = math.exp(-y - z)
    s = series_S(y, z)
    ts = 1.0 - decay * s
    tg = 1.0 - decay * (s - m0(y * z))
    return ts, tg


def main():
    out = '/app/outputs' if os.path.isdir('/app') else os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, 'temperature_values.csv')
    with open(path, 'w') as f:
        f.write('y,z,Ts_T0,Tg_T0\n')
        for y in GRID:
            for z in GRID:
                ts, tg = temperatures(y, z)
                f.write('%.6g,%.6g,%.12g,%.12g\n' % (y, z, ts, tg))
    print('wrote', path)
    for yz in [(0.0, 0.0), (0.0, 5.0), (5.0, 5.0), (10.0, 10.0), (10.0, 0.5)]:
        print(yz, temperatures(*yz))
    return 0


if __name__ == '__main__':
    sys.exit(main())
