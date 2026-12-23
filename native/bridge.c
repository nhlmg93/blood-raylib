#include "raylib.h"
// Blood has no C ellipsis. Treat the entire input as data (including %).
void br_TraceLog(int level, const char *text) { TraceLog(level, "%s", text); }
const char *br_TextFormat(const char *text) { return TextFormat("%s", text); }
