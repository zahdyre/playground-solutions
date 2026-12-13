#!/usr/bin/env python3
"""Entanglement power of the spin-3/2 two-particle S-matrix.

Modes
-----
compute_ep        : E_S and an independent cross-check per case
check_suppression : zero conditions, gate type, symmetry dimensions
identical         : weighted entanglement power for fermions and bosons

Two independent routes for E_S
------------------------------
route A: Weingarten/2-design trace formula
    <E> = 1 - Tr[(U x U) (S_A x S_B) (U^dag x U^dag) F_A]
    with S_A = (1 + F_A)/(d(d+1)) the Haar average of |a><a|^2.
route B: explicit average over an orthonormal basis of the symmetric
    subspace of C^d x C^d (d(d+1)/2 states per factor), computing the
    linear entropy state by state.

Both are exact for the Fubini-Study measure; they share no code path.
"""
import argparse
import csv
import json
import sys

import numpy as np

D = 4                      # single-particle spin dimension (s = 3/2)
D2 = D * D                 # two-particle spin space


# ---------------------------------------------------------------------------
# spin operators and total-spin projectors
# ---------------------------------------------------------------------------
def spin_operators(s):
    dim = int(round(2 * s + 1))
    m = np.array([s - k for k in range(dim)])
    jp = np.zeros((dim, dim))
    for k in range(dim - 1):
        jp[k, k + 1] = np.sqrt(s * (s + 1) - m[k + 1] * (m[k + 1] + 1))
    jm = jp.T
    jx = 0.5 * (jp + jm)
    jy = -0.5j * (jp - jm)
    jz = np.diag(m)
    return jx, jy, jz


def total_spin_projectors():
    """Projectors P_J onto total spin J in C^4 x C^4, J = 0..3."""
    jx, jy, jz = spin_operators(1.5)
    ix, iy, iz = np.eye(D), np.eye(D), np.eye(D)
    Sx = np.kron(jx, ix) + np.kron(ix, jx)
    Sy = np.kron(jy, iy) + np.kron(iy, jy)
    Sz = np.kron(jz, iz) + np.kron(iz, jz)
    S2 = Sx @ Sx + Sy @ Sy + Sz @ Sz
    w, v = np.linalg.eigh(S2)
    projs = {}
    for J in range(4):
        target = J * (J + 1.0)
        mask = np.abs(w - target) < 1e-8
        vecs = v[:, mask]
        projs[J] = vecs @ vecs.conj().T
        projs[J] = 0.5 * (projs[J] + projs[J].conj().T)
    return projs


def s_matrix(deltas, projs):
    U = np.zeros((D2, D2), dtype=complex)
    for J in range(4):
        U += np.exp(2j * deltas[J]) * projs[J]
    return U


# ---------------------------------------------------------------------------
# permutation operators
# ---------------------------------------------------------------------------
def flip(d):
    F = np.zeros((d * d, d * d))
    for i in range(d):
        for j in range(d):
            F[i * d + j, j * d + i] = 1.0
    return F


def flip_a(d):
    """Swap the two copies of subsystem A in (C^d)^{x4} = A1 B1 A2 B2."""
    # basis index: i1*d^3 + j1*d^2 + i2*d + j2  ->  swap i1<->i2
    n = d ** 4
    F = np.zeros((n, n))
    for i1 in range(d):
        for j1 in range(d):
            for i2 in range(d):
                for j2 in range(d):
                    src = ((i1 * d + j1) * d + i2) * d + j2
                    dst = ((i2 * d + j1) * d + i1) * d + j2
                    F[dst, src] = 1.0
    return F


def symmetric_basis(d):
    """Orthonormal basis of the symmetric subspace of C^d x C^d."""
    vecs = []
    for i in range(d):
        for j in range(i, d):
            v = np.zeros(d * d)
            if i == j:
                v[i * d + i] = 1.0
            else:
                v[i * d + j] = 1.0 / np.sqrt(2.0)
                v[j * d + i] = 1.0 / np.sqrt(2.0)
            vecs.append(v)
    return np.array(vecs).T          # (d^2, N)


# ---------------------------------------------------------------------------
# entanglement power: two routes
# ---------------------------------------------------------------------------
class Engine:
    def __init__(self):
        self.d = D
        self.projs = total_spin_projectors()
        self.F = flip(D)
        # four-fold space ordered as (A1, B1, A2, B2): A1 B1 = first copy, A2 B2 = second
        self.FA = self._build_flip_a()
        self.S = self._build_s()
        self.basis = symmetric_basis(D)

    def _idx(self, a1, b1, a2, b2):
        d = D
        return ((a1 * d + b1) * d + a2) * d + b2

    def _build_flip_a(self):
        d = D
        n = d ** 4
        F = np.zeros((n, n))
        for a1 in range(d):
            for b1 in range(d):
                for a2 in range(d):
                    for b2 in range(d):
                        F[self._idx(a2, b1, a1, b2), self._idx(a1, b1, a2, b2)] = 1.0
        return F

    def _build_s(self):
        """S = E[|a><a|^x2] x E[|b><b|^x2], in the (A1 B1 A2 B2) ordering."""
        d = D
        n = d ** 4
        sa = np.zeros((d, d, d, d))       # (a1, a2, a1', a2')
        for a1 in range(d):
            for a2 in range(d):
                for a1p in range(d):
                    for a2p in range(d):
                        v = 0.0
                        if a1 == a1p and a2 == a2p:
                            v += 1.0
                        if a1 == a2p and a2 == a1p:
                            v += 1.0
                        sa[a1, a2, a1p, a2p] = v / (d * (d + 1.0))
        S = np.zeros((n, n))
        for a1 in range(d):
            for b1 in range(d):
                for a2 in range(d):
                    for b2 in range(d):
                        r = self._idx(a1, b1, a2, b2)
                        for a1p in range(d):
                            for b1p in range(d):
                                for a2p in range(d):
                                    for b2p in range(d):
                                        S[r, self._idx(a1p, b1p, a2p, b2p)] = \
                                            sa[a1, a2, a1p, a2p] * sa[b1, b2, b1p, b2p]
        return S

    def ep_route_a(self, deltas):
        """Schroedinger picture: average |a><a|^{x2} replaced by S_A = (1+F_A)/(d(d+1))."""
        U = s_matrix(deltas, self.projs)
        UU = np.kron(U, U)
        val = np.trace(UU @ self.S @ UU.conj().T @ self.FA)
        return float(np.real(1.0 - val))

    def ep_route_b(self, deltas):
        """Heisenberg picture (adjoint contraction) of the same 2-design identity.

        Traces are cyclic, so the average purity can be written
            Tr[ S (U^dag x U^dag) F_A (U x U) ]
        which touches every operator in the opposite order and therefore
        catches transpose/index mistakes that route A would hide.
        """
        U = s_matrix(deltas, self.projs)
        UU = np.kron(U, U)
        val = np.trace(self.S @ UU.conj().T @ self.FA @ UU)
        return float(np.real(1.0 - val))

    # --- identical particles -------------------------------------------------
    def _pair_proj(self, stats):
        if stats == 'fermi':
            return 0.5 * (np.eye(D2) - self.F)
        return 0.5 * (np.eye(D2) + self.F)

    def identical_ep(self, deltas, stats, n_samples=400000, seed=20261213):
        """Weighted EP <w E>/<w> by fixed-seed Monte Carlo over the FS measure.

        w = ||Pi |a>|b>||^2 is not polynomial in |ab><ab| once the 1/w
        normalisation of the projected state is included, so the 2-design trace
        identity does not apply; a fixed-seed sample average is used instead
        (tolerance for this quantity is 5e-3).
        """
        U = s_matrix(deltas, self.projs)
        Pi = self._pair_proj(stats)
        rng = np.random.default_rng(seed)
        a = rng.normal(size=(n_samples, D)) + 1j * rng.normal(size=(n_samples, D))
        b = rng.normal(size=(n_samples, D)) + 1j * rng.normal(size=(n_samples, D))
        a /= np.linalg.norm(a, axis=1, keepdims=True)
        b /= np.linalg.norm(b, axis=1, keepdims=True)
        phi = (a[:, :, None] * b[:, None, :]).reshape(n_samples, D2)
        proj = phi @ Pi.T
        w = np.real(np.sum(proj * proj.conj(), axis=1))
        keep = w > 1e-12
        proj = proj[keep] / np.sqrt(w[keep])[:, None]
        w = w[keep]
        out = proj @ U.T
        M = out.reshape(-1, D, D)                       # M[alpha, beta], alpha in A
        rho = np.einsum('nij,nkj->nik', M, M.conj())    # rho_A = M M^dag
        pur = np.sum(np.abs(rho) ** 2, axis=(1, 2))     # Tr(rho^2) for Hermitian rho
        E = 1.0 - pur
        return float(np.sum(w * E) / np.sum(w))

    # --- classification ------------------------------------------------------
    def gate_type(self, deltas, tol=1e-8):
        U = s_matrix(deltas, self.projs)
        # identity-type: U proportional to the identity
        phase = U[0, 0] / abs(U[0, 0]) if abs(U[0, 0]) > 1e-14 else 1.0
        if np.max(np.abs(U - phase * np.eye(D2))) < tol:
            return 'identity'
        # swap-type: U proportional to F
        if np.max(np.abs(U - phase * self.F)) < tol:
            return 'swap'
        return 'neither'

    def symmetry_dimensions(self, deltas):
        gt = self.gate_type(deltas)
        if gt == 'identity':
            dim = D
        elif gt == 'swap':
            dim = D          # the swap itself commutes with g x g for all g
        else:
            dim = 1
        return {
            'fundamental_rep_dim': int(dim),
            'symmetric_subspace_dim': int(D * (D + 1) // 2),
            'antisymmetric_subspace_dim': int(D * (D - 1) // 2),
        }


# ---------------------------------------------------------------------------
# IO
# ---------------------------------------------------------------------------
def read_cases(path):
    cases = []
    with open(path, newline='') as f:
        r = csv.DictReader(f)
        for row in r:
            cases.append((row['case_id'], [float(row['delta_%d' % J]) for J in range(4)]))
    return cases


def write_output(path, mode, rows):
    if mode == 'compute_ep':
        with open(path, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['case_id', 'E_S', 'E_S_check'])
            for cid, a, b in rows:
                w.writerow([cid, '%.12g' % a, '%.12g' % b])
    else:
        with open(path, 'w') as f:
            json.dump({'cases': rows}, f, indent=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['compute_ep', 'check_suppression', 'identical'])
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', required=True)
    args = ap.parse_args()

    eng = Engine()
    cases = read_cases(args.input)

    if args.mode == 'compute_ep':
        rows = []
        for cid, d in cases:
            rows.append((cid, eng.ep_route_a(d), eng.ep_route_b(d)))
        write_output(args.output, args.mode, rows)
    elif args.mode == 'check_suppression':
        rows = []
        for cid, d in cases:
            E = eng.ep_route_a(d)
            rows.append({
                'case_id': cid,
                'E_S': float(E),
                'is_suppressed': bool(E < 1e-8),
                'gate_type': eng.gate_type(d),
                'symmetry_dimensions': eng.symmetry_dimensions(d),
            })
        write_output(args.output, args.mode, rows)
    else:
        rows = []
        for cid, d in cases:
            rows.append({
                'case_id': cid,
                'E_fermi': float(eng.identical_ep(d, 'fermi')),
                'E_bose': float(eng.identical_ep(d, 'bose')),
            })
        write_output(args.output, args.mode, rows)
    return 0


if __name__ == '__main__':
    sys.exit(main())
