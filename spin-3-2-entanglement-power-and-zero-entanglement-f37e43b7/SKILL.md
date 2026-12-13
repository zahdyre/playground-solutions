---
name: spin-3-2-entanglement-power
description: Compute the Fubini-Study-averaged entanglement power of the spin-3/2 two-particle S-matrix, classify its zeros (identity-type, swap-type), report symmetry dimensions, and evaluate the weighted identical-particle entanglement power.
---

# Spin-3/2 Entanglement Power

Closed-form and exact-numerical treatment of the S-wave S-matrix on
$\mathbb{C}^4\otimes\mathbb{C}^4$, decomposed over total spin
$J=0,1,2,3$.

## Workflow

### 1. Build the total-spin projectors
- Spin-3/2 operators from the standard ladder construction; form
  $S^2=(\mathbf s_1+\mathbf s_2)^2$ on the 16-dimensional product basis.
- Diagonalise, group eigenvectors by eigenvalue $J(J+1)$, form $P_J$.
- Verify $\sum_J P_J=\mathbb 1$, $P_JP_K=\delta_{JK}P_J$, $\mathrm{tr}P_J=2J+1$.

### 2. Entanglement power (route A)
- $\hat S=\sum_J e^{2i\delta_J}P_J$.
- $\mathcal E=1-\mathrm{tr}[(U\otimes U)(S_A\otimes S_B)(U^\dagger\otimes U^\dagger)F_A]$
  with $S_A=S_B=(\mathbb 1+F)/(d(d+1))$.
- Note the index ordering: the fourfold space is $(A_1B_1A_2B_2)$, so $S$ is
  built explicitly rather than as `kron(S_A,S_B)`.

### 3. Independent check (route B)
- Same identity contracted in the Heisenberg picture; equal to route A to
  machine precision, catches transpose/index mistakes.

### 4. Zeros and symmetry
- $\mathcal E=0$ iff $U$ preserves every product state, i.e.
  $U=g\otimes g$ or $U=(g\otimes g)F$; by irreducibility on each $J$ sector
  this forces $U\propto\mathbb 1$ or $U\propto F$.
- Branches: $\delta_J\equiv\delta$ (identity) and
  $\delta_J\equiv\delta+J\pi/2$ (swap); no `neither` zero exists.
- Dims: `fundamental_rep_dim` 4 for both branches, 1 for generic phases;
  symmetric/antisymmetric exchange subspaces $10$ and $6$.

### 5. Identical particles
- Project onto the exchange sector, weight by $w=\|\Pi|ab\rangle\|^2$,
  average $wE/w$ over Fubini-Study.
- The $1/w$ makes it non-polynomial, so use a fixed-seed Monte Carlo with
  $4\times10^5$ samples (tolerance $5\times10^{-3}$).

## Validation

- `python solver.py compute_ep --input <csv> --output <path>` exits 0 and writes
  `case_id,E_S,E_S_check`.
- Identity input gives exactly $0$; swap input $(\delta_J=J\pi/2)$ gives $0$;
  random phases give a strictly positive value.
- Route A and route B agree to $<10^{-12}$ on all tested inputs.
- `check_suppression` labels identity/swap correctly and returns integer dims.
- `identical` returns finite values in $[0,0.75]$ and reproduces $0.5$ for the
  fermionic identity case.
- The $4^4$ phase grid contains exactly 64 zeros, all identity- or swap-type.

## Failure modes

- **All cases give the same E_S**: the fourfold index ordering is wrong;
  build $S$ in $(A_1B_1A_2B_2)$ explicitly instead of `kron`.
- **Identity case gives a nonzero E_S**: the trace is contracting $S$ with the
  wrong flip operator.
- **Identical-particle values near 1**: the reduced density matrix was formed
  from $U$ rather than from the projected state, or the purity was computed as
  $\mathrm{tr}(M^2)$ instead of $\mathrm{tr}(MM^\dagger MM^\dagger)$.
- **Negative E**: numerical noise on exact zeros; clamp values with
  $|E|<10^{-12}$ to 0 before writing.
