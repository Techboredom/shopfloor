#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace gfx1030 {

inline float bf16_bits_to_float(uint16_t bits) {
    uint32_t u = static_cast<uint32_t>(bits) << 16;
    float f = 0.0f;
    std::memcpy(&f, &u, sizeof(f));
    return f;
}

inline uint16_t float_to_bf16_bits(float f) {
    uint32_t u = 0;
    std::memcpy(&u, &f, sizeof(u));
    uint32_t lsb = (u >> 16) & 1u;
    u += 0x7FFFu + lsb;
    return static_cast<uint16_t>(u >> 16);
}

inline float dot2c_bf16(uint32_t packed_a, uint32_t packed_b, float acc) {
    float a0 = bf16_bits_to_float(static_cast<uint16_t>(packed_a & 0xFFFFu));
    float a1 = bf16_bits_to_float(static_cast<uint16_t>(packed_a >> 16));
    float b0 = bf16_bits_to_float(static_cast<uint16_t>(packed_b & 0xFFFFu));
    float b1 = bf16_bits_to_float(static_cast<uint16_t>(packed_b >> 16));
    return acc + a0 * b0 + a1 * b1;
}

inline float w4a8_sdot4_group32(
    const int8_t a[32],
    const uint8_t w_packed[16],
    float a_scale,
    float w_scale
) {
    int32_t dot_u = 0;
    int32_t sum_a = 0;
    for (int j = 0; j < 16; j++) {
        int32_t a0 = static_cast<int32_t>(a[2 * j]);
        int32_t a1 = static_cast<int32_t>(a[2 * j + 1]);
        int32_t q0 = static_cast<int32_t>(w_packed[j] & 0x0Fu);
        int32_t q1 = static_cast<int32_t>((w_packed[j] >> 4) & 0x0Fu);
        dot_u += a0 * q0 + a1 * q1;
        sum_a += a0 + a1;
    }
    int32_t dot_i32 = dot_u - 8 * sum_a;
    return static_cast<float>(dot_i32) * a_scale * w_scale;
}

inline void quantize_row_int8_group32(
    const float* x,
    int8_t* q_out,
    float* scale_out,
    int k
) {
    int num_groups = k / 32;
    for (int g = 0; g < num_groups; g++) {
        const float* gx = x + g * 32;
        int8_t* gq = q_out + g * 32;
        float amax = 0.0f;
        for (int i = 0; i < 32; i++) {
            float v = std::fabs(gx[i]);
            if (v > amax) amax = v;
        }
        if (amax == 0.0f) {
            scale_out[g] = 0.0f;
            for (int i = 0; i < 32; i++) gq[i] = 0;
            continue;
        }
        float scale = amax / 127.0f;
        float inv_scale = 1.0f / scale;
        scale_out[g] = scale;
        for (int i = 0; i < 32; i++) {
            long q = std::lround(gx[i] * inv_scale);
            q = std::clamp(q, -127L, 127L);
            gq[i] = static_cast<int8_t>(q);
        }
    }
}

}  // namespace gfx1030
