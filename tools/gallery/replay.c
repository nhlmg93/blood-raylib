// Test-only entry points for both languages. Rename these symbols throughout
// the static archive with objcopy --redefine-sym X=real_X before linking.
// WRAP: InitWindow WindowShouldClose EndDrawing GetTime GetFrameTime GetFPS DrawFPS WaitTime GetMousePosition GetMouseX GetMouseY GetMouseDelta GetMouseWheelMove GetMouseWheelMoveV InitAudioDevice SetMasterVolume GetMusicTimePlayed glfwWindowShouldClose glfwSwapBuffers UpdateCamera UpdateCameraPro GetCameraForward GetCameraUp GetCameraRight CameraMoveForward CameraMoveUp CameraMoveRight CameraMoveToTarget CameraYaw CameraPitch CameraRoll GetCameraViewMatrix GetCameraProjectionMatrix
#include "raylib.h"
#include "rlgl.h"
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
// Two clock examples read libc calendar time instead of the game clock.
time_t time(time_t *out) { const time_t now = 1700000000; if (out) *out = now; return now; }
#include <stdio.h>
#include <stdlib.h>

// Frame count is also read by examples calling GetTime from an audio thread.
static _Atomic int presented;
static int capture_frame = 3;
static bool click;

static void capture(int width, int height)
{
    // rlReadScreenPixels uses a signed int byte count internally.
    if (width <= 0 || height <= 0 || width > INT32_MAX/4/height) {
        fprintf(stderr, "replay: invalid framebuffer %dx%d\n", width, height);
        exit(EXIT_FAILURE);
    }
    rlDrawRenderBatchActive();
    unsigned char *pixels = rlReadScreenPixels(width, height);
    const int32_t dimensions[] = { width, height };
    const size_t count = (size_t)width*height;
    FILE *out = fopen("frame.rgba", "wb");
    if (!pixels || !out || fwrite(dimensions, sizeof dimensions, 1, out) != 1 ||
        fwrite(pixels, 4, count, out) != count || fclose(out) != 0) {
        fprintf(stderr, "replay: failed to save frame.rgba\n");
        exit(EXIT_FAILURE);
    }
    free(pixels); // default desktop rlgl uses calloc/free
}

// The standalone example provides its own rlgl implementation. Its C build
// defines REPLAY_GLFW_ONLY to avoid pulling a second one in via rcore.o.
typedef struct GLFWwindow GLFWwindow;
extern void glfwGetFramebufferSize(GLFWwindow *, int *, int *);
extern void real_glfwSwapBuffers(GLFWwindow *);

int glfwWindowShouldClose(GLFWwindow *window)
{
    (void)window;
    return presented >= capture_frame;
}

void glfwSwapBuffers(GLFWwindow *window)
{
    if (presented == capture_frame - 1) {
        int w = 0, h = 0;
        glfwGetFramebufferSize(window, &w, &h);
        capture(w, h);
    }
    // Raylib's own calls resolve to real_glfwSwapBuffers, so count only
    // direct GLFW calls here, never a second time inside real_EndDrawing.
    real_glfwSwapBuffers(window);
    if (++presented > capture_frame + 1) exit(EXIT_SUCCESS);
}

#ifndef REPLAY_GLFW_ONLY
// Compiling the same upstream camera implementation here routes its internal
// frame time and mouse calls through the replay clock. Inside rcore.o these
// would instead bind to real_GetFrameTime and rotate at wall-clock speed.
#define RCAMERA_IMPLEMENTATION
#include "rcamera.h"

extern void real_InitWindow(int, int, const char *);
extern void real_EndDrawing(void);
extern void real_InitAudioDevice(void);
extern void real_SetMasterVolume(float);
static bool replay_right;

void InitWindow(int width, int height, const char *title)
{
    real_InitWindow(width, height, title);
    if (!IsWindowReady()) exit(EXIT_FAILURE);
    presented = 0;
    const char *name = getenv("REPLAY_DEMO");
    if (name && !strcmp(name,"shapes_logo_raylib_anim")) capture_frame = 18;
    click = name && (!strcmp(name,"textures_sprite_explosion") || !strcmp(name,"shaders_rlgl_compute"));
    // InitWindow normally seeds with wall time. Seed both rand and rprand.
    srand(12345);
    SetRandomSeed(12345);
    SetMousePosition(GetScreenWidth()/2, GetScreenHeight()/2);
    const char *option = getenv("REPLAY_RIGHT");
    replay_right = option && option[0] == '1' && !option[1];
}

bool WindowShouldClose(void) { return presented >= capture_frame; }

void EndDrawing(void)
{
    if (presented == capture_frame - 1) capture(GetRenderWidth(), GetRenderHeight());
    real_EndDrawing();
    int frame = ++presented;
    // Pinned rcore.c AutomationEventType: 2 = key down, 1 = key up. Input
    // replay is opt-in; otherwise leave all keys alone during the recording.
    if (click && frame <= 2) {
        PlayAutomationEvent((AutomationEvent){ .type = frame == 1 ? 6 : 5, .params = { MOUSE_BUTTON_LEFT } });
    }
    if (replay_right && frame <= 2) {
        PlayAutomationEvent((AutomationEvent){ .type = frame == 1 ? 2 : 1, .params = { KEY_RIGHT } });
    }
    // core_window_should_close needs one more iteration to confirm with Y.
    if (frame == capture_frame) PlayAutomationEvent((AutomationEvent){ .type = 2, .params = { KEY_Y } });
    if (frame > capture_frame + 1) exit(EXIT_SUCCESS); // loop ignores close requests
}

double GetTime(void) { return presented/60.0; }
float GetFrameTime(void) { return 1.0f/60.0f; }
int GetFPS(void) { return 60; }
void DrawFPS(int x, int y) { (void)x; (void)y; }
void WaitTime(double seconds) { (void)seconds; }
int GetMouseX(void) { return GetScreenWidth()/2; }
int GetMouseY(void) { return GetScreenHeight()/2; }
Vector2 GetMousePosition(void) { return (Vector2){ GetMouseX(), GetMouseY() }; }
Vector2 GetMouseDelta(void) { return (Vector2){ 0 }; }
float GetMouseWheelMove(void) { return 0; }
Vector2 GetMouseWheelMoveV(void) { return (Vector2){ 0 }; }
void InitAudioDevice(void)
{
    real_InitAudioDevice();
    if (IsAudioDeviceReady()) real_SetMasterVolume(0);
}
void SetMasterVolume(float volume) { (void)volume; }
float GetMusicTimePlayed(Music music) { (void)music; return (float)GetTime(); }
#endif
