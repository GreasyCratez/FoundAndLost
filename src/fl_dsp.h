// fl_dsp.h - Found & Lost: small DSP helpers shared by the twelve modes, the engine and the tests.
//
// SPDX-License-Identifier: MIT
//
// Header-only, no plugin framework. Nothing here allocates except Pool's constructor (called from the plugin's
// constructor, never from the audio thread).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace fl {

constexpr float kPi = 3.14159265358979f;
constexpr float kTiny = 1e-20f;   // added to recirculating paths so they never sink into denormals

inline float clamp01(float x) { return x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x); }
inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }
inline float lerp(float a, float b, float t) { return a + (b - a) * t; }

// xorshift32: -1..1 / 0..1. Every random thing in the plugin owns one, so nothing shares a sequence.
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    void seed(uint32_t v) { s = v ? v : 1u; }
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }
    float uni() { return 0.5f * next() + 0.5f; }
    int below(int n) { return (int)(uni() * (float)n * 0.99999f); }
};

inline float softClip(float x)   // transparent below ~0.25, smooth, never above 1
{
    if (x > -0.25f && x < 0.25f) return x * (1.0f - 0.2963f * x * x);
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// sin(2 pi ph) for any ph, no library call (parabola + one refinement step, error < 0.1 %).
inline float sin2pi(float ph)
{
    float t = ph - std::floor(ph);
    if (t >= 0.5f) t -= 1.0f;                      // -0.5 .. 0.5
    float y = 8.0f * t - 16.0f * t * std::fabs(t);
    return 0.225f * (y * std::fabs(y) - y) + y;
}

struct OnePole   // low-pass
{
    float a = 1.0f, z = 0.0f;
    void setHz(float hz, float fs) { a = 1.0f - std::exp(-2.0f * kPi * std::min(hz, 0.45f * fs) / fs); }
    void setTime(float sec, float fs) { a = 1.0f - std::exp(-1.0f / std::max(1.0f, sec * fs)); }
    float run(float x) { z += a * (x - z); return z; }
    void clear() { z = 0.0f; }
};

struct DcBlock
{
    float x1 = 0.0f, y1 = 0.0f, r = 0.995f;
    float run(float x) { const float y = x - x1 + r * y1; x1 = x; y1 = y; return y; }
    void clear() { x1 = y1 = 0.0f; }
};

// Envelope follower with separate attack / release (one-pole on |x|).
struct Env
{
    float a = 0.1f, r = 0.001f, z = 0.0f;
    void set(float atkSec, float relSec, float fs)
    {
        a = 1.0f - std::exp(-1.0f / std::max(1.0f, atkSec * fs));
        r = 1.0f - std::exp(-1.0f / std::max(1.0f, relSec * fs));
    }
    float run(float x) { x = std::fabs(x); z += (x > z ? a : r) * (x - z); return z; }
    void clear() { z = 0.0f; }
};

struct BqC { float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f, a1 = 0.0f, a2 = 0.0f; };
struct Bq
{
    float z1 = 0.0f, z2 = 0.0f;
    float run(float x, const BqC& c)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
    void clear() { z1 = z2 = 0.0f; }
};
inline BqC bqLowpass(float f, float q, float fs)
{
    f = std::clamp(f, 10.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f - c) / a0; r.b1 = (1.0f - c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}
inline BqC bqHighpass(float f, float q, float fs)
{
    f = std::clamp(f, 5.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f + c) / a0; r.b1 = -(1.0f + c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}

// Topology-preserving state-variable filter (Zavalishin). Coefficients are set at control rate.
struct Svf
{
    float g = 0.1f, k = 1.0f, a1 = 0.0f, a2 = 0.0f, a3 = 0.0f, ic1 = 0.0f, ic2 = 0.0f;
    void set(float hz, float q, float fs)
    {
        g = std::tan(kPi * std::clamp(hz, 10.0f, 0.45f * fs) / fs);
        k = 1.0f / std::max(0.3f, q);
        a1 = 1.0f / (1.0f + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    // returns band-pass; lp / hp by reference
    float run(float x, float& lp, float& hp)
    {
        const float v3 = x - ic2;
        const float v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        lp = v2; hp = x - k * v1 - v2;
        return v1;
    }
    float bp(float x) { float l, h; return run(x, l, h); }
    float low(float x) { float l, h; run(x, l, h); return l; }
    void clear() { ic1 = ic2 = 0.0f; }
};

// Smooth random: smoothstep glides between random points at random intervals. -1..1
struct SmoothRnd
{
    float a = 0.0f, b = 0.0f, ph = 1.0f, inc = 0.0f;
    float step(Rng& r, float lenMin, float lenMax, float fs)
    {
        ph += inc;
        if (ph >= 1.0f)
        {
            ph = std::min(ph - 1.0f, 0.999f);
            a = b; b = r.next();
            inc = 1.0f / (std::max(0.001f, lenMin + (lenMax - lenMin) * r.uni()) * fs);
        }
        const float t = ph;
        return a + (b - a) * t * t * (3.0f - 2.0f * t);
    }
    void reset() { a = b = 0.0f; ph = 1.0f; inc = 0.0f; }
};

// Grain window, ph 0..1: two windows half a period apart sum to exactly 1.
inline float hann(float ph)
{
    float t = ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;
    t = clamp01(t);
    return t * t * (3.0f - 2.0f * t);
}

// ------------------------------------------------------------------------------------------------------------------
// Memory: each channel owns one Pool, allocated once in the constructor. When a channel changes mode the pool is
// handed out again (no allocation, no clearing): Rings remember how much has been written since, and read silence
// beyond that, so a new mode never hears what the old one left in memory.
// ------------------------------------------------------------------------------------------------------------------
struct Pool
{
    std::vector<float> mem;
    size_t used = 0;
    bool shortfall = false;   // a ring got less than it asked for (the tests check this never happens)
    explicit Pool(size_t n = 0) : mem(n, 0.0f) {}
    void rewind() { used = 0; }
    // Takes the smallest power of two >= want (at least 16), or less if the pool runs out. Returns the size taken.
    uint32_t take(uint32_t want, float*& out)
    {
        uint32_t n = 16;
        while (n < want && n < (1u << 24)) n <<= 1;
        while (n > 16 && used + n > mem.size()) { n >>= 1; shortfall = true; }
        if (used + n > mem.size()) { out = mem.data(); return 0; }   // never happens with the sizes we ask for
        out = mem.data() + used;
        used += n;
        return n;
    }
};

struct Ring
{
    float* b = nullptr;
    uint32_t mask = 0, w = 0, filled = 0, count = 0;   // count: samples written ever (wraps), for absolute reads
    void init(Pool& p, uint32_t want)
    {
        float* m = nullptr;
        const uint32_t n = p.take(want, m);
        b = m; mask = n ? n - 1 : 0; w = 0; filled = 0; count = 0;
    }
    uint32_t size() const { return mask + 1; }
    void clearState() { w = 0; filled = 0; count = 0; }
    void push(float x)
    {
        b[w] = x;
        w = (w + 1) & mask;
        ++count;
        if (filled <= mask) ++filled;
    }
    // d >= 1: the sample written d pushes ago (silence if older than what this mode wrote)
    float tap(uint32_t d) const { return (d == 0 || d > filled) ? 0.0f : b[(w - d) & mask]; }
    float lin(float d) const
    {
        d = std::clamp(d, 1.0f, (float)mask - 2.0f);
        const uint32_t i = (uint32_t)d;
        const float f = d - (float)i;
        return tap(i) + f * (tap(i + 1) - tap(i));
    }
    float herm(float d) const
    {
        d = std::clamp(d, 2.0f, (float)mask - 3.0f);
        const uint32_t i = (uint32_t)d;
        const float f = d - (float)i;
        const float xm1 = tap(i - 1), x0 = tap(i), x1 = tap(i + 1), x2 = tap(i + 2);
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        // reading backwards in time: the polynomial runs from x0 (newer) to x1 (older)
        return ((c3 * f + c2) * f + c1) * f + x0;
    }
    // Absolute position read (pos = sample index counted from the first push; wraps with count).
    float absLin(double pos) const
    {
        const double age = (double)count - pos;   // 1 = newest sample
        if (age < 1.0 || age > (double)filled - 2.0) return 0.0f;
        return lin((float)age);
    }
};

// Schroeder all-pass on a Ring (fixed length).
struct AllPass
{
    Ring r;
    uint32_t d = 1;
    float run(float x, float g)
    {
        const float v = r.tap(d);
        const float y = -g * x + v;
        r.push(x + g * y + kTiny);
        return y;
    }
};

// Two-window delay-line pitch shifter. W = window in samples, ratio = pitch ratio.
struct Shifter
{
    Ring buf;
    float ph = 0.0f;
    void init(Pool& p, float maxWindow) { buf.init(p, (uint32_t)maxWindow + 16); ph = 0.0f; }
    float run(float x, float ratio, float W)
    {
        buf.push(x);
        W = std::min(W, (float)buf.mask - 8.0f);
        ph += (1.0f - ratio) / W;
        ph -= std::floor(ph);
        float p2 = ph + 0.5f; if (p2 >= 1.0f) p2 -= 1.0f;
        return buf.lin(2.0f + ph * W) * hann(ph) + buf.lin(2.0f + p2 * W) * hann(p2);
    }
};

// Onset detector: a fast envelope jumping well above a slow one.
struct Onset
{
    Env fast, slow;
    bool armed = true;
    void set(float fs) { fast.set(0.001f, 0.030f, fs); slow.set(0.060f, 0.060f, fs); }
    bool run(float x)
    {
        const float f = fast.run(x), s = slow.run(x);
        if (armed && f > 2.2f * s + 0.002f) { armed = false; return true; }
        if (!armed && f < 1.3f * s + 0.001f) armed = true;
        return false;
    }
    void clear() { fast.clear(); slow.clear(); armed = true; }
};

// ------------------------------------------------------------------------------------------------------------------
// Tempo: TIME picks a subdivision of the tempo unless UNSYNC is on (the pedal's 13 subdivisions, CC 53/54 order).
// ------------------------------------------------------------------------------------------------------------------
constexpr int kNumSubdiv = 13;
constexpr float kSubdivBeats[kNumSubdiv] = { 0.125f, 0.25f, 1.0f / 6.0f, 0.5f, 1.0f / 3.0f, 0.75f, 1.0f, 2.0f / 3.0f, 1.5f,
                                             2.0f, 3.0f, 4.0f, 8.0f };
constexpr const char* kSubdivName[kNumSubdiv] = { "1/32", "1/16", "1/16T", "1/8", "1/8T", "1/8.", "1/4", "1/4T", "1/4.",
                                                  "1/2", "1/2.", "1/1", "2/1" };
// The knob walks the subdivisions from shortest to longest (sorted by length, so it always turns one way).
constexpr int kSubdivOrder[kNumSubdiv] = { 0, 2, 1, 4, 3, 7, 5, 6, 8, 9, 10, 11, 12 };
inline int subdivOf(float t01, bool faster)   // faster: clockwise = shorter (rates)
{
    int k = (int)std::lround(clamp01(t01) * (kNumSubdiv - 1));
    if (faster) k = kNumSubdiv - 1 - k;
    return kSubdivOrder[k];
}
inline float subdivSec(int idx, double bpm) { return (float)(kSubdivBeats[idx] * 60.0 / std::clamp(bpm, 30.0, 300.0)); }

}  // namespace fl
