#!/usr/bin/env python3
"""Enstrophy and solenoidal-dissipation amplification across a normal shock."""
import math
import os
import sys

GAMMA = 1.4
C_OMEGA = 1.55
B_OMEGA = 0.5
ALPHA = 0.76
MS = [1.1, 1.2, 1.3, 1.4, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
AUT = [0.0, 0.58, 1.0, 2.0, 4.0, -0.58]


def rankine_hugoniot(M1):
    num = 2.0 + (GAMMA - 1.0) * M1 ** 2
    den = (GAMMA + 1.0) * M1 ** 2
    u_ratio = num / den                       # u2/u1
    t_ratio = ((2.0 * GAMMA * M1 ** 2 - (GAMMA - 1.0)) * ((GAMMA - 1.0) * M1 ** 2 + 2.0)) \
        / ((GAMMA + 1.0) ** 2 * M1 ** 2)      # T2/T1
    return u_ratio, t_ratio


def main():
    rows = []
    for M1 in MS:
        u2_u1, t2_t1 = rankine_hugoniot(M1)
        b_prime = 0.25 * B_OMEGA * (1.0 + math.exp(1.0 - M1))
        for A in AUT:
            expo = C_OMEGA * (1.0 + b_prime * A)
            ens = (1.0 / u2_u1) ** expo
            eps = (t2_t1 ** ALPHA) * (1.0 / u2_u1) ** (expo - 1.0)
            rows.append((M1, A, ens, eps))

    out = '/app/outputs' if os.path.isdir('/app') else os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, 'model_predictions.csv')
    with open(path, 'w') as f:
        f.write('M1,A_uT,enstrophy_ratio,epsilon_s_ratio\n')
        for M1, A, ens, eps in rows:
            f.write('%.6g,%.6g,%.10g,%.10g\n' % (M1, A, ens, eps))
    print('rows', len(rows), '->', path)
    for r in rows[:3]:
        print(r)
    return 0


if __name__ == '__main__':
    sys.exit(main())
