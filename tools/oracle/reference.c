// Keep the oracle boundary scalar-only: no generated wrappers or aggregate ABI.
#include "../../native/raylib.h"
#include "../../native/raymath.h"
#include <stdint.h>
#include <string.h>

float br_length(float x, float y) {
    return Vector2Length((Vector2){x, y});
}

float br_transform(float x, float y, float z, float a, float b, float c, int axis) {
    Vector3 v = {x, y, z}, angles = {a, b, c};
    Vector3 out = Vector3Transform(Vector3CrossProduct(v, angles), MatrixRotateXYZ(angles));
    return axis == 0 ? out.x : axis == 1 ? out.y : out.z;
}

float br_overlap(float x, float y, float w, float h, int field) {
    Rectangle a = {x, y, w, h}, b = {-3, -2, 8, 6};
    if (field == 0) return CheckCollisionRecs(a, b) ? 1 : 0;
    Rectangle r = GetCollisionRec(a, b);
    return field == 1 ? r.x : field == 2 ? r.y : field == 3 ? r.width : r.height;
}

int br_blend(unsigned dst, unsigned src, unsigned tint) {
    return ColorToInt(ColorAlphaBlend(GetColor(dst), GetColor(src), GetColor(tint)));
}

uint64_t br_pixels(int w, int h, int angle, unsigned a, unsigned b, int channel) {
    Image image = GenImageGradientLinear(w, h, angle, GetColor(a), GetColor(b));
    Image crop = ImageFromImage(image, (Rectangle){1, 1, w - 2, h - 2});
    Image plane = ImageFromChannel(crop, channel);
    uint64_t hash = 0;
    for (int y = 0; y < plane.height; y++) {
        for (int x = 0; x < plane.width; x++) {
            Color p = GetImageColor(plane, x, y);
            hash = (hash*257 + (uint32_t)ColorToInt(p)) % 4294967291ULL;
        }
    }
    UnloadImage(plane);
    UnloadImage(crop);
    UnloadImage(image);
    return hash;
}

// Only the native test executable defines this static-lifetime Blood callback.
extern bool br_save(const char *, const char *) __attribute__((weak));
SaveFileTextCallback br_callback(void) { return br_save; }
const char *br_null_device(void) {
#ifdef _WIN32
    return "NUL";
#else
    return "/dev/null";
#endif
}
bool br_check(const char *path, const char *text) {
    return !strcmp(path, br_null_device()) && !strcmp(text, "yes");
}
