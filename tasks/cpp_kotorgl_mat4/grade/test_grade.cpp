#include "math.h"
#include <cmath>
#include <cstdio>

static bool nearf(float a, float b, float eps = 1e-4f) { return std::fabs(a - b) <= eps; }

static int g_pass = 0, g_total = 0;
#define CHECK(cond) do { if (!(cond)) { std::printf("  FAIL: %s (line %d)\n", #cond, __LINE__); return false; } } while (0)
#define RUN_TEST(fn) do { g_total++; if (fn()) { g_pass++; std::printf("PASS %s\n", #fn); } else { std::printf("FAIL %s\n", #fn); } } while (0)

using namespace kgl::r;

static bool test_matmul_order() {
    Mat4 T = Mat4::translation(10.0f, 20.0f, 30.0f);
    Mat4 S = Mat4::scaling(2.0f, 3.0f, 4.0f);
    Mat4 TS = T * S;
    Vec4 p = TS * Vec4{1.0f, 2.0f, 3.0f, 1.0f};
    CHECK(nearf(p.x, 12.0f));
    CHECK(nearf(p.y, 26.0f));
    CHECK(nearf(p.z, 42.0f));
    CHECK(nearf(p.w, 1.0f));
    return true;
}

static bool test_rotation_right_handed() {
    Mat4 Rz = Mat4::rotation(90.0f, 0.0f, 0.0f, 2.0f);
    Vec4 vx = Rz * Vec4{1.0f, 0.0f, 0.0f, 1.0f};
    CHECK(nearf(vx.x, 0.0f) && nearf(vx.y, 1.0f) && nearf(vx.z, 0.0f));
    Mat4 Rx = Mat4::rotation(90.0f, 1.0f, 0.0f, 0.0f);
    Vec4 vy = Rx * Vec4{0.0f, 1.0f, 0.0f, 1.0f};
    CHECK(nearf(vy.x, 0.0f) && nearf(vy.y, 0.0f) && nearf(vy.z, 1.0f));
    return true;
}

static bool test_inverse_and_near_singular() {
    Mat4 T = Mat4::translation(10.0f, 20.0f, 30.0f);
    Mat4 Rz = Mat4::rotation(90.0f, 0.0f, 0.0f, 1.0f);
    Mat4 S = Mat4::scaling(2.0f, 3.0f, 4.0f);
    Mat4 M = T * Rz * S;
    Mat4 I = M * M.inverse();
    for (int r = 0; r < 4; r++)
        for (int c = 0; c < 4; c++)
            CHECK(nearf(I.at(r, c), r == c ? 1.0f : 0.0f, 1e-3f));

    Mat4 near_sing = Mat4::scaling(1e-5f, 1e-5f, 1e-5f);
    Mat4 inv_ns = near_sing.inverse();
    for (int i = 0; i < 16; i++)
        CHECK(nearf(inv_ns.m[i], Mat4::identity().m[i]));
    return true;
}

static bool test_look_at_standard() {
    Mat4 V = Mat4::look_at({0, 0, 5}, {0, 0, 0}, {0, 1, 0});
    Vec4 eye_v = V * Vec4{0, 0, 5, 1};
    Vec4 ctr_v = V * Vec4{0, 0, 0, 1};
    Vec4 right_v = V * Vec4{1, 0, 5, 1};
    CHECK(nearf(eye_v.x, 0) && nearf(eye_v.y, 0) && nearf(eye_v.z, 0));
    CHECK(nearf(ctr_v.x, 0) && nearf(ctr_v.y, 0) && nearf(ctr_v.z, -5.0f));
    CHECK(nearf(right_v.x, 1.0f) && nearf(right_v.y, 0) && nearf(right_v.z, 0));

    Mat4 V2 = Mat4::look_at({3, 4, 5}, {3, 4, 0}, {0, 1, 0});
    Vec4 ctr2 = V2 * Vec4{3, 4, 0, 1};
    CHECK(nearf(ctr2.x, 0) && nearf(ctr2.y, 0) && nearf(ctr2.z, -5.0f));
    return true;
}

static bool test_look_at_degenerate() {
    Mat4 Vdeg = Mat4::look_at({1, 2, 3}, {1, 2, 3}, {0, 1, 0});
    for (int i = 0; i < 16; i++)
        CHECK(nearf(Vdeg.m[i], Mat4::identity().m[i]));
    return true;
}

int main() {
    RUN_TEST(test_matmul_order);
    RUN_TEST(test_rotation_right_handed);
    RUN_TEST(test_inverse_and_near_singular);
    RUN_TEST(test_look_at_standard);
    RUN_TEST(test_look_at_degenerate);
    std::printf("SUBTESTS: %d/%d passed\n", g_pass, g_total);
    return g_pass == g_total ? 0 : 1;
}
