#include "raylib.h"
// Blood has no C ellipsis. Treat the entire input as data (including %).
void br_TraceLog(int level, const char *text) { TraceLog(level, "%s", text); }
const char *br_TextFormat(const char *text) { return TextFormat("%s", text); }

// C long is 32-bit on Win64, 64-bit on macOS/Linux. Preserve its sign.
#include <stdint.h>
int64_t br_GetFileModTime(const char *name) { return (int64_t)GetFileModTime(name); }
