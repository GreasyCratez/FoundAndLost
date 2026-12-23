# Found & Lost

A Lost + Found-style two-channel multi-effect for Akai MPC standalones.

![Found & Lost: the PEDAL page](docs/screenshots/found-lost.png)

Each channel has three effect modes, and each mode has two variants (A and B). The left channel plays Reverb, Pitch
or Warp. The right channel plays Delay, Synth or Bend. You can put the channels in series or in parallel. The screen
shows the pedal face, the hidden options, the 16 dip switches, a MIDI page and a BENT page with circuit bends.

Not affiliated with or endorsed by the makers of the original hardware.

The full manual is in [docs/MANUAL.md](docs/MANUAL.md).

## Requirements

- MPC OS 3.10.1 or later.
- On the MPC, go to Preferences > Enhancements (Beta). Turn on Enable Enhancements and External Plugin Support.

## Install

**With the OpenMPC Plugin Manager.** The [OpenMPC catalog](https://open-mpc.github.io/) lists Found & Lost (id
`found-lost`). Open the Plugin Manager on the MPC, select Found & Lost, and push Apply.

**By hand.**

1. Download `Found-Lost-<version>-mpc-sdk.zip` from the [Releases](../../releases) page.
2. Unzip it.
3. Copy the folder `GreasyCratez - VST - Found & Lost` into a folder named `VST2 Plugins` on an MPC drive.
4. Restart the MPC.
5. Add an insert effect: External VST Plugins > GreasyCratez > Found & Lost.

One folder works on 32-bit and 64-bit MPCs. To remove the plugin, delete the folder.

## MPC Sample (Knob FX)

Found & Lost runs on the MPC Sample as a Knob FX. The MPC Sample needs firmware 1.4.0 or later.

1. On the MPC Sample, go to MIDI Config > Dev Enhancements (Beta).
2. Turn on Custom Plug-In Support.
3. Copy the plugin folder to the microSD card (SD Card Access mode).

On the MPC Sample, six parameters are the full interface:

| Knob | Parameter | SHIFT + knob | Parameter |
|---|---|---|---|
| 1 | Mix | 1 | L Time |
| 2 | L Modify | 2 | Blend |
| 3 | R Modify | 3 | R Time |

## Pages and Q-Links

The PEDAL and HIDDEN pages use vertical Q-Link banks: each bank is one column of four controls, read from top to
bottom. The DIPS, MIDI and BENT pages use horizontal banks: each bank is one row of four controls, read from left to
right. Touch a control to put its bank on the Q-Link knobs.

| PEDAL (columns) | Bank 1 (left strip) | Bank 2 (centre strip) | Bank 3 (right strip) |
|---|---|---|---|
| 1 | L Time | Mix | R Time |
| 2 | L Modify | Blend | R Modify |
| 3 | L Mode (1 / 2 / 3) | Routing (L>R / L+R / L<R) | R Mode (4 / 5 / 6) |
| 4 | L On (footswitch) | Preset (L / LIVE / R) | R On (footswitch) |

| HIDDEN (columns) | Bank 1 | Bank 2 | Bank 3 |
|---|---|---|---|
| 1 | L Alt | Spill | R Alt |
| 2 | L EQ | Glue | R EQ |
| 3 | Dry Kill | Spread To | Res Type |
| 4 | L Hold | Wet Vol | R Hold |

| DIPS (rows) | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Bank 1 | Ramp L Time | Ramp L Mod | Ramp Blend | Ramp R Mod |
| Bank 2 | Ramp R Time | Bounce | Sweep | Polarity |
| Bank 3 | Miso | Spread | Latch | L Swap |
| Bank 4 | R Swap | Unsync | Trails | Bank |

| MIDI (rows) | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Bank 1 | Expression | Ramp Speed | Tempo | MIDI Ch |

| BENT (rows) | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Bank 1 (top row) | Xtal | Addr Slip | Lost | Found |
| Bank 2 (bottom row) | Mode Hop | X-Talk | Bits | Bend |

| Program mode (rows) | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Bank 1 | L Time | L Modify | R Time | R Modify |
| Bank 2 | Mix | Blend | L Alt | R Alt |
| Bank 3 | Spill | Glue | L EQ | R EQ |
| Bank 4 | L Mode | Routing | R Mode | Wet Vol |

## Gallery

| | |
|---|---|
| ![PEDAL](docs/skin-preview/Found%20%26%20Lost%20-%20PEDAL.png) | ![HIDDEN](docs/skin-preview/Found%20%26%20Lost%20-%20HIDDEN.png) |
| ![DIPS](docs/skin-preview/Found%20%26%20Lost%20-%20DIPS.png) | ![MIDI](docs/skin-preview/Found%20%26%20Lost%20-%20MIDI.png) |
| ![BENT](docs/skin-preview/Found%20%26%20Lost%20-%20BENT.png) | |

On the PEDAL, HIDDEN, DIPS and MIDI previews, the orange frame shows one Q-Link bank.

## Tested on

From [tested.json](tested.json):

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 0.1.0 | MPC Key 61 | 3.10.1.12 | 2026-12-05 |
| 0.1.2 | MPC Key 61 | 3.10.1.12 | 2026-12-06 |
| 0.1.4 | MPC Key 61 | 3.11.0.12 | 2026-12-20 |
| 0.2.0 | MPC Key 61 | 3.11.0.12 | 2026-12-22 |

The Key 61 ran this same build under the version number 0.1.3, before the bump to 0.1.4 (0.1.4 changes only the BENT page's logo).

## Build from source

Put this folder in `plugins/` of Akai's MPC Plugin SDK, then run `python tools/build_all.py` (Python with Pillow).
The result is `build/GreasyCratez - VST - Found & Lost`. Release steps: [docs/RELEASING.md](docs/RELEASING.md).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 GreasyCratez. All DSP code is original. The fonts Barlow Semi
Condensed and Sedgwick Ave use the SIL Open Font License (texts in `tools/fonts/`).

## Changes

- **0.2.0** (2026-12-22): The PEDAL and HIDDEN pages in 3D: the pedal and its hidden-options panel on a wooden desk, raised letter tiles and paper confetti, bigger print, glass value windows. Sound, parameters, Q-Links unchanged.
- **0.1.1** (2026-12-06): The OpenMPC Plugin Manager installs it again. Its installer stopped with "settings edit failed" on every MPC because of the "&" in the name (issue #1). Sound and settings are unchanged from 0.1.0.
- **0.1.2** (2026-12-06): Level-matched: switching it on no longer jumps in volume against the dry signal: the wet sat about 8 dB under the dry, so a linear MIX lost 3-5 dB (fixed +6.8 dB wet makeup; WET VOL still reads relative to it), and GLUE's drive compensation took 2-6 dB off (exponent 0.6 to 0.35; Worn Cassette Glue 70 to 78, Glass Organ / Prism Wash / Worn Cassette / Glued Room got a Wet Vol). Saved projects get louder.
- **0.1.3** (2026-12-12): Picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
- **0.1.0** (2026-12-05): First version.
- **0.1.4** (2026-12-20): BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
