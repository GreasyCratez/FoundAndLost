# Found & Lost: pedal CC map

Each plugin parameter uses the MIDI CC value of the matching control on the Lost + Found pedal. The skin shows this
map on the MIDI page. An MPC MIDI track can send the same values to the real pedal (channel 2 is the pedal's default).

- The knobs use the same values (0 to 127) in the plugin and on the pedal.
- The three-way toggles do not. The plugin counts 0, 1, 2. The pedal wants 1, 2, 3. Send the value in the right
  column.

Source: the pedal's MIDI manual. Not affiliated with or endorsed by the makers of the original hardware.

| CC | Pedal control | Send the pedal |
|---|---|---|
| 14 | L TIME | 0-127 |
| 15 | MIX | 0-127 |
| 16 | R TIME | 0-127 |
| 17 | L MODIFY | 0-127 (below 64 = A, above = B) |
| 18 | BLEND | 0-127 |
| 19 | R MODIFY | 0-127 |
| 20 | RAMP SPEED | 0-127 |
| 21 | L mode toggle | 1, 2 or 3 |
| 22 | ROUTING toggle | 1 L>R, 2 L+R, 3 L<R |
| 23 | R mode toggle | 1 (mode 4), 2 (mode 5), 3 (mode 6) |
| 24 | L ALT (hidden) | 0-127 |
| 25 | SPILL (hidden) | 0-127 |
| 26 | R ALT (hidden) | 0-127 |
| 27 | L EQ (hidden) | 0-127 |
| 28 | GLUE (hidden) | 0-127 |
| 29 | R EQ (hidden) | 0-127 |
| 30 | MASTER WET VOLUME (hidden) | 0-127 |
| 32 | SPREAD (hidden) | 1 L only, 2 both, 3 R only |
| 33 | RESONATOR TYPE (hidden) | 1 hybrid, 2 clean, 3 clipped |
| 51 | MIDI clock | 0 ignore, 1+ follow (the plugin's CLOCK is the other way round: Host = follow) |
| 52 | Stop ramping | see the pedal's manual (the plugin's RAMPING is Stop / Run) |
| 57 | DRY KILL | 0 off, 1+ on |
| 61-68 | CONTROL dips: L TIME, L MODIFY, BLEND, R MODIFY, R TIME, BOUNCE, SWEEP, POLARITY | 0 off (SWEEP B, POLARITY F), 1+ on (T, R) |
| 71-78 | CUSTOMIZE dips: MISO, SPREAD, LATCH, L SWAP, R SWAP, UNSYNC, TRAILS, BANK | 0 off, 1+ on |
| 100 | EXPRESSION (EOM) | 0-127 |
| 102 | R footswitch | 0 off, 1+ on |
| 103 | L footswitch | 0 off, 1+ on |
| 105 | L HOLD | 0 off, 1+ on |
| 106 | R HOLD | 0 off, 1+ on |
| PC | presets | 0 live, 1 = right slot, 2 = left slot |

Plugin only (no pedal CC): the preset toggle, EXP ON, TEMPO, MIDI CH, SAVE L / SAVE R and the BENT page.

The MPC gives an effect plugin no MIDI. Inside the MPC, these CCs do nothing to the plugin. They are only for an MPC
MIDI track that drives the real pedal. The pedal reads its mode toggles by value: 0 or 1 = position 1, 2 = position 2,
3 or more = position 3.
