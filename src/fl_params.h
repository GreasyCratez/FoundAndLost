// fl_params.h - Found & Lost parameter list and its map onto the pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the MPC Sample Knob FX mapping depend
// on it). Only ever append.
//
// Every knob parameter holds the pedal's own MIDI value (0..127), so a knob's plugin value is the CC value the real
// pedal wants (Lost + Found MIDI manual). Switches are counted from 0 here; the pedal wants 1 / 2 / 3 for its
// three-way toggles (docs/CC-MAP.md). kCC below is that map; it is also printed in
// docs/CC-MAP.md and drawn on the skin's MIDI tab. Default MIDI channel 2 (the pedal's default).
//
// Parameter 0 is the WET VOLUME (the pedal's master wet volume, CC 30): the MPC nudges parameter 0 on every load, so it
// must be harmless.

#pragma once

namespace flp {

enum P
{
    kWetVol,                                   // hidden on the pedal (hold R + turn MIX); parameter 0 = a volume
    // --- pedal face: one column per vertical strip (the Q-Link banks of the PEDAL tab) -----------------------
    kLTime, kLModify, kLMode, kLOn,            // left strip:   TIME, MODIFY, 1-2-3 toggle, L footswitch
    kMix, kBlend, kRouting, kPreset,           // centre strip: MIX (RAMP), BLEND, routing toggle, preset toggle
    kRTime, kRModify, kRMode, kROn,            // right strip:  TIME, MODIFY, 4-5-6 toggle, R footswitch
    // --- hidden options (hold both footswitches): each sits where it lives on the pedal --------------------------
    kLAlt, kSpill, kRAlt,                      // under L TIME, MIX, R TIME
    kLEq, kGlue, kREq,                         // under L MODIFY, BLEND, R MODIFY
    kDryKill, kSpreadTo, kResType,             // under the 1-2-3 toggle (a power-up option on the pedal), routing, 4-5-6
    kLHold, kRHold,                            // the footswitches' hold functions (freeze / pause / infinite / ...)
    // --- dip switches: left bank CONTROL (CC 61-68), right bank CUSTOMIZE (CC 71-78), left to right --------------
    kDipLTime, kDipLMod, kDipBlend, kDipRMod, kDipRTime, kDipBounce, kDipSweep, kDipPolarity,
    kDipMiso, kDipSpread, kDipLatch, kDipLSwap, kDipRSwap, kDipUnsync, kDipTrails, kDipBank,
    // --- MIDI / ramp / clock / preset slots ------------------------------------------------------------------------
    kRamping, kExpression, kExpActive, kRampSpeed, kClock, kTempo, kMidiCh, kSaveL, kSaveR,
    // --- BENT page: circuit bends on the DSP board, all inert while Bend is down ----------------------------------
    kBXtal, kBSlip, kBLost, kBFound, kBHop, kBXTalk, kBBits, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    30,
    14, 17, 21, 103,
    15, 18, 22, -1,
    16, 19, 23, 102,
    24, 25, 26,
    27, 28, 29,
    57, 32, 33,
    105, 106,
    61, 62, 63, 64, 65, 66, 67, 68,
    71, 72, 73, 74, 75, 76, 77, 78,
    52, 100, -1, 20, 51, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace flp
