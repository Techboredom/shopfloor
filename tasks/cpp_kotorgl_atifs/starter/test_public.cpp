#include "atifs.h"
#include <cassert>
#include <cstdio>

int main() {
    using namespace kgl::r;
    Target targets[max_units] = {Target::tex2d};
    AtiShader sh;
    AtiInstruction sample{};
    sample.kind = AtiInstruction::SAMPLE;
    sample.dst = GL_REG_0_ATI;
    sample.interp = GL_TEXTURE0;
    sh.code.push_back(sample);

    std::string glsl = translate_atifs(sh, targets);
    assert(glsl.find("texture(s0") != std::string::npos);
    std::printf("public tests ok\n");
    return 0;
}
