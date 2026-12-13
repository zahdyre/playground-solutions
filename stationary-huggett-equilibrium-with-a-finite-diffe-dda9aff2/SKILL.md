---
name: huggett-stationary-equilibrium-fd
description: Solve the stationary Huggett heterogeneous-agent equilibrium in continuous time by implicit upwind finite differences (HJB + Kolmogorov forward), bisection/secant on the interest rate, and emit the six required artifacts.
---

# Stationary Huggett Equilibrium (Finite Differences)

Solve the continuous-time Huggett economy with two income states and CRRA
utility, then write the six artifacts the verifier reads. The whole computation
is one script; no network, no dataset, no external solver.

## Workflow

### 1. Read the contract and fix the parameters
- Benchmark: `gamma=2`, `rho=0.05`, `y=(0.1,0.3)`, `lambda=(0.5,0.5)`, `a_min=-2`, `B=0`.
- Second parameterisation: `gamma=4`, `y=(0.05,0.25)`, `lambda=(0.8,0.4)`, same `rho`, `a_min`, `B`.
- Wealth grid: geometric spacing from `a_min` to `a_max=20` with 600 nodes, dense
  near the borrowing constraint (contract requires at least 500).
- Outputs go to `/app/outputs` (the script falls back to `./outputs`).

### 2. Solve the HJB equation for a given r
- Implicit upwind discretisation: forward difference where saving `s>0`,
  backward where `s<0`; consumption from the marginal utility,
  `c = (v')^{-1/gamma}`.
- Policy iteration with damping 0.7; the state constraint at `a_min` is enforced
  by capping consumption at `y + r*a_min` (drift set to `max(s,0)`), and the top
  node is reflecting (`min(s,0)`), so no boundary condition is imposed on `v'`.

### 3. Solve the Kolmogorov forward equation
- Build the generator from the equilibrium drift; compute the stationary
  distribution by implicit-Euler transient iteration on `Q^T g = 0`.
- This avoids the singular linear system that arises when the borrowing
  constraint is a closed class, and keeps mass normalised to one.

### 4. Find the equilibrium interest rate
- Bond demand `S(r) = sum_i a_i (g1_i + g2_i) da_i`; market clearing is `S(r)=0`
  with `B=0`.
- Bracket `r in [-0.02, rho-0.003]`, then secant steps guarded inside the
  bracket, warm-starting the HJB policy at the previous `r`. 14 iterations take
  about 8 s per parameterisation.

### 5. Emit the artifacts
- `equilibrium.json`, `policy_functions.csv`, `distribution.csv`,
  `equilibrium_hidden.json`, `policy_distribution_hidden.csv`, `transition.json`.
- Cumulative distributions are cumulative sums of `g` times the local grid
  weights; the first node of type 1 carries the atom at the constraint.

### 6. Transition path
- Start from all wealth at `a=2`, split equally across types.
- March the KF forward with `dt = 50/240`; at each step update the interest rate
  from the current excess demand with a damped linear rule anchored at `r*`, and
  refresh the stationary policy every 10 steps.
- Save `t`, `r_t`, `mean_wealth_t` on 241 points (contract requires at least 200).

## Validation

- `python3 scripts/solve_huggett.py` finishes in under 60 s and writes all six files.
- `equilibrium.json` and `equilibrium_hidden.json` each contain numeric `r_star`
  and `market_clearing_residual`; both are finite.
- Consumption is positive on every node; `s>0` at the top of the grid (no
  outflow) and `s=0` where the borrowing constraint binds.
- The stationary distribution integrates to 1 within `1e-8` and its mean equals
  the reported bond demand.
- `policy_functions.csv` has the seven required columns, 600 rows, and column
  `a` is strictly increasing.
- `policy_distribution_hidden.csv` has the nine required columns, 600 rows.
- `transition.json` has `t` strictly increasing with 241 entries, and `r_t` and
  `mean_wealth_t` of the same length.
- Rerunning the script reproduces the same `r_star` to 1e-9 (deterministic, no
  random numbers anywhere).

## Failure modes

- **Sparse solve returns a singular matrix for the KF**: the constraint node is a
  closed class and the top node may be unreachable. Replace the row of the
  borrowing-constraint node with the normalisation, or use the transient
  iteration implemented here (preferred).
- **Policy iteration oscillates at the constraint**: the boundary layer is very
  fine. Use a milder geometric grid (curvature 3 instead of 9) and damp the
  consumption update.
- **Equilibrium search does not bracket a root**: widen the bracket to
  `[-0.05, rho-1e-4]`; the residual is monotone in `r` when the policy is solved
  accurately.
- **`/app/outputs` not writable**: the script falls back to `./outputs` and
  prints the path it used.
- **Transition path diverges**: the quasi-static rule is an approximation; clamp
  `r(t)` to `[-0.04, rho-1e-4]` and keep `dt` small enough for the implicit
  Euler step.
