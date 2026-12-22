#include "atifs.h"

#include <cstdio>
#include <string>

namespace kgl::r {
namespace {

std::string reg(GLuint r) { return "r" + std::to_string(r - GL_REG_0_ATI); }

std::string coords(GLuint interp, GLenum swizzle) {
    std::string c = interp >= GL_TEXTURE0 && interp < GL_TEXTURE0 + 8
                        ? "v_tex[" + std::to_string(interp - GL_TEXTURE0) + "]"
                        : reg(interp);
    switch (swizzle) {
    case GL_SWIZZLE_STQ_ATI: return "vec4(" + c + ".xyw, 1.0)";
    case GL_SWIZZLE_STR_DR_ATI: return "vec4(" + c + ".xy / " + c + ".z, 1.0 / " + c + ".z, 1.0)";
    case GL_SWIZZLE_STQ_DQ_ATI: return "vec4(" + c + ".xy / " + c + ".w, 1.0 / " + c + ".w, 1.0)";
    default: return "vec4(" + c + ".xyz, 1.0)";
    }
}

std::string sample(Target t, int unit, const std::string &c) {
    char buf[200];
    switch (t) {
    case Target::cube: snprintf(buf, sizeof buf, "texture(s%d, (%s).xyz)", unit, c.c_str()); break;
    case Target::tex1d: snprintf(buf, sizeof buf, "texture(s%d, (%s).x)", unit, c.c_str()); break;
    case Target::tex2d: snprintf(buf, sizeof buf, "texture(s%d, (%s).xy)", unit, c.c_str()); break;
    default: return "vec4(0.0)";
    }
    return buf;
}

std::string arg(GLuint a, GLuint rep, GLuint mod, bool alpha) {
    (void)alpha;
    std::string v;
    if (a >= GL_REG_0_ATI && a <= GL_REG_5_ATI)
        v = reg(a);
    else if (a >= GL_CON_0_ATI && a <= GL_CON_7_ATI)
        v = "u_ati_const[" + std::to_string(a - GL_CON_0_ATI) + "]";
    else if (a == GL_ZERO)
        v = "vec4(0.0)";
    else if (a == GL_ONE)
        v = "vec4(1.0)";
    else if (a == GL_PRIMARY_COLOR_ARB)
        v = "p";
    else if (a == GL_SECONDARY_INTERPOLATOR_ATI)
        v = "p2";
    else
        v = "vec4(0.0)";

    switch (rep) {
    case GL_RED: v += ".rrrr"; break;
    case GL_GREEN: v += ".gggg"; break;
    case GL_BLUE: v += ".bbbb"; break;
    case GL_ALPHA: v += ".aaaa"; break;
    default: break;  // BUG: missing alpha default .aaaa
    }
    // BUG: wrong modifier order (NEGATE/2X before COMP/BIAS)
    if (mod & GL_NEGATE_BIT_ATI)
        v = "(-" + v + ")";
    if (mod & GL_2X_BIT_ATI)
        v = "(" + v + " * 2.0)";
    if (mod & GL_COMP_BIT_ATI)
        v = "(1.0 - " + v + ")";
    if (mod & GL_BIAS_BIT_ATI)
        v = "(" + v + " - 0.5)";
    return v;
}

std::string operation(const AtiInstruction &in, bool alpha) {
    std::string a[3];
    for (int i = 0; i < in.args; i++)
        a[i] = arg(in.arg[i], in.rep[i], in.mod[i], alpha);
    switch (in.op) {
    case GL_MOV_ATI: return a[0];
    case GL_ADD_ATI: return a[0] + " + " + a[1];
    case GL_MUL_ATI: return a[0] + " * " + a[1];
    case GL_SUB_ATI: return a[0] + " - " + a[1];
    case GL_DOT3_ATI: return "vec4(dot((" + a[0] + ").rgb, (" + a[1] + ").rgb))";
    case GL_DOT4_ATI: return "vec4(dot(" + a[0] + ", " + a[1] + "))";
    case GL_MAD_ATI: return a[0] + " * " + a[1] + " + " + a[2];
    case GL_LERP_ATI: return "mix(" + a[2] + ", " + a[1] + ", " + a[0] + ")";
    case GL_CND_ATI: return "mix(" + a[1] + ", " + a[0] + ", step(0.5001, " + a[2] + "))";
    case GL_CND0_ATI: return "mix(" + a[1] + ", " + a[0] + ", step(0.0, " + a[2] + "))";
    case GL_DOT2_ADD_ATI:
        return "vec4((" + a[0] + ").r * (" + a[1] + ").r + (" + a[0] + ").g * (" + a[1] + ").g + (" + a[2] + ").b)";
    default: return "vec4(0.0)";
    }
}

std::string dst_mod(const std::string &v, GLuint mod) {
    std::string out = v;
    if (mod & GL_SATURATE_BIT_ATI)
        return "clamp(" + out + ", 0.0, 1.0)";  // BUG: drops scale modifiers and hardware [-8, 8] clamp
    return out;
}

}  // namespace

std::string translate_atifs(const AtiShader &shader, const Target targets[max_units]) {
    std::string out = "    vec4 r0 = vec4(0.0), r1 = vec4(0.0), r2 = vec4(0.0), r3 = vec4(0.0), r4 = vec4(0.0),"
                      " r5 = vec4(0.0);\n";
    for (const AtiInstruction &in : shader.code) {
        std::string d = reg(in.dst);
        switch (in.kind) {
        case AtiInstruction::PASS:
            out += "    " + d + " = " + coords(in.interp, in.swizzle) + ";\n";
            break;
        case AtiInstruction::SAMPLE: {
            int unit = int(in.dst - GL_REG_0_ATI);
            Target t = unit < max_units ? targets[unit] : Target::none;
            out += "    " + d + " = " + sample(t, unit, coords(in.interp, in.swizzle)) + ";\n";
            break;
        }
        case AtiInstruction::COLOR: {
            std::string v = dst_mod("(" + operation(in, false) + ").rgb", in.dst_mod);
            // BUG: ignores partial dst_mask and DOT4 alpha write
            out += "    " + d + ".rgb = " + v + ";\n";
            break;
        }
        case AtiInstruction::ALPHA:
            out += "    " + d + ".a = " + dst_mod("(" + operation(in, true) + ").a", in.dst_mod) + ";\n";
            break;
        }
    }
    return out;
}

}  // namespace kgl::r
