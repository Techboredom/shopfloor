#pragma once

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
    // Round-to-nearest-even
    uint32_t lsb = (u >> 16) & 1u;
    u += 0x7FFFu + lsb;
    return static_cast<uint16_t>(u >> 16);
}

inline float dot2c_bf16(uint32_t packed_a, uint32_t packed_b, float acc) {
    (void)packed_a;
    (void)packed_b;
    return acc;  // TODO: implement
}

inline float w4a8_sdot4_group32(
    const int8_t a[32],
    const uint8_t w_packed[16],
    float a_scale,
    float w_scale
) {
    (void)a;
    (void)w_packed;
    (void)a_scale;
    (void)w_scale;
    return 0.0f;  // TODO: implement
}

inline void quantize_row_int8_group32(
    const float* x,
    int8_t* q_out,
    float* scale_out,
    int k
) {
    (void)x;
    (void)q_out;
    (void)scale_out;
    (void)k;
    // TODO: implement
}

}  // namespace gfx1030
