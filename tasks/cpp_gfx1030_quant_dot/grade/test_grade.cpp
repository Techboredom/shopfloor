#include "quant_dot.hpp"
#include <cmath>
#include <cstdio>
#include <vector>

static int g_pass = 0, g_total = 0;
#define CHECK(cond) do { if (!(cond)) { std::printf("  FAIL: %s (line %d)\n", #cond, __LINE__); return false; } } while (0)
#define RUN_TEST(fn) do { g_total++; if (fn()) { g_pass++; std::printf("PASS %s\n", #fn); } else { std::printf("FAIL %s\n", #fn); } } while (0)

static uint32_t pack_bf16(float lo, float hi) {
    return uint32_t(gfx1030::float_to_bf16_bits(lo)) | (uint32_t(gfx1030::float_to_bf16_bits(hi)) << 16);
}

using namespace gfx1030;

static bool test_dot2c_bf16() {
    float r1 = dot2c_bf16(pack_bf16(-1.5f, 2.25f), pack_bf16(4.0f, -2.0f), 10.0f);
    CHECK(std::fabs(r1 - (-0.5f)) < 1e-3f);
    float r2 = dot2c_bf16(pack_bf16(0.0f, -0.0f), pack_bf16(100.0f, 200.0f), -3.25f);
    CHECK(std::fabs(r2 - (-3.25f)) < 1e-4f);
    return true;
}

static bool test_w4a8_sdot4_mixed() {
    int8_t a[32];
    uint8_t w[16];
    int32_t expected = 0;
    for (int i = 0; i < 32; i++) {
        a[i] = static_cast<int8_t>((i % 2 == 0) ? (127 - 7 * i) : (-128 + 6 * i));
    }
    for (int j = 0; j < 16; j++) {
        uint8_t lo = static_cast<uint8_t>(j);
        uint8_t hi = static_cast<uint8_t>((15 - j) & 15);
        w[j] = static_cast<uint8_t>(lo | (hi << 4));
        expected += int32_t(a[2 * j]) * (int32_t(lo) - 8);
        expected += int32_t(a[2 * j + 1]) * (int32_t(hi) - 8);
    }
    float got = w4a8_sdot4_group32(a, w, 0.25f, 0.5f);
    float want = static_cast<float>(expected) * 0.25f * 0.5f;
    CHECK(std::fabs(got - want) < 1e-3f);
    return true;
}

static bool test_w4a8_sdot4_extremes() {
    int8_t a_min[32];
    uint8_t w_zero[16] = {0};
    for (int i = 0; i < 32; i++) a_min[i] = -128;
    float got_max = w4a8_sdot4_group32(a_min, w_zero, 1.0f, 1.0f);
    CHECK(std::fabs(got_max - 32768.0f) < 1e-3f);
    return true;
}

static bool test_quantize_int8_normal_and_zero_group() {
    std::vector<float> x(64, 0.0f);
    for (int i = 0; i < 32; i++) {
        x[i] = (i - 16) * 0.5f;
    }
    std::vector<int8_t> q(64, 42);
    std::vector<float> scales(2, -1.0f);

    quantize_row_int8_group32(x.data(), q.data(), scales.data(), 64);
    CHECK(std::fabs(scales[0] - (8.0f / 127.0f)) < 1e-6f);
    CHECK(q[0] == -127);
    CHECK(q[16] == 0);
    for (int i = 0; i < 32; i++) {
        float deq = static_cast<float>(q[i]) * scales[0];
        CHECK(std::fabs(deq - x[i]) <= scales[0] * 0.51f);
    }
    CHECK(scales[1] == 0.0f);
    CHECK(!std::isnan(scales[1]));
    for (int i = 32; i < 64; i++) {
        CHECK(q[i] == 0);
    }
    return true;
}

int main() {
    RUN_TEST(test_dot2c_bf16);
    RUN_TEST(test_w4a8_sdot4_mixed);
    RUN_TEST(test_w4a8_sdot4_extremes);
    RUN_TEST(test_quantize_int8_normal_and_zero_group);
    std::printf("SUBTESTS: %d/%d passed\n", g_pass, g_total);
    return g_pass == g_total ? 0 : 1;
}
