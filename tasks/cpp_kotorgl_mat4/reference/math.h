// Small vector and matrix types for the renderer: column-major like GL (from kotor-gl).
#pragma once

#include <cmath>

namespace kgl::r {

struct Vec3 {
    float x = 0, y = 0, z = 0;
};

struct Vec4 {
    float x = 0, y = 0, z = 0, w = 0;
    float &operator[](int i) { return (&x)[i]; }
    float operator[](int i) const { return (&x)[i]; }
    bool operator==(const Vec4 &o) const { return x == o.x && y == o.y && z == o.z && w == o.w; }
    bool operator!=(const Vec4 &o) const { return !(*this == o); }
};

struct Mat4 {
    float m[16];  // column-major: m[col * 4 + row]

    static Mat4 identity() { return {{1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1}}; }

    float &at(int row, int col) { return m[col * 4 + row]; }
    float at(int row, int col) const { return m[col * 4 + row]; }

    Mat4 operator*(const Mat4 &b) const {
        Mat4 r{};
        for (int c = 0; c < 4; c++)
            for (int row = 0; row < 4; row++) {
                float s = 0;
                for (int k = 0; k < 4; k++)
                    s += at(row, k) * b.at(k, c);
                r.at(row, c) = s;
            }
        return r;
    }

    Vec4 operator*(const Vec4 &v) const {
        Vec4 r;
        for (int row = 0; row < 4; row++)
            r[row] = at(row, 0) * v.x + at(row, 1) * v.y + at(row, 2) * v.z + at(row, 3) * v.w;
        return r;
    }

    Mat4 transposed() const {
        Mat4 r;
        for (int row = 0; row < 4; row++)
            for (int c = 0; c < 4; c++)
                r.at(row, c) = at(c, row);
        return r;
    }

    Mat4 inverse() const {
        const float *a = m;
        float inv[16];
        inv[0] = a[5] * a[10] * a[15] - a[5] * a[11] * a[14] - a[9] * a[6] * a[15] + a[9] * a[7] * a[14] +
                 a[13] * a[6] * a[11] - a[13] * a[7] * a[10];
        inv[4] = -a[4] * a[10] * a[15] + a[4] * a[11] * a[14] + a[8] * a[6] * a[15] - a[8] * a[7] * a[14] -
                 a[12] * a[6] * a[11] + a[12] * a[7] * a[10];
        inv[8] = a[4] * a[9] * a[15] - a[4] * a[11] * a[13] - a[8] * a[5] * a[15] + a[8] * a[7] * a[13] +
                 a[12] * a[5] * a[11] - a[12] * a[7] * a[9];
        inv[12] = -a[4] * a[9] * a[14] + a[4] * a[10] * a[13] + a[8] * a[5] * a[14] - a[8] * a[6] * a[13] -
                  a[12] * a[5] * a[10] + a[12] * a[6] * a[9];
        inv[1] = -a[1] * a[10] * a[15] + a[1] * a[11] * a[14] + a[9] * a[2] * a[15] - a[9] * a[3] * a[14] -
                 a[13] * a[2] * a[11] + a[13] * a[3] * a[10];
        inv[5] = a[0] * a[10] * a[15] - a[0] * a[11] * a[14] - a[8] * a[2] * a[15] + a[8] * a[3] * a[14] +
                 a[12] * a[2] * a[11] - a[12] * a[3] * a[10];
        inv[9] = -a[0] * a[9] * a[15] + a[0] * a[11] * a[13] + a[8] * a[1] * a[15] - a[8] * a[3] * a[13] -
                 a[12] * a[1] * a[11] + a[12] * a[3] * a[9];
        inv[13] = a[0] * a[9] * a[14] - a[0] * a[10] * a[13] - a[8] * a[1] * a[14] + a[8] * a[2] * a[13] +
                  a[12] * a[1] * a[10] - a[12] * a[2] * a[9];
        inv[2] = a[1] * a[6] * a[15] - a[1] * a[7] * a[14] - a[5] * a[2] * a[15] + a[5] * a[3] * a[14] +
                 a[13] * a[2] * a[7] - a[13] * a[3] * a[6];
        inv[6] = -a[0] * a[6] * a[15] + a[0] * a[7] * a[14] + a[4] * a[2] * a[15] - a[4] * a[3] * a[14] -
                 a[12] * a[2] * a[7] + a[12] * a[3] * a[6];
        inv[10] = a[0] * a[5] * a[15] - a[0] * a[7] * a[13] - a[4] * a[1] * a[15] + a[4] * a[3] * a[13] +
                  a[12] * a[1] * a[7] - a[12] * a[3] * a[5];
        inv[14] = -a[0] * a[5] * a[14] + a[0] * a[6] * a[13] + a[4] * a[1] * a[14] - a[4] * a[2] * a[13] -
                  a[12] * a[1] * a[6] + a[12] * a[2] * a[5];
        inv[3] = -a[1] * a[6] * a[11] + a[1] * a[7] * a[10] + a[5] * a[2] * a[11] - a[5] * a[3] * a[10] -
                 a[9] * a[2] * a[7] + a[9] * a[3] * a[6];
        inv[7] = a[0] * a[6] * a[11] - a[0] * a[7] * a[10] - a[4] * a[2] * a[11] + a[4] * a[3] * a[10] +
                 a[8] * a[2] * a[7] - a[8] * a[3] * a[6];
        inv[11] = -a[0] * a[5] * a[11] + a[0] * a[7] * a[9] + a[4] * a[1] * a[11] - a[4] * a[3] * a[9] -
                  a[8] * a[1] * a[7] + a[8] * a[3] * a[5];
        inv[15] = a[0] * a[5] * a[10] - a[0] * a[6] * a[9] - a[4] * a[1] * a[10] + a[4] * a[2] * a[9] +
                  a[8] * a[1] * a[6] - a[8] * a[2] * a[5];
        float det = a[0] * inv[0] + a[1] * inv[4] + a[2] * inv[8] + a[3] * inv[12];
        if (std::fabs(det) < 1e-12f)
            return identity();
        Mat4 r;
        for (int i = 0; i < 16; i++)
            r.m[i] = inv[i] / det;
        return r;
    }

    static Mat4 translation(float x, float y, float z) {
        Mat4 r = identity();
        r.m[12] = x, r.m[13] = y, r.m[14] = z;
        return r;
    }

    static Mat4 scaling(float x, float y, float z) {
        Mat4 r = identity();
        r.m[0] = x, r.m[5] = y, r.m[10] = z;
        return r;
    }

    static Mat4 rotation(float degrees, float x, float y, float z) {
        float len = std::sqrt(x * x + y * y + z * z);
        if (len == 0)
            return identity();
        x /= len, y /= len, z /= len;
        float a = degrees * 3.14159265358979f / 180.0f, c = std::cos(a), s = std::sin(a), ic = 1.0f - c;
        return {{x * x * ic + c, y * x * ic + z * s, x * z * ic - y * s, 0,
                 x * y * ic - z * s, y * y * ic + c, y * z * ic + x * s, 0,
                 x * z * ic + y * s, y * z * ic - x * s, z * z * ic + c, 0,
                 0, 0, 0, 1}};
    }

    static Mat4 look_at(Vec3 eye, Vec3 center, Vec3 up) {
        float fx = center.x - eye.x;
        float fy = center.y - eye.y;
        float fz = center.z - eye.z;
        float flen = std::sqrt(fx * fx + fy * fy + fz * fz);
        if (flen == 0.0f)
            return identity();
        fx /= flen; fy /= flen; fz /= flen;

        // s = normalize(cross(f, up))
        float sx = fy * up.z - fz * up.y;
        float sy = fz * up.x - fx * up.z;
        float sz = fx * up.y - fy * up.x;
        float slen = std::sqrt(sx * sx + sy * sy + sz * sz);
        if (slen == 0.0f)
            return identity();
        sx /= slen; sy /= slen; sz /= slen;

        // u = cross(s, f)
        float ux = sy * fz - sz * fy;
        float uy = sz * fx - sx * fz;
        float uz = sx * fy - sy * fx;

        Mat4 r = identity();
        r.at(0, 0) = sx;  r.at(0, 1) = sy;  r.at(0, 2) = sz;  r.at(0, 3) = -(sx * eye.x + sy * eye.y + sz * eye.z);
        r.at(1, 0) = ux;  r.at(1, 1) = uy;  r.at(1, 2) = uz;  r.at(1, 3) = -(ux * eye.x + uy * eye.y + uz * eye.z);
        r.at(2, 0) = -fx; r.at(2, 1) = -fy; r.at(2, 2) = -fz; r.at(2, 3) = (fx * eye.x + fy * eye.y + fz * eye.z);
        return r;
    }
};

}  // namespace kgl::r
