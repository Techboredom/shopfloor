#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace kgl::r {

using GLuint = uint32_t;
using GLenum = uint32_t;

constexpr int max_units = 6;

enum class Target { none, tex1d, tex2d, cube };

constexpr GLuint GL_NONE = 0;
constexpr GLuint GL_ZERO = 0;
constexpr GLuint GL_ONE = 1;
constexpr GLuint GL_RED = 0x1903;
constexpr GLuint GL_GREEN = 0x1904;
constexpr GLuint GL_BLUE = 0x1905;
constexpr GLuint GL_ALPHA = 0x1906;
constexpr GLuint GL_TEXTURE0 = 0x84C0;
constexpr GLuint GL_PRIMARY_COLOR_ARB = 0x8577;

constexpr GLuint GL_REG_0_ATI = 0x8921;
constexpr GLuint GL_REG_1_ATI = 0x8922;
constexpr GLuint GL_REG_2_ATI = 0x8923;
constexpr GLuint GL_REG_3_ATI = 0x8924;
constexpr GLuint GL_REG_4_ATI = 0x8925;
constexpr GLuint GL_REG_5_ATI = 0x8926;
constexpr GLuint GL_CON_0_ATI = 0x8941;
constexpr GLuint GL_CON_7_ATI = 0x8948;
constexpr GLuint GL_SECONDARY_INTERPOLATOR_ATI = 0x896D;

constexpr GLuint GL_MOV_ATI = 0x8961;
constexpr GLuint GL_ADD_ATI = 0x8963;
constexpr GLuint GL_MUL_ATI = 0x8964;
constexpr GLuint GL_SUB_ATI = 0x8965;
constexpr GLuint GL_DOT3_ATI = 0x8966;
constexpr GLuint GL_DOT4_ATI = 0x8967;
constexpr GLuint GL_MAD_ATI = 0x8968;
constexpr GLuint GL_LERP_ATI = 0x8969;
constexpr GLuint GL_CND_ATI = 0x896A;
constexpr GLuint GL_CND0_ATI = 0x896B;
constexpr GLuint GL_DOT2_ADD_ATI = 0x896C;

constexpr GLuint GL_SWIZZLE_STR_ATI = 0x8976;
constexpr GLuint GL_SWIZZLE_STQ_ATI = 0x8977;
constexpr GLuint GL_SWIZZLE_STR_DR_ATI = 0x8978;
constexpr GLuint GL_SWIZZLE_STQ_DQ_ATI = 0x8979;

constexpr GLuint GL_RED_BIT_ATI = 0x01;
constexpr GLuint GL_GREEN_BIT_ATI = 0x02;
constexpr GLuint GL_BLUE_BIT_ATI = 0x04;

constexpr GLuint GL_2X_BIT_ATI = 0x01;
constexpr GLuint GL_4X_BIT_ATI = 0x02;
constexpr GLuint GL_8X_BIT_ATI = 0x04;
constexpr GLuint GL_HALF_BIT_ATI = 0x08;
constexpr GLuint GL_QUARTER_BIT_ATI = 0x10;
constexpr GLuint GL_EIGHTH_BIT_ATI = 0x20;
constexpr GLuint GL_SATURATE_BIT_ATI = 0x40;

constexpr GLuint GL_COMP_BIT_ATI = 0x02;
constexpr GLuint GL_NEGATE_BIT_ATI = 0x04;
constexpr GLuint GL_BIAS_BIT_ATI = 0x08;

struct AtiInstruction {
    enum Kind { PASS, SAMPLE, COLOR, ALPHA } kind = COLOR;
    GLuint op = GL_MOV_ATI;
    GLuint dst = GL_REG_0_ATI;
    GLuint dst_mask = GL_NONE;
    GLuint dst_mod = GL_NONE;
    GLuint interp = GL_TEXTURE0;
    GLenum swizzle = GL_SWIZZLE_STR_ATI;
    int args = 0;
    GLuint arg[3] = {0, 0, 0};
    GLuint rep[3] = {GL_NONE, GL_NONE, GL_NONE};
    GLuint mod[3] = {GL_NONE, GL_NONE, GL_NONE};
};

struct AtiShader {
    std::vector<AtiInstruction> code;
};

std::string translate_atifs(const AtiShader &shader, const Target targets[max_units]);

}  // namespace kgl::r
