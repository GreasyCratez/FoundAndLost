# Found & Lost: engineering notes

These notes describe the signal flow, the algorithms, the realtime rules and the limits. The user manual is
[MANUAL.md](MANUAL.md).

The modes follow the published description of the Lost + Found pedal (its user manual and MIDI manual). The
descriptions give almost no numbers. All times, depths, sizes and EQ values here are set by ear. Nothing was measured
on a real pedal. All the DSP code is original (MIT). No code or data comes from the pedal.

## Files

| File | Contents |
|---|---|
| `src/fl_dsp.h` | DSP parts: random numbers, soft clip, one-pole, biquad and state-variable filters, a fixed memory pool, ring buffers with interpolated taps, all-pass filters, a two-window pitch shifter, an onset detector, the tempo subdivisions |
| `src/fl_modes.h` | The twelve modes (six categories, A and B) and their value text |
| `src/fl_engine.h` | A channel (mode change, on / off, trails, EQ), routing, GLUE, the BENT board, the ramp generator |
| `src/fl_params.h` | The fixed parameter order and the CC map |
| `src/FoundLost.cpp` | Parameters, ramping and expression, the preset slots, the deferred reset, value text, programs |
| `tools/make_skin.py` | The skin and the page previews, from code |
| `tools/bent_board.py`, `tools/bent_spec.py` | The BENT page: the shared board drawing (identical in every GreasyCratez plugin) and this plugin's board |
| `tests/dsp_test.cpp` | The engine tests (`tools/run_tests.py`) |

## Realtime rules

- Each channel gets its buffers from one memory pool (2^21 floats, 8 MB). The BENT board has one more pool. The
  plugin makes the pools in the constructor and in `prepare()`. `process()` does no allocation.
- The pool gives power-of-two ring buffers. If memory is short, it sets a flag and does not fail. The tests check
  that every mode fits at 44.1, 48 and 96 kHz.
- `prepare()` and `reset()` can come from the UI thread while audio runs. They only set a flag. The engine resets at
  the start of the next block, on the audio thread.
- The engine works in chunks of 256 samples. Control calculations (LFO coefficients, mode cross-fades) run once per
  chunk or every 16 to 32 samples. Sines use a parabolic approximation.
- A NaN guard resets the engine. The output is clamped to +/-4.
- The plugin does not call the host, does not write its own parameters and starts no threads.

## A channel

- **MODIFY** has its centre at noon. Below 63.5 is variant A, above is variant B. The amount is the distance from
  noon. The effect fades in over the first 6 % of the travel, so at noon the channel output is the input (a test
  checks this to 1e-5).
- **Mode change** (toggle, swap dip, A / B side): an 8 ms fade-out, a fresh start of the new mode, an 8 ms fade-in.
- **Footswitch off**: a 10 ms fade to the input. With TRAILS, the mode input fades and the tail rings out. Without
  TRAILS, the mode stops and starts empty when switched on again.
- **EQ**: clockwise, a high-pass from 20 Hz to 1.5 kHz. Counter-clockwise, a low-pass from 20 kHz to 600 Hz. Flat at noon.
- **SPREAD** (dip) makes the modes stereo. The hidden SPREAD TO toggle selects the channel.

## The modes

- **1 Reverb.** An 8-line feedback delay network. Bloom (A): size 1 to 3, decay 2 to 30 s, and an envelope that
  swells the reverb in after each onset. Room (B): size 0.35 to 1.75, decay 0.3 to 7.5 s. ALT blends the feedback
  matrix from identity to Householder and adds input all-pass filters (diffusion). Freeze: full diffusion, no
  damping, unity feedback.
- **2 Pitch.** Choir (A): an envelope swell into a two-window pitch shifter inside an all-pass feedback loop (ALT =
  feedback, up to 0.92). Repeat (B): an onset-gated feedback delay with a pitch shifter in the loop, 2 to 16 repeats
  over a tempo-synced span. MODIFY selects the step: -oct, 0, +4th, +5th, +oct.
- **3 Warp.** Ping (A): a 2 to 64 pole all-pass phaser with resonance (ALT). Prism (B): 12 state-variable bands. A
  sine oscillator at each band centre plays the band again, with vibrato and tremolo. ALT sets the band resonance and
  soft clipping. Hold stops the movement.
- **4 Delay.** Tape (A): a 4.1 s ring buffer with gliding time, wow, flutter, a low-pass and hiss that increase with
  ALT (wear). Feedback goes up to 1.08 through a soft clipper. Ping-pong with spread. Tumble (B): grains at absolute
  buffer positions, 35 % reversed, with crisp to smooth (Hann) envelopes on ALT. Hold freezes the buffer. Synced
  TIME uses the pedal's subdivision order (1/32 to 2/1).
- **5 Synth.** Sub (A): six bands. Each band is tracked by its zero crossings and plays a voice one octave down, with
  glide (TIME), phase-modulated texture (MODIFY) and a gated low-pass (ALT = attack). Pipes (B): twelve chromatic
  comb resonators per channel, excited by onsets. ALT sets the octave. RES TYPE sets the voice (hybrid, clean with a
  compressor, clipped).
- **6 Bend.** Ensemble (A): 2 to 6 modulated voices (ALT). Hold changes the LFOs to smooth random movement. Worn (B):
  wow, flutter and hiss, with drop-outs and snags from ALT. Hold is a tape stop with a spin-up and a cross-fade.

## Routing, GLUE, ramping

- **L+R** (parallel): each channel gets the input. BLEND balances them linearly.
- **L>R and L<R** (series): the second channel gets the first channel's output plus SPILL x the dry input. BLEND
  fades from the first channel's output to the second channel's output.
- **Output:** dry x (1 - MIX) (no dry with DRY KILL) + MIX x WET VOLUME x the routed wet, then GLUE (a bus
  compressor that saturates above 50 %). MISO sums the input to mono and sends it to both sides.
- **Bypass:** with both channels off and TRAILS off, the output is the exact input (a test checks it bit for bit).
- **Ramping** moves the knobs whose CONTROL dips are on. BOUNCE moves them back and forth. Without BOUNCE, the ramp
  moves once each time a channel is switched on. SWEEP and POLARITY set the range and the direction. EXP ON gives the
  same knobs to EXPRESSION (MIX when no CONTROL dip is on).
- **Preset slots:** a recalled value stays until its control moves. On / off, hold, the preset toggle, BANK, DRY
  KILL, CLOCK, TEMPO and MIDI CH are not part of a slot.

## BENT

The bends change only the wet signal, after routing, and only while BEND is on. With every bend at 0, BEND on gives
the same output as BEND off (a test checks both). The bends use their own random number generator, so they do not
change the random sequence of the normal signal path.

- Xtal: sample-and-hold at 1 / (1 + 15 x^2) of the sample rate, with clock jitter.
- Bits: rounding to 12 or 8 bits.
- Addr Slip: a 30 to 250 ms slice from a random earlier point, looped 2 to 6 times, with 2 ms edges.
- Lost: 20 to 300 ms drop-outs with 1 ms ramps.
- Found: up to two ghosts at a time from an 8.5 s history (0.5x, 1x, 2x or reversed, 0.2 to 1.2 s long, Hann
  envelope, random pan).
- Mode Hop: each channel changes to a random mode of its own toggle and a random variant, every 4 s down to every
  0.16 s, with the normal mode-change cross-fade.
- X-Talk: each channel input gets up to 0.8 x the other channel's previous chunk, soft-clipped.

## Tests

`tests/dsp_test.cpp` has 331 checks: every mode and variant with hold and spread, noon = input, bit-exact bypass,
BEND off = stock, tempo-synced delay times, pitch shift accuracy, freeze sustain, sub-octave tracking, routing and
mode-change stress, GLUE, and memory at 44.1, 48 and 96 kHz.

## Skin

The skin is drawn in code (`tools/make_skin.py`, Pillow). The MIDI page's knobs are 84 px, so one film-strip frame (84 x 84 x 4
bytes) fits in the 32 KB window of PNG compression. Backgrounds use a blending ImageDraw (`bdraw`), because
`ImageDraw.Draw(im, "RGBA")` on an RGBA image replaces pixels instead of blending them.

### 3D face (0.2.0, 2026-12-22)

Skin only; `skins/Q-Links.json` is byte-identical to 0.1.4's. PEDAL and HIDDEN are one baked page: `tools/face3d.py`
holds the artwork and the flat positions, `tools/stomp3d/` is the family kit (its README has the loop), `tools/chassis/`
the checked-in results. Re-bake with `python tools/stomp3d/bake.py` (Blender 5.1); `build_all.py` never needs Blender.
The confetti is placed last, by a fixed random seed, and keeps clear of every word and part. The mode notes under the
HOLD keys stand on two lines, because at a readable size they do not fit on one. The preset LED is lit on L and R and
dark on LIVE, so `make_skin.py` reorders its baked frames.

## Limits

- CPU on the MPC is not measured. On a desktop PC, the slowest mode pair (Prism with the 64-pole phaser) runs about
  60 times faster than real time.
- The LATCH dip has no function: the touch HOLD buttons always latch.
