#include "math.h"
#include <cassert>
#include <cmath>
#include <cstdio>

static bool nearf(float a, float b, float eps = 1e-4f) { return std::fabs(a - b) <= eps; }

int main() {
    using namespace kgl::r;
    Mat4 t = Mat4::translation(3.0f, 4.0f, 5.0f);
    Vec4 p = t * Vec4{1.0f, 2.0f, 3.0f, 1.0f};
    assert(nearf(p.x, 4.0f) && nearf(p.y, 6.0f) && nearf(p.z, 8.0f));
    std::printf("public tests ok\n");
    return 0;
}
