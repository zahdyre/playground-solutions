#!/usr/bin/env python3
"""Analytical design of a microfluidic incubation chamber and diluter."""
import json
import os
import sys

A_M = 200e-6            # spacing a
D = 1e-9                # diffusion constant
A_CH = 0.35e-6          # chamber cross-section (m^2)
L_CH = 1.4e-3           # chamber length (m)
A_MIX = 0.01e-6         # mixing channel cross-section (m^2)
L_MIX = 50e-6           # mixing half-width (m)

M3_PER_S_TO_UL_PER_MIN = 1e9 * 60.0


def main():
    l_diff_max = A_M / 2.0
    t_max = l_diff_max ** 2 / (2.0 * D)
    q_min = A_CH * L_CH / t_max                       # m^3/s
    q_out = q_min / 5.0
    q_channel = 1.11 * q_out
    t_channel = L_MIX ** 2 / (2.0 * D)
    l_channel_min = q_channel * t_channel / A_MIX

    res = {
        'Q_min_ul_per_min': q_min * M3_PER_S_TO_UL_PER_MIN,
        'l_channel_min_mm': l_channel_min * 1e3,
        'Q1_5_ul_per_min': q_out * M3_PER_S_TO_UL_PER_MIN,
        'Q_channel_ul_per_min': q_channel * M3_PER_S_TO_UL_PER_MIN,
        't_channel_s': t_channel,
        'output_flow_rates': [q_out * M3_PER_S_TO_UL_PER_MIN] * 5,
    }

    out = '/app/outputs' if os.path.isdir('/app') else os.path.join(os.getcwd(), 'outputs')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'design_outputs.json'), 'w') as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
