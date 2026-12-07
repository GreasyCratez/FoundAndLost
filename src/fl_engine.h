// fl_engine.h - Found & Lost DSP engine: two channels (Left: Reverb / Pitch / Warp, Right: Delay / Synth / Bend), the
// routing between them, GLUE, and the BENT page's circuit bends.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. Knob values are the
// pedal's MIDI values (0..127 floats), so a value here equals the CC value on the pedal. See docs/DESIGN.md.
//
// Signal flow (one block):
//
//   in -> [MISO: mono] -> routing:
//        L+R   x -> L channel -> a ;  x -> R channel -> b ;            stage = BLEND crossfade (a .. b)
//        L>R   x -> L channel -> a ;  a + SPILL*x -> R channel -> b ;  stage = BLEND crossfade (a .. b) = R's mix
//        L<R   the same, right into left
//      -> [BENT: crystal clock, word size, address slips, lost blocks, found ghosts]  (only while Bend is up)
//      -> out = dry * (1 - MIX) + stage * MIX * WET VOLUME   (DRY KILL removes the dry)
//      -> GLUE (compressor that tips into saturation) -> out
//
// A channel: input -> [mode, 100 % wet, faded in from noon on MODIFY] -> EQ -> engaged / bypassed (TRAILS lets the
// bypassed effect ring out). Both channels bypassed (and no TRAILS) = the input, untouched.

#pragma once

#include "fl_modes.h"

namespace fl {

inline float volumeGain(float v)   // WET VOLUME: noon = unity, 0 = silent, 127 = +6 dB
{
    v = clamp127(v);
    return v <= 64.0f ? std::pow(v / 64.0f, 1.6f) : 1.0f + (v - 64.0f) / 63.0f;
}

// Plain values for one block (after ramping / expression / preset slots).
struct Settings
{
    float wetVol = 64.0f, mix = 64.0f, blend = 64.0f, spill = 0.0f, glue = 0.0f;
    float wetMakeup = 1.0f;          // level-matched, 2026-12-06: fixed wet-path makeup (the plugin sets it); 1 = the pedal-literal wet
    float time[2] = { 64.0f, 64.0f }, modify[2] = { 40.0f, 90.0f }, alt[2] = { 64.0f, 64.0f }, eq[2] = { 64.0f, 64.0f };
    int mode[2] = { 0, 0 };          // the 1-2-3 / 4-5-6 toggles (0..2)
    int routing = 1;                 // 0 L>R, 1 L+R, 2 L<R
    int spreadTo = 1;                // hidden SPREAD toggle: 0 left only, 1 both, 2 right only
    int resType = 1;                 // 0 hybrid, 1 clean, 2 clipped
    bool on[2] = { true, true }, hold[2] = { false, false };
    bool dryKill = false, miso = false, spreadDip = false, lswap = false, rswap = false, unsync = false, trails = false;
    double bpm = 120.0;
    // BENT
    bool bend = false;
    float bXtal = 0.0f, bSlip = 0.0f, bLost = 0.0f, bFound = 0.0f, bHop = 0.0f, bXTalk = 0.0f;
    int bBits = 0;                   // 0 = 24 (stock), 1 = 12, 2 = 8
};

// Which category a channel plays: the left channel's toggle picks Reverb / Pitch / Warp, the right's Delay / Synth /
// Bend; L SWAP / R SWAP give a channel the other side's three.
inline int channelCat(int ch, const Settings& s)
{
    const int family = ch == 0 ? (s.lswap ? 1 : 0) : (s.rswap ? 0 : 1);
    return family * 3 + std::clamp(s.mode[ch], 0, 2);
}
inline int modifySide(float v) { return v < 63.5f ? 0 : 1; }
inline float modifyAmount(float v) { return std::min(1.0f, std::fabs(v - 63.5f) / 63.5f); }

// ------------------------------------------------------------------------------------------------------------------
class Channel
{
public:
    static constexpr size_t kPoolFloats = (size_t)1 << 21;   // 8 MB: Tape's 4 s stereo at up to 96 kHz

    Channel() : pool_(kPoolFloats) {}

    void prepare(float fs) { fs_ = fs; reset(); }
    void reset()
    {
        cur_ = -1; fade_ = 0.0f; g_ = -1.0f; amt_ = 0.0f; stale_ = true;
        eqL_.clear(); eqR_.clear(); eqKind_ = 0; lastEq_ = -1.0f;
    }

    // in -> out (may alias). cat/side may be overridden by the BENT page's Mode Hop.
    void process(const float* inL, const float* inR, float* outL, float* outR, int n, const Settings& s, int ch, int cat,
                 int side)
    {
        const float mod = s.modify[ch];
        Ctl c;
        c.side = side;
        const float m = modifyAmount(mod);
        c.m = clamp01((m - 0.03f) / 0.97f);
        c.t = clamp127(s.time[ch]) / 127.0f;
        c.a = clamp127(s.alt[ch]) / 127.0f;
        c.hold = s.hold[ch];
        c.spread = s.spreadDip && (s.spreadTo == 1 || s.spreadTo == ch * 2);
        c.synced = !s.unsync;
        c.bpm = s.bpm;
        c.resType = s.resType;
        const float amtT = clamp01(m / 0.06f);                        // noon = no effect, faded in over the first 6 %
        const int tid = cat * 2 + side;
        const bool on = s.on[ch];
        if (g_ < 0.0f) g_ = on ? 1.0f : 0.0f;                         // first block after a reset: no fade
        const float gT = on ? 1.0f : 0.0f;
        const bool trails = s.trails;

        // fully bypassed with no trails: the input, nothing runs (and the old tail is forgotten)
        if (!on && !trails && g_ <= 0.0f)
        {
            if (outL != inL) std::memcpy(outL, inL, sizeof(float) * (size_t)n);
            if (outR != inR) std::memcpy(outR, inR, sizeof(float) * (size_t)n);
            stale_ = true;
            return;
        }
        if (cur_ != tid && fade_ <= 0.0f) { startMode(tid); }
        else if (stale_ && !trails) { startMode(cur_ >= 0 ? cur_ : tid); }
        stale_ = false;
        if (cur_ >= 0) modes_[cur_ / 2]->control(c);
        setEq(s.eq[ch]);

        const float kG = 1.0f / (0.01f * fs_), kF = 1.0f / (0.008f * fs_), kA = 1.0f / (0.02f * fs_);
        const float fadeT = cur_ == tid ? 1.0f : 0.0f;
        bool needMode = false;
        for (int i = 0; i < n; ++i)
        {
            g_ += std::clamp(gT - g_, -kG, kG);
            fade_ += std::clamp(fadeT - fade_, -kF, kF);
            amt_ += std::clamp(amtT - amt_, -kA, kA);
            gs_[i] = g_;
            ws_[i] = amt_ * fade_;
            if (ws_[i] > 0.0f) needMode = true;
            const float gi = trails ? g_ : 1.0f;
            bufL_[i] = inL[i] * gi;
            bufR_[i] = inR[i] * gi;
            dryL_[i] = bufL_[i]; dryR_[i] = bufR_[i];
        }
        if (needMode && cur_ >= 0) modes_[cur_ / 2]->process(bufL_, bufR_, n);
        for (int i = 0; i < n; ++i)
        {
            const float w = ws_[i];
            float eL = needMode ? dryL_[i] + w * (bufL_[i] - dryL_[i]) : dryL_[i];
            float eR = needMode ? dryR_[i] + w * (bufR_[i] - dryR_[i]) : dryR_[i];
            if (eqKind_) { eL = eqL_.run(eL, eqc_); eR = eqR_.run(eR, eqc_); }
            const float g = gs_[i];
            const float xl = inL[i], xr = inR[i];
            outL[i] = xl * (1.0f - g) + (trails ? eL : g * eL);
            outR[i] = xr * (1.0f - g) + (trails ? eR : g * eR);
        }
    }

    int current() const { return cur_; }
    bool poolShort() const { return pool_.shortfall; }

private:
    void startMode(int id)
    {
        pool_.rewind();
        Mode* md = modes_[id / 2];
        md->init(pool_, fs_, id % 2);
        cur_ = id;
        fade_ = 0.0f;
    }

    void setEq(float v)
    {
        if (v == lastEq_) return;
        lastEq_ = v;
        const float e = (clamp127(v) - 63.5f) / 63.5f;   // clockwise cuts lows (thinner), counter-clockwise cuts highs (darker)
        const int kind = std::fabs(e) < 0.03f ? 0 : (e > 0.0f ? 1 : 2);
        if (kind != eqKind_) { eqL_.clear(); eqR_.clear(); }
        eqKind_ = kind;
        if (kind == 1) eqc_ = bqHighpass(20.0f * std::pow(75.0f, e), 0.707f, fs_);
        else if (kind == 2) eqc_ = bqLowpass(20000.0f * std::pow(0.03f, -e), 0.707f, fs_);
    }

    static constexpr int kMaxBlock = 256;
    Pool pool_;
    ReverbMode rv_;
    PitchMode pm_;
    WarpMode wm_;
    DelayMode dm_;
    SynthMode sm_;
    BendMode bm_;
    Mode* modes_[kNumCats] = { &rv_, &pm_, &wm_, &dm_, &sm_, &bm_ };
    Bq eqL_, eqR_;
    BqC eqc_;
    float fs_ = 48000.0f, fade_ = 0.0f, g_ = -1.0f, amt_ = 0.0f, lastEq_ = -1.0f;
    int cur_ = -1, eqKind_ = 0;
    bool stale_ = true;
    float bufL_[kMaxBlock] = {}, bufR_[kMaxBlock] = {}, dryL_[kMaxBlock] = {}, dryR_[kMaxBlock] = {}, gs_[kMaxBlock] = {},
          ws_[kMaxBlock] = {};
};

// ------------------------------------------------------------------------------------------------------------------
// GLUE: compression that turns into saturation further up (off at 0).
// ------------------------------------------------------------------------------------------------------------------
class Glue
{
public:
    void prepare(float fs) { fs_ = fs; env_.set(0.003f, 0.12f, fs); reset(); }
    void reset() { env_.clear(); gain_ = 1.0f; sub_ = 0; step_ = 0.0f; }
    void process(float* L, float* R, int n, float glue127)
    {
        const float gl = clamp127(glue127) / 127.0f;
        if (gl <= 0.0f) { gain_ = 1.0f; return; }
        const float c = std::min(1.0f, gl * 2.0f);
        const float thrDb = -6.0f - 24.0f * c, ratio = 1.0f + 5.0f * c, makeup = std::pow(10.0f, c * 6.0f / 20.0f);
        const float drive = 1.0f + 10.0f * std::max(0.0f, gl - 0.5f);
        const float comp = 1.0f / std::pow(drive, 0.35f);   // level-matched, 2026-12-06: was ^0.6, which took 2-6 dB off every GLUE-heavy sound
        for (int i = 0; i < n; ++i)
        {
            const float e = env_.run(std::max(std::fabs(L[i]), std::fabs(R[i])));
            if (sub_ == 0)
            {
                const float overDb = 20.0f * std::log10(std::max(e, 1e-6f)) - thrDb;
                const float grDb = overDb > 0.0f ? overDb * (1.0f - 1.0f / ratio) : 0.0f;
                const float target = std::pow(10.0f, -grDb / 20.0f) * makeup;
                step_ = (target - gain_) / 16.0f;
            }
            sub_ = (sub_ + 1) & 15;
            gain_ += step_;
            L[i] = drive > 1.0f ? softClip(L[i] * gain_ * drive) * comp : L[i] * gain_;
            R[i] = drive > 1.0f ? softClip(R[i] * gain_ * drive) * comp : R[i] * gain_;
        }
    }

private:
    Env env_;
    float fs_ = 48000.0f, gain_ = 1.0f, step_ = 0.0f;
    int sub_ = 0;
};

// ------------------------------------------------------------------------------------------------------------------
// BENT: what a circuit bender did to the DSP board. Runs on the wet signal only, only while Bend is up, from its own
// random generator and memory, so the stock pedal is untouched (tests/dsp_test.cpp proves it bit for bit).
//   XTAL       the DSP's crystal slowed with a pot: the wet is sample-and-held at 1/1 .. 1/16 with clock jitter
//   ADDR SLIP  a wire on the RAM address lines: the read jumps and loops a short slice a few times
//   LOST       a cold joint on the output: whole blocks of the wet drop out
//   FOUND      the memory still holds old audio: ghosts of the last 8 seconds come back (half / double speed, backwards)
//   MODE HOP   (in the engine) the mode switch pins shorted: channels hop between modes and A / B
//   X-TALK     (in the engine) the two channels bleed into each other's inputs
//   BITS       the word size: 24 (stock) / 12 / 8
// ------------------------------------------------------------------------------------------------------------------
class Bent
{
public:
    Bent() : pool_(((size_t)1 << 21) + ((size_t)1 << 19)) {}
    void prepare(float fs)
    {
        fs_ = fs;
        pool_.rewind();
        for (int c = 0; c < 2; ++c) { hist_[c].init(pool_, (uint32_t)(8.5f * fs)); slip_[c].init(pool_, (uint32_t)(1.1f * fs)); }
        reset();
    }
    void reset()
    {
        for (int c = 0; c < 2; ++c) { hist_[c].clearState(); slip_[c].clearState(); held_[c] = 0.0f; }
        holdPh_ = 1.0f; slipLeft_ = 0; lostT_ = 0.0f; lostG_ = 1.0f;
        for (auto& g : ghost_) g.on = false;
        rng_.seed(0x6C057u);
    }
    bool poolShort() const { return pool_.shortfall; }

    void process(float* L, float* R, int n, const Settings& s)
    {
        const float xt = s.bXtal / 127.0f, sl = s.bSlip / 127.0f, lo = s.bLost / 127.0f, fo = s.bFound / 127.0f;
        const float q = s.bBits == 1 ? 2048.0f : (s.bBits == 2 ? 128.0f : 0.0f);
        const float slipP = sl * 3.0f / fs_, lostP = lo * 3.0f / fs_, foundP = fo * 1.2f / fs_;
        const float kL = 1.0f - std::exp(-1.0f / (0.001f * fs_));
        for (int i = 0; i < n; ++i)
        {
            float l = L[i], r = R[i];
            // XTAL: sample-and-hold at a slowed, jittery clock
            if (xt > 0.0f)
            {
                holdPh_ += 1.0f / (1.0f + 15.0f * xt * xt * (1.0f + 0.3f * xt * rng_.next()));
                if (holdPh_ >= 1.0f) { holdPh_ -= std::floor(holdPh_); held_[0] = l; held_[1] = r; }
                l = held_[0]; r = held_[1];
            }
            // BITS
            if (q > 0.0f) { l = std::floor(l * q + 0.5f) / q; r = std::floor(r * q + 0.5f) / q; }
            // ADDR SLIP: loop a short slice from a jumped address a few times
            slip_[0].push(l); slip_[1].push(r);
            if (slipLeft_ <= 0 && sl > 0.0f && rng_.uni() < slipP)
            {
                slipLen_ = (int)((0.03f + 0.22f * rng_.uni()) * fs_);
                const float back = (float)slipLen_ + rng_.uni() * std::max(0.0f, (float)slip_[0].filled - 2.0f * (float)slipLen_ - 8.0f);
                slipStart_ = (double)slip_[0].count - back;
                slipLeft_ = slipLen_ * (2 + rng_.below(5));
                slipPos_ = 0;
            }
            if (slipLeft_ > 0)
            {
                const double pos = slipStart_ + (double)(slipPos_ % slipLen_);
                const int edge = std::min(slipPos_ % slipLen_, slipLen_ - 1 - slipPos_ % slipLen_);
                const float w = std::min(1.0f, (float)edge / 96.0f);
                l = lerp(l, slip_[0].absLin(pos), w);
                r = lerp(r, slip_[1].absLin(pos), w);
                ++slipPos_;
                --slipLeft_;
            }
            // LOST: drop-outs
            if (lostT_ <= 0.0f && lo > 0.0f && rng_.uni() < lostP) lostT_ = (0.02f + 0.28f * rng_.uni()) * fs_;
            lostG_ += ((lostT_ > 0.0f ? 0.0f : 1.0f) - lostG_) * kL;
            if (lostT_ > 0.0f) lostT_ -= 1.0f;
            l *= lostG_; r *= lostG_;
            // FOUND: ghosts of the last seconds
            hist_[0].push(L[i]); hist_[1].push(R[i]);
            if (fo > 0.0f && rng_.uni() < foundP) startGhost(fo);
            for (auto& g : ghost_)
            {
                if (!g.on) continue;
                const float w = hann((float)g.age / (float)g.len) * g.gain;
                l += hist_[0].absLin(g.rp) * w * g.pl;
                r += hist_[1].absLin(g.rp) * w * g.pr;
                g.rp += g.inc;
                if (++g.age >= g.len) g.on = false;
            }
            L[i] = l; R[i] = r;
        }
    }

private:
    struct Ghost { bool on = false; double rp = 0.0; float inc = 1.0f, gain = 0.5f, pl = 1.0f, pr = 1.0f; int len = 1, age = 0; };
    void startGhost(float fo)
    {
        Ghost* g = nullptr;
        for (auto& x : ghost_) if (!x.on) { g = &x; break; }
        if (!g) return;
        static constexpr float rates[5] = { 0.5f, 1.0f, 1.0f, 2.0f, -1.0f };
        const float inc = rates[rng_.below(5)];
        const int len = (int)((0.2f + 1.0f * rng_.uni()) * fs_);
        const float need = (float)len * (inc > 0.0f ? std::max(0.0f, inc - 1.0f) : 2.0f) + 1.5f * fs_;
        const float span = (float)hist_[0].filled - need - 8.0f;
        if (span <= 0.0f) return;
        const float back = need + rng_.uni() * std::min(span, 6.5f * fs_);
        g->on = true; g->len = len; g->age = 0; g->inc = inc;
        g->rp = (double)hist_[0].count - back;
        g->gain = 0.8f * fo;
        const float pan = rng_.next();
        g->pl = 1.0f - std::max(0.0f, pan); g->pr = 1.0f + std::min(0.0f, pan);
    }

    Pool pool_;
    Ring hist_[2], slip_[2];
    Ghost ghost_[2];
    Rng rng_{ 0x6C057u };
    double slipStart_ = 0.0;
    float fs_ = 48000.0f, holdPh_ = 1.0f, held_[2] = {}, lostT_ = 0.0f, lostG_ = 1.0f;
    int slipLen_ = 1, slipLeft_ = 0, slipPos_ = 0;
};

// ------------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    static constexpr int kChunk = 256;

    Engine() { prepare(48000.0f); }   // memory is carved here; prepare() only re-carves it for another rate

    void prepare(float fs)
    {
        fs_ = fs;
        ch_[0].prepare(fs); ch_[1].prepare(fs);
        glue_.prepare(fs);
        bent_.prepare(fs);
        reset();
    }
    void reset()
    {
        ch_[0].reset(); ch_[1].reset(); glue_.reset(); bent_.reset();
        first_ = true; gb_ = 1.0f;
        for (int c = 0; c < 2; ++c) { hopT_[c] = 0.0f; hopCat_[c] = -1; hopSide_[c] = 0; }
        hopRng_.seed(0x40B5u);
        std::memset(prevL_, 0, sizeof prevL_); std::memset(prevR_, 0, sizeof prevR_);
    }
    void set(const Settings& s) { s_ = s; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int i0 = 0; i0 < n; i0 += kChunk)
        {
            const int m = std::min(kChunk, n - i0);
            chunk(inL + i0, inR + i0, outL + i0, outR + i0, m);
        }
    }

    int currentMode(int ch) const { return ch_[ch].current(); }
    bool poolShort() const { return ch_[0].poolShort() || ch_[1].poolShort() || bent_.poolShort(); }

private:
    void chunk(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const Settings& s = s_;
        // input (in-place safe: everything is copied before outputs are written)
        for (int i = 0; i < n; ++i)
        {
            xl_[i] = inL[i]; xr_[i] = inR[i];
            if (s.miso) { const float mono = 0.5f * (xl_[i] + xr_[i]); ml_[i] = mr_[i] = mono; }
            else { ml_[i] = xl_[i]; mr_[i] = xr_[i]; }
        }
        // per-block targets, smoothed linearly across the block
        const float mixT = clamp127(s.mix) / 127.0f;
        const float dryT = s.dryKill ? 0.0f : 1.0f - mixT;
        // level-matched, 2026-12-06: the wet engines sit ~8 dB under the dry (a reverb / pitch / warp tail on a plucked or held note), so a linear MIX at noon lost 3-5 dB against bypass; a fixed makeup brings the wet back (see Settings::wetMakeup)
        const float wetT = mixT * volumeGain(s.wetVol) * s.wetMakeup;
        const float blendT = clamp127(s.blend) / 127.0f, spillT = clamp127(s.spill) / 127.0f;
        if (first_) { dry_ = dryT; wet_ = wetT; blend_ = blendT; spill_ = spillT; first_ = false; }
        const float inv = 1.0f / (float)n;
        const float dD = (dryT - dry_) * inv, dW = (wetT - wet_) * inv, dB = (blendT - blend_) * inv, dS = (spillT - spill_) * inv;

        int cat[2], side[2];
        for (int c = 0; c < 2; ++c) { cat[c] = channelCat(c, s); side[c] = modifySide(s.modify[c]); }
        if (s.bend) hop(cat, side, n, s);

        // X-TALK (bent): each channel hears the other's last chunk
        const float xt = s.bend ? s.bXTalk / 127.0f * 0.8f : 0.0f;
        float* aL = chL_[0]; float* aR = chR_[0];
        float* bL = chL_[1]; float* bR = chR_[1];
        if (s.routing == 1)
        {
            for (int i = 0; i < n; ++i)
            {
                aL[i] = ml_[i]; aR[i] = mr_[i]; bL[i] = ml_[i]; bR[i] = mr_[i];
                if (xt > 0.0f) { aL[i] += xt * softClip(prevR_[1][i]); aR[i] += xt * softClip(prevL_[1][i]);
                                 bL[i] += xt * softClip(prevR_[0][i]); bR[i] += xt * softClip(prevL_[0][i]); }
            }
            ch_[0].process(aL, aR, aL, aR, n, s, 0, cat[0], side[0]);
            ch_[1].process(bL, bR, bL, bR, n, s, 1, cat[1], side[1]);
            float b = blend_;
            for (int i = 0; i < n; ++i, b += dB) { stL_[i] = aL[i] + b * (bL[i] - aL[i]); stR_[i] = aR[i] + b * (bR[i] - aR[i]); }
        }
        else
        {
            const int first = s.routing == 0 ? 0 : 1, second = 1 - first;
            float* fL = chL_[first]; float* fR = chR_[first];
            float* sL = chL_[second]; float* sR = chR_[second];
            for (int i = 0; i < n; ++i)
            {
                fL[i] = ml_[i]; fR[i] = mr_[i];
                if (xt > 0.0f) { fL[i] += xt * softClip(prevR_[second][i]); fR[i] += xt * softClip(prevL_[second][i]); }
            }
            ch_[first].process(fL, fR, fL, fR, n, s, first, cat[first], side[first]);
            float sp = spill_;
            for (int i = 0; i < n; ++i, sp += dS) { sL[i] = fL[i] + sp * ml_[i]; sR[i] = fR[i] + sp * mr_[i]; }
            ch_[second].process(sL, sR, sL, sR, n, s, second, cat[second], side[second]);
            // BLEND = how much of the second channel is heard (its mix)
            float b = blend_;
            for (int i = 0; i < n; ++i, b += dB) { stL_[i] = fL[i] + b * (sL[i] - fL[i]); stR_[i] = fR[i] + b * (sR[i] - fR[i]); }
        }
        if (s.bend)
        {
            for (int c = 0; c < 2; ++c) { std::memcpy(prevL_[c], chL_[c], sizeof(float) * (size_t)n); std::memcpy(prevR_[c], chR_[c], sizeof(float) * (size_t)n); }
            bent_.process(stL_, stR_, n, s);
        }
        // mix, GLUE, global bypass
        float d = dry_, w = wet_;
        for (int i = 0; i < n; ++i, d += dD, w += dW)
        {
            stL_[i] = d * ml_[i] + w * stL_[i];
            stR_[i] = d * mr_[i] + w * stR_[i];
        }
        dry_ = dryT; wet_ = wetT; blend_ = blendT; spill_ = spillT;
        glue_.process(stL_, stR_, n, s.glue);
        const float gbT = (s.on[0] || s.on[1] || s.trails) ? 1.0f : 0.0f;
        const float kB = 1.0f / (0.01f * fs_);
        for (int i = 0; i < n; ++i)
        {
            gb_ += std::clamp(gbT - gb_, -kB, kB);
            float l = gb_ >= 1.0f ? stL_[i] : (gb_ <= 0.0f ? xl_[i] : xl_[i] + gb_ * (stL_[i] - xl_[i]));
            float r = gb_ >= 1.0f ? stR_[i] : (gb_ <= 0.0f ? xr_[i] : xr_[i] + gb_ * (stR_[i] - xr_[i]));
            if (!std::isfinite(l) || !std::isfinite(r)) { l = r = 0.0f; bad_ = true; }
            outL[i] = std::clamp(l, -4.0f, 4.0f);
            outR[i] = std::clamp(r, -4.0f, 4.0f);
        }
        if (bad_) { bad_ = false; ch_[0].reset(); ch_[1].reset(); glue_.reset(); bent_.reset(); }
    }

    // MODE HOP (bent): the toggle pins shorted - each channel jumps to a random mode of its three, and A or B
    void hop(int* cat, int* side, int n, const Settings& s)
    {
        const float h = s.bHop / 127.0f;
        for (int c = 0; c < 2; ++c)
        {
            if (h <= 0.0f) { hopCat_[c] = -1; continue; }
            hopT_[c] -= (float)n;
            if (hopT_[c] <= 0.0f)
            {
                hopT_[c] = (4.0f * std::pow(0.04f, h)) * fs_ * (0.5f + hopRng_.uni());   // every 4 s .. 0.16 s
                hopCat_[c] = (cat[c] / 3) * 3 + hopRng_.below(3);
                hopSide_[c] = hopRng_.below(2);
            }
            if (hopCat_[c] >= 0) { cat[c] = hopCat_[c]; side[c] = hopSide_[c]; }
        }
    }

    Settings s_;
    Channel ch_[2];
    Glue glue_;
    Bent bent_;
    Rng hopRng_{ 0x40B5u };
    float fs_ = 48000.0f, dry_ = 0.5f, wet_ = 0.5f, blend_ = 0.5f, spill_ = 0.0f, gb_ = 1.0f;
    float hopT_[2] = {};
    int hopCat_[2] = { -1, -1 }, hopSide_[2] = {};
    bool first_ = true, bad_ = false;
    float xl_[kChunk] = {}, xr_[kChunk] = {}, ml_[kChunk] = {}, mr_[kChunk] = {}, stL_[kChunk] = {}, stR_[kChunk] = {};
    float chL_[2][kChunk] = {}, chR_[2][kChunk] = {}, prevL_[2][kChunk] = {}, prevR_[2][kChunk] = {};
};

// ------------------------------------------------------------------------------------------------------------------
// Ramping (BOUNCE / RAMP) and expression: moves the knobs whose CONTROL dip switches are on.
// ------------------------------------------------------------------------------------------------------------------
class Ramper
{
public:
    // RAMP SPEED (CC20): 0 = one cycle in 30 s, 127 = ten cycles a second.
    static double periodSec(float speed) { return 30.0 * std::pow(1.0 / 300.0, std::clamp(speed, 0.0f, 127.0f) / 127.0); }

    void trigger() { rampPos_ = 0.0; }    // RAMP (bounce off): one movement when a channel is engaged
    void reset() { phase_ = 0.0; rampPos_ = 1.0; }

    // Advances by dt seconds and returns the modulation position 0..1.
    float advance(double dt, float speed, bool bounce, bool running)
    {
        const double P = periodSec(speed);
        if (!bounce)
        {
            if (running && rampPos_ < 1.0) rampPos_ = std::min(1.0, rampPos_ + dt / (0.5 * P));
            return (float)rampPos_;
        }
        if (running) { phase_ += dt / P; phase_ -= std::floor(phase_); }
        const float ph = (float)phase_;
        return ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;   // triangle
    }

    // SWEEP B (bottom) = the knob sets the top of the range (0..knob); SWEEP T (top) = the knob sets the bottom (knob..127).
    static float apply(float knob, float w, bool sweepTop) { return sweepTop ? knob + (127.0f - knob) * (1.0f - w) : knob * w; }

private:
    double phase_ = 0.0, rampPos_ = 1.0;
};

}  // namespace fl
