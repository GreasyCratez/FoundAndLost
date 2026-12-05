# Found & Lost manual

Found & Lost is a two-channel multi-effect plugin for Akai MPC standalones. Its layout and MIDI values follow the
Lost + Found pedal (Lost + Found-style). Not affiliated with or endorsed by the makers of the original hardware.

This manual is for version 0.1.0.

## 1. Signal flow

1. The input goes to the two channels. With the MISO dip on, the plugin first sums the input to mono.
2. The ROUTING toggle connects the channels:
   - **L>R**: the left channel feeds the right channel (series).
   - **L+R**: both channels get the input (parallel).
   - **L<R**: the right channel feeds the left channel (series).
3. BLEND sets the balance between the two channel outputs.
4. The output is the dry signal multiplied by (1 - MIX), plus the wet signal multiplied by MIX and WET VOL.
   DRY KILL removes the dry signal.
5. GLUE (a bus compressor) processes the sum.

The plugin is an insert effect. It has two inputs and two outputs. It does not receive or send MIDI.

## 2. Modes

Each channel has a three-way mode toggle. Each mode has two variants. MODIFY selects the variant:

- Turn MODIFY counter-clockwise from noon for variant A.
- Turn MODIFY clockwise from noon for variant B.
- The further MODIFY is from noon, the stronger the effect.
- At noon, the channel passes its input with no effect.

| Mode | Channel | A (MODIFY left) | B (MODIFY right) |
|---|---|---|---|
| 1 Reverb | left | Bloom: a large reverb that swells in after each note | Room: small to large rooms |
| 2 Pitch | left | Choir: pitch-shifted swells in a feedback loop | Repeat: 2 to 16 repeats per note, each shifted one more step |
| 3 Warp | left | Ping: a 2 to 64 pole resonant phaser | Prism: 12 bands, each played again by a moving sine |
| 4 Delay | right | Tape: a tape echo of up to 4 s | Tumble: grains from the last seconds, some reversed |
| 5 Synth | right | Sub: a synth one octave down that follows the input | Pipes: twelve pipe resonators that ring with the input |
| 6 Bend | right | Ensemble: 2 to 6 chorus voices | Worn: wow, flutter, hiss and tape faults |

With the L SWAP dip on, the left channel plays modes 4, 5 and 6. With the R SWAP dip on, the right channel plays modes
1, 2 and 3.

### What TIME, MODIFY, ALT and HOLD do in each mode

| Mode | TIME | MODIFY (amount) | ALT (hidden) | HOLD |
|---|---|---|---|---|
| Bloom | size | decay, 2 to 30 s | diffusion | Freeze |
| Room | size | decay, 0.3 to 7.5 s | diffusion | Freeze |
| Choir | swell time, 0.05 to 4 s | pitch step | feedback | Freeze |
| Repeat | span of the repeats (synced) | pitch step | number of repeats, 2 to 16 | Freeze |
| Ping | sweep rate (synced) | number of poles, 2 to 64 | resonance | Pause |
| Prism | modulation rate (synced) | depth | band resonance | Pause |
| Tape | delay time (synced), up to 4 s | feedback (past unity it saturates) | wear: wow, flutter, dark repeats, hiss | Infinite |
| Tumble | grain size, 20 ms to 0.6 s | feedback | grain shape, crisp to smooth | Infinite |
| Sub | glide, 1 ms to 0.8 s | texture, sine to buzz | filter attack, 2 ms to 1 s | Infinite |
| Pipes | onset time | feedback | octave: -1, 0 or +1 | Freeze |
| Ensemble | rate (synced) | depth | voices, 2 to 6 | Random |
| Worn | wobble rate (synced) | wobble depth | crinkle: drop-outs and snags | Stop |

The pitch steps are, from noon outwards: -oct, 0, +4th, +5th, +oct.

"Synced" means: when the UNSYNC dip is off, TIME selects a note value of the tempo (1/32, 1/16, 1/16T, 1/8, 1/8T,
1/8., 1/4, 1/4T, 1/4., 1/2, 1/2., 1/1, 2/1). The tempo comes from the MPC (CLOCK = Host) or from TEMPO (CLOCK = Free).
When UNSYNC is on, TIME sets a free time or rate.

HOLD functions:

- **Freeze**: the sound stays and the input stops going in.
- **Pause**: the sweep stops where it is.
- **Infinite**: the repeats stop fading.
- **Random**: the chorus voices move at random.
- **Stop**: the tape slows to a stop.

## 3. PEDAL page

The pedal face has three vertical strips. Each strip is one Q-Link bank (a column of four, top to bottom).

| Control | Range | What it does |
|---|---|---|
| L Time | 0 to 127 | TIME of the left channel (see section 2) |
| L Modify | 0 to 127 | Variant and amount of the left channel. 64 = no effect |
| L Mode | 1 / 2 / 3 | Mode of the left channel |
| L On | Off / On | Left footswitch. Turns the left channel on or off |
| Mix | 0 to 100 % | Wet level against dry level |
| Blend | 0 to 100 % | Balance of the two channels |
| Routing | L>R / L+R / L<R | How the channels connect |
| Preset | L / LIVE / R | Recalls the left or right preset slot. LIVE uses the controls as they are |
| R Time | 0 to 127 | TIME of the right channel |
| R Modify | 0 to 127 | Variant and amount of the right channel. 64 = no effect |
| R Mode | 4 / 5 / 6 | Mode of the right channel |
| R On | Off / On | Right footswitch. Turns the right channel on or off |

The LEDs above the footswitches show the channel state. The centre LED shows the preset toggle.

When a channel is switched off, it fades out in 10 ms. With the TRAILS dip on, its echoes and reverb ring out.

Touch controls:

- Drag a knob up or down to turn it. Double-tap a knob for the large editor.
- Touch a legend under a toggle (for example "2" or "L+R") to select that position, or drag the lever.
- Touch a footswitch to turn its channel on or off.

## 4. HIDDEN page

The HIDDEN OPTIONS panel is on the same screen as the pedal. On the HIDDEN page, the Q-Links control its three columns.

| Control | Range | What it does |
|---|---|---|
| L Alt | 0 to 127 | ALT of the left channel (see section 2) |
| Spill | None to Unity | Series routing only: how much dry input the second channel also gets |
| R Alt | 0 to 127 | ALT of the right channel |
| L EQ | Dark / Flat / Thin | Tone of the left channel. Counter-clockwise: low-pass, 20 kHz down to 600 Hz. Clockwise: high-pass, 20 Hz up to 1.5 kHz |
| Glue | Off to 100 % | Bus compressor on the output. Above 50 % it also saturates |
| R EQ | Dark / Flat / Thin | Tone of the right channel |
| Dry Kill | Off / Kill | Kill removes the dry signal |
| Spread To | L / Both / R | Which channel becomes stereo when the SPREAD dip is on |
| Res Type | Hybrid / Clean / Clipped | Voice of the Pipes mode. Clean adds a compressor. Clipped adds clipping |
| L Hold | Off / On | HOLD function of the left channel (latching) |
| Wet Vol | Off to +6 dB | Level of the wet signal. Noon = 0 dB |
| R Hold | Off / On | HOLD function of the right channel (latching) |

## 5. DIPS page

The page shows the two dip switch banks of the pedal's top edge. Touch a switch to change it. The switches are a
horizontal strip, so each Q-Link bank is a row of four adjacent switches.

CONTROL bank (left):

| Switch | What it does when on |
|---|---|
| Ramp L Time, Ramp L Mod, Ramp Blend, Ramp R Mod, Ramp R Time | The ramp or EXPRESSION moves this knob |
| Bounce | The ramp moves back and forth all the time. When off, the ramp moves once each time a channel is switched on |
| Sweep | Off (Bottom): the ramp moves between the bottom of the range and the knob. On (Top): between the knob and the top |
| Polarity | Off (Fwd): normal direction. On (Rev): reverse direction |

CUSTOMIZE bank (right):

| Switch | What it does when on |
|---|---|
| Miso | Mono in, stereo out |
| Spread | Stereo modes: ping-pong delays, panned grains, wide pipes. SPREAD TO selects the channel |
| Latch | No function in the plugin. The HOLD buttons always latch |
| L Swap | The left channel plays modes 4, 5 and 6 |
| R Swap | The right channel plays modes 1, 2 and 3 |
| Unsync | TIME sets a free time or rate (no tempo sync) |
| Trails | Echoes and reverbs ring out when a channel is switched off |
| Bank | The preset toggle uses a second pair of slots (four slots in all) |

The plugin saves every dip with the project and in each preset slot.

## 6. MIDI page

EXPRESSION, RAMP SPEED, TEMPO and MIDI CH are one Q-Link bank (a row, from left to right).

| Control | Range | What it does |
|---|---|---|
| Expression | 0 to 127 | With EXP ON, moves the knobs that the CONTROL dips select (MIX when no dip is on) |
| Ramp Speed | 30 s to 0.1 s | Time of one ramp cycle |
| Tempo | 40 to 240 BPM | Tempo for synced TIME when CLOCK = Free |
| MIDI Ch | 1 to 16 | Kept for the CC map only. The plugin receives no MIDI |
| Ramping | Stop / Run | Run moves the selected knobs. Stop holds the ramp at its position |
| Clock | Host / Free | Host: follow the MPC tempo. Free: use TEMPO |
| Exp On | Off / On | EXPRESSION moves the selected knobs instead of the ramp |
| Save L / Save R | button | Stores the current sound in the left or right preset slot |

The right half of the page shows the pedal's MIDI CC map. See [CC-MAP.md](CC-MAP.md).

## 7. BENT page

The BENT page shows the plugin's circuit board with circuit bends. The bends change only the wet signal.

- When BEND is down (Off), the plugin ignores every bend. The output is the same as the plugin without bends.
- When BEND is up (On) and every bend knob is at 0, the output is also the same.

The Q-Links use two rows: bank 1 is the top row (Xtal, Addr Slip, Lost, Found), bank 2 is the bottom row (Mode Hop,
X-Talk, Bits, Bend).

| Control | Range | What it does |
|---|---|---|
| Xtal | Off to 1/16 | Slows the sample clock of the wet signal, with jitter. Adds aliasing |
| Addr Slip | Off to 100 % | The read point jumps back and loops a 30 to 250 ms slice 2 to 6 times |
| Lost | Off to 100 % | Parts of the wet signal (20 to 300 ms) drop out |
| Found | Off to 100 % | Parts of the last 8 seconds come back at half speed, double speed or reversed, at random pan positions |
| Mode Hop | Off to 100 % | Each channel jumps to a random mode of its toggle and a random variant. From every 4 s to every 0.16 s |
| X-Talk | Off to 100 % | Each channel gets part of the other channel's input |
| Bits | 24 / 12 / 8 | Word size of the wet signal |
| Bend | Off / On | Master switch for all bends |

### Program mode Q-Links

In Program mode, the Q-Links use four rows: L Time, L Modify, R Time, R Modify / Mix, Blend, L Alt, R Alt /
Spill, Glue, L EQ, R EQ / L Mode, Routing, R Mode, Wet Vol.

## 8. Preset slots

The preset slots store the sound. They do not move the controls on the screen.

1. Set the sound.
2. On the MIDI page, touch SAVE L (or SAVE R).
3. On the PEDAL page, set the preset toggle to L (or R). The stored sound plays.
4. Turn a control to take it back from the slot. The other stored values stay.
5. Set the preset toggle to LIVE to use all controls as they are.

The slots do not store: L On, R On, the HOLD switches, the preset toggle, BANK, DRY KILL, CLOCK, TEMPO and MIDI CH.
The plugin saves the slots with the project.

## 9. Programs

| Program | Sound |
|---|---|
| Init | Default settings: Bloom on the left, Tape on the right, in parallel |
| Last Bus Home | Tape echo into a large Bloom reverb, right channel dark |
| Choir Loft | Choir pitch swells into an Ensemble chorus |
| Marble Run | Pitch Repeat into Tumble grains, stereo |
| Rubber Phaser | Ping phaser into Worn tape |
| Glass Organ | Sub synth into a Room reverb |
| Pipe Dream | Pipes resonators into a Bloom reverb, Hybrid voice |
| Prism Wash | Prism into a Tape echo |
| Chorus Line | Ensemble into a Room reverb, stereo |
| Worn Cassette | Worn tape only, full wet, with GLUE |
| Glued Room | Room reverb only, with strong GLUE |
| Tumble Dry | Tumble grains only, stereo |
| Slow Ramp Swell | Bloom and Tape, with a slow ramp on L MODIFY |
| Bent: Lost Tapes | Tape echo with Found, Lost and Xtal bends |
| Bent: Mode Roulette | Mode Hop and Addr Slip bends |
| Bent: Crosstalk Choir | Choir and Pipes with X-Talk, 12 bits |
| Bent: Eight Bit Attic | Worn tape at 8 bits with Xtal and Addr Slip |

## 10. Procedures

### 10.1 Put a delay into a reverb

1. Set L Mode to 1 (Reverb). Turn L Modify counter-clockwise for Bloom.
2. Set R Mode to 4 (Delay). Turn R Modify counter-clockwise for Tape.
3. Set Routing to L<R. The right channel (delay) now feeds the left channel (reverb).
4. Turn Blend clockwise to hear more of the reverb.
5. Turn Mix to set the wet level.

### 10.2 Freeze a sound

1. Go to the HIDDEN page.
2. Play a note.
3. Touch L HOLD (or R HOLD). The channel holds the sound.
4. Touch the HOLD button again to release it.

### 10.3 Move a knob with the ramp

1. On the DIPS page, turn on the CONTROL dip of the knob (for example Ramp L Mod).
2. Turn on BOUNCE for a continuous movement.
3. On the MIDI page, set RAMPING to Run.
4. Turn RAMP SPEED to set the speed.
5. Use SWEEP and POLARITY to set the range and the direction.

### 10.4 Use the bends

1. Go to the BENT page.
2. Set one bend knob above 0 (for example Lost).
3. Set BEND to up (On).
4. Set BEND to down (Off) to hear the plugin without bends.

## 11. MPC Sample (Knob FX)

On the MPC Sample (firmware 1.4.0 or later), the plugin runs as a Knob FX. It has no screen there. Six parameters are
the full interface:

| Knob | Parameter | SHIFT + knob | Parameter |
|---|---|---|---|
| 1 | Mix | 1 | L Time |
| 2 | L Modify | 2 | Blend |
| 3 | R Modify | 3 | R Time |

## 12. Limits and CPU

- The plugin receives no MIDI. The MPC gives effect plugins no MIDI input and drops plugin MIDI output. The parameter
  values follow the pedal's MIDI CC values, so an MPC MIDI track can drive the real pedal with the same values
  ([CC-MAP.md](CC-MAP.md)).
- The LATCH dip has no function. The HOLD buttons always latch.
- The modes are interpretations of the pedal's published description. They are not measurements of the pedal.
- CPU: on a desktop PC, the host simulator measures about 1 % of the time of a 128-frame block on average. CPU on
  the MPC is not measured. If the audio drops out on a slower MPC, switch one channel off.
- Memory: each channel uses an 8 MB buffer, and the BENT page uses one more. The plugin reserves all memory when it
  loads. It does no memory allocation while it plays.
