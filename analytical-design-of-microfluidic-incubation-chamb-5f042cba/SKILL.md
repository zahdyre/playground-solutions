---
name: microfluidic-chamber-diluter-design
description: Compute the analytical design quantities for a microfluidic incubation chamber with a three-stage logarithmic dilution cascade — minimum chamber flow rate, mixing-channel length, per-output flow rates and mixing time.
---

# Microfluidic Incubation Chamber and Diluter Design

## Workflow

### 1. Diffusion constraint in the chamber
- `L_diff_max = a/2` (a = 200 µm) → 100 µm.
- `t_max = L_diff_max^2/(2D)` with `D = 1e-9 m²/s` → 5 s.
- `Q_min = A l / t_max` with `A = 0.35 mm²`, `l = 1.4 mm` → 5.88 µL/min.

### 2. Dilution cascade
- Five equal output streams: `Q_out = Q_min/5` → 1.176 µL/min each.
- Fastest branch carries `Q_channel = 1.11 Q_out` → 1.30536 µL/min.

### 3. Mixing channel
- `t_channel = L^2/(2D)` with `L = 50 µm` half-width → 1.25 s.
- `l_channel_min = Q_channel t_channel / A_channel` with `A_channel = 0.01 mm²`
  → 2.7195 mm.

### 4. Units
- Convert m³/s to µL/min by multiplying with `1e9 * 60`; lengths to mm by `1e3`.

## Validation

- `Q_min` times `t_max` equals the chamber volume `A l`: 5.88 µL/min × 5 s =
  0.49 µL against 0.49 µL.
- `l_channel_min` is positive and of order millimetres, consistent with the
  channel cross-section.
- Five output rates are identical and sum to `Q_min`.
- JSON keys match the contract exactly.

## Failure modes

- **Flow rate off by 1000**: mm² and µm were mixed; convert every length to
  metres before forming volumes.
- **Sum of outputs larger than the chamber rate**: the cascade outputs were
  scaled by the channel factor instead of the per-output fraction.
- **Mixing length from the wrong width**: the task supplies the half-width
  (50 µm); doubling it changes `t_channel` by a factor of four.
