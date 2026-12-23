// Compile with -DEXAMPLE='"category/name.c"' and the appropriate switches.
#include "raylib.h"
#include <stdlib.h>
static int frame;
static void key(unsigned type, int code) {
    PlayAutomationEvent((AutomationEvent){0, type, {code}});
}
static bool done(void) {
#ifdef KEYS
    if (frame == 0) key(2, KEY_RIGHT);
    if (frame == 4) key(2, KEY_UP);
    if (frame == 8) key(1, KEY_RIGHT);
    if (frame == 11) key(1, KEY_UP);
#endif
#ifdef AUDIO
    if (frame == 0) {
        if (!IsAudioDeviceReady()) abort();
        SetMasterVolume(0);
        key(2, KEY_SPACE);
        key(2, KEY_ENTER);
    }
#endif
    return frame >= COUNT;
}
static void finish(void) {
    if (++frame == COUNT) {
        BeginScissorMode(0, 0, 800, 450);
        EndScissorMode();
        TakeScreenshot("reference.png");
    }
    EndDrawing();
}
#define WindowShouldClose() done()
#define EndDrawing() finish()
#define DrawFPS(x,y) ((void)0)
#ifdef AUDIO
#define BeginDrawing() do { key(1, KEY_SPACE); key(1, KEY_ENTER); BeginDrawing(); } while (0)
#define PlaySound(s) do { PlaySound(s); if (!IsSoundPlaying(s)) abort(); } while (0)
#endif
#include EXAMPLE
