// fl_modes.h - Found & Lost: the six effect categories, each with an A and a B variant (twelve modes).
//
// SPDX-License-Identifier: MIT
//
// Every mode is our own design from the pedal's published description (what TIME, MODIFY, ALT and the footswitch hold
// do); no code or data from the pedal. See docs/DESIGN.md for the interpretations.
//
//   cat  A (MODIFY counter-clockwise)       B (MODIFY clockwise)          TIME           MODIFY        ALT          HOLD
//   1    Bloom  swelling reverb            Room  general reverb            size (+swell)  decay         diffusion    freeze
//   2    Choir  pitch-shifted swells       Repeat pitch repeater           swell / span   pitch steps   feedback / N freeze
//   3    Ping   2..64-pole phaser          Prism  spectral modulator      rate           poles / depth resonance    pause
//   4    Tape   tape echo (4 s)            Tumble granular delay          time / size    feedback      wear / shape infinite
//   5    Sub    sub-octave synth           Pipes  sympathetic resonator   glide / onset  texture / fb  filter / oct infinite / freeze
//   6    Ensemble rack chorus              Worn   tape wobble             rate           depth         voices / crinkle random / stop
//
// A mode processes a block in place (100 % wet). The channel around it handles the noon dead zone, bypass, trails and
// EQ. Modes never allocate: their memory comes from the channel's Pool in init().

#pragma once

#include "fl_dsp.h"

#include <cstdio>
#include <string>

namespace fl {

enum Cat { kReverb, kPitch, kWarp, kDelay, kSynth, kBend, kNumCats };

struct Ctl
{
    int side = 0;              // 0 = A, 1 = B
    float t = 0.5f;            // TIME 0..1
    float m = 0.5f;            // MODIFY amount 0..1, away from noon
    float a = 0.5f;            // ALT 0..1
    bool hold = false;         // the footswitch's hold function
    bool spread = false;       // SPREAD dip (and the hidden SPREAD toggle includes this channel)
    bool synced = true;        // TIME picks a subdivision (UNSYNC off)
    double bpm = 120.0;
    int resType = 1;           // 0 hybrid, 1 clean, 2 clipped (Pipes)
};

class Mode
{
public:
    virtual ~Mode() = default;
    virtual void init(Pool& p, float fs, int side) = 0;   // fresh memory and state
    virtual void control(const Ctl& c) = 0;                // once per block
    virtual void process(float* L, float* R, int n) = 0;   // in place
};

// ---- value maps shared with the plugin's readouts -------------------------------------------------------------------
constexpr const char* kVariant[kNumCats][2] = {
    { "Bloom", "Room" }, { "Choir", "Repeat" }, { "Ping", "Prism" },
    { "Tape", "Tumble" }, { "Sub", "Pipes" }, { "Ensemble", "Worn" } };
constexpr const char* kHoldName[kNumCats][2] = {
    { "Freeze", "Freeze" }, { "Freeze", "Freeze" }, { "Pause", "Pause" },
    { "Infinite", "Infinite" }, { "Infinite", "Freeze" }, { "Random", "Stop" } };

inline float pitchRatioOf(float m)   // the pedal's steps, from noon outwards: -oct, 0 (about 10:00), +4th, +5th, +oct
{
    if (m < 0.25f) return 0.5f;
    if (m < 0.50f) return 1.0f;
    if (m < 0.70f) return 1.33484f;
    if (m < 0.85f) return 1.49831f;
    return 2.0f;
}
inline const char* pitchNameOf(float m)
{
    return m < 0.25f ? "-oct" : (m < 0.5f ? "0" : (m < 0.7f ? "+4th" : (m < 0.85f ? "+5th" : "+oct")));
}
inline float reverbSize(int side, float t) { return side ? 0.35f + 1.4f * t : 1.0f + 2.0f * t; }
inline float reverbRt60(int side, float m) { return side ? 0.3f * std::pow(25.0f, m) : 2.0f * std::pow(15.0f, m); }
inline float swellSec(float t) { return 0.05f + 4.0f * t * std::sqrt(t); }
inline float repeatSpanSec(const Ctl& c) { return c.synced ? subdivSec(subdivOf(c.t, false), c.bpm) : 0.08f * std::pow(25.0f, c.t); }
inline int repeatCount(float a) { return 2 + (int)std::lround(clamp01(a) * 14.0f); }
inline int polesOf(float m) { return 2 * (1 + (int)std::lround(clamp01(m) * 31.0f)); }
inline float rateHz(const Ctl& c, float freeLo, float freeSpan, float periodMul)   // clockwise = faster
{
    if (c.synced) return 1.0f / (periodMul * subdivSec(subdivOf(c.t, true), c.bpm));
    return freeLo * std::pow(freeSpan, c.t);
}
inline float tapeSec(const Ctl& c) { return std::min(4.0f, c.synced ? subdivSec(subdivOf(c.t, false), c.bpm) : 0.02f * std::pow(200.0f, c.t)); }
inline float grainSec(float t) { return 0.02f * std::pow(30.0f, t); }
inline float glideSec(float t) { return 0.001f * std::pow(800.0f, t); }
inline float onsetSec(float t) { return 0.001f * std::pow(400.0f, t); }
inline int octaveOf(float a) { return (int)std::lround(clamp01(a) * 2.0f) - 1; }
inline int voicesOf(float a) { return 2 + (int)std::lround(clamp01(a) * 4.0f); }
inline float stopSec(float t) { return 0.1f * std::pow(30.0f, t); }

// ================================================================================================================
// 1  REVERB: an eight-line feedback delay network. A = Bloom (vast, swelling in after every onset, slow decay),
//    B = Room (general purpose). ALT = diffusion: low = discrete echoes and loops, high = a smooth cloud.
// ================================================================================================================
class ReverbMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        fs_ = fs; side_ = side; first_ = true;
        for (int k = 0; k < 8; ++k) { line_[k].init(p, (uint32_t)(fs * kBase[k] * 0.001f * 3.1f) + 64); damp_[k].clear(); }
        static constexpr float dl[4] = { 4.77f, 3.59f, 12.73f, 9.31f }, dr[4] = { 5.11f, 3.83f, 11.89f, 8.97f };
        for (int k = 0; k < 4; ++k)
        {
            difL_[k].r.init(p, (uint32_t)(fs * 0.016f)); difL_[k].d = (uint32_t)(dl[k] * 0.001f * fs);
            difR_[k].r.init(p, (uint32_t)(fs * 0.016f)); difR_[k].d = (uint32_t)(dr[k] * 0.001f * fs);
        }
        onset_.set(fs); onset_.clear();
        swell_ = 1.0f; inGain_ = 1.0f;
        modPh_[0] = 0.0f; modPh_[1] = 0.37f;
        modInc_[0] = 0.43f / fs; modInc_[1] = 0.31f / fs;
    }
    void control(const Ctl& c) override
    {
        const float size = reverbSize(side_, c.t);
        const float rt = reverbRt60(side_, c.m);
        const bool freeze = c.hold;
        for (int k = 0; k < 8; ++k)
        {
            lenT_[k] = std::min(std::round(kBase[k] * size * 0.001f * fs_), (float)line_[k].mask - 8.0f);
            if (first_) len_[k] = lenT_[k];
            g_[k] = freeze ? 1.0f : std::pow(10.0f, -3.0f * lenT_[k] / (rt * fs_));
            damp_[k].setHz(freeze ? 16000.0f : (side_ ? 9000.0f : 5500.0f), fs_);
        }
        first_ = false;
        freeze_ = freeze;
        dif_ = freeze ? 1.0f : 0.15f + 0.85f * c.a;   // frozen: the exact Householder matrix, lossless
        apg_ = 0.1f + 0.6f * c.a;
        modDepth_ = (side_ ? 0.0003f : 0.0012f) * fs_;
        swellK_ = 1.0f - std::exp(-1.0f / (swellSec(c.t) * 0.6f * fs_));
        width_ = c.spread ? 1.0f : 0.45f;
        inGainT_ = freeze ? 0.0f : 1.0f;
    }
    void process(float* L, float* R, int n) override
    {
        float o[8];
        for (int i = 0; i < n; ++i)
        {
            inGain_ += (inGainT_ - inGain_) * 0.002f;
            float xl = L[i], xr = R[i];
            if (side_ == 0)
            {
                if (onset_.run(0.5f * (xl + xr))) swell_ = 0.0f;
                swell_ += (1.0f - swell_) * swellK_;
                xl *= swell_; xr *= swell_;
            }
            xl *= inGain_; xr *= inGain_;
            for (int k = 0; k < 4; ++k) { xl = difL_[k].run(xl, apg_); xr = difR_[k].run(xr, apg_); }
            modPh_[0] += modInc_[0]; if (modPh_[0] >= 1.0f) modPh_[0] -= 1.0f;
            modPh_[1] += modInc_[1]; if (modPh_[1] >= 1.0f) modPh_[1] -= 1.0f;
            const float m0 = (1.0f + sin2pi(modPh_[0])) * modDepth_, m1 = (1.0f + sin2pi(modPh_[1])) * modDepth_;
            float sum = 0.0f;
            for (int k = 0; k < 8; ++k)
            {
                len_[k] += (lenT_[k] - len_[k]) * 0.0006f;
                const float d = len_[k] + (k == 2 ? m0 : (k == 6 ? m1 : 0.0f));
                const float raw = line_[k].lin(d);
                o[k] = (freeze_ ? raw : damp_[k].run(raw)) * g_[k];
                sum += o[k];
            }
            const float h = sum * 0.25f * dif_;   // Householder (I - 2/N 11^T), blended with the identity by ALT
            for (int k = 0; k < 8; ++k) line_[k].push(o[k] - h + (k < 4 ? xl : xr) * 0.5f + kTiny);
            const float ol = 0.42f * (o[0] - o[2] + o[4] + o[6]);
            const float orr = 0.42f * (o[1] + o[3] - o[5] + o[7]);
            const float mid = 0.5f * (ol + orr);
            L[i] = mid + width_ * (ol - mid);
            R[i] = mid + width_ * (orr - mid);
        }
    }

private:
    static constexpr float kBase[8] = { 29.7f, 37.1f, 41.1f, 43.7f, 53.3f, 59.9f, 67.7f, 73.3f };   // ms at size 1
    Ring line_[8];
    AllPass difL_[4], difR_[4];
    OnePole damp_[8];
    Onset onset_;
    float len_[8] = {}, lenT_[8] = {}, g_[8] = {};
    float fs_ = 48000.0f, dif_ = 0.5f, apg_ = 0.4f, modDepth_ = 0.0f, swellK_ = 0.01f, swell_ = 1.0f, width_ = 1.0f;
    float inGain_ = 1.0f, inGainT_ = 1.0f, modPh_[2] = {}, modInc_[2] = {};
    int side_ = 0;
    bool first_ = true, freeze_ = false;
};

// ================================================================================================================
// 2  PITCH. A = Choir: every onset swells in (TIME = fade-in) through a pitch shifter and a diffusing feedback loop
//    (ALT = feedback, so the shifted swells climb). B = Repeat: each note repeated ALT = 2..16 times inside TIME's
//    span, every repeat shifted one more step. MODIFY picks the step (-oct, 0, +4th, +5th, +oct).
// ================================================================================================================
class PitchMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        fs_ = fs; side_ = side; first_ = true;
        for (int c = 0; c < 2; ++c)
        {
            sh_[c].init(p, 0.06f * fs);
            dl_[c].init(p, (uint32_t)((side ? 2.1f : 0.3f) * fs));
            ap_[c][0].r.init(p, (uint32_t)(0.05f * fs)); ap_[c][0].d = (uint32_t)((c ? 0.027f : 0.023f) * fs);
            ap_[c][1].r.init(p, (uint32_t)(0.05f * fs)); ap_[c][1].d = (uint32_t)((c ? 0.041f : 0.037f) * fs);
            prev_[c] = 0.0f;
        }
        loopD_[0] = 0.19f * fs; loopD_[1] = 0.23f * fs;
        onset_.set(fs); onset_.clear();
        swell_ = 1.0f; timer_ = 0.0f; fbg_ = 0.0f; inG_ = 1.0f;
    }
    void control(const Ctl& c) override
    {
        ratio_ = pitchRatioOf(c.m);
        hold_ = c.hold; spread_ = c.spread;
        if (side_ == 0)
        {
            swellK_ = 1.0f - std::exp(-1.0f / (swellSec(c.t) * 0.5f * fs_));
            fb_ = c.a * 0.92f;
            W_ = 0.05f * fs_;
        }
        else
        {
            n_ = repeatCount(c.a);
            const float span = std::clamp(repeatSpanSec(c), 0.05f, 2.0f);
            Dt_ = std::max(0.02f * fs_, span * fs_ / (float)n_);
            if (first_) D_ = Dt_;
            W_ = std::min(0.03f * fs_, 0.5f * Dt_);
        }
        first_ = false;
    }
    void process(float* L, float* R, int n) override
    {
        const float inT = hold_ ? 0.0f : 1.0f;
        if (side_ == 0)
        {
            const float fbh = hold_ ? 0.995f : fb_;
            for (int i = 0; i < n; ++i)
            {
                inG_ += (inT - inG_) * 0.003f;
                if (onset_.run(0.5f * (L[i] + R[i]))) swell_ = 0.0f;
                swell_ += (1.0f - swell_) * swellK_;
                float* io[2] = { &L[i], &R[i] };
                float y[2];
                for (int c = 0; c < 2; ++c)
                {
                    const float u = *io[c] * swell_ * inG_ + fbh * prev_[c];
                    float v = hold_ ? u : sh_[c].run(u, ratio_ * (spread_ && c ? 1.004f : 1.0f), W_);
                    v = ap_[c][0].run(v, 0.6f);
                    v = ap_[c][1].run(v, 0.55f);
                    dl_[c].push(softClip(v) + kTiny);
                    prev_[c] = dl_[c].lin(loopD_[c]);
                    y[c] = v;
                }
                if (spread_) { L[i] = y[0]; R[i] = y[1]; }
                else L[i] = R[i] = 0.5f * (y[0] + y[1]);
            }
            return;
        }
        const float kF = 1.0f - std::exp(-1.0f / (0.005f * fs_));
        for (int i = 0; i < n; ++i)
        {
            inG_ += (inT - inG_) * 0.003f;
            const float mono = 0.5f * (L[i] + R[i]);
            if (onset_.run(mono)) timer_ = (float)n_ * D_ + 0.01f * fs_;
            const bool open = hold_ || timer_ > 0.0f;
            if (timer_ > 0.0f) timer_ -= 1.0f;
            fbg_ += ((open ? 0.985f : 0.0f) - fbg_) * kF;
            D_ += (Dt_ - D_) * 0.0005f;
            const float y0 = dl_[0].lin(D_), y1 = dl_[1].lin(D_);
            float in0, in1, src0, src1;
            if (spread_) { in0 = mono; in1 = 0.0f; src0 = y1; src1 = y0; }   // ping-pong
            else { in0 = L[i]; in1 = R[i]; src0 = y0; src1 = y1; }
            dl_[0].push(softClip(sh_[0].run(in0 * inG_ + fbg_ * src0, ratio_, W_)) + kTiny);
            dl_[1].push(softClip(sh_[1].run(in1 * inG_ + fbg_ * src1, ratio_, W_)) + kTiny);
            L[i] = y0; R[i] = y1;
        }
    }

private:
    Shifter sh_[2];
    Ring dl_[2];
    AllPass ap_[2][2];
    Onset onset_;
    float fs_ = 48000.0f, ratio_ = 1.0f, swellK_ = 0.01f, swell_ = 1.0f, fb_ = 0.0f, W_ = 2400.0f;
    float prev_[2] = {}, loopD_[2] = {}, D_ = 4800.0f, Dt_ = 4800.0f, timer_ = 0.0f, fbg_ = 0.0f, inG_ = 1.0f;
    int side_ = 0, n_ = 4;
    bool hold_ = false, spread_ = false, first_ = true;
};

// ================================================================================================================
// 3  WARP. A = Ping: 2..64 first-order all-pass poles swept by an LFO, with resonance (feedback); PAUSE stops the
//    sweep (a plinky filter). B = Prism: twelve bands, each resynthesised by a sine at the band centre and modulated
//    (vibrato + tremolo, phases spread across the spectrum); ALT = band resonance and soft clipping.
// ================================================================================================================
class WarpMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        (void)p;
        fs_ = fs; side_ = side;
        for (auto& ch : z_) for (float& v : ch) v = 0.0f;
        fbv_[0] = fbv_[1] = 0.0f; ph_ = 0.0f; sub_ = 0;
        aCur_[0] = aCur_[1] = aTgt_[0] = aTgt_[1] = 0.0f;
        for (int k = 0; k < kBands; ++k)
        {
            fk_[k] = 150.0f * std::pow(40.0f, (float)k / (kBands - 1));
            for (int c = 0; c < 2; ++c) { bp_[c][k].clear(); env_[c][k].set(0.004f, 0.06f, fs); env_[c][k].clear(); re_[c][k] = 1.0f; im_[c][k] = 0.0f; }
        }
        lastQ_ = -1.0f;
    }
    void control(const Ctl& c) override
    {
        hold_ = c.hold; spread_ = c.spread;
        if (side_ == 0)
        {
            poles_ = polesOf(c.m);
            res_ = c.a * 0.9f;
            inc_ = rateHz(c, 0.03f, 267.0f, 2.0f) / fs_;
        }
        else
        {
            depth_ = c.m;
            drive_ = 1.0f + 5.0f * c.a;
            inc_ = rateHz(c, 0.05f, 160.0f, 2.0f) / fs_;
            const float q = 1.5f + 8.0f * c.a;
            if (std::fabs(q - lastQ_) > 0.05f)
            {
                lastQ_ = q;
                for (int k = 0; k < kBands; ++k) for (int ch = 0; ch < 2; ++ch) bp_[ch][k].set(fk_[k], q, fs_);
            }
        }
    }
    void process(float* L, float* R, int n) override
    {
        if (side_ == 0) ping(L, R, n);
        else prism(L, R, n);
    }

private:
    static constexpr int kBands = 12, kSub = 16, kSubP = 32;

    float coef(float lfo) const
    {
        const float fc = 120.0f * std::pow(4000.0f / 120.0f, 0.5f + 0.5f * lfo);
        const float t = std::tan(kPi * std::min(fc, 0.45f * fs_) / fs_);
        return (t - 1.0f) / (t + 1.0f);
    }

    void ping(float* L, float* R, int n)
    {
        float* io[2] = { L, R };
        for (int i = 0; i < n; ++i)
        {
            if (sub_ == 0)
            {
                if (!hold_) { ph_ += inc_ * kSub; ph_ -= std::floor(ph_); }
                for (int c = 0; c < 2; ++c)
                {
                    aCur_[c] = aTgt_[c];
                    aTgt_[c] = coef(sin2pi(ph_ + (spread_ && c ? 0.25f : 0.0f)));
                    aStep_[c] = (aTgt_[c] - aCur_[c]) / kSub;
                }
            }
            sub_ = (sub_ + 1) % kSub;
            for (int c = 0; c < 2; ++c)
            {
                aCur_[c] += aStep_[c];
                const float a = aCur_[c];
                const float x = io[c][i];
                float y = x + res_ * softClip(fbv_[c]);
                float* z = z_[c];
                for (int k = 0; k < poles_; ++k)
                {
                    const float o = a * y + z[k];
                    z[k] = y - a * o + kTiny;
                    y = o;
                }
                fbv_[c] = y;
                io[c][i] = 0.5f * (x + y) * (1.0f - 0.3f * res_);
            }
        }
    }

    void prism(float* L, float* R, int n)
    {
        const int nch = spread_ ? 2 : 1;
        const float dry = 1.0f - 0.6f * depth_, syn = 1.4f * depth_, inv = 1.0f / drive_;
        for (int i0 = 0; i0 < n; i0 += kSubP)
        {
            const int m = std::min(kSubP, n - i0);
            if (!hold_) { ph_ += inc_ * (float)m; ph_ -= std::floor(ph_); }
            for (int c = 0; c < nch; ++c)
                for (int k = 0; k < kBands; ++k)
                {
                    const float lfo = sin2pi(ph_ + (float)k / kBands + (c ? 0.5f : 0.0f));
                    const float w = 2.0f * kPi * fk_[k] * (1.0f + 0.04f * depth_ * lfo) / fs_;
                    rc_[c][k] = std::cos(w); rs_[c][k] = std::sin(w);
                    am_[c][k] = 1.0f - 0.6f * depth_ * (0.5f + 0.5f * lfo);
                    const float mag = re_[c][k] * re_[c][k] + im_[c][k] * im_[c][k];
                    const float nrm = 1.5f - 0.5f * mag;   // keeps the oscillator on the unit circle
                    re_[c][k] *= nrm; im_[c][k] *= nrm;
                }
            for (int i = i0; i < i0 + m; ++i)
            {
                const float in[2] = { spread_ ? L[i] : 0.5f * (L[i] + R[i]), R[i] };
                float out[2] = { 0.0f, 0.0f };
                for (int c = 0; c < nch; ++c)
                    for (int k = 0; k < kBands; ++k)
                    {
                        const float b = bp_[c][k].bp(in[c]);
                        const float e = env_[c][k].run(b);
                        const float r0 = re_[c][k];
                        re_[c][k] = r0 * rc_[c][k] - im_[c][k] * rs_[c][k];
                        im_[c][k] = r0 * rs_[c][k] + im_[c][k] * rc_[c][k];
                        out[c] += softClip(drive_ * (b * dry + syn * e * re_[c][k])) * inv * am_[c][k];
                    }
                L[i] = 0.55f * out[0];
                R[i] = 0.55f * (spread_ ? out[1] : out[0]);
            }
        }
    }

    float z_[2][64] = {};
    float fbv_[2] = {}, aCur_[2] = {}, aTgt_[2] = {}, aStep_[2] = {};
    Svf bp_[2][kBands];
    Env env_[2][kBands];
    float fk_[kBands] = {}, re_[2][kBands] = {}, im_[2][kBands] = {}, rc_[2][kBands] = {}, rs_[2][kBands] = {}, am_[2][kBands] = {};
    float fs_ = 48000.0f, ph_ = 0.0f, inc_ = 0.0f, res_ = 0.0f, depth_ = 0.0f, drive_ = 1.0f, lastQ_ = -1.0f;
    int side_ = 0, poles_ = 8, sub_ = 0;
    bool hold_ = false, spread_ = false;
};

// ================================================================================================================
// 4  DELAY. A = Tape: up to 4 s, feedback past unity saturates, ALT = wear (wow, flutter, darker repeats, hiss).
//    B = Tumble: grains cut from the last seconds and tumbled (some backwards); feedback stacks them; ALT = grain
//    shape (crisp .. smooth). INFINITE stops the input and loops what is there (Tumble: a pattern per TIME position).
// ================================================================================================================
class DelayMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        fs_ = fs; side_ = side; first_ = true;
        for (int c = 0; c < 2; ++c)
        {
            r_[c].init(p, (uint32_t)((side ? 3.0f : 4.1f) * fs));
            lp_[c].clear(); hp_[c].clear(); last_[c] = 0.0f;
        }
        wow_.reset(); flPh_ = 0.0f; inG_ = 1.0f;
        for (auto& g : gr_) g.on = false;
        spawn_ = 0.0f; wasHold_ = false;
        rng_.seed(0xA511u);
    }
    void control(const Ctl& c) override
    {
        hold_ = c.hold; spread_ = c.spread;
        if (side_ == 0)
        {
            Dt_ = std::clamp(tapeSec(c), 0.01f, ((float)r_[0].mask - 16.0f) / fs_) * fs_;
            if (first_) D_ = Dt_;
            fb_ = c.m * 1.08f;
            wowD_ = c.a * 0.0025f * fs_; flD_ = c.a * 0.0003f * fs_;
            for (auto& l : lp_) l.setHz(7500.0f * std::pow(0.3f, c.a), fs_);
            noise_ = c.a * 0.0015f;
        }
        else
        {
            G_ = grainSec(c.t) * fs_;
            fb_ = c.m * 0.92f;
            shape_ = c.a;
            if (hold_ && !wasHold_) rng_.seed(1234u + 7919u * (uint32_t)std::lround(c.t * 24.0f));   // a pattern per TIME position
            wasHold_ = hold_;
        }
        first_ = false;
    }
    void process(float* L, float* R, int n) override
    {
        if (side_ == 0) tape(L, R, n);
        else tumble(L, R, n);
    }

private:
    struct Grain { bool on = false; double rp = 0.0; float inc = 1.0f, pl = 1.0f, pr = 1.0f; int len = 1, age = 0; };

    void tape(float* L, float* R, int n)
    {
        const float inT = hold_ ? 0.0f : 1.0f;
        const float fb = hold_ ? 1.0f : fb_;
        const float kD = 1.0f / (0.12f * fs_);
        const float flInc = 6.8f / fs_;
        for (int i = 0; i < n; ++i)
        {
            inG_ += (inT - inG_) * 0.003f;
            D_ += (Dt_ - D_) * kD;
            flPh_ += flInc; if (flPh_ >= 1.0f) flPh_ -= 1.0f;
            const float wv = wow_.step(rng_, 0.3f, 1.2f, fs_);
            const float d = D_ + wowD_ * (0.5f + 0.5f * wv) + flD_ * sin2pi(flPh_);
            const float y0 = r_[0].herm(d), y1 = r_[1].herm(d);
            const float l0 = hp_[0].run(lp_[0].run(y0)), l1 = hp_[1].run(lp_[1].run(y1));
            float in0 = L[i], in1 = R[i], s0 = l0, s1 = l1;
            if (spread_) { in0 = 0.5f * (L[i] + R[i]); in1 = 0.0f; s0 = l1; s1 = l0; }
            const float hiss = noise_ * rng_.next();
            r_[0].push(in0 * inG_ + softClip(fb * s0) + hiss + kTiny);
            r_[1].push(in1 * inG_ + softClip(fb * s1) - hiss + kTiny);
            L[i] = y0; R[i] = y1;
        }
    }

    void tumble(float* L, float* R, int n)
    {
        for (int i = 0; i < n; ++i)
        {
            if (!hold_)
            {
                r_[0].push(L[i] + softClip(fb_ * last_[0]) + kTiny);
                r_[1].push(R[i] + softClip(fb_ * last_[1]) + kTiny);
            }
            spawn_ -= 1.0f;
            if (spawn_ <= 0.0f)
            {
                spawn_ = G_ * 0.5f * (0.8f + 0.4f * rng_.uni());
                start();
            }
            float o0 = 0.0f, o1 = 0.0f;
            for (auto& g : gr_)
            {
                if (!g.on) continue;
                const float ph = (float)g.age / (float)g.len;
                const float crisp = std::min(1.0f, ph * 40.0f) * (1.0f - ph) * (1.0f - ph) * (1.0f - ph);
                const float w = lerp(crisp, hann(ph), shape_);
                o0 += r_[0].absLin(g.rp) * w * g.pl;
                o1 += r_[1].absLin(g.rp) * w * g.pr;
                g.rp += g.inc;
                if (++g.age >= g.len) g.on = false;
            }
            last_[0] = 0.8f * o0; last_[1] = 0.8f * o1;
            L[i] = last_[0]; R[i] = last_[1];
        }
    }

    void start()
    {
        Grain* g = nullptr;
        for (auto& x : gr_) if (!x.on) { g = &x; break; }
        if (!g) return;
        const int len = std::max(64, (int)G_);
        const float filled = (float)r_[0].filled - 4.0f;
        const bool rev = rng_.uni() < 0.35f;
        const float minBack = (float)len + 8.0f + (hold_ ? (float)len : 0.0f);
        float maxBack = (fb_ < 0.35f && !hold_) ? 2.0f * len + 0.1f * fs_ : 1.6f * fs_;
        maxBack = std::min(maxBack, filled - (rev ? 2.0f * len : 0.0f));
        if (maxBack < minBack) return;
        const float back = minBack + rng_.uni() * (maxBack - minBack);
        g->on = true; g->len = len; g->age = 0;
        g->rp = (double)r_[0].count - back;
        g->inc = rev ? -1.0f : 1.0f;
        if (spread_)
        {
            const float pan = rng_.next();
            g->pl = 1.0f - std::max(0.0f, pan); g->pr = 1.0f + std::min(0.0f, pan);
        }
        else g->pl = g->pr = 1.0f;
    }

    Ring r_[2];
    OnePole lp_[2];
    DcBlock hp_[2];
    SmoothRnd wow_;
    Rng rng_{ 0xA511u };
    Grain gr_[8];
    float fs_ = 48000.0f, D_ = 24000.0f, Dt_ = 24000.0f, fb_ = 0.3f, wowD_ = 0.0f, flD_ = 0.0f, noise_ = 0.0f, flPh_ = 0.0f;
    float inG_ = 1.0f, G_ = 4800.0f, shape_ = 0.5f, spawn_ = 0.0f, last_[2] = {};
    int side_ = 0;
    bool hold_ = false, spread_ = false, first_ = true, wasHold_ = false;
};

// ================================================================================================================
// 5  SYNTH. A = Sub: six bands, each tracked by its zero crossings, play a sub-octave voice (polyphonic, with
//    glide = TIME, texture = MODIFY: sine to phase-modulated buzz) through a filter that opens while you play
//    (ALT = attack / release). B = Pipes: twelve chromatic comb "pipes" that ring with what you play (feedback =
//    MODIFY, ALT = octave -1/0/+1, TIME = onset), voiced Hybrid / Clean (compressed) / Clipped.
// ================================================================================================================
class SynthMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        fs_ = fs; side_ = side;
        static constexpr float centres[kVoices] = { 82.0f, 123.0f, 185.0f, 277.0f, 415.0f, 622.0f };
        for (int k = 0; k < kVoices; ++k)
        {
            fc_[k] = centres[k];
            band_[k].set(centres[k], 2.0f, fs); band_[k].clear();
            benv_[k].set(0.004f, 0.09f, fs); benv_[k].clear();
            vf_[k] = tf_[k] = centres[k] * 0.5f; vph_[k] = 0.0f; gk_[k] = 0.0f; cnt_[k] = 0.0f; prevX_[k] = 0.0f;
        }
        inEnv_.set(0.002f, 0.05f, fs); inEnv_.clear();
        lc_ = 6.3f; sub_ = 0; maxEnv_ = 0.0f;
        for (auto& f : lpf_) f.clear();
        for (int c = 0; c < 2; ++c)
            for (int k = 0; k < kPipes; ++k) { comb_[c][k].init(p, (uint32_t)(fs / 40.0f) + 16); clp_[c][k].clear(); }
        ef_.set(0.001f, 0.03f, fs); ef_.clear(); es_ = 0.0f;
        comp_.set(0.005f, 0.15f, fs); comp_.clear();
        inG_ = 1.0f;
    }
    void control(const Ctl& c) override
    {
        hold_ = c.hold; spread_ = c.spread;
        if (side_ == 0)
        {
            kPort_ = 1.0f - std::exp(-1.0f / (glideSec(c.t) * fs_));
            tex_ = c.m;
            const float atk = 0.002f * std::pow(500.0f, c.a), rel = 0.05f * std::pow(80.0f, c.a);
            kAtk_ = 1.0f - std::exp(-1.0f / (atk * fs_)); kRel_ = 1.0f - std::exp(-1.0f / (rel * fs_));
        }
        else
        {
            const float oct = std::pow(2.0f, (float)octaveOf(c.a));
            for (int k = 0; k < kPipes; ++k)
            {
                P_[k] = std::min(fs_ / (130.81f * std::pow(2.0f, k / 12.0f) * oct), (float)comb_[0][k].mask - 4.0f);
                for (int ch = 0; ch < 2; ++ch) clp_[ch][k].setHz(c.resType == 2 ? 3800.0f : 5200.0f, fs_);
            }
            fb_ = hold_ ? 0.9995f : 0.85f + 0.145f * c.m;
            kOn_ = 1.0f - std::exp(-1.0f / (onsetSec(c.t) * fs_));
            resType_ = c.resType;
        }
    }
    void process(float* L, float* R, int n) override
    {
        if (side_ == 0) subSynth(L, R, n);
        else pipes(L, R, n);
    }

private:
    static constexpr int kVoices = 6, kPipes = 12;

    void subSynth(float* L, float* R, int n)
    {
        for (int i = 0; i < n; ++i)
        {
            const float x = 0.5f * (L[i] + R[i]);
            float newMax = 0.0f;
            if (!hold_)
                for (int k = 0; k < kVoices; ++k)
                {
                    const float b = band_[k].bp(x);
                    const float e = benv_[k].run(b);
                    newMax = std::max(newMax, e);
                    cnt_[k] += 1.0f;
                    if (prevX_[k] < 0.0f && b >= 0.0f)   // rising zero crossing: one period of this band
                    {
                        const float frac = prevX_[k] / (prevX_[k] - b);
                        const float period = cnt_[k] - 1.0f + frac;
                        const float f = fs_ / std::max(2.0f, period);
                        if (f > 0.65f * fc_[k] && f < 1.6f * fc_[k] && e > 0.001f) tf_[k] = 0.5f * f;   // an octave down
                        cnt_[k] = 1.0f - frac;
                    }
                    prevX_[k] = b;
                    const float target = (e > 0.35f * maxEnv_ && e > 0.0015f) ? e : 0.0f;
                    gk_[k] += (target - gk_[k]) * 0.002f;
                }
            if (!hold_) maxEnv_ = newMax;
            float o0 = 0.0f, o1 = 0.0f;
            for (int k = 0; k < kVoices; ++k)
            {
                vf_[k] += (tf_[k] - vf_[k]) * kPort_;
                vph_[k] += vf_[k] / fs_; if (vph_[k] >= 1.0f) vph_[k] -= 1.0f;
                const float w = sin2pi(vph_[k] + 0.35f * tex_ * sin2pi(2.0f * vph_[k]));
                const float v = w * gk_[k] * 1.8f;
                if (spread_) { if (k & 1) { o1 += v; o0 += 0.35f * v; } else { o0 += v; o1 += 0.35f * v; } }
                else { o0 += v; o1 += v; }
            }
            // the filter opens while the input plays and closes in silence
            const bool gate = hold_ || inEnv_.run(x) > 0.004f;
            lc_ += ((gate ? 13.0f : 6.3f) - lc_) * (gate ? kAtk_ : kRel_);
            if (sub_ == 0) { const float f = std::exp2(lc_); lpf_[0].set(f, 0.8f, fs_); lpf_[1].set(f, 0.8f, fs_); }
            sub_ = (sub_ + 1) & 15;
            L[i] = softClip(lpf_[0].low(o0));
            R[i] = softClip(lpf_[1].low(o1));
        }
    }

    float shape(float v) const
    {
        if (resType_ == 1) return v;
        const float d = resType_ == 2 ? 1.8f : 1.25f;
        return softClip(v * d) / d;
    }

    void pipes(float* L, float* R, int n)
    {
        const float inT = hold_ ? 0.0f : 1.0f;
        for (int i = 0; i < n; ++i)
        {
            inG_ += (inT - inG_) * 0.003f;
            const float mono = 0.5f * (L[i] + R[i]);
            const float f = ef_.run(mono);
            es_ += (f > es_ ? kOn_ : 0.01f) * (f - es_);               // onset: how quickly the pipes are excited
            const float g = std::min(1.0f, es_ / (f + 1e-4f)) * 0.22f * inG_;
            float in[2] = { L[i] * g, R[i] * g };
            if (spread_) in[0] = in[1] = mono * g;
            float out[2] = { 0.0f, 0.0f };
            for (int c = 0; c < 2; ++c)
                for (int k = 0; k < kPipes; ++k)
                {
                    if (spread_ && ((k & 1) != c)) continue;   // spread: even pipes left, odd pipes right
                    const float y = comb_[c][k].lin(P_[k]);
                    comb_[c][k].push(in[c] + fb_ * shape(clp_[c][k].run(y)) + kTiny);
                    out[c] += y;
                }
            float gain = 0.5f;
            if (resType_ != 2)   // Clean and Hybrid keep the pipes under a compressor
            {
                const float e = comp_.run(std::max(std::fabs(out[0]), std::fabs(out[1])) * 0.5f);
                const float thr = resType_ == 1 ? 0.3f : 0.4f;
                if (e > thr) gain *= thr / e;
            }
            L[i] = out[0] * gain; R[i] = out[1] * gain;
        }
    }

    // Sub
    Svf band_[kVoices], lpf_[2];
    Env benv_[kVoices], inEnv_;
    float fc_[kVoices] = {}, vf_[kVoices] = {}, tf_[kVoices] = {}, vph_[kVoices] = {}, gk_[kVoices] = {}, cnt_[kVoices] = {},
          prevX_[kVoices] = {};
    float kPort_ = 0.01f, tex_ = 0.0f, kAtk_ = 0.01f, kRel_ = 0.001f, lc_ = 6.3f, maxEnv_ = 0.0f;
    int sub_ = 0;
    // Pipes
    Ring comb_[2][kPipes];
    OnePole clp_[2][kPipes];
    Env ef_, comp_;
    float P_[kPipes] = {}, fb_ = 0.9f, kOn_ = 0.01f, es_ = 0.0f, inG_ = 1.0f;
    int resType_ = 1;
    float fs_ = 48000.0f;
    int side_ = 0;
    bool hold_ = false, spread_ = false;
};

// ================================================================================================================
// 6  BEND. A = Ensemble: 2..6 modulated chorus lines (ALT = voices), RANDOM swaps the LFOs for smooth random motion.
//    B = Worn: a small tape machine: wow and flutter (rate = TIME, depth = MODIFY, with hiss), ALT = crinkles
//    (drop-outs) and snags (pitch catches); STOP brakes the tape to a halt (TIME = how long it takes).
// ================================================================================================================
class BendMode : public Mode
{
public:
    void init(Pool& p, float fs, int side) override
    {
        fs_ = fs; side_ = side;
        for (int c = 0; c < 2; ++c) { r_[c].init(p, (uint32_t)((side ? 4.5f : 0.05f) * fs)); hiss_[c].clear(); hiss_[c].setHz(6000.0f, fs); }
        for (auto& s : rnd_) s.reset();
        ph_ = 0.0f; flPh_ = 0.0f; wowR_.reset();
        state_ = kRun; v_ = 1.0f; xf_ = 0.0f; rp_ = 0.0;
        dropT_ = 0.0f; dropG_ = 1.0f; dropDepth_ = 0.5f; snag_ = 0.0f;
        snagK_ = std::exp(-1.0f / (0.08f * fs));
        rng_.seed(0xB3E7u);
    }
    void control(const Ctl& c) override
    {
        hold_ = c.hold; spread_ = c.spread;
        if (side_ == 0)
        {
            inc_ = rateHz(c, 0.05f, 120.0f, 4.0f) / fs_;
            depth_ = c.m * 0.006f * fs_;
            voices_ = voicesOf(c.a);
        }
        else
        {
            inc_ = rateHz(c, 0.1f, 60.0f, 4.0f) / fs_;
            depth_ = c.m * 0.006f * fs_;
            flD_ = c.m * 0.00025f * fs_;
            hissAmt_ = c.m * 0.004f;
            crinkle_ = c.a;
            stopStep_ = 1.0f / (stopSec(c.t) * fs_);
        }
    }
    void process(float* L, float* R, int n) override
    {
        if (side_ == 0) ensemble(L, R, n);
        else worn(L, R, n);
    }

private:
    enum { kRun, kStop, kSpin };

    void ensemble(float* L, float* R, int n)
    {
        const int V = voices_;
        const float norm = 1.1f / std::sqrt((float)V);
        for (int i = 0; i < n; ++i)
        {
            if (spread_) { const float mono = 0.5f * (L[i] + R[i]); r_[0].push(mono); r_[1].push(mono); }
            else { r_[0].push(L[i]); r_[1].push(R[i]); }
            ph_ += inc_; if (ph_ >= 1.0f) ph_ -= 1.0f;
            float o0 = 0.0f, o1 = 0.0f;
            for (int v = 0; v < V; ++v)
            {
                const float mod = hold_ ? rnd_[v].step(rng_, 0.15f, 0.6f, fs_) : sin2pi(ph_ + (float)v / (float)V);
                const float d = (0.007f + 0.011f * (float)v / (float)(V - 1)) * fs_ + depth_ * (0.5f + 0.5f * mod);
                if (spread_)
                {
                    const float y = r_[0].lin(d);
                    const float pan = (v & 1) ? 0.8f : -0.8f;
                    o0 += y * (1.0f - std::max(0.0f, pan)); o1 += y * (1.0f + std::min(0.0f, pan));
                }
                else { o0 += r_[0].lin(d); o1 += r_[1].lin(d); }
            }
            L[i] = o0 * norm; R[i] = o1 * norm;
        }
    }

    void worn(float* L, float* R, int n)
    {
        const float flInc = 9.0f / fs_;
        const float dropP = crinkle_ * crinkle_ * 1.2f / fs_, snagP = crinkle_ * 0.8f / fs_;
        const float kG = 1.0f - std::exp(-1.0f / (0.003f * fs_));
        for (int i = 0; i < n; ++i)
        {
            r_[0].push(L[i]); r_[1].push(R[i]);
            ph_ += inc_; if (ph_ >= 1.0f) ph_ -= 1.0f;
            flPh_ += flInc; if (flPh_ >= 1.0f) flPh_ -= 1.0f;
            const float wr = wowR_.step(rng_, 0.4f, 1.5f, fs_);
            // crinkles (drop-outs) and snags (pitch catches)
            if (dropT_ <= 0.0f && rng_.uni() < dropP) { dropT_ = (0.03f + 0.17f * rng_.uni()) * fs_; dropDepth_ = 0.4f + 0.55f * rng_.uni(); }
            if (rng_.uni() < snagP) snag_ = (0.0005f + 0.0025f * rng_.uni()) * fs_;
            snag_ *= snagK_;
            dropG_ += ((dropT_ > 0.0f ? 1.0f - dropDepth_ : 1.0f) - dropG_) * kG;
            if (dropT_ > 0.0f) dropT_ -= 1.0f;
            const float wow = depth_ * (0.5f + 0.5f * (0.7f * sin2pi(ph_) + 0.3f * wr));
            const float d = 0.004f * fs_ + wow + flD_ * sin2pi(flPh_) + snag_;
            float y0, y1;
            // tape stop: the read head brakes to a halt (TIME = how long), spins back up on release
            if (hold_ && state_ == kRun) { state_ = kStop; rp_ = (double)r_[0].count - d; }
            if (!hold_ && state_ == kStop) state_ = kSpin;
            if (state_ == kRun) { y0 = r_[0].herm(d); y1 = r_[1].herm(d + (spread_ ? 0.3f * wow : 0.0f)); }
            else
            {
                if (state_ == kStop) v_ = std::max(0.0f, v_ - stopStep_);
                else
                {
                    v_ = std::min(1.0f, v_ + 1.0f / (0.15f * fs_));
                    if (v_ >= 1.0f) xf_ = std::min(1.0f, xf_ + 1.0f / (0.03f * fs_));
                }
                rp_ += v_;
                const float g = v_;
                const float s0 = r_[0].absLin(rp_) * g, s1 = r_[1].absLin(rp_) * g;
                const float l0 = r_[0].herm(d), l1 = r_[1].herm(d);
                y0 = lerp(s0, l0, xf_); y1 = lerp(s1, l1, xf_);
                if (xf_ >= 1.0f) { state_ = kRun; xf_ = 0.0f; v_ = 1.0f; }
            }
            const float h0 = hissAmt_ * hiss_[0].run(rng_.next()), h1 = hissAmt_ * hiss_[1].run(rng_.next());
            L[i] = (y0 + h0) * dropG_;
            R[i] = (y1 + h1) * dropG_;
        }
    }

    Ring r_[2];
    SmoothRnd rnd_[6], wowR_;
    OnePole hiss_[2];
    Rng rng_{ 0xB3E7u };
    double rp_ = 0.0;
    float fs_ = 48000.0f, ph_ = 0.0f, inc_ = 0.0f, depth_ = 0.0f, flD_ = 0.0f, flPh_ = 0.0f, hissAmt_ = 0.0f, crinkle_ = 0.0f;
    float stopStep_ = 0.0001f, v_ = 1.0f, xf_ = 0.0f, dropT_ = 0.0f, dropG_ = 1.0f, dropDepth_ = 0.5f, snag_ = 0.0f, snagK_ = 0.999f;
    int side_ = 0, voices_ = 3, state_ = kRun;
    bool hold_ = false, spread_ = false;
};

// ---- readouts (shared by the plugin's formatValue) -----------------------------------------------------------------
inline std::string fmtSec(float s)
{
    char b[24];
    if (s < 1.0f) std::snprintf(b, sizeof b, "%d ms", (int)std::lround(s * 1000.0f));
    else std::snprintf(b, sizeof b, "%.1f s", (double)s);
    return b;
}
inline std::string fmtHz(float hz)
{
    char b[24];
    std::snprintf(b, sizeof b, hz < 10.0f ? "%.2f Hz" : "%.1f Hz", (double)hz);
    return b;
}

// TIME readout for a mode (the value the knob sets).
inline std::string describeTime(int cat, int side, const Ctl& c)
{
    const bool syncedTime = c.synced && ((cat == kPitch && side) || (cat == kDelay && !side));
    const bool syncedRate = c.synced && (cat == kWarp || cat == kBend);
    if (syncedTime) return kSubdivName[subdivOf(c.t, false)];
    if (syncedRate) return kSubdivName[subdivOf(c.t, true)];
    char b[24];
    switch (cat)
    {
        case kReverb: std::snprintf(b, sizeof b, "Size %d%%", (int)std::lround(c.t * 100.0f)); return b;
        case kPitch: return side ? fmtSec(repeatSpanSec(c)) : fmtSec(swellSec(c.t));
        case kWarp: return fmtHz(rateHz(c, side ? 0.05f : 0.03f, side ? 160.0f : 267.0f, 2.0f));
        case kDelay: return side ? fmtSec(grainSec(c.t)) : fmtSec(tapeSec(c));
        case kSynth: return side ? fmtSec(onsetSec(c.t)) : fmtSec(glideSec(c.t));
        default: return fmtHz(rateHz(c, side ? 0.1f : 0.05f, side ? 60.0f : 120.0f, 4.0f));
    }
}

// MODIFY readout: "<variant> <amount>".
inline std::string describeModify(int cat, int side, float m)
{
    char b[32];
    const char* v = kVariant[cat][side];
    const int pct = (int)std::lround(m * 100.0f);
    switch (cat)
    {
        case kReverb: std::snprintf(b, sizeof b, "%s %s", v, fmtSec(reverbRt60(side, m)).c_str()); break;
        case kPitch: std::snprintf(b, sizeof b, "%s %s", v, pitchNameOf(m)); break;
        case kWarp:
            if (side) std::snprintf(b, sizeof b, "%s %d%%", v, pct);
            else std::snprintf(b, sizeof b, "%s %dp", v, polesOf(m));
            break;
        default: std::snprintf(b, sizeof b, "%s %d%%", v, pct); break;
    }
    return b;
}

// ALT readout.
inline std::string describeAlt(int cat, int side, float a)
{
    char b[32];
    const int pct = (int)std::lround(a * 100.0f);
    switch (cat)
    {
        case kReverb: std::snprintf(b, sizeof b, "Diffuse %d%%", pct); break;
        case kPitch:
            if (side) std::snprintf(b, sizeof b, "%d repeats", repeatCount(a));
            else std::snprintf(b, sizeof b, "Fdbk %d%%", pct);
            break;
        case kWarp: std::snprintf(b, sizeof b, "Res %d%%", pct); break;
        case kDelay:
            if (side) std::snprintf(b, sizeof b, "Smooth %d%%", pct);
            else std::snprintf(b, sizeof b, "Wear %d%%", pct);
            break;
        case kSynth:
            if (side) { const int o = octaveOf(a); std::snprintf(b, sizeof b, "Oct %s", o < 0 ? "-1" : (o > 0 ? "+1" : "0")); }
            else std::snprintf(b, sizeof b, "Atk %s", fmtSec(0.002f * std::pow(500.0f, a)).c_str());
            break;
        default:
            if (side) std::snprintf(b, sizeof b, "Crinkle %d%%", pct);
            else std::snprintf(b, sizeof b, "%d voices", voicesOf(a));
            break;
    }
    return b;
}

}  // namespace fl
