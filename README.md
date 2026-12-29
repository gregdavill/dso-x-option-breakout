# DSO-X option slot breakout

A pass-through card for the module slot on the back of Agilent/Keysight
DSO-X 2000/3000 oscilloscopes.
Brings all 80 contacts out to 0.1" headers outside the scope, ends in a Samtec
HSEC8-140-01-L-DV-A so modules can be plugged in and observed.

![Render of the PCB. Module socket. Two headers. Card edge.](images/render.png)

## Ordering

- 4 layers, 1.6 mm, 0.15 mm track/space, 0.3 mm holes.
- Edge fingers: ENIG is a cheap option. Bevel both sides (30 deg x 0.45 mm).

## Licence

This source describes Open Hardware and is licensed under the CERN-OHL-P v2
([LICENSE](LICENSE), SPDX `CERN-OHL-P-2.0`).

**Derived from** [aewallin/DSOXLAN](https://github.com/aewallin/DSOXLAN) by Anders E.E.
Wallin, CERN-OHL-P-2.0: the board outline, mounting holes and edge contact
geometry.

**Not covered by this licence:**

- `refs/strip_hsec8-140-01-l-dv-a.stp`: the socket's 3D model, from TraceParts under
  their terms.
