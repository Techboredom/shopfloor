#include "atifs.h"
#include <cstdio>

static int g_pass = 0, g_total = 0;
#define CHECK(cond) do { if (!(cond)) { std::printf("  FAIL: %s (line %d)\n", #cond, __LINE__); return false; } } while (0)
#define RUN_TEST(fn) do { g_total++; if (fn()) { g_pass++; std::printf("PASS %s\n", #fn); } else { std::printf("FAIL %s\n", #fn); } } while (0)

using namespace kgl::r;

static bool test_modifier_order_and_hw_clamp() {
    Target targets[max_units] = {Target::tex2d};
    AtiShader sh;
    AtiInstruction ins{};
    ins.kind = AtiInstruction::COLOR;
    ins.op = GL_MOV_ATI;
    ins.dst = GL_REG_0_ATI;
    ins.args = 1;
    ins.arg[0] = GL_REG_1_ATI;
    ins.mod[0] = GL_COMP_BIT_ATI | GL_BIAS_BIT_ATI | GL_2X_BIT_ATI | GL_NEGATE_BIT_ATI;
    sh.code.push_back(ins);
    std::string g = translate_atifs(sh, targets);
    CHECK(g.find("(-((((1.0 - r1) - 0.5) * 2.0)))") != std::string::npos ||
          g.find("(-(((1.0 - r1) - 0.5) * 2.0))") != std::string::npos);
    CHECK(g.find("clamp(") != std::string::npos);
    CHECK(g.find("-8.0, 8.0") != std::string::npos);
    return true;
}

static bool test_alpha_default_rep_and_saturate() {
    Target targets[max_units] = {Target::tex2d};
    AtiShader sh;
    AtiInstruction ins{};
    ins.kind = AtiInstruction::ALPHA;
    ins.op = GL_MUL_ATI;
    ins.dst = GL_REG_0_ATI;
    ins.dst_mod = GL_2X_BIT_ATI | GL_SATURATE_BIT_ATI;
    ins.args = 2;
    ins.arg[0] = GL_REG_1_ATI;
    ins.rep[0] = GL_NONE;
    ins.arg[1] = GL_CON_0_ATI;
    ins.rep[1] = GL_RED;
    sh.code.push_back(ins);
    std::string g = translate_atifs(sh, targets);
    CHECK(g.find("r1.aaaa * u_ati_const[0].rrrr") != std::string::npos);
    CHECK(g.find("* 2.0") != std::string::npos);
    CHECK(g.find("0.0, 1.0") != std::string::npos);
    return true;
}

static bool test_partial_dst_mask_and_dot4_alpha() {
    Target targets[max_units] = {Target::tex2d};
    AtiShader sh;
    AtiInstruction ins{};
    ins.kind = AtiInstruction::COLOR;
    ins.op = GL_DOT4_ATI;
    ins.dst = GL_REG_0_ATI;
    ins.dst_mask = GL_RED_BIT_ATI | GL_BLUE_BIT_ATI;
    ins.dst_mod = GL_HALF_BIT_ATI;
    ins.args = 2;
    ins.arg[0] = GL_REG_1_ATI;
    ins.arg[1] = GL_REG_2_ATI;
    sh.code.push_back(ins);
    std::string g = translate_atifs(sh, targets);
    CHECK(g.find("r0.r = t.r;") != std::string::npos);
    CHECK(g.find("r0.b = t.b;") != std::string::npos);
    CHECK(g.find("r0.g = t.g;") == std::string::npos);
    CHECK(g.find("r0.rgb =") == std::string::npos);
    CHECK(g.find("r0.a = r0.r;") != std::string::npos);
    CHECK(g.find("* 0.5") != std::string::npos);
    CHECK(g.find("-8.0, 8.0") != std::string::npos);
    return true;
}

int main() {
    RUN_TEST(test_modifier_order_and_hw_clamp);
    RUN_TEST(test_alpha_default_rep_and_saturate);
    RUN_TEST(test_partial_dst_mask_and_dot4_alpha);
    std::printf("SUBTESTS: %d/%d passed\n", g_pass, g_total);
    return g_pass == g_total ? 0 : 1;
}
