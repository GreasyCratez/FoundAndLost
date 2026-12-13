// FoundLost.cpp - Found & Lost: a two-channel multi-effect for standalone MPCs (twelve modes, series or parallel,
// GLUE) in the style of the Lost + Found pedal, with every control on the pedal's own MIDI CC values, its dip
// switches, hidden options, preset slots and a circuit-bent BENT page.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/fl_engine.h + src/fl_modes.h + src/fl_dsp.h, the parameter list and CC map in src/fl_params.h
// (all shared with the tests). This file feeds the engine, runs ramping / expression, handles the preset toggle's
// slots (four with the BANK dip), and formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 / GenLoss rules): Found & Lost never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters
// and starts no threads.
//   * LEDs are drawn by the skin straight from the footswitch and preset parameters.
//   * SAVE L/R act on any change of their parameter (each touch flips it), so nothing has to reset them.
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its control is moved, then the control takes over (updatePresetHold, audio thread only).
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// parameter values are the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "fl_engine.h"
#include "fl_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <thread>   // std::this_thread::yield only: Found & Lost starts no threads
#include <vector>

using namespace flp;

class FoundLost : public mpc::Plugin
{
public:
    FoundLost() : mpc::Plugin(makeInfo()), engine_(new fl::Engine())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        knob("wetvol", "Wet Vol", 64);                 // 0: the master wet volume (noon = unity)
        // pedal face: left strip
        knob("ltime", "L Time", 64);
        knob("lmodify", "L Modify", 34);               // A side (counter-clockwise): Bloom
        tri("lmode", "L Mode", { "1", "2", "3" }, 0);
        addParam(boolParam("lon", "L On", true));
        // centre strip
        knob("mix", "Mix", 64);
        knob("blend", "Blend", 64);
        tri("routing", "Routing", { "L>R", "L+R", "L<R" }, 1);
        tri("preset", "Preset", { "Left", "Live", "Right" }, 1);
        // right strip
        knob("rtime", "R Time", 70);
        knob("rmodify", "R Modify", 36);               // A side: Tape
        tri("rmode", "R Mode", { "4", "5", "6" }, 0);
        addParam(boolParam("ron", "R On", true));
        // hidden options
        knob("lalt", "L Alt", 64);
        knob("spill", "Spill", 0);
        knob("ralt", "R Alt", 40);
        knob("leq", "L EQ", 64);
        knob("glue", "Glue", 0);
        knob("req", "R EQ", 64);
        addParam(boolParam("drykill", "Dry Kill", false));
        tri("spreadto", "Spread To", { "L", "Both", "R" }, 1);
        tri("restype", "Res Type", { "Hybrid", "Clean", "Clipped" }, 1);
        addParam(boolParam("lhold", "L Hold", false));
        addParam(boolParam("rhold", "R Hold", false));
        // dip switches: CONTROL
        addParam(boolParam("dip_ltime", "Ramp L Time", false));
        addParam(boolParam("dip_lmod", "Ramp L Mod", false));
        addParam(boolParam("dip_blend", "Ramp Blend", false));
        addParam(boolParam("dip_rmod", "Ramp R Mod", false));
        addParam(boolParam("dip_rtime", "Ramp R Time", false));
        addParam(boolParam("dip_bounce", "Bounce", false));
        tri("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        tri("dip_polarity", "Polarity", { "Fwd", "Rev" }, 0);
        // dip switches: CUSTOMIZE
        addParam(boolParam("dip_miso", "Miso", false));
        addParam(boolParam("dip_spread", "Spread", false));
        addParam(boolParam("dip_latch", "Latch", false));
        addParam(boolParam("dip_lswap", "L Swap", false));
        addParam(boolParam("dip_rswap", "R Swap", false));
        addParam(boolParam("dip_unsync", "Unsync", false));
        addParam(boolParam("dip_trails", "Trails", false));
        addParam(boolParam("dip_bank", "Bank", false));
        // MIDI / ramp / clock / preset slots
        tri("ramping", "Ramping", { "Stop", "Run" }, 1);
        knob("expr", "Expression", 0);
        addParam(boolParam("expactive", "Exp Active", false));
        knob("rampspeed", "Ramp Speed", 64);
        tri("clock", "Clock", { "Host", "Free" }, 0);
        addParam(intParam("tempo", "Tempo", 40, 240, 120));
        addParam(intParam("midich", "MIDI Ch", 1, 16, 2));
        { Param p = boolParam("savel", "Save Left", false); p.automatable = false; addParam(p); }
        { Param p = boolParam("saver", "Save Right", false); p.automatable = false; addParam(p); }
        // BENT page: circuit bends on the DSP board. Plugin-only (no pedal CC); all inert while Bend is down.
        knob("b_xtal", "Xtal", 0);         // the DSP crystal slowed: sample-and-hold 1/1 .. 1/16 with jitter
        knob("b_slip", "Addr Slip", 0);    // RAM address lines: the read jumps and loops a slice
        knob("b_lost", "Lost", 0);         // cold joint: blocks of the wet drop out
        knob("b_found", "Found", 0);       // old audio comes back: ghosts of the last 8 s
        knob("b_hop", "Mode Hop", 0);      // toggle pins shorted: channels hop between modes and A / B
        knob("b_xtalk", "X-Talk", 0);      // the channels bleed into each other's inputs
        tri("b_bits", "Bits", { "24", "12", "8" }, 0);
        addParam(boolParam("b_bend", "Bend", false));   // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Found & Lost: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_->prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        double bpm = (double)effInt(kTempo);
        if (effInt(kClock) == 0 && ctx.transport.valid && ctx.transport.tempoValid && ctx.transport.bpm > 20.0) bpm = ctx.transport.bpm;
        bpm_.store((float)bpm, std::memory_order_relaxed);

        fl::Settings s;
        s.wetMakeup = 2.2f;   // level-matched, 2026-12-06 (+6.8 dB on the wet; WET VOL still reads relative to this)
        s.wetVol = eff(kWetVol); s.spill = eff(kSpill); s.glue = eff(kGlue);
        s.alt[0] = eff(kLAlt); s.alt[1] = eff(kRAlt); s.eq[0] = eff(kLEq); s.eq[1] = eff(kREq);
        s.mode[0] = effInt(kLMode); s.mode[1] = effInt(kRMode);
        s.routing = effInt(kRouting); s.spreadTo = effInt(kSpreadTo); s.resType = effInt(kResType);
        s.on[0] = getBool(kLOn); s.on[1] = getBool(kROn);
        s.hold[0] = getBool(kLHold); s.hold[1] = getBool(kRHold);
        s.dryKill = getBool(kDryKill);
        s.miso = effBool(kDipMiso); s.spreadDip = effBool(kDipSpread);
        s.lswap = effBool(kDipLSwap); s.rswap = effBool(kDipRSwap);
        s.unsync = effBool(kDipUnsync); s.trails = effBool(kDipTrails);
        s.bpm = bpm;
        s.bend = effBool(kBend);
        s.bXtal = eff(kBXtal); s.bSlip = eff(kBSlip); s.bLost = eff(kBLost); s.bFound = eff(kBFound);
        s.bHop = eff(kBHop); s.bXTalk = eff(kBXTalk); s.bBits = effInt(kBBits);

        // --- ramping / expression on the knobs whose CONTROL dips are on ---
        float lt = eff(kLTime), lm = eff(kLModify), bl = eff(kBlend), rm = eff(kRModify), rt = eff(kRTime), mix = eff(kMix);
        const bool bounce = effBool(kDipBounce);
        const bool anyOn = s.on[0] || s.on[1];
        if (anyOn && !prevAnyOn_ && !bounce) ramper_.trigger();   // RAMP: one movement when the pedal is engaged
        prevAnyOn_ = anyOn;
        const bool targets = effBool(kDipLTime) || effBool(kDipLMod) || effBool(kDipBlend) || effBool(kDipRMod) || effBool(kDipRTime);
        const bool rev = effInt(kDipPolarity) == 1;
        const bool top = effInt(kDipSweep) == 1;
        if (effBool(kExpActive))
        {
            float w = eff(kExpression) / 127.0f;
            if (rev) w = 1.0f - w;
            if (targets) applyTargets(w, top, lt, lm, bl, rm, rt);
            else mix = fl::Ramper::apply(mix, w, top);   // no targets: expression moves MIX
        }
        else if (targets)
        {
            float w = ramper_.advance(dt, eff(kRampSpeed), bounce, effInt(kRamping) == 1);
            if (rev) w = 1.0f - w;
            applyTargets(w, top, lt, lm, bl, rm, rt);
        }
        s.time[0] = lt; s.modify[0] = lm; s.blend = bl; s.modify[1] = rm; s.time[1] = rt; s.mix = mix;

        engine_->set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_->process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d%%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        auto ctlFor = [&](int ch, float timeV, float altV) {
            fl::Ctl c;
            c.side = fl::modifySide(get(ch ? kRModify : kLModify));
            c.t = fl::clamp127(timeV) / 127.0f;
            c.a = fl::clamp127(altV) / 127.0f;
            c.synced = !getBool(kDipUnsync);
            c.bpm = bpm_.load(std::memory_order_relaxed);
            return c;
        };
        switch (index)
        {
            case kWetVol:
            {
                const float g = fl::volumeGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kLTime: case kRTime:
            {
                const int ch = index == kRTime ? 1 : 0;
                const fl::Ctl c = ctlFor(ch, v, get(ch ? kRAlt : kLAlt));
                out = fl::describeTime(catOf(ch), c.side, c);
                return true;
            }
            case kLModify: case kRModify:
            {
                const int ch = index == kRModify ? 1 : 0;
                const float m = fl::modifyAmount(v);
                if (m < 0.03f) { out = "Off"; return true; }
                out = fl::describeModify(catOf(ch), fl::modifySide(v), fl::clamp01((m - 0.03f) / 0.97f));
                return true;
            }
            case kLAlt: case kRAlt:
            {
                const int ch = index == kRAlt ? 1 : 0;
                out = fl::describeAlt(catOf(ch), fl::modifySide(get(ch ? kRModify : kLModify)), fl::clamp127(v) / 127.0f);
                return true;
            }
            case kLMode: case kRMode:
            {
                static const char* names[6] = { "1 Reverb", "2 Pitch", "3 Warp", "4 Delay", "5 Synth", "6 Bend" };
                const int ch = index == kRMode ? 1 : 0;
                const bool swap = getBool(ch ? kDipRSwap : kDipLSwap);
                const int family = ch == 0 ? (swap ? 1 : 0) : (swap ? 0 : 1);
                out = names[family * 3 + std::clamp(iv, 0, 2)];
                return true;
            }
            case kMix: out = pct(v); return true;
            case kBlend:
            {
                const int r = getInt(kRouting);
                const int b = (int)std::lround(v / 127.0f * 100.0f);
                if (r == 1) std::snprintf(buf, sizeof buf, "L%d R%d", 100 - b, b);
                else std::snprintf(buf, sizeof buf, "%s %d%%", r == 0 ? "R" : "L", b);
                out = buf; return true;
            }
            case kSpill: out = iv <= 0 ? "None" : (iv >= 127 ? "Unity" : pct(v)); return true;
            case kGlue: out = iv <= 0 ? "Off" : pct(v); return true;
            case kLEq: case kREq:
            {
                const float e = (fl::clamp127(v) - 63.5f) / 63.5f;
                if (std::fabs(e) < 0.03f) { out = "Flat"; return true; }
                std::snprintf(buf, sizeof buf, e > 0.0f ? "Thin %d%%" : "Dark %d%%", (int)std::lround(std::fabs(e) * 100.0f));
                out = buf; return true;
            }
            case kLHold: case kRHold:
            {
                const int ch = index == kRHold ? 1 : 0;
                const int cat = catOf(ch);
                const char* name = fl::kHoldName[cat][fl::modifySide(get(ch ? kRModify : kLModify))];
                std::snprintf(buf, sizeof buf, "%s %s", name, iv ? "ON" : "off");
                out = buf; return true;
            }
            case kRampSpeed:
            {
                const double p = fl::Ramper::periodSec(v);
                std::snprintf(buf, sizeof buf, p < 1.0 ? "%.2f s" : "%.1f s", p);
                out = buf; return true;
            }
            case kTempo: std::snprintf(buf, sizeof buf, "%d BPM", iv); out = buf; return true;
            case kBXtal:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "1/%.1f", 1.0 + 15.0 * (v / 127.0) * (v / 127.0));
                out = buf; return true;
            case kBSlip: case kBLost: case kBFound: case kBHop: case kBXTalk:
                out = iv <= 0 ? "Off" : pct(v); return true;
            case kSaveL: case kSaveR: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "FLS1" | u32 nParams | 4 x slot {u8 valid, f32 x n} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from an older version may hold fewer parameters: the rest keep their current values.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + kSlots * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < kSlots; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x31534C46;   // "FLS1"
    static constexpr int kSlots = 4;                 // L / R, and L / R of the second bank (BANK dip)
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[kSlots]; float v[kSlots][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Found & Lost";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('F', 'n', 'L', 's');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    int catOf(int ch) const
    {
        fl::Settings s;
        s.wetMakeup = 2.2f;   // level-matched, 2026-12-06 (+6.8 dB on the wet; WET VOL still reads relative to this)
        s.mode[0] = getInt(kLMode); s.mode[1] = getInt(kRMode);
        s.lswap = getBool(kDipLSwap); s.rswap = getBool(kDipRSwap);
        return fl::channelCat(ch, s);
    }

    void applyTargets(float w, bool top, float& lt, float& lm, float& bl, float& rm, float& rt)
    {
        if (effBool(kDipLTime)) lt = fl::Ramper::apply(lt, w, top);
        if (effBool(kDipLMod)) lm = fl::Ramper::apply(lm, w, top);
        if (effBool(kDipBlend)) bl = fl::Ramper::apply(bl, w, top);
        if (effBool(kDipRMod)) rm = fl::Ramper::apply(rm, w, top);
        if (effBool(kDipRTime)) rt = fl::Ramper::apply(rt, w, top);
    }

    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches and their holds,
    // the toggle itself, the bank, the save buttons, dry kill (global on the pedal), the clock or the MIDI channel.
    static bool inPreset(int i)
    {
        return i != kLOn && i != kROn && i != kLHold && i != kRHold && i != kPreset && i != kDipBank && i != kDryKill
            && i != kClock && i != kTempo && i != kMidiCh && i != kSaveL && i != kSaveR;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        const int bank = getBool(kDipBank) ? 1 : 0;
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            SlotA& sl = slots_[bank * 2 + k];
            for (int i = 0; i < kNumParams; ++i) sl.v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            sl.valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_ || bank != lastBank_)
        {
            const bool moved = pr != lastPreset_;
            lastPreset_ = pr; lastBank_ = bank;
            const int slot = bank * 2 + (pr == 0 ? 0 : 1);
            const bool recall = pr != 1 && slots_[slot].valid.load();
            if (moved || recall)
                for (int i = 0; i < kNumParams; ++i)
                {
                    const bool hold = recall && inPreset(i);
                    held_[i].store(hold);
                    if (hold) { eff_[i].store(slots_[slot].v[i].load()); heldAt_[i] = getNormalised(i); }
                }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_->reset();
        ramper_.reset();
        prevAnyOn_ = getBool(kLOn) || getBool(kROn);
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        lastBank_ = getBool(kDipBank) ? 1 : 0;
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < kSlots; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    // MODIFY: below 64 = the A mode (counter-clockwise), above = the B mode; the further from noon, the more.
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});
        prog("Last Bus Home", { { kLMode, 0 }, { kLModify, 20 }, { kLTime, 90 }, { kLAlt, 90 }, { kRMode, 0 }, { kRModify, 40 },
                                { kRTime, 76 }, { kRAlt, 70 }, { kRouting, 2 }, { kBlend, 80 }, { kMix, 70 }, { kREq, 40 } });
        prog("Choir Loft", { { kLMode, 1 }, { kLModify, 3 }, { kLTime, 70 }, { kLAlt, 70 }, { kRMode, 2 }, { kRModify, 30 },
                             { kRTime, 30 }, { kRAlt, 64 }, { kRouting, 0 }, { kBlend, 64 }, { kMix, 60 } });
        prog("Marble Run", { { kLMode, 1 }, { kLModify, 90 }, { kLTime, 74 }, { kLAlt, 50 }, { kRMode, 0 }, { kRModify, 104 },
                             { kRTime, 40 }, { kRAlt, 30 }, { kRouting, 0 }, { kBlend, 70 }, { kMix, 64 }, { kDipSpread, 1 } });
        prog("Rubber Phaser", { { kLMode, 2 }, { kLModify, 30 }, { kLTime, 50 }, { kLAlt, 100 }, { kRMode, 2 }, { kRModify, 100 },
                                { kRTime, 40 }, { kRAlt, 50 }, { kRouting, 0 }, { kBlend, 50 }, { kMix, 90 } });
        prog("Glass Organ", { { kWetVol, 44 }, { kLMode, 0 }, { kLModify, 100 }, { kLTime, 60 }, { kLAlt, 90 }, { kRMode, 1 }, { kRModify, 30 },
                              { kRTime, 40 }, { kRAlt, 60 }, { kRouting, 2 }, { kBlend, 64 }, { kMix, 80 } });
        prog("Pipe Dream", { { kLMode, 0 }, { kLModify, 10 }, { kLTime, 80 }, { kLAlt, 100 }, { kRMode, 1 }, { kRModify, 112 },
                             { kRTime, 30 }, { kRAlt, 64 }, { kRouting, 2 }, { kBlend, 70 }, { kMix, 70 }, { kResType, 0 } });
        prog("Prism Wash", { { kWetVol, 54 }, { kLMode, 2 }, { kLModify, 100 }, { kLTime, 40 }, { kLAlt, 40 }, { kRMode, 0 }, { kRModify, 30 },
                             { kRTime, 64 }, { kRAlt, 30 }, { kRouting, 0 }, { kBlend, 60 }, { kMix, 70 } });
        prog("Chorus Line", { { kLMode, 0 }, { kLModify, 90 }, { kLTime, 50 }, { kLAlt, 100 }, { kRMode, 2 }, { kRModify, 30 },
                              { kRTime, 40 }, { kRAlt, 100 }, { kRouting, 2 }, { kBlend, 90 }, { kMix, 64 }, { kDipSpread, 1 } });
        prog("Worn Cassette", { { kWetVol, 127 }, { kLOn, 0 }, { kRMode, 2 }, { kRModify, 110 }, { kRTime, 40 }, { kRAlt, 60 }, { kGlue, 78 },
                                { kMix, 127 }, { kREq, 30 } });
        prog("Glued Room", { { kWetVol, 127 }, { kLModify, 96 }, { kLTime, 40 }, { kROn, 0 }, { kGlue, 90 }, { kMix, 50 } });
        prog("Tumble Dry", { { kLOn, 0 }, { kRModify, 100 }, { kRTime, 50 }, { kRAlt, 80 }, { kDipSpread, 1 }, { kMix, 64 } });
        prog("Slow Ramp Swell", { { kLModify, 4 }, { kLTime, 100 }, { kRModify, 26 }, { kDipLMod, 1 }, { kDipBounce, 1 },
                                  { kRampSpeed, 30 }, { kDipSweep, 1 } });
        // the BENT page
        prog("Bent: Lost Tapes", { { kRModify, 30 }, { kRTime, 60 }, { kRAlt, 90 }, { kBend, 1 }, { kBFound, 90 }, { kBLost, 40 },
                                   { kBXtal, 30 } });
        prog("Bent: Mode Roulette", { { kLModify, 24 }, { kRModify, 104 }, { kBend, 1 }, { kBHop, 70 }, { kBSlip, 30 } });
        prog("Bent: Crosstalk Choir", { { kLMode, 1 }, { kLModify, 2 }, { kLAlt, 80 }, { kRMode, 1 }, { kRModify, 110 }, { kBend, 1 },
                                        { kBXTalk, 80 }, { kBBits, 1 } });
        prog("Bent: Eight Bit Attic", { { kLModify, 16 }, { kRMode, 2 }, { kRModify, 100 }, { kBend, 1 }, { kBBits, 2 }, { kBXtal, 70 },
                                        { kBSlip, 60 } });
    }

    std::unique_ptr<fl::Engine> engine_;
    fl::Ramper ramper_;
    double fs_ = 48000.0;
    bool prevAnyOn_ = true;
    std::atomic<float> bpm_{ 120.0f };
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[kSlots];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1, lastBank_ = 0;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(FoundLost)
