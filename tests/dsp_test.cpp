// DSP tests for src/fl_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
#include "fl_engine.h"
#include "fl_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace fl;
static int fails = 0, checks = 0;
#define CHECK(c, ...) do { ++checks; if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static float FS = 48000.0f;
static int B = 128;

// MODIFY value for side A/B at amount m (0..1 away from noon)
static float modA(float m) { return 63.5f - m * 63.5f; }
static float modB(float m) { return 63.5f + m * 63.5f; }

// Settings with one channel playing category cat (0..5) on side, the other bypassed.
static Settings solo(int cat, int side, float m = 0.6f)
{
    Settings s;
    const int ch = cat < 3 ? 0 : 1;
    s.on[0] = ch == 0; s.on[1] = ch == 1;
    s.mode[ch] = cat % 3;
    s.modify[ch] = side ? modB(m) : modA(m);
    s.mix = 127.0f;
    return s;
}

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    std::vector<float> L, R;
    Run() { e->prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& sf,
              const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a((size_t)B), b((size_t)B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[(size_t)k] = f(i + k); b[(size_t)k] = fr ? fr(i + k) : a[(size_t)k]; }
            e->set(sf(i));
            e->process(a.data(), b.data(), a.data(), b.data(), m);
            for (int k = 0; k < m; ++k) { L[(size_t)(i + k)] = a[(size_t)k]; R[(size_t)(i + k)] = b[(size_t)k]; }
        }
    }
    float rms(int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to; ++i) { s += (double)L[(size_t)i] * L[(size_t)i] + (double)R[(size_t)i] * R[(size_t)i]; c += 2; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    float peak() const
    {
        float p = 0.0f;
        for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i])));
        return p;
    }
    bool finite() const
    {
        for (size_t i = 0; i < L.size(); ++i) if (!std::isfinite(L[i]) || !std::isfinite(R[i])) return false;
        return true;
    }
};

// test material: plucks (decaying chords) with gaps, a bit of noise
static float pluck(int i)
{
    const int per = (int)(0.75f * FS);
    const int k = i % per;
    const float env = k < (int)(0.5f * FS) ? std::exp(-(float)k / (0.12f * FS)) : 0.0f;
    const float t = (float)i / FS;
    const float f = (i / per) % 2 ? 196.0f : 146.8f;
    return 0.35f * env * (std::sin(2 * kPi * f * t) + 0.5f * std::sin(2 * kPi * f * 1.5f * t) + 0.3f * std::sin(2 * kPi * f * 2.01f * t));
}

int main()
{
    std::printf("Found & Lost DSP tests\n");
    const char* catName[6] = { "Reverb", "Pitch", "Warp", "Delay", "Synth", "Bend" };

    // 1. every mode, A and B, with and without hold / spread, across the knob range: finite, bounded, audible
    for (int cat = 0; cat < 6; ++cat)
        for (int side = 0; side < 2; ++side)
            for (int hs = 0; hs < 4; ++hs)
            {
                const bool hold = hs & 1, spread = (hs & 2) != 0;
                for (float knob : { 0.0f, 0.5f, 1.0f })
                {
                    Run r;
                    const int n = (int)(3.0f * FS);
                    r.feed(n, pluck, [&](int i) {
                        Settings s = solo(cat, side, knob < 0.01f ? 0.08f : knob);
                        const int ch = cat < 3 ? 0 : 1;
                        s.time[ch] = 127.0f * knob; s.alt[ch] = 127.0f * (1.0f - knob);
                        s.spreadDip = spread; s.resType = (int)(knob * 2.0f);
                        s.hold[ch] = hold && i > (int)(1.2f * FS);
                        return s;
                    });
                    CHECK(r.finite(), "%s %c hold %d spread %d knob %.1f: not finite", catName[cat], side ? 'B' : 'A', hold, spread, (double)knob);
                    CHECK(r.peak() < 2.5f, "%s %c hold %d spread %d knob %.1f: peak %.2f", catName[cat], side ? 'B' : 'A', hold, spread,
                          (double)knob, (double)r.peak());
                    if (!hold && !spread && knob == 0.5f)
                        CHECK(r.rms(0, n) > 0.01f, "%s %c: silent (rms %.4f)", catName[cat], side ? 'B' : 'A', (double)r.rms(0, n));
                }
            }

    // 2. MODIFY at noon: no effect, the input passes untouched (GLUE off, EQ flat)
    for (int cat = 0; cat < 6; ++cat)
    {
        Run r;
        const int n = (int)(1.0f * FS);
        r.feed(n, pluck, [&](int) { Settings s = solo(cat, 0); s.modify[cat < 3 ? 0 : 1] = 63.5f; s.mix = 90.0f; return s; });
        float err = 0.0f;
        for (int i = (int)(0.2f * FS); i < n; ++i) err = std::max(err, std::fabs(r.L[(size_t)i] - pluck(i)));
        CHECK(err < 1e-5f, "%s at noon changes the signal (err %g)", catName[cat], (double)err);
    }

    // 3. both channels bypassed (no trails): the input bit for bit
    {
        Run r;
        const int n = (int)(1.0f * FS);
        r.feed(n, pluck, [](int) { Settings s; s.on[0] = s.on[1] = false; s.glue = 100.0f; s.mix = 127.0f; return s; });
        bool same = true;
        for (int i = (int)(0.05f * FS); i < n; ++i) if (r.L[(size_t)i] != pluck(i)) { same = false; break; }
        CHECK(same, "bypassed pedal is not the input");
    }

    // 4. BEND down = stock, bit for bit, whatever the bend knobs say; Bend up with every bend at zero = stock too
    {
        auto base = [](int) { Settings s; s.mix = 90.0f; s.modify[0] = 30.0f; s.modify[1] = 100.0f; s.mode[1] = 1; return s; };
        Run a, b, c;
        const int n = (int)(2.0f * FS);
        a.feed(n, pluck, base);
        b.feed(n, pluck, [&](int i) { Settings s = base(i); s.bXtal = 90; s.bSlip = 100; s.bLost = 80; s.bFound = 127; s.bHop = 127;
                                      s.bXTalk = 60; s.bBits = 2; return s; });
        c.feed(n, pluck, [&](int i) { Settings s = base(i); s.bend = true; return s; });
        bool sameB = true, sameC = true;
        for (int i = 0; i < n; ++i)
        {
            if (a.L[(size_t)i] != b.L[(size_t)i] || a.R[(size_t)i] != b.R[(size_t)i]) sameB = false;
            if (a.L[(size_t)i] != c.L[(size_t)i] || a.R[(size_t)i] != c.R[(size_t)i]) sameC = false;
        }
        CHECK(sameB, "bend knobs change the sound while Bend is down");
        CHECK(sameC, "Bend up with every bend at zero is not the stock sound");
        // and with the bends up it really is different, and still sane
        Run d;
        d.feed(n, pluck, [&](int i) { Settings s = base(i); s.bend = true; s.bXtal = 90; s.bSlip = 100; s.bLost = 80; s.bFound = 127;
                                      s.bHop = 127; s.bXTalk = 60; s.bBits = 2; return s; });
        double diff = 0.0;
        for (int i = 0; i < n; ++i) diff += std::fabs(a.L[(size_t)i] - d.L[(size_t)i]);
        CHECK(diff / n > 1e-3, "the bends do nothing (mean diff %g)", diff / n);
        CHECK(d.finite() && d.peak() < 2.5f, "bent output not sane (peak %.2f)", (double)d.peak());
    }

    // 5. Tape echo: TIME on 1/4 at 120 BPM = 500 ms
    {
        Run r;
        const int n = (int)(1.0f * FS);
        const float t = 7.0f / 12.0f * 127.0f;   // the 8th knob step = 1/4
        r.feed(n, [](int i) { return i < 32 ? 0.8f : 0.0f; }, [&](int) {
            Settings s = solo(3, 0, 0.07f); s.time[1] = t; s.alt[1] = 0.0f; s.bpm = 120.0; return s; });
        int pk = 0; float pv = 0.0f;
        for (int i = (int)(0.1f * FS); i < n; ++i) if (std::fabs(r.L[(size_t)i]) > pv) { pv = std::fabs(r.L[(size_t)i]); pk = i; }
        CHECK(std::abs(pk - 24000) < 40, "tape echo at %d samples, expected ~24000 (1/4 at 120 BPM)", pk);
        CHECK(pv > 0.2f, "tape echo too quiet (%.3f)", (double)pv);
        CHECK(std::string(kSubdivName[subdivOf(t / 127.0f, false)]) == "1/4", "subdivision readout");
    }

    // 6. Pitch shifter: a 300 Hz sine one octave up crosses zero ~ twice as often
    {
        Pool p((size_t)1 << 16);
        Shifter sh; sh.init(p, 0.06f * FS);
        int zc = 0; float prev = 0.0f;
        const int n = (int)FS;
        for (int i = 0; i < n; ++i)
        {
            const float y = sh.run(std::sin(2 * kPi * 300.0f * i / FS), 2.0f, 0.05f * FS);
            if (i > 4800 && prev < 0.0f && y >= 0.0f) ++zc;
            prev = y;
        }
        const float hz = zc / ((n - 4800) / FS);
        CHECK(hz > 560.0f && hz < 640.0f, "shifter +oct gives %.0f Hz from 300 Hz", (double)hz);
    }

    // 7. Freeze holds the reverb after the input stops; without it the room dies away
    {
        auto run = [&](bool hold) {
            Run r;
            const int n = (int)(6.0f * FS);
            r.feed(n, [](int i) { return i < (int)(1.0f * FS) ? pluck(i) : 0.0f; }, [&](int i) {
                Settings s = solo(0, 1, 0.3f); s.hold[0] = hold && i > (int)(0.8f * FS); return s; });
            return r.rms((int)(5.0f * FS), n);
        };
        const float frozen = run(true), free_ = run(false);
        CHECK(frozen > 0.005f && frozen > 20.0f * free_, "freeze: %.5f vs free %.6f", (double)frozen, (double)free_);
    }

    // 8. Sub synth makes a sub octave of a held 196 Hz note (energy near 98 Hz)
    {
        Run r;
        const int n = (int)(2.0f * FS);
        r.feed(n, [](int i) { return 0.3f * std::sin(2 * kPi * 196.0f * i / FS); }, [](int) { return solo(4, 0, 0.1f); });
        double c98 = 0, s98 = 0, c196 = 0, s196 = 0;
        for (int i = (int)FS; i < n; ++i)
        {
            const double t = i / (double)FS, y = r.L[(size_t)i];
            c98 += y * std::cos(2 * 3.141592653589793 * 98 * t); s98 += y * std::sin(2 * 3.141592653589793 * 98 * t);
            c196 += y * std::cos(2 * 3.141592653589793 * 196 * t); s196 += y * std::sin(2 * 3.141592653589793 * 196 * t);
        }
        const double a98 = std::hypot(c98, s98), a196 = std::hypot(c196, s196);
        CHECK(a98 > 3.0 * a196 && a98 > 50.0, "sub octave: 98 Hz %.1f vs 196 Hz %.1f", a98, a196);
    }

    // 9. Series routing L>R with SPILL and BLEND, mode flips every block, ramping MODIFY across noon: all sane
    {
        Run r;
        const int n = (int)(4.0f * FS);
        r.feed(n, pluck, [](int i) {
            Settings s;
            s.routing = (i / 9600) % 3; s.spill = 64; s.blend = 100; s.mix = 100;
            s.mode[0] = (i / 128) % 3; s.mode[1] = (i / 384) % 3;
            s.modify[0] = 63.5f + 63.0f * std::sin(i / 5000.0f); s.modify[1] = 63.5f - 63.0f * std::sin(i / 7000.0f);
            s.trails = (i / 48000) % 2; s.on[0] = (i / 20000) % 3 != 0; s.on[1] = true; s.glue = 100; s.miso = true;
            return s;
        });
        CHECK(r.finite() && r.peak() < 2.5f, "routing / switching stress: peak %.2f", (double)r.peak());
    }

    // 10. GLUE compresses: a loud signal comes out with less dynamic range
    {
        Run r;
        const int n = (int)(1.0f * FS);
        r.feed(n, [](int i) { return (i % 24000 < 12000 ? 0.8f : 0.08f) * std::sin(2 * kPi * 220.0f * i / FS); },
               [](int) { Settings s; s.modify[0] = s.modify[1] = 63.5f; s.glue = 60; return s; });
        const float loud = r.rms(4000, 11000), quiet = r.rms(16000, 23000);
        CHECK(loud / quiet < 7.0f, "glue: loud/quiet %.2f (dry 10)", (double)(loud / quiet));
    }

    // 11. memory: every mode fits its pool at 44.1, 48 and 96 kHz
    for (float fs : { 44100.0f, 48000.0f, 96000.0f })
    {
        FS = fs;
        Run r;
        bool shortAny = false;
        for (int cat = 0; cat < 6; ++cat)
            for (int side = 0; side < 2; ++side)
            {
                r.feed(2048, pluck, [&](int) { Settings s = solo(cat, side); s.bend = true; s.bFound = 10; return s; });
                shortAny = shortAny || r.e->poolShort();
            }
        CHECK(!shortAny, "a mode ran out of memory at %.0f Hz", (double)fs);
    }
    FS = 48000.0f;

    // 12. CPU: both channels busy, worst pairs
    {
        std::printf("CPU (x real time, both channels, this PC):\n");
        const int n = (int)(4.0f * FS);
        for (int l = 0; l < 3; ++l)
            for (int rr = 0; rr < 3; ++rr)
            {
                Run r;
                const auto t0 = std::chrono::steady_clock::now();
                r.feed(n, pluck, [&](int) { Settings s; s.mode[0] = l; s.mode[1] = rr; s.modify[0] = 120.0f; s.modify[1] = 10.0f;
                                            s.alt[0] = s.alt[1] = 127.0f; s.spreadDip = true; s.glue = 80; return s; });
                const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                std::printf("  %-7s B + %-6s A : %6.1fx\n", catName[l], catName[3 + rr], 4.0 / sec);
#ifndef FL_ASAN   // sanitizer builds run far slower: the speed check means nothing there
                CHECK(4.0 / sec > 20.0, "too slow: %s + %s at %.1fx", catName[l], catName[3 + rr], 4.0 / sec);
#endif
            }
    }

    std::printf("%d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
