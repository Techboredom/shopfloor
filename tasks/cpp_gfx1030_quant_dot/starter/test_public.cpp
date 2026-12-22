#include "quant_dot.hpp"
#include <cassert>
#include <cmath>
#include <cstdio>

static uint32_t pack_bf16(float lo, float hi) {
    return uint32_t(gfx1030::float_to_bf16_bits(lo)) | (uint32_t(gfx1030::float_to_bf16_bits(hi)) << 16);
}

int main() {
    float r = gfx1030::dot2c_bf16(pack_bf16(1.0f, 2.0f), pack_bf16(3.0f, 4.0f), 0.5f);
    assert(std::fabs(r - 11.5f) < 1e-4f);
    std::printf("public tests ok\n");
    return 0;
}
