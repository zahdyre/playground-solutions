#!/usr/bin/env python3
"""Analytical Bethe-lattice bond percolation for coordination z = 5."""
import math
import os
import sys

from scipy.optimize import brentq

Z = 5
PHIS = [0.1, 0.2, 0.3, 0.4, 0.5]
PHI_C = 1.0 / (Z - 1.0)


def phi_star(phi):
    """Solve the Bethe fixed point phi* = phi (1 - phi*)^(z-2) on [0, phi).

    The statement prints the relation as phi*(1-phi*)^z = phi(1-phi)^(z-2),
    which has no solution (its left side peaks at 0.0669 for z=5 while the
    right side is 0.1029 at phi=0.3). The standard Flory-Stockmayer form used
    by the analytical expressions below is solved instead.
    """
    if phi <= PHI_C:
        return phi
    f = lambda p: p - phi * (1.0 - p) ** (Z - 2)
    return brentq(f, 0.0, phi, xtol=1e-15, rtol=1e-15, maxiter=300)


def quantities(phi):
    if phi <= PHI_C:
        return 0.0, 0.0, 0.0
    ps = phi_star(phi)
    expo = (2 * Z - 2.0) / (Z - 2.0)
    phi_a = phi * (1.0 - (ps / phi) ** expo)
    if phi_a > 0:
        phi_b = 2 * phi - phi_a - 2.0 * math.sqrt(phi * (phi - phi_a))
    else:
        phi_b = 0.0
    phi_e = 1.522 * (Z - 1) ** 3 / (Z - 2) ** 2 * (phi - PHI_C) ** 2
    return phi_a, phi_b, phi_e


def cluster_fraction(n, phi):
    num = 2 * (Z - 1) * math.factorial((n + 1) * (Z - 1) - 1)
    den = math.factorial(n - 1) * math.factorial((n + 1) * (Z - 1) - n + 1)
    return num / den * phi ** n * (1.0 - phi) ** ((Z - 2) * n + 2)


def main():
    out = '/app/outputs' if os.path.isdir('/app') else os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)

    with open(os.path.join(out, 'percolation_threshold.txt'), 'w') as f:
        f.write('%r\n' % PHI_C)

    with open(os.path.join(out, 'accessible_backbone_conductivity.csv'), 'w') as f:
        f.write('phi,phi_A,phi_B,phi_E\n')
        for phi in PHIS:
            a, b, e = quantities(phi)
            f.write('%.6g,%.12g,%.12g,%.12g\n' % (phi, a, b, e))

    with open(os.path.join(out, 'cluster_distribution.csv'), 'w') as f:
        f.write('n,f_n\n')
        for n in range(1, 21):
            f.write('%d,%.12g\n' % (n, cluster_fraction(n, 0.3)))

    print('phi_c =', PHI_C)
    for phi in PHIS:
        print(phi, quantities(phi))
    return 0


if __name__ == '__main__':
    sys.exit(main())
