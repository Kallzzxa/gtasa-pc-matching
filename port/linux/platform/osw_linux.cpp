// win/osw.cpp for Linux: the game's platform layer (skeleton/platform.h's ps* functions, osw.h's and win.h's), its
// entry point and its main loop, on the port's window layer (platform.h: SDL2, or headless).
//
// It follows osw.cpp's logic where that is the game's: WinMain's state machine (start-up splashes, the two movies,
// the front end, the game), psSelectDevice's choice of a video mode, MainWndProc's handling of focus, keys and the
// mouse, gtaTranslateShiftKey, InitUserDirectories' folders and CGamma. What is Windows' only has no counterpart: the
// single-instance event, sticky keys, the multi-monitor dialog, the CPU, OS, DirectX and memory checks, the code
// checksum, the DVD drive search, and DirectShow (movies go to platform.h's PortMovie*). DirectInput's mouse and pads
// are the window layer's mouse and, for now, no pads (phase 4 puts SDL's game controllers behind CapturePad).
#include "platform.h"

#include <windows.h>
#include <d3d9.h>
#include <prerelease/dinput.h>

#include <rwcore.h>
#include <rwplcore.h>

#ifndef __EMSCRIPTEN__
#include <execinfo.h>
#endif
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "Core/Camera.h"
#include "win/GameState.h"
#include "win/osw.h"
#include "win/win.h"
#include "skeleton/skeleton.h"
#include "skeleton/platform.h"
#include "Core/controllerconfig.h"
#include "Core/Pad.h"
#include "Core/Main.h"
#include "FrontEnd/Frontend.h"
#include "FrontEnd/loadingscreen.h"
#include "RwStuff/MemoryMgr.h"
#include "RwStuff/setup.h"
#include "SaveLoad/pcsave.h"
#include "Text/text.h"
#include "Core/FileMgr.h"
#include "Core/Game.h"
#include "Core/Timer.h"
#include "Control/cheat.h"
#include "Control/replay.h"
#include "Audio/AudioEngine.h"
#include "Renderer/PostEffects.h"

// ---- osw.cpp's globals that other units read (osw.h, win.h) ----

extern "C" {
char **arrayOfVideomode;
D3DGAMMARAMP gammaTable;
D3DGAMMARAMP savedGamma;
}
RwBool dontCreateVideoPlayer;
bool8 bGammaSaved;
int32 PC_Scratch[4096];
uint32 gGameState;
psGlobalType PsGlobal;
RwUInt32 dwTotalVideoMemory = 256u << 20;  // what GetVideoModeStringArray_ weighs a mode against
RwBool bWindowActive;
RwBool bRWInitialised;
RwBool videoModeNotSelected = TRUE;
RwBool ForegroundApp = TRUE;
static RwBool windowMinimised;
static RwInt32 GcurSelVM = -1;
static RwInt32 nVideoModeListSubSystem = -1;
RwMemoryFunctions memFuncs = {CMemoryMgr::Malloc, CMemoryMgr::Free, CMemoryMgr::Realloc, CMemoryMgr::Calloc};
CGamma gamma;
CJoySticks AllValidWinJoys;

// ---- DirectInput's mouse, on the window layer's ----

namespace {

struct PortMouseDevice : IDirectInputDevice8
{
    HRESULT STDMETHODCALLTYPE GetCapabilities(LPDIDEVCAPS caps)
    {
        // a wheel mouse with five buttons, as a Windows one reports itself
        caps->dwAxes = 3;
        caps->dwButtons = 5;
        caps->dwPOVs = 0;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GetDeviceState(DWORD size, LPVOID data)
    {
        PortMouseState mouse;
        PortWindowGetMouseState(&mouse);
        DIMOUSESTATE2 state;
        memset(&state, 0, sizeof(state));
        state.lX = mouse.dx;
        state.lY = mouse.dy;
        state.lZ = mouse.wheel;
        memcpy(state.rgbButtons, mouse.buttons, sizeof(state.rgbButtons));
        memcpy(data, &state, size < sizeof(state) ? size : sizeof(state));
        return S_OK;
    }
};

PortMouseDevice mouseDevice;

}  // namespace

CGamma::CGamma() {}
CGamma::~CGamma() {}

void CGamma::init()
{
    // osw.cpp asks the device whether it takes a gamma ramp: the port's renderer has none yet (phase 2)
    m_field0 = 0;
    m_field4 = 0.0f;
    m_field8 = -1.0f;
    m_fieldc = 0.0f;
}

void CGamma::setGamma(float fGamma, bool bApply)
{
    m_fieldc = fGamma;
    if (!m_field0 || (!bApply && m_field8 == fGamma))
        return;
    m_field8 = fGamma;
}

void CJoySticks::ClearJoyInfo(int JoyNumber)
{
    JoyStickNum[JoyNumber].wDeviceID = 0;
    JoyStickNum[JoyNumber].bJoyAttachedToPort = false;
    JoyStickNum[JoyNumber].bZAxisPresent = false;
    JoyStickNum[JoyNumber].bZRotPresent = false;
}

CJoySticks::CJoySticks()
{
    for (int JoyNumber = 0; JoyNumber < 2; JoyNumber++)
        ClearJoyInfo(JoyNumber);
}

// ---- the user's folders: "GTA San Andreas User Files" is the port's user folder (paths.cpp) ----

char *InitUserDirectories()
{
    static char gUserFilesDir[256];
    static char gGalleryDir[256];
    static char gUserTracksDir[256];
    snprintf(gUserFilesDir, sizeof(gUserFilesDir), "%s", PortGameUserDirectory());
    snprintf(gGalleryDir, sizeof(gGalleryDir), "%s/Gallery", gUserFilesDir);
    snprintf(gUserTracksDir, sizeof(gUserTracksDir), "%s/User Tracks", gUserFilesDir);
    mkdir(gGalleryDir, 0755);
    mkdir(gUserTracksDir, 0755);
    return gUserFilesDir;
}

// osw.cpp's registry helpers, on settings.ini's [GTA:San Andreas] (nothing in the game calls them today)
LONG ReadRegistryValue(const char *name, void *data, DWORD *type, DWORD size)
{
    if (!PortSettingsGetString("GTA:San Andreas", name, (char *)data, size))
        return -1;
    if (type)
        *type = 1;  // REG_SZ
    return 0;
}

LONG WriteRegistryString(const char *name, const char *value)
{
    PortSettingsSetString("GTA:San Andreas", name, value);
    return 0;
}

LONG WriteRegistryDword(const char *name, DWORD value)
{
    PortSettingsSetInt("GTA:San Andreas", name, (int)value);
    return 0;
}

// ---- skeleton/platform.h ----

void psWindowSetText(const RwChar *text) { PortWindowSetTitle(text); }
void psErrorMessage(const RwChar *message) { PortWindowMessageBox(true, RsGlobal.appName, message); }
void psWarningMessage(const RwChar *message) { PortWindowMessageBox(false, RsGlobal.appName, message); }

RwBool psCameraBeginUpdate(RwCamera *pCamera)
{
    if (!RwCameraBeginUpdate(Scene.camera)) {
        RsEventHandler(rsACTIVATE, (void *)FALSE);
        return FALSE;
    }
    return TRUE;
}

void psCameraShowRaster(RwCamera *camera)
{
    if (FrontEndMenuManager.m_PrefsFrameLimiter || CLoadingScreen::IsActive())
        RwCameraShowRaster(camera, PSGLOBAL(m_field0), rwRASTERFLIPWAITVSYNC);
    else
        RwCameraShowRaster(camera, PSGLOBAL(m_field0), 0);
}

RwUInt32 psTimer() { return GetTickCount(); }

RwImage *psGrabScreen(RwCamera *camera)
{
    (void)camera;  // the renderer's back buffer, once it has one (phase 2)
    return NULL;
}

void psMouseSetVisibility(RwBool visible) { PortWindowShowCursor(visible != FALSE); }

void psMouseSetPos(RwV2d *pos)
{
    PortWindowWarpMouse((int)pos->x, (int)pos->y);
    PSGLOBAL(lastMousePos).x = (RwReal)(LONG)pos->x;
    PSGLOBAL(lastMousePos).y = (RwReal)(LONG)pos->y;
}

RwChar *psPathnameCreate(const RwChar *srcBuffer)
{
    // the game's paths keep Windows' separator: the file calls resolve it (win32.cpp)
    RwChar *dstBuffer = (RwChar *)CMemoryMgr::Malloc(rwstrlen(srcBuffer) + 1, 0);
    if (dstBuffer) {
        RwChar *charToConvert;
        rwstrcpy(dstBuffer, srcBuffer);
        while ((charToConvert = rwstrchr(dstBuffer, '/')))
            *charToConvert = '\\';
    }
    return dstBuffer;
}

void psPathnameDestroy(RwChar *buffer)
{
    if (buffer)
        RwFree(buffer);
}

RwChar psPathGetSeparator() { return '\\'; }
RwMemoryFunctions *psGetMemoryFunctions() { return &memFuncs; }
RwBool psInstallFileSystem() { return TRUE; }
RwBool psNativeTextureSupport() { return RwD3D9DeviceSupportsDXTTexture(); }
void psTerminate() {}
RwBool psAlwaysOnTop(RwBool) { return TRUE; }

// InitialiseLanguage: the locale's language where Windows' gives the user's and the keyboard layout's
static void InitialiseLanguage()
{
    const char *names[] = {getenv("LC_ALL"), getenv("LC_MESSAGES"), getenv("LANG")};
    const char *locale = "";
    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
        if (names[i] && *names[i]) {
            locale = names[i];
            break;
        }
    }
    LANGUAGE keyboard = LANGUAGE_ENGLISH;
    if (!strncmp(locale, "fr", 2))
        keyboard = LANGUAGE_FRENCH;
    else if (!strncmp(locale, "de", 2))
        keyboard = LANGUAGE_GERMAN;
    else if (!strncmp(locale, "it", 2))
        keyboard = LANGUAGE_ITALIAN;
    else if (!strncmp(locale, "es", 2))
        keyboard = LANGUAGE_SPANISH;
    // Windows' LANG_ codes, which the movies' choice reads (LANG_FRENCH 0x0c, LANG_GERMAN 0x07, else LANG_ENGLISH 9)
    FrontEndMenuManager.OS_Language = keyboard == LANGUAGE_FRENCH ? 0x0c : keyboard == LANGUAGE_GERMAN ? 0x07 : 0x09;
    FrontEndMenuManager.m_PrefsKeyboardLanguage = keyboard;
    FrontEndMenuManager.m_PrefsLanguage = keyboard == LANGUAGE_SPANISH ? LANGUAGE_SPANISH : LANGUAGE_ENGLISH;
    TheText.Unload(false);
    TheText.Load(false);
}

RwBool psInitialize()
{
    PsGlobal.lastMousePos.y = 0.0f;
    PsGlobal.lastMousePos.x = 0.0f;
    PsGlobal.fullScreen = FALSE;
    PsGlobal.m_field18 = NULL;
    PsGlobal.m_field1c = NULL;
    PsGlobal.m_field20 = NULL;
    PsGlobal.m_field24 = NULL;
    RsGlobal.ps = &PsGlobal;

    CFileMgr::Initialise();
    C_PcSave::SetSaveDirectory(InitUserDirectories());
    InitialiseLanguage();

    gGameState = GS_START_UP;

    FrontEndMenuManager.LoadSettings();
    TheText.Unload(false);
    return TRUE;
}

// ---- video modes ----

RwInt32 j__RwEngineGetNumVideoModes() { return RwEngineGetNumVideoModes(); }

static RwBool FreeVideoModeList()
{
    RwInt32 numModes = RwEngineGetNumVideoModes();
    if (arrayOfVideomode) {
        for (RwInt32 i = 0; i < numModes; i++)
            RwFree(arrayOfVideomode[i]);
        RwFree(arrayOfVideomode);
        arrayOfVideomode = NULL;
    }
    return TRUE;
}

extern "C" char **GetVideoModeStringArray_()
{
    RwVideoMode vm;
    if (arrayOfVideomode) {
        if (nVideoModeListSubSystem == RwEngineGetCurrentSubSystem())
            return arrayOfVideomode;
        FreeVideoModeList();
    }
    nVideoModeListSubSystem = RwEngineGetCurrentSubSystem();
    RwInt32 numModes = RwEngineGetNumVideoModes();
    arrayOfVideomode = (char **)CMemoryMgr::Calloc(numModes, sizeof(char *), 0);
    for (RwInt32 i = 0; i < numModes; i++) {
        RwEngineGetVideoModeInfo(&vm, i);
        // PC lists 4:3, 5:4 and 16:10 modes only; the port lists every full-screen mode of 640x480 and up
        if ((vm.flags & rwVIDEOMODEEXCLUSIVE) && vm.width >= 640 && vm.height >= 480) {
            char *text = (char *)CMemoryMgr::Calloc(100, 1, 0);
            arrayOfVideomode[i] = text;
            rwsprintf(text, "%lu X %lu X %lu", (unsigned long)vm.width, (unsigned long)vm.height,
                      (unsigned long)vm.depth);
        } else
            arrayOfVideomode[i] = NULL;
    }
    return arrayOfVideomode;
}

extern "C" void CSettings__SetCurrentVideoMode(RwInt32 Mode)
{
    RwD3D9ChangeVideoMode(Mode);
    CPostEffects::SetupBackBufferVertex();
    RsGlobal.screenWidth = RwRasterGetWidth(RwCameraGetRaster(Scene.camera));
    RsGlobal.screenHeight = RwRasterGetHeight(RwCameraGetRaster(Scene.camera));
}

RwUInt8 isCurrentModeFullscreen()
{
    RwVideoMode vm;
    RwEngineGetVideoModeInfo(&vm, GcurSelVM);
    return (vm.flags & rwVIDEOMODEEXCLUSIVE) != 0;
}

// osw.cpp's single-monitor path: the front end's resolution if it's a mode, else the first 800x600x32 one
RwBool psSelectDevice()
{
    RwVideoMode vm;
    if (!RwEngineGetNumSubSystems() || !RwEngineSetSubSystem(RwEngineGetCurrentSubSystem()))
        return FALSE;

    char **modes = GetVideoModeStringArray_();
    RwInt32 numModes = RwEngineGetNumVideoModes();
    if (FrontEndMenuManager.m_PrefsResolutionDisp > 0 && FrontEndMenuManager.m_PrefsResolutionDisp < numModes &&
        modes[FrontEndMenuManager.m_PrefsResolutionDisp]) {
        FrontEndMenuManager.m_PrefsResolution = FrontEndMenuManager.m_PrefsResolutionDisp;
        GcurSelVM = FrontEndMenuManager.m_PrefsResolutionDisp;
    } else {
        GcurSelVM = -1;
        for (RwInt32 i = 0; i < numModes && GcurSelVM < 0; i++) {
            RwEngineGetVideoModeInfo(&vm, i);
            if (vm.width == 800 && vm.height == 600 && vm.depth == 32 && (vm.flags & rwVIDEOMODEEXCLUSIVE))
                GcurSelVM = i;
        }
        if (GcurSelVM < 0) {
            PortWindowMessageBox(true, "GTA: San Andreas", "Cannot find 800x600x32 video mode");
            return FALSE;
        }
    }
    RwEngineGetVideoModeInfo(&vm, GcurSelVM);
    FrontEndMenuManager.CurrentOption = 0;
    if (!RwEngineSetVideoMode(GcurSelVM))
        return FALSE;
    if (vm.flags & rwVIDEOMODEEXCLUSIVE) {
        RsGlobal.screenWidth = vm.width;
        RsGlobal.screenHeight = vm.height;
        PSGLOBAL(fullScreen) = TRUE;
    }
    RwD3D9EngineSetMultiSamplingLevels(FrontEndMenuManager.m_PrefsAntiAliasing);
    return TRUE;
}

// ---- focus, input ----

bool IsForeground() { return ForegroundApp != FALSE; }
bool isForegroundWindow() { return ForegroundApp != FALSE; }

long DInput_InitMouseDevice(bool exclusive)
{
    (void)exclusive;
    PSGLOBAL(m_field1c) = &mouseDevice;
    return S_OK;
}

long DInput8_GetMouseState(struct _DIMOUSESTATE2 *state)
{
    if (!PSGLOBAL(m_field1c))
        return 1;
    return mouseDevice.GetDeviceState(sizeof(DIMOUSESTATE2), state);
}

void DIReleaseMouse() { PSGLOBAL(m_field1c) = NULL; }

// No pads yet: phase 4 gives SDL's game controllers as DIJOYSTATE2s here (ControlsManager's m_NewJoyState)
int CapturePad(unsigned int padID)
{
    (void)padID;
    return 0;
}

char *getDvdGamePath() { return NULL; }

extern "C" void gtaTranslateShiftKey(RsKeyCodes *ck, int down)
{
    (void)down;
    *ck = PortWindowIsShiftDown(false) ? rsLSHIFT : rsNULL;
    if (*ck != rsNULL)
        RsKeyboardEventHandler(rsKEYDOWN, ck);
    *ck = PortWindowIsShiftDown(true) ? rsRSHIFT : rsNULL;
    if (*ck != rsNULL)
        RsKeyboardEventHandler(rsKEYDOWN, ck);
    *ck = !PortWindowIsShiftDown(false) ? rsLSHIFT : rsNULL;
    if (*ck != rsNULL)
        RsKeyboardEventHandler(rsKEYUP, ck);
    *ck = !PortWindowIsShiftDown(true) ? rsRSHIFT : rsNULL;
    if (*ck != rsNULL)
        RsKeyboardEventHandler(rsKEYUP, ck);
}

// MainWndProc's cases, for the window layer's events
static void HandleEvent(const PortEvent &event)
{
    switch (event.type) {
    case PORT_EVENT_QUIT:
        RsGlobal.quit = TRUE;
        break;
    case PORT_EVENT_FOCUS:
        if (!event.down) {
            AudioEngine.PauseAllSounds();
            ForegroundApp = FALSE;
            RsEventHandler(rsACTIVATE, (void *)FALSE);
        } else {
            AudioEngine.ResumeAllSounds();
            RsEventHandler(rsACTIVATE, (void *)TRUE);
            CGame::InitAfterLostFocus();
            ForegroundApp = TRUE;
        }
        CPad::GetPad(0)->Clear(false, true);
        CPad::GetPad(1)->Clear(false, true);
        break;
    case PORT_EVENT_MINIMISED:
        windowMinimised = event.down;
        break;
    case PORT_EVENT_RESIZE:
        if (bRWInitialised && event.x > 0 && event.y > 0) {
            RwRect rect = {0, 0, event.x, event.y};
            RsEventHandler(rsCAMERASIZE, &rect);
        }
        break;
    case PORT_EVENT_KEY: {
        RsKeyCodes ck = (RsKeyCodes)event.key;
        if (ck != rsNULL)
            RsKeyboardEventHandler(event.down ? rsKEYDOWN : rsKEYUP, &ck);
        else
            gtaTranslateShiftKey(&ck, event.down);
        break;
    }
    case PORT_EVENT_MOUSE_MOVE:
        FrontEndMenuManager.WinMousePosX = event.x;
        FrontEndMenuManager.WinMousePosY = event.y;
        break;
    default:
        break;
    }
}

void MessageLoop()
{
    PortEvent event;
    while (PortWindowPollEvent(&event))
        HandleEvent(event);
}

// user32's cursor calls (windows.h's subset): the window's client area is the screen
extern "C" BOOL WINAPI ClientToScreen(HWND, LPPOINT) { return TRUE; }

extern "C" BOOL WINAPI SetCursorPos(int x, int y)
{
    PortWindowWarpMouse(x, y);
    return TRUE;
}

extern "C" int WINAPI ShowCursor(BOOL show)
{
    PortWindowShowCursor(show != FALSE);
    return show ? 0 : -1;
}

// ---- the entry point: osw.cpp's WinMain ----

// a movie state: plays until it ends or a key, button or click skips it (osw.cpp's GS_LOGO_MPEG and GS_INTRO_MPEG)
static bool MovieSkipped()
{
    CPad::UpdatePads();
    return dontCreateVideoPlayer || !PortMovieUpdate() || ControlsManager.GetJoyButtonJustDown() ||
           CPad::GetPad(0)->NewState.CheckForInput() || CPad::GetPad(0)->GetLeftMouseButtonJustDown() ||
           CPad::GetPad(0)->GetReturnJustDown() || CPad::GetPad(0)->GetKeyJustDown(' ') ||
           CPad::GetPad(0)->GetAltJustDown() || CPad::GetPad(0)->GetTabJustDown();
}

#ifndef __EMSCRIPTEN__
// A crash prints the game state and a backtrace to stderr (no Windows crash dialog to fall back on)
static void CrashHandler(int signal)
{
    void *frames[64];
    char text[64];
    int length = snprintf(text, sizeof(text), "signal %d in game state %u\n", signal, (unsigned)gGameState);
    if (write(2, text, length) < 0) {
    }
    backtrace_symbols_fd(frames, backtrace(frames, 64), 2);
    _exit(128 + signal);
}

// a hardened toolchain's stack protector names the function whose frame was overrun, which glibc's doesn't
extern "C" char __executable_start;
extern "C" void __stack_chk_fail(void)
{
    char text[128];
    int length = snprintf(text, sizeof(text), "stack overrun in the function at %p (base %p, game state %u)\n",
                          __builtin_return_address(0), (void *)&__executable_start, (unsigned)gGameState);
    if (write(2, text, length) < 0) {
    }
    _exit(134);
}
#endif

int main(int argc, char **argv)
{
    bool8 firstRun = true;
    RwV2d pos;
    uint32 lastState = ~0u;
    bool trace = getenv("GTASA_PORT_TRACE") != NULL;

    // the game's folder, before anything reads it (CFileMgr::Initialise takes the working directory)
    if (!PortSelectDataDirectory(&argc, argv))
        return 1;

#ifndef __EMSCRIPTEN__
    {
        // on a stack of its own, as a crash may be the stack's
        static char crashStack[65536];
        stack_t alternate;
        alternate.ss_sp = crashStack;
        alternate.ss_size = sizeof(crashStack);
        alternate.ss_flags = 0;
        sigaltstack(&alternate, NULL);
        struct sigaction action;
        memset(&action, 0, sizeof(action));
        action.sa_handler = CrashHandler;
        action.sa_flags = SA_ONSTACK | SA_RESETHAND;
        sigaction(SIGSEGV, &action, NULL);
        sigaction(SIGBUS, &action, NULL);
        sigaction(SIGFPE, &action, NULL);
        sigaction(SIGABRT, &action, NULL);
    }
#endif

    if (!PortWindowInitialise())
        return 1;

    if (RsEventHandler(rsINITIALIZE, NULL) == rsEVENTERROR)
        return 1;

    for (int i = 1; i < argc; i++)
        RsEventHandler(rsPREINITCOMMANDLINE, argv[i]);

    PSGLOBAL(m_field0) = PortWindowCreate(RsGlobal.appName, RsGlobal.screenWidth, RsGlobal.screenHeight, false);
    if (!PSGLOBAL(m_field0))
        return 1;

    ControlsManager.MakeControllerActionsBlank();
    ControlsManager.InitDefaultControlConfiguration();
    DInput_InitMouseDevice(false);
    ControlsManager.InitDefaultControlConfigMouse(MousePointerStateHelper.GetMouseSetUp(),
                                                  FrontEndMenuManager.m_ControlMethod == 0);

    if (!RsEventHandler(rsRWINITIALIZE, PSGLOBAL(m_field0))) {
        PortWindowDestroy();
        RsEventHandler(rsTERMINATE, NULL);
        return 1;
    }

    for (int i = 1; i < argc; i++)
        RsEventHandler(rsCOMMANDLINE, argv[i]);

    {
        RwRect rect = {0, 0, RsGlobal.screenWidth, RsGlobal.screenHeight};
        RsEventHandler(rsCAMERASIZE, &rect);
    }

    PortWindowShow();

    CFileMgr::SetDirMyDocuments();
    int file = CFileMgr::OpenFile("gta_sa.set", "rb");
    if (file) {
        if (!ControlsManager.LoadSettings(file))
            ControlsManager.ReinitControls();
        CFileMgr::CloseFile(file);
    }
    CFileMgr::SetDir("");

    while (true) {
        pos.x = RsGlobal.screenWidth * 0.5f;
        pos.y = RsGlobal.screenHeight * 0.5f;
        bRWInitialised = TRUE;
        RsMouseSetPos(&pos);
        gamma.init();

        while (!RsGlobal.quit && !FrontEndMenuManager.m_WantsToRestartGame) {
            MessageLoop();
            if (RsGlobal.quit)
                break;
            if (!ForegroundApp) {
                bWindowActive = FALSE;
                Sleep(100);
                continue;
            }

            if (trace && gGameState != lastState)
                fprintf(stderr, "game state %u\n", (unsigned)(lastState = gGameState));
            switch (gGameState) {
            case GS_START_UP:
                CLoadingScreen::LoadSplashes(true, false);
                CLoadingScreen::Init(true, true);
                CLoadingScreen::DoPCTitleFadeIn();
                CLoadingScreen::DoPCTitleFadeOut();
                CLoadingScreen::Shutdown(false);
                CLoadingScreen::LoadSplashes(true, true);
                CLoadingScreen::Init(true, true);
                CLoadingScreen::DoPCTitleFadeIn();
                CLoadingScreen::DoPCTitleFadeOut();
                CLoadingScreen::Shutdown(false);
                gGameState = GS_INIT_LOGO_MPEG;
                break;
            case GS_INIT_LOGO_MPEG:
                if (!dontCreateVideoPlayer)
                    PortMovieOpen("movies\\Logo.mpg");
                gGameState = GS_LOGO_MPEG;
                break;
            case GS_LOGO_MPEG:
            case GS_INTRO_MPEG:
                if (MovieSkipped())
                    gGameState++;
                break;
            case GS_INIT_INTRO_MPEG:
                PortMovieClose();
                if (FrontEndMenuManager.OS_Language == 0x0c || FrontEndMenuManager.OS_Language == 0x07)
                    PortMovieOpen("movies\\GTAtitlesGER.mpg");
                else
                    PortMovieOpen("movies\\GTAtitles.mpg");
                gGameState = GS_INTRO_MPEG;
                break;
            case GS_INIT_ONCE:
                PortMovieClose();
                CLoadingScreen::Init(true, false);
                CLoadingScreen::DoPCTitleFadeIn();
                if (!CGame::InitialiseEssentialsAfterRW())
                    RsGlobal.quit = TRUE;
                CGame::InitialiseCoreDataAfterRW();
                gGameState = GS_INIT_FRONTEND;
                break;
            case GS_INIT_FRONTEND:
                FrontEndMenuManager.m_field33 = true;
                FrontEndMenuManager.m_MainMenu = true;
                if (videoModeNotSelected) {
                    FrontEndMenuManager.m_PrefsResolution = GcurSelVM;
                    FrontEndMenuManager.m_PrefsResolutionDisp = GcurSelVM;
                    videoModeNotSelected = FALSE;
                }
                gGameState = GS_FRONTEND;
                CLoadingScreen::DoPCTitleFadeOut();
                break;
            case GS_FRONTEND:
                if (!windowMinimised)
                    RsEventHandler(rsFRONTENDIDLE, NULL);
                // a test run (no input): $GTASA_PORT_PLAY leaves the menu at once, as "start game" does. The menu
                // also ends the user pause its opening started (CMenuManager's exit, Frontend.cpp), or the game's
                // timer stays paused: no fade in (DoFade returns), and a dark screen over the last loading screen
                if (getenv("GTASA_PORT_PLAY") && FrontEndMenuManager.m_field5c) {
                    FrontEndMenuManager.m_field5c = false;
                    CTimer::EndUserPause();
                }
                if (FrontEndMenuManager.m_field5c && !FrontEndMenuManager.WantsToLoad)
                    break;
                gGameState = GS_INIT_PLAYING_GAME;
                if (!FrontEndMenuManager.WantsToLoad)
                    break;
                // fall through, as osw.cpp's does
            case GS_INIT_PLAYING_GAME:
                AudioEngine.StartLoadingTune();
                InitialiseGame();
                gGameState = GS_PLAYING_GAME;
                FrontEndMenuManager.m_MainMenu = false;
                AudioEngine.InitialisePostLoading();
                break;
            case GS_PLAYING_GAME: {
                float cycles = (float)CTimer::GetCurrentTimeInCycles();
                float ms = cycles / (float)CTimer::GetCyclesPerMillisecond();
                if (bRWInitialised &&
                    ((!FrontEndMenuManager.m_PrefsFrameLimiter && CReplay::Mode != REPLAY_MODE_PLAYBACK &&
                      !AudioEngine.IsBeatInfoPresent()) ||
                     1000.0f / RsGlobal.maxFPS < ms))
                    RsEventHandler(rsIDLE, (void *)TRUE);
                break;
            }
            }
            bWindowActive = TRUE;
        }

        bRWInitialised = FALSE;
        FrontEndMenuManager.UnloadTextures();
        if (!FrontEndMenuManager.m_WantsToRestartGame)
            break;

        CCheat::ResetCheats();
        CPad::StopPadsShaking();
        CTimer::Stop();
        if (FrontEndMenuManager.WantsToLoad) {
            CGame::ShutDownForRestart();
            CGame::InitialiseWhenRestarting();
            FrontEndMenuManager.WantsToLoad = false;
        } else if (firstRun) {
            CTimer::Stop();
            gGameState = FrontEndMenuManager.m_field5e == 1 ? GS_INIT_FRONTEND : GS_INIT_PLAYING_GAME;
        } else {
            CCheat::ResetCheats();
            CGame::ShutDownForRestart();
            CTimer::Stop();
            CGame::InitialiseWhenRestarting();
        }
        firstRun = false;
        FrontEndMenuManager.m_field5e = false;
        FrontEndMenuManager.m_WantsToRestartGame = false;
    }

    if (gGameState == GS_PLAYING_GAME)
        CGame::Shutdown();
    // osw.cpp shuts the audio engine down whatever the state, but it is only initialised in GS_INIT_ONCE
    // (CGame::InitialiseCoreDataAfterRW). Quitting during the start-up movies would reach Shutdown's
    // ReportFrontendAudioEvent, which reads CAEAudioEntity::m_pAudioEventVolumes while it is still NULL: a crash
    // in the original too (AddAudioEvent at 0x4dd5a3). The port skips it until the engine has been set up (#4563).
    if (gGameState > GS_INIT_ONCE)
        AudioEngine.Shutdown();
    FreeVideoModeList();
    RsEventHandler(rsRWTERMINATE, NULL);
    PortWindowDestroy();
    RsEventHandler(rsTERMINATE, NULL);
    PortWindowShutdown();
    CMemoryMgr::Shutdown();
    return 0;
}
