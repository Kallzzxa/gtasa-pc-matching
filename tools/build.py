#!/usr/bin/env python3
"""Builds the game and compares it against the original.

usage: build.py [--link-only] [--compact | --normal-sha256] [--nonmatching] [--no-pch] [--link7 | --ld]

asm/ is what's linked until a function is in config/matched/, and then it's what cl makes of src/. GNU ld does the
linking, as a linker script can put a function anywhere and give it any name, which Microsoft's linker can't, and what
it's given is the same either way: the code generation is all ML's and cl's. A .asm file of src/ is hand-written asm, for
the few functions that were assembly in the original: ML assembles it as it does asm/, and each of its functions gets a
section of its own (coff.split_functions), after which it's placed as cl's code is. The import thunks aren't in asm/
either: thunks.py writes them from config/import-thunks.csv, as Microsoft's linker writes them from import libraries,
and they're placed the same way. Nor is the library code config/libraries/ has: libraries.py takes it out of the user's
own library files in deps/ at each link, or libsource.py compiles it from the library's source in thirdparty/, and it's placed by
section as well, with its data where config/libraries/<library>-data.csv has it (library-data.py). Nor are the
resources: src/Game/win/gta_sa.rc is compiled by rc.exe and made an object by cvtres.exe, as Microsoft's linker has them
do, and that object's .rsrc$01 and .rsrc$02 are .rsrc (compile_resources).

Dual functions (try-func.py --dual) are cl 13's code but where SecuROM re-encoded the original's, so no compiler gives
the compact exe's bytes for them, and equivalent ones are the same where VC10 isn't compared. The build links all of
them config/securom.csv says the SecuROM pass handles from src/, placed as matching ones are, and makes two exes of
that one link (#3736, the user's decision of 2026-11-30):
- **the compact exe**, build/gta_sa.exe, the default and what the project delivers: held to config/gta_sa.sha256, the
  game's compact exe byte for byte. The SecuROM pass rewrites those functions' slots with SecuROM's re-encoding of
  cl's code (tools/securom.py), which is the compact exe's bytes: cl's code disassembled and assembled again by ML,
  all of it in one run, as SecuROM's was by an ML of the time. What ML doesn't give, SecuROM's inline sequences and
  its bytes after a moved function's code, the pass takes from asm/securom/, data at the offsets the table has
  (securom_bytes.py). build/gta_sa_original.exe is the same file, kept by that name for the tools that read the
  original's bytes from it (try-func.py, data-coverage.py, link7.py --compare, report.py).
- **the normal exe**, build/gta_sa_normal.exe: no SecuROM pass at all. Each of those functions is cl's code as the
  link has it, in the same slot, padded to the slot's end as the linker pads it, so everything is at the compact exe's
  addresses. No game exe is that, so it's held to a sha256 of our own, config/gta_sa_normal.sha256, so that nothing
  changes it unseen, and it has to be the compact exe's bytes outside the slots the pass writes there: any other byte
  that differs fails the build (postlink.check_normal), which is what vouches for a new sha256. When a dual or
  equivalent function's code changes, the normal exe does, and --normal-sha256 writes its sha256 again, only if that
  check passes (commit it with the change).
No game exe is read to build: deps/compact/gta_sa_compact.exe only says where a build differs, when it's there, down
to the slot for what the pass writes.
--compact makes only the compact exe. What's done to each linked exe after ld (the dump's IAT, the SecuROM pass for
the compact one, the game's headers, the file's end) is tools/postlink.py's run(), which is also the post-build step
for a link by LINK 7.0.

--link7 links with VS.NET 2002's LINK.EXE 7.0 instead of ld, as the original was (#3736): the script is written as
ever, but tools/link7.py links the objects from it (link7.script_reference), and postlink.py's passes run on LINK's exe
and map. It's off by default, as LINK's link doesn't match yet (the function order, #3750). In place of ld's map it
writes the script's layout as ld's map has it (link7.write_layout) where that map would be, build/obj/gta_sa.map,
which try-func.py, check-relocation.py, bss-order.py, data-coverage.py, link7.py and ide.py read, so they work after
either link. With --nonmatching, it's link7.py --nonmatching's link of the non-matching build by LINK, in
build/link7/gta_sa_nonmatching.exe, in the object order of the matching build's layout, so a matching build (of
either linker) has to have been made first. LINK7_BY_DEFAULT makes --link7 the default, and --ld then links with ld.

--nonmatching links everything in src/, matching or not, with NONMATCHING defined, wherever it ends up, so what moves
things around has to work: the import tables come from import libraries instead of imports.py's, the header is the linker's own, and there's nothing
to compare against.

The game's cl 13 files are compiled with a precompiled header (pch_flags), as the original was built with one (#2746):
that's what gives a file's .bss the original's order. Its text is src/Game/precompiled.h's, the headers the original's
.bss says were in it, which come ahead of each file's own includes in its symbol numbers too. It's made by compiling
src/Game/win/event.cpp /Yc (PCH_CREATOR), the project's "Create Precompiled Header" file as the original's .bss says,
and that compile is event.obj; C's is made from a unit of build.py's own (PCH_UNIT). The few units of NO_PCH_UNITS are
compiled without it, the one exception (#3750), those of EMPTY_PCH_UNITS with a second one that holds no header
(src/Game/precompiled_empty.h, #3751), and those of MATHS_PCH_UNITS with a third that holds only the maths headers
(src/Game/precompiled_maths.h, #3751), those of TLATE_PCH_UNITS with a fourth, precompiled.h's with Timer.h after
tag.h (src/Game/precompiled_tlate.h, #3751), those of PLACEABLE_PCH_UNITS with a fifth, the maths headers and
Placeable.h (src/Game/precompiled_placeable.h, #3751), those of SHORT_PCH_UNITS with a sixth, the fourth's
without the six headers they parse themselves (src/Game/precompiled_short.h, #3751), those of MFIRST_PCH_UNITS with a
seventh, the sixth's without Renderer.h and with the maths headers first (src/Game/precompiled_mfirst.h, #3751),
those of VTIMER_PCH_UNITS with an eighth, the sixth's without four more and with Timer.h after Vector.h
(src/Game/precompiled_vtimer.h, #3751), those of ANIM_PCH_UNITS with a ninth, the sixth's with the animation headers
ahead of AnimManager.h (src/Game/precompiled_anim.h, #3751), and those of STREAMING_PCH_UNITS with a tenth, precompiled.h's
in streaming.obj's copy order (src/Game/precompiled_streaming.h, #4475). --no-pch (or GTASA_PCH=0 for any tool that compiles through build.py)
compiles them without it, for comparison only: that build doesn't match. GTASA_PCH_FILE=<header> makes the precompiled
header that file's text instead, for experiments only (2026-11-20, pchbss): its `#include "..."` lines are found from
src/, and what they reach of src/ is in the cache keys (pch_digest).
"""
import atexit
import bisect
import collections
import contextlib
import csv
import glob
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff
import imports
import libraries
import thunks
import vc7

ROOT = vc7.ROOT
ORIGINAL = os.path.join(ROOT, "deps", "compact", "gta_sa_compact.exe")
BUILD = os.path.join(ROOT, "build")
OBJ = os.path.join(BUILD, "obj")
# the compact exe, the default output
OUTPUT = os.path.join(BUILD, "gta_sa.exe")
# the same file, which try-func.py and the other tools take the original's bytes and labels from
REFERENCE = os.path.join(BUILD, "gta_sa_original.exe")
# the normal exe: the same link with no SecuROM pass, held to its own sha256 and to the compact exe outside the
# pass's slots
NORMAL_OUTPUT = os.path.join(BUILD, "gta_sa_normal.exe")
REFERENCE_LINK = os.path.join(BUILD, "obj", "gta_sa.exe")
TARGET = os.path.join(ROOT, "config", "gta_sa.sha256")
NORMAL_TARGET = os.path.join(ROOT, "config", "gta_sa_normal.sha256")
MATCHING = "matching"
DUAL = "dual"
EQUIVALENT = "equivalent"
NONMATCHING_OUTPUT = os.path.join(BUILD, "gta_sa_nonmatching.exe")
HEADER = os.path.join(ROOT, "config", "pe-header.bin")
IMPORT_DEFINITIONS = os.path.join(ROOT, "config", "imports")
# the Ogg Vorbis SDK's import library
VORBISFILE_LIBRARY = os.path.join(ROOT, "deps", "oggvorbis-win32sdk-1.0.1", "lib", "vorbisfile.lib")
# Creative's EAX Unified import library: EAX.DLL by ordinal, EAXDirectSoundCreate8 at 6
EAX_LIBRARY = os.path.join(ROOT, "deps", "eax-unified", "lib", "eax.lib")
SDK_LIBRARIES = ["advapi32.lib", "gdi32.lib", "kernel32.lib", "ole32.lib", "user32.lib", "winmm.lib", "ws2_32.lib"]
SCRIPT = os.path.join(BUILD, "gta_sa.ld")
# the import thunks, which Microsoft's linker writes for an import library's functions, and thunks.py from
# config/import-thunks.csv
THUNK_OBJECT = os.path.join(OBJ, "import-thunks.obj")
SRC_OBJ = os.path.join(BUILD, "src")
DRAFT_OBJ = os.path.join(BUILD, "src-nonmatching")
# /Od compiles, only for the keys of initialisers whose /O2 code has none (keyed_object)
UNOPTIMISED_OBJ = os.path.join(BUILD, "src-od")
# build.py's own link is the only thing that compiles into the three above. Every other run, try-func.py's, il-dump.py's,
# securom.py's, compiles into a folder of its process's own under this, removed when it ends: runs of one source at
# once in a worktree would otherwise read each other's objects, and cache them under their own keys
# (docs/symptoms/2026-11-15-0251-*)
TEMP = os.path.join(BUILD, "tmp")
# a folder of TEMP that old, left by a run that was killed, is removed by the next one
TEMP_AGE = 24 * 3600
SHARED = False
_private = {}
_private_lock = threading.Lock()
# one file per source file, so that work on different ones can't conflict
# objects by what they were assembled from, shared between builds. Pipelines have one, as almost no file changes per run
OBJECT_CACHE = os.environ.get("GTASA_OBJ_CACHE") or ("/tmp/gtasa-obj-cache" if "GITHUB_ACTIONS" in os.environ else None)
CONSTANTS = ("__real@", "??_C@")
LINK_FAILED = os.path.join(BUILD, "link-failed")
# a tool's output is printed from its end, the last 2,000 characters or so, unless GTASA_FULL_OUTPUT is set: tools/ide.py
# sets it, so that an IDE's error list gets every one of cl's errors, the first included (ide/README.md)
FULL_OUTPUT = bool(os.environ.get("GTASA_FULL_OUTPUT"))


def tail(text, size):
    """The end of a tool's output to print: all of it with GTASA_FULL_OUTPUT."""
    return text if FULL_OUTPUT else text[-size:]


DOESNT_MATCH = os.path.join(BUILD, "doesnt-match")
COMPILE_CACHE = os.path.join(OBJECT_CACHE or BUILD, "compiled")
# what in extra flags names a file or folder that decides the object: a forced include, and an include folder
FORCED_INCLUDE = ("/FI", "-FI")
INCLUDE_FOLDER = ("/I", "-I")
# a listing's frame line: _name$ or _name$<n> for a local, $T<n> for a front end temporary and tv<n> for one of C2's
FRAME_SLOT = re.compile(r"^(\S+\$\S*|\$T\d+|tv\d+)\s+= (-?\d+)")
INCLUDE_LINE = re.compile(rb'^\s*#\s*include\s*["<]([^">]+)[">]', re.M)
MATCHED = os.path.join(ROOT, "config", "matched")
ALIASES = os.path.join(ROOT, "config", "aliases")
LABELS = os.path.join(ROOT, "config", "labels")
# data placed from src/, a section at a time, as config/matched/ places functions (#2746)
DATA = os.path.join(ROOT, "config", "data")
INCLUDES = [os.path.join(ROOT, "src"), os.path.join(ROOT, "deps", "rw36", "RW36", "Graphics", "rwsdk", "include", "d3d9"),
            os.path.join(ROOT, "deps", "oggvorbis-win32sdk-1.0.1", "include")]
# the game's own flags, and RenderWare's, which schedules for the Pentium
CL_FLAGS = ["/nologo", "/c", "/O2", "/Gy", "/GX", "/MT"]
# RenderWare's own compiler, VC6 SP5 with the Processor Pack (its SDK objects are stamped tool 48 build 9044), inlining any
# function it sees fit as the original does
RENDERWARE_FLAGS = ["/G5", "/Ob2"]
# the game's own code is built with char unsigned: its first object has LOCALE.H's __dummy, which only /J defines
# (docs/symptoms/2026-11-12-2252-*)
GAME_FLAGS = ["/J"]
RENDERWARE = "RenderWare"
# the game's files are compiled with src/Game/precompiled.h's text as a precompiled header (pch_flags) unless it's 0,
# as build.py --no-pch sets it for the tools it runs too
PCH_VARIABLE = "GTASA_PCH"
PCH_FOLDER = os.path.join(BUILD, "pch")
with open(os.path.join(ROOT, "src", "Game", "precompiled.h")) as f:
    PCH_HEADER = f.read()
# GTASA_PCH_FILE, for experiments only: a header to precompile instead (docs/decompiling.md#a-real-precompiled-header)
if os.environ.get("GTASA_PCH_FILE"):
    with open(os.environ["GTASA_PCH_FILE"]) as f:
        PCH_HEADER = f.read()
# the unit /Yc makes it from: /Yc with no name, through #pragma hdrstop, not /Yc of the header's name. Through the name,
# cl compiles the class templates' members the header's inlines use (CPool<CEntryExit>::GetSlot, for entryexits.h's
# GetEntryExit) into the .pch, and a unit's later callers stop waiting for them; through the pragma each unit compiles
# them at its end with its own instances, as the original's objects show (entryexits.cpp's, ColStore.cpp's and
# streaming.cpp's end-of-pass batches of CPool copies have GetSlot in them). Nothing else changes: the same bytes and
# .bss (docs/symptoms/2026-11-23-0700-*)
PCH_UNIT = '#include "{name}"\n#pragma hdrstop\n'
# the game's C++ precompiled header is made by compiling event.cpp /Yc with no name, through the #pragma hdrstop it
# starts with, right after the forced include, and that compile is event.obj: it's the project's "Create Precompiled
# Header" file, as a VS.NET 2002 project has one (maintainer, 2026-11-24, #3736). /Yc compiles the rest of the unit
# without the precompiled header, which is what gives its .bss the original's order (GAME_ACCELERATION_CONST first,
# c8cdb8 on: docs/decompiling.md#linking-with-link-70). The header it makes is the same as PCH_UNIT's, which still
# makes the C one (a C file can't use C++'s). The compile writes it into a folder of its own (PCH_MADE), and
# compile_creator moves it into build/pch
PCH_CREATOR = os.path.join(ROOT, "src", "Game", "win", "event.cpp")
PCH_MADE = "created.pch"
# the units compiled without the precompiled header (no /FI, no /Yu), the one exception to it (maintainer, 2026-11-25,
# #3750): under /Yu a precompiled inline holds each caller whose IL comes before the inline's in the .pch to the end of
# its unit (docs/symptoms/2026-11-25-1428-*), and nothing backed gives these units the IL to wait less (pch5, pch6);
# without it each comes out nearer the original's function order with the same bytes and .bss (npch). It's this
# list, not a per-file mechanism: font.cpp, TxdLoad.cpp and credits.cpp want the same but their .bss proves /Yu
# (pchm2).
# Journals: docs/journal/2026-11-25-1340-pchm2-*, -1530-pch5-*, -1900-pch6-*, -2000-npch-*, 2026-11-26-*-npch2-*,
# 2026-11-28-*-pcho-*
NO_PCH_UNITS = [
    "src/Game/Animation/AnimBlendAssocGroup.cpp",  # 3 to 0 out of place; held on GetAnimation, GetHashKey (pch5)
    "src/Game/Animation/AnimBlendAssociation.cpp",  # 4 to 0; held on CAnimBlendHierarchy's accessors (pch5)
    "src/Game/Animation/AnimBlendHierarchy.cpp",  # 4 to 0; FindSequence (ex 0x123) can't pass any .pch (pch6)
    "src/Game/Animation/AnimBlendSequence.cpp",  # 1 to 0; held on its own header's accessors (pch5)
    "src/Game/Animation/RpAnimBlendClump.cpp",  # 1 to 0; held on GetHashKey (pch5)
    "src/Game/Audio/AEFrontendAudioEntity.cpp",  # 1 to 0; AddAudioEvent held on CAESound(), no .bss (pcho)
    "src/Game/Audio/AETwinLoopSoundManager.cpp",  # 2 to 0; held on CAESound's setters (pch5)
    "src/Game/Audio/AEWaterCannonAudioEntity.cpp",  # 1 to 0; held on CAESound::SetEnvironment (pch6)
    "src/Game/Core/cutscenecamera.cpp",  # 1 to 0; held on CVector::operator+=, .bss 7 of 7 in place (npch2)
    "src/Game/Maths/Matrix.cpp",  # 9 to 2; held on CMaths::Cos, CMatrix() (pch5, pch6)
    "src/Game/Maths/Quaternion.cpp",  # 1 to 0; held on CMaths' and CQuaternion's inlines (pch5)
    "src/Game/Pipes/CarFXRenderer.cpp",  # 2 to 0; held on CCustomCarEnvMapPipeline's accessors (pch6)
    "src/Game/Pipes/MBR/CustomBuildingPipeline.cpp",  # 2 to 0; held on CustomEnvMapPipeMaterialData's accessors (pch6)
    "src/Game/Pipes/PC_PlantsMgr_overlay.cpp",  # 2 to 0; held on CRGBA::~CRGBA (pch6)
    "src/Game/RwStuff/handy.cpp",  # 1 to 0; held on CVector::operator+= (pch5)
    "src/Game/Vehicles/VehicleAnimGroupData.cpp",  # 1 to 0; held on CMaths::Pow, GetAnimSequence (pch5)
]
# the units compiled with /FI and /Yu of EMPTY_PCH_HEADER, a second precompiled header that holds no header, instead of
# precompiled.h (user, 2026-11-28, #3751: "Accept, listed with evidence", the no-PCH exception extended). Each one's
# copies come out nearer the original's order without precompiled.h's inline bodies, as with no /Yu, but its .bss needs
# /Yu (pchx, pchy): under an empty /Yu it keeps the same bytes and the original's .bss order. The numbers are copies out
# of order in the unit, main's .pch to the empty one, on d0254d5ce. Journals: docs/journal/2026-11-28-1925-wp1-*,
# -2000-wp1-*
EMPTY_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_empty.h")
EMPTY_PCH_UNITS = [
    "src/Game/Animation/AnimBlendUpdate.cpp",  # 4 to 1
    "src/Game/Audio/AEPedSpeechAudioEntity.cpp",  # 1 to 0
    "src/Game/Collision/ColModel.cpp",  # 1 to 0
    "src/Game/Control/carctrl.cpp",  # 17 to 13
    "src/Game/Control/script11.cpp",  # 3 to 2
    "src/Game/Control/script4.cpp",  # 1 to 0
    "src/Game/Control/script5.cpp",  # 1 to 0
    "src/Game/Core/FileLoader.cpp",  # 1 to 0
    "src/Game/Core/FileLoader_overlay.cpp",  # 2 to 0
    "src/Game/Core/Physical.cpp",  # 4 to 1
    # .rdata: the header-constant block after RadarBlipSpriteFilenames' strings (86695c), with specialfx.h at
    # Android's place; .bss the same, copies 1 to 1, and #4361's Pad.h line goes (rdx)
    "src/Game/FrontEnd/Radar.cpp",
    "src/Game/Renderer/Sprite.cpp",  # 1 to 0, with its two FAKEMATCH (#4358) moves: AddTrilistIndices at its head (spr)
    "src/Game/Renderer/fluff.cpp",  # 1 to 0
    "src/Game/Renderer/font.cpp",  # PrintChar in place (own 1 to 0); .bss proves /Yu (pchm2)
    "src/Game/Task/TaskBasic.cpp",  # 2 to 0
    "src/Game/Weapons/WeaponInfo.cpp",  # 1 to 0
]
# the units compiled with /FI and /Yu of MATHS_PCH_HEADER, a third precompiled header that holds only the maths
# headers, made and used as EMPTY_PCH_HEADER is (user, 2026-11-29, #3751: "Accept, listed with evidence"). The
# original's copies of Maths.h's, Vector.h's, Vector2D.h's and matrix.h's inlines come where neither the empty header
# nor precompiled.h puts them (wp6, cpo6). The numbers are copies out of order (seq2), the list each came from to this
# one, on d488e073d. Journals: docs/journal/2026-11-29-0140-wp6-*, 2026-11-29-*-cpo6-maths-*
MATHS_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_maths.h")
MATHS_PCH_UNITS = [
    # NO_PCH_UNITS' (copies 9 to 3 without the .pch, pcho): 1 to 0, InitSlerp
    "src/Game/Animation/AnimBlendNode.cpp",
    # EMPTY_PCH_UNITS' (4 to 3 under it): 3 to 2, CPlaceable::GetMatrix
    "src/Game/Collision/Collision.cpp",
    # precompiled.h's (2 to 2 under it, 1 under the empty header or none, with ReturnFloat after TimeCycle.h): 2 to 0,
    # CClock::GetGameClockSeconds and GetMinutesSinceMidnight after ReturnFloat (wpi, #3751)
    "src/Game/Core/TimeCycle.cpp",
    # SHORT_PCH_UNITS' (precompiled.h's 6 to 2 under it, with Streaming.h and shopping.h after TaskCarAccessories.h):
    # 1 to 0, CQuaternion(float, float, float, float) ahead of CMatrix::Translate in the late copies (46ade0, 46ae00),
    # with no change to the unit (lc2, #4475)
    "src/Game/Control/script10.cpp",
    # precompiled.h's: 1 to 0, CVector2D::operator+= (5de710) ahead of ColModel.h's and Entity.h's copies, with no
    # change to the unit (the mfirst header gives the same; lc2, #4475)
    "src/Game/Peds/Ped.cpp",
]
# the units compiled with /FI and /Yu of TLATE_PCH_HEADER, a fourth precompiled header that holds precompiled.h's
# headers with Timer.h after tag.h, made and used as EMPTY_PCH_HEADER is (user, 2026-11-29, #3751: standing approval for
# precompiled-header list changes, listed with evidence). Their callers of CTimer's inlines wait on them where the
# original's do (pcg, #3751 7260702574). The numbers are copies out of order (seq2), precompiled.h's to this one, on
# 24baa5833. Journal: docs/journal/2026-11-29-*-pcl-*
TLATE_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_tlate.h")
TLATE_PCH_UNITS = [
    "src/Game/Audio/AERadioTrackManager.cpp",  # 1 to 0
    "src/Game/Audio/AEStaticChannel_PC.cpp",  # 1 to 0, its ??_G
    "src/Game/Control/carai.cpp",  # 3 to 2
    "src/Game/Control/cheat.cpp",  # 2 to 0
    "src/Game/Control/record.cpp",  # 1 to 0
]
# the units compiled with /FI and /Yu of PLACEABLE_PCH_HEADER, a fifth precompiled header that holds the maths headers
# and Placeable.h, made and used as EMPTY_PCH_HEADER is (#3751, draft for the user's ruling). The original's copies of
# CSimpleTransform::GetTranslate and CPlaceable::GetPosition (404380, 4043a0) come where only a precompiled Placeable.h
# puts them, but Collision.cpp and TimeCycle.cpp get worse with it in MATHS_PCH_HEADER (copies 1 to 4 and 0 to 1), so it
# can't be the maths header's. The numbers are LINK 7 image bytes against the patched exe, on 3a84264a8. Journal:
# docs/journal/2026-11-29-*-pcl-placeable-*
PLACEABLE_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_placeable.h")
PLACEABLE_PCH_UNITS = [
    # MATHS_PCH_UNITS' (EMPTY_PCH_UNITS' before them): IplStore.obj's bytes 2,074 to 36, the run 404190-4043c0 in place
    "src/Game/Buildings/IplStore.cpp",
]
# the units compiled with /FI and /Yu of SHORT_PCH_HEADER, a sixth precompiled header that holds TLATE_PCH_HEADER's
# headers without CutsceneMgr.h, weather.h, tag.h, entryexits.h, Streaming.h and shopping.h, made and used as
# EMPTY_PCH_HEADER is (#3751, draft for the user's ruling). Their copies of those headers' inlines come where the
# original's do only once the unit parses the headers itself, at the include lines its copy run places; .bss the same.
# shopping.cpp's .bss isn't (CShopping's statics reorder), so it stays on precompiled.h, and changing the tlate header
# itself breaks carai.cpp's 41da30 (its count), so the tlate header stays. The numbers are copies out of order (seq2),
# the list each came from to this one, on 00c24c5bc. Journal: docs/journal/2026-11-30-*-fpa-*
SHORT_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_short.h")
SHORT_PCH_UNITS = [
    # precompiled.h's: 1 to 0, ClearEntryExitStack, with entryexits.h after PostEffects.h
    "src/Game/Control/gamelogic.cpp",
    # precompiled.h's: 2 to 1, IsCutsceneLoaded, with CutsceneMgr.h last
    "src/Game/Control/pickups.cpp",
    # TLATE_PCH_UNITS' (10 to 8 under it): 8 to 5, EnableStreaming, DisableAllEntryExits and GetShopLoaded, with
    # entryexits.h and shopping.h after TaskCarAccessories.h
    "src/Game/Control/script.cpp",
    # precompiled.h's: 1 to 0, SetProcessingCutscene, with CutsceneMgr.h ahead of credits.h
    "src/Game/Control/script6.cpp",
    # precompiled.h's: 1 to 0, SetUsesCollisionRecords, with CutsceneMgr.h next to Streaming.h, after Ped.h
    "src/Game/Control/script7.cpp",
    # precompiled.h's: 1 to 0, GetCutsceneObject, with CutsceneMgr.h after TaskAttack.h
    "src/Game/Core/World.cpp",
    # precompiled.h's: 1 to 0, IsRaining, with weather.h after TaskCollisionResponse.h
    "src/Game/Event/Events.cpp",
    # precompiled.h's: 1 to 0, CVehicle::SetMatrixForOrientation ahead of weather.h's IsSandStorm, with no change to
    # the unit (fpc, on 484baca04)
    "src/Game/Vehicles/Heli.cpp",
    # precompiled.h's: 4 to 3, CEntryExitManager::GetEnterState, with entryexits.h after AnimBlendAssociation.h (fpc)
    "src/Game/Control/replay.cpp",
]
# the units compiled with /FI and /Yu of MFIRST_PCH_HEADER, a seventh precompiled header that holds SHORT_PCH_HEADER's
# headers without Renderer.h, with math.h, Draw.h, Maths.h, Vector.h and ColStore.h first, made and used as
# EMPTY_PCH_HEADER is (#3751, standing approval (2)). Camera.obj's run has math.h's, CDraw's, CMaths' and CVector's
# copies ahead of Camera.h's own inlines, which only these headers first give; Renderer.h's and CutsceneMgr.h's copies
# come at the include lines its copy run places. The eighth header's order (VTIMER_PCH_HEADER) costs Camera.cpp's
# count-fragile Process_DW_* functions their bytes, and ColStore.cpp needs ColStore.h ahead of Timer.h, where the
# eighth needs Timer.h right after Vector.h. .bss the same. Numbers as SHORT_PCH_UNITS', on 484baca04. Journal:
# docs/journal/2026-11-30-*-fpc-*
MFIRST_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_mfirst.h")
MFIRST_PCH_UNITS = [
    # precompiled.h's: 8 to 1 (~CVehicleCamTweak left, Camera.h's own order), with World.h and Entity.h ahead of
    # Camera.h (FAKEMATCH #4424), Renderer.h after PedIntelligence.h and CutsceneMgr.h after PostEffects.h
    "src/Game/Core/Camera.cpp",
    # precompiled.h's: 1 to 0, CColStore::GetSize after CColModel::GetLevel, with no change to the unit (ColStore.h
    # parsed by the unit puts it there too but changes its .bss: CColStore's statics reorder)
    "src/Game/Collision/ColStore.cpp",
    # SHORT_PCH_UNITS' (TLATE_PCH_UNITS' 5 to 3, then 3 to 1 with CutsceneMgr.h and tag.h after gangwars.h): 1 to 0,
    # DotProduct(CVector2D) ahead of Camera.h's copies (474540), with no change to the unit (lc2, #4475)
    "src/Game/Control/script12.cpp",
]
# the units compiled with /FI and /Yu of VTIMER_PCH_HEADER, an eighth precompiled header that holds SHORT_PCH_HEADER's
# headers without FileMgr.h, Renderer.h, specialfx.h and ColStore.h, with math.h, Draw.h, Maths.h and Vector.h after
# Clock.h and then Timer.h, made and used as EMPTY_PCH_HEADER is (#3751, standing approval (2)). Their copies of those
# four headers' inlines come where the original's do once the unit parses the header itself, at the include line its
# copy run places, and Entity.obj's CTimer copy wants Timer.h's records after Vector.h's. .bss the same. Numbers as
# SHORT_PCH_UNITS', on 484baca04. Journal: docs/journal/2026-11-30-*-fpc-*
VTIMER_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_vtimer.h")
VTIMER_PCH_UNITS = [
    # precompiled.h's: 1 to 0, CFileMgr::GetCurrentDirectory, with FileMgr.h after CUserTracksStuff::SetScanState
    "src/Game/Audio/AEUserRadioTrackManager.cpp",
    # precompiled.h's: 2 to 1, CTimer::GetTimeStepInSecondsNonClipped, with no change to the unit (CRect::Add left)
    "src/Game/Core/Entity.cpp",
    # precompiled.h's: 2 to 1, CRenderer::SetLodDistanceScale, with Renderer.h after EmptyFrontendFunction2
    # (CMousePointerStateHelper() left)
    "src/Game/FrontEnd/Frontend.cpp",
    # precompiled.h's: 1 to 0, CSpecialFX::TriggerCameraFlash, with specialfx.h after TimeCycle.h
    "src/Game/Renderer/PostEffects.cpp",
]
# the units compiled with /FI and /Yu of ANIM_PCH_HEADER, a ninth precompiled header that holds SHORT_PCH_HEADER's
# headers with AnimBlendAssocGroup.h, List.h, Quaternion.h, AnimBlendHierarchy.h and AnimBlendAssociation.h ahead of
# AnimManager.h, made and used as EMPTY_PCH_HEADER is (#3751, standing approval (2)): AnimManager.obj's copy run is
# those headers' records in that order. .bss the same. Numbers as SHORT_PCH_UNITS', on 94947346d. Journal:
# docs/journal/2026-11-30-*-fpc-*
ANIM_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_anim.h")
ANIM_PCH_UNITS = [
    # SHORT_PCH_UNITS' (TLATE's 14 to 8, short's 9 to 5): 5 to 0, AddListLink, CQuaternion::Invert,
    # CAnimBlendStaticAssociation::SetFlag, CAnimBlendAssociation's SetFlags and GetList, with AtomicModelInfo.h first
    # (FAKEMATCH #4435)
    "src/Game/Animation/AnimManager.cpp",
]
# the units compiled with /FI and /Yu of STREAMING_PCH_HEADER, a tenth precompiled header that holds precompiled.h's
# headers with zones.h and the maths headers, in the order of streaming.obj's head run of copies (406c90-407410), made
# and used as EMPTY_PCH_HEADER is (#4475, standing approval (2)): a precompiled inline's copy comes out where the unit's
# own IL passes the inline's offset in the .pch (docs/symptoms/2026-11-25-1428-*), so the headers' order and the IL
# between them interleave the precompiled copies (math.h's, CMaths', CVector's, CTimer's, CAnimManager's, CFileMgr's,
# CStreamingInfo's, CTheZones', CRenderer's, CCutsceneMgr's) with the ones of the headers the unit parses itself, as
# the original's run does. Streaming.h stays precompiled, which streaming.cpp's .bss needs (pch2, #3258). .bss the
# same. The numbers are copies out of order (seq2), precompiled.h's to this one. Journal: docs/journal/2026-11-30-*-lc3-*
STREAMING_PCH_HEADER = os.path.join(ROOT, "src", "Game", "precompiled_streaming.h")
STREAMING_PCH_UNITS = [
    # precompiled.h's: 36 to 13 (one-unit compiles), with EmptyStreamingFunction0 (was nullsub_212) at the head of the unit
    "src/Game/Renderer/streaming.cpp",
]
# what every compile that makes a precompiled header holds, in every process of the worktree (pch_lock)
PCH_LOCK = "pch.lock"
_pch_making = threading.Lock()
HDRSTOP_LINE = re.compile(r"^[ \t]*#[ \t]*pragma[ \t]+hdrstop\b.*$\n?", re.M)
_pch = {}
# taken again by compile_source as it makes the header for pch_flags
_pch_lock = threading.RLock()
# hand-written asm in src/, for the few functions that were assembly in the original, assembled as asm/ is
ASM = ".asm"
LINKER = "i686-w64-mingw32-ld"
# --link7: LINK 7.0 links instead of LINKER (link_with_link7, link_nonmatching_with_link7). main() sets it, so the
# tools that link through build.py for their own trials (securom.py, check-relocation.py) keep ld's link and its map
LINK7 = False
# the switch-over (#3736, ROADMAP.md Phase 2): True makes LINK 7.0 build.py's link, and --ld ld's again for a while;
# ide.py follows it. It goes True once build.py --link7 matches (the function order, #3750)
LINK7_BY_DEFAULT = False
# what deps/ has to hold, one file of each piece the build can't do without, and what that piece is: README.md's
# "Getting started" says where each comes from. main() checks them before it starts, as ide.py does
DEPS = [("deps/vc7/BIN/CL.EXE", "VS.NET 2002's cl 13"), ("deps/vc7/BIN/ML.EXE", "VS.NET 2002's ML 7"),
        ("deps/vc7/BIN/LINK.EXE", "VS.NET 2002's LINK 7.0"),
        ("deps/vc7/PLATFORMSDK/Include/Windows.h", "VS.NET 2002's Platform SDK"),
        ("deps/vc6/BIN/CL.EXE", "VC6 SP5's cl, RenderWare's"),
        ("deps/vc6/BIN/C2.DLL", "the VC6 Processor Pack's C2.DLL"),
        ("deps/dx90bsdk/sdk/Include/d3d9.h", "the DirectX 9.0b SDK"),
        ("deps/rw36/RW36/Graphics/rwsdk/include/d3d9", "the RenderWare 3.6 SDK"),
        ("deps/qt6sdk/QT6 SDK (Win)/Interfaces & Libraries/QTDevWin/Libraries/qtmlClient.lib",
         "the QuickTime 6 SDK for Windows"),
        ("deps/wmfsdk9/sdk/include/wmsdk.h", "the Windows Media Format 9 Series SDK"),
        ("deps/oggvorbis-win32sdk-1.0.1/lib/vorbisfile.lib", "the Ogg Vorbis SDK"),
        ("deps/eax40/include/eax.h", "the EAX 4.0 SDK's eax.h"),
        ("deps/eax-unified/lib/eax.lib", "Creative's EAX Unified eax.lib")]


def missing_prerequisites(ld):
    """What a build needs and hasn't got, one line each (README.md, "Getting started"): deps/'s pieces, wine where
    this isn't Windows, GNU ld if it links with ld, and capstone. Checked first, so that nothing is left to fail on
    after minutes of compiling."""
    problems = [f"{path} is missing ({what})" for path, what in DEPS
                if not os.path.exists(os.path.join(ROOT, *path.split("/")))]
    if not vc7.WINDOWS and not shutil.which("wine"):
        problems.append("wine isn't on the PATH: the compilers in deps/ are Windows programs")
    if ld and not shutil.which(LINKER):
        problems.append(f"{LINKER} isn't on the PATH: binutils for mingw-w64's i686 target (on Windows, MSYS2's "
                        r"mingw-w64-cross-mingw32-binutils, with C:\msys64\opt\bin and C:\msys64\usr\bin on the PATH)")
    try:
        import capstone  # noqa: F401
    except ImportError:
        problems.append(f"capstone isn't installed for {sys.executable}: python -m pip install capstone")
    return problems


CODE_START = 0x401000
LAUNCH_ATTEMPTS = 3
LAUNCH_FAILURE = "ShellExecuteEx failed"
LINK_FLAGS = [
    "-m", "i386pe", "-nostdlib", "-T", SCRIPT, "--image-base=0x400000", "--section-alignment=0x1000",
    "--file-alignment=0x200", "-e", "_CrtMain", "--subsystem", "windows:4.0", "--stack=0x200000", "--heap=0x200000",
]
SECTIONS = [
    (".text", 0x401000, ["text/"], [".text"]),
    ("_rwcseg", 0x857000, ["rwcseg/"], ["_rwcseg"]),
    (".rdata", 0x858000, ["imports/", "rdata/"], [".rdata"]),
    (".data", 0x8a4000, ["data/"], [".data"]),
    # Microsoft's linker puts .bss at the end of .data, from delayimp's data's end, and the file has its first bytes up
    # to .data's file alignment (IplStore.cpp's, eecdstream_osw.cpp's): the matching build starts it there, unaligned,
    # which only the headers fix-pe-header.py replaces see
    (".bss", 0x8e3ee0, ["bss/"], [".bss"]),
    ("_TEXT_HA", 0xc9e000, ["text_ha/"], ["_TEXT_HA"]),
    ("_rwdseg", 0xcaf000, ["rwdseg/"], ["_rwdseg"]),
    (".rsrc", 0xcb0000, ["rsrc/"], [".rsrc$01", ".rsrc$02"]),
]
# the resources: a script rc.exe compiles and cvtres.exe makes an object of, as Microsoft's linker has them do, in place
# of the asm/ file, with its icon
RESOURCE_SCRIPT = os.path.join(ROOT, "src", "Game", "win", "gta_sa.rc")
RESOURCE_ICON = os.path.join(ROOT, "src", "Game", "win", "gta_sa.ico")
RESOURCE_FILE = "rsrc/00cb0000.asm"
RESOURCE_FOLDER = os.path.join(BUILD, "rsrc")
RESOURCE_OBJECT = os.path.join(OBJ, "gta_sa.res.obj")
ALIGN_16 = 0x00500000
IMPORT_SECTIONS = ".idata$2 .idata$3 .idata$4 .idata$5 .idata$6 .idata$7".split()
DISCARDED = [".debug$S", ".debug$F", ".drectve", coff.UNUSED]
ASSEMBLE_ATTEMPTS = 3


def object_path(path):
    return os.path.join(OBJ, os.path.basename(path)[:-4] + ".obj")


def running(pid):
    """Whether a process of that id is there, as far as this can tell."""
    try:
        os.kill(int(pid), 0)
    except (ValueError, ProcessLookupError):
        return False
    except OSError:
        return True
    return True


def private_folder(kind):
    """A folder of TEMP for this process alone, removed when it ends, with a subfolder per kind of compile."""
    with _private_lock:
        if "root" not in _private:
            os.makedirs(TEMP, exist_ok=True)
            for old in os.listdir(TEMP):
                if not vc7.WINDOWS and running(old.split("-")[0]):
                    continue
                old = os.path.join(TEMP, old)
                try:
                    if time.time() - os.path.getmtime(old) > TEMP_AGE:
                        shutil.rmtree(old, ignore_errors=True)
                except OSError:
                    pass
            _private["root"] = tempfile.mkdtemp(prefix=f"{os.getpid()}-", dir=TEMP)
            atexit.register(shutil.rmtree, _private["root"], True)
        path = os.path.join(_private["root"], kind)
        os.makedirs(path, exist_ok=True)
        return path


def store_in_cache(path, cached):
    """Copies an object into a cache under a name of its own first, then renames it, as other builds may be reading it
    and other threads writing it. On Windows a file another process has open can't be replaced: the one there is then
    kept, as it was made from the same key."""
    os.makedirs(os.path.dirname(cached), exist_ok=True)
    handle, partial = tempfile.mkstemp(prefix=os.path.basename(cached) + ".", suffix=".partial", dir=os.path.dirname(cached))
    try:
        with os.fdopen(handle, "wb") as f, open(path, "rb") as source:
            shutil.copyfileobj(source, f)
        try:
            os.replace(partial, cached)
        except PermissionError:
            if not os.path.exists(cached):
                raise
            os.remove(partial)
    except BaseException:
        if os.path.exists(partial):
            os.remove(partial)
        raise


def sources():
    with open(os.path.join(ROOT, "config", "link.txt")) as f:
        return [line.strip() for line in f if line.strip()]


def nonmatching_sources():
    return [path for path in sources() if not path.startswith("imports/")]


def cached_object(path):
    with open(os.path.join(ROOT, "asm", path), "rb") as f:
        key = hashlib.sha256(os.path.basename(path).encode() + b"\0" + f.read()).hexdigest()
    return os.path.join(OBJECT_CACHE, key[:2], key + ".obj")


def store_objects(files):
    """Only after a build has matched, as a batch that died can leave a bad object that would then stay around."""
    for path in files:
        cached = cached_object(path)
        if not os.path.exists(cached):
            store_in_cache(object_path(path), cached)


def assemble(files):
    stale = []
    for path in files:
        source = os.path.join(ROOT, "asm", path)
        obj = object_path(path)
        if not os.path.exists(obj) or os.path.getmtime(obj) < os.path.getmtime(source):
            stale.append(path)
    if OBJECT_CACHE:
        os.makedirs(OBJ, exist_ok=True)
        cached = {path: cached_object(path) for path in stale}
        for path, source in cached.items():
            if os.path.exists(source):
                shutil.copyfile(source, object_path(path))
        print(f"{sum(os.path.exists(source) for source in cached.values())} objects came from the cache")
        stale = [path for path in stale if not os.path.exists(cached[path])]
    print(f"assembling {len(stale)} of {len(files)} files")
    # a fatal error stops the rest of ML's batch, so what's left gets further tries
    for attempt in range(ASSEMBLE_ATTEMPTS):
        if not stale:
            return
        errors = vc7.assemble([os.path.join(ROOT, "asm", path) for path in stale], OBJ)
        stale = [path for path in stale if not os.path.exists(object_path(path))]
    for name, line in errors:
        print(f"{name}({line}): error")
    if stale:
        sys.exit(f"nothing was assembled for {len(stale)} files, the first {stale[0]}")


def read_file(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(csv.DictReader(f))


def read_rows(directory):
    """Everything in one of the lists, from all of its files."""
    paths = [os.path.join(folder, name) for folder, _, names in os.walk(directory) for name in names]
    return [row for path in sorted(paths) for row in read_file(path)]


def list_file(directory, source):
    """A source's file in one of the lists: src/Game/Core/KeyGen.cpp has Game/Core/KeyGen.csv."""
    relative = os.path.relpath(os.path.join(ROOT, source), os.path.join(ROOT, "src"))
    return os.path.join(directory, os.path.splitext(relative)[0] + ".csv")


def library_slot(address, slots, starts=None):
    """The start of the library slot an address is in (libraries.slots), or None. starts is sorted(slots), for a caller
    that asks of many addresses."""
    starts = sorted(slots) if starts is None else starts
    i = bisect.bisect_right(starts, address) - 1
    if i >= 0 and address < starts[i] + slots[starts[i]][3]:
        return starts[i]
    return None


def read_data():
    """The data sections placed from src/, by address: config/data/<unit>.csv has a row for each, with the source, a
    symbol defined at its start, its size and what fills the rest of its slot. An asm/ file with a row at its start is
    replaced by the rows from there to the next file."""
    return {int(row["address"], 16): row for row in read_rows(DATA)}


def data_sources():
    """The sources config/data/ has a file for, which are linked even with no function placed from them: a unit that
    holds only data (Menus.cpp, AnimManagerData.cpp) has a file there before data-rows.py places anything of it, with
    only the header, and its source is the .cpp or .c of that name in src/."""
    found = set()
    for folder, _, names in os.walk(DATA):
        for name in names:
            path = os.path.join(folder, name)
            rows = read_file(path)
            if rows:
                found.update(row["source"] for row in rows)
                continue
            stem = os.path.splitext(os.path.relpath(path, DATA))[0]
            candidates = [f"src/{stem}{ext}".replace(os.sep, "/") for ext in (".cpp", ".c")]
            source = next((c for c in candidates if os.path.exists(os.path.join(ROOT, c))), None)
            if source is None:
                sys.exit(f"{os.path.relpath(path, ROOT)} has no rows and no source of its name")
            found.add(source)
    return found


def data_section_name(address):
    return f".d{address & 0xffffff:06x}"


# (source, symbol) of each row of config/data/ that names a C common: it has no section, and the script gives it its
# room (ready_object fills it in, script_lines reads it)
COMMON_ROWS = set()


def compile_resources():
    """The resources' object: the script compiled by rc.exe, with the icon copied next to it first, and made an
    object of by cvtres.exe. Done again only when the script or the icon changed."""
    os.makedirs(RESOURCE_FOLDER, exist_ok=True)
    with open(RESOURCE_SCRIPT, "rb") as f:
        script = f.read()
    with open(RESOURCE_ICON, "rb") as f:
        icon = f.read()
    digest = hashlib.sha256(script + b"\0" + icon).hexdigest()
    stamp = RESOURCE_OBJECT + ".sha256"
    if os.path.exists(RESOURCE_OBJECT) and os.path.exists(stamp) and open(stamp).read() == digest:
        return RESOURCE_OBJECT
    for name, data in (("gta_sa.rc", script), ("gta_sa.ico", icon)):
        with open(os.path.join(RESOURCE_FOLDER, name), "wb") as f:
            f.write(data)
    for path in (RESOURCE_OBJECT, stamp, os.path.join(RESOURCE_FOLDER, "gta_sa.res")):
        if os.path.exists(path):
            os.remove(path)
    result = vc7.run("RC.EXE", ["/fo", "gta_sa.res", "gta_sa.rc"], RESOURCE_FOLDER)
    if result.returncode or not os.path.exists(os.path.join(RESOURCE_FOLDER, "gta_sa.res")):
        sys.exit(f"rc.exe failed on {os.path.relpath(RESOURCE_SCRIPT, ROOT)}: {result.stdout[-1500:]}")
    os.makedirs(OBJ, exist_ok=True)
    result = vc7.run("CVTRES.EXE", ["/NOLOGO", "/MACHINE:X86", f"/OUT:{vc7.winpath(RESOURCE_OBJECT)}", "gta_sa.res"],
                     RESOURCE_FOLDER)
    if result.returncode or not os.path.exists(RESOURCE_OBJECT):
        sys.exit(f"cvtres.exe failed: {result.stdout[-1500:]}")
    # cvtres.exe gives its sections no alignment, which Microsoft's linker takes for 16 bytes and ld for 1: the
    # resources' data starts at cb00f0, after the 0xe8 bytes of the directory
    obj = coff.Object(RESOURCE_OBJECT)
    for section in obj.sections:
        flags = struct.unpack_from("<I", obj.data, section["header"] + 36)[0]
        if not flags & coff.ALIGNMENT:
            struct.pack_into("<I", obj.data, section["header"] + 36, flags | ALIGN_16)
    obj.save(RESOURCE_OBJECT)
    with open(stamp, "w") as f:
        f.write(digest)
    return RESOURCE_OBJECT


def asm_files(files, placed):
    """What's still linked from asm/: not what's placed from src/, nor the import thunks (thunks.py), nor what's linked
    from a library (libraries.py), nor the data config/data/ places, nor the resources (compile_resources)."""
    files = [path for path in files if path != RESOURCE_FILE]
    replaced = set(placed) | set(thunks.read()) | set(read_data())
    for row in placed.values():
        replaced.update(int(address, 16) for address in row["funclet_files"].split())
    slots = libraries.slots()
    starts = sorted(slots)
    return [
        path for path in files
        if int(os.path.basename(path)[:8], 16) not in replaced
        and library_slot(int(os.path.basename(path)[:8], 16), slots, starts) is None
    ]


def read_placed(nonmatching=False, rewritten=None):
    """What's linked from src/, by the address of what it replaces. Drafts only are in a non-matching build. rewritten
    has the dual and equivalent functions the SecuROM pass gives the compact exe's bytes for (securom.linked): they're
    placed as matching ones are, for the pass to rewrite after the link (the normal exe keeps them as the link has
    them)."""
    rows = read_rows(MATCHED)
    if nonmatching:
        return {int(row["address"], 16): row for row in rows}
    placed = {}
    for row in rows:
        address = int(row["address"], 16)
        if row["status"] == MATCHING:
            placed[address] = row
        elif row["status"] in (DUAL, EQUIVALENT) and rewritten and address in rewritten:
            # the pass writes the whole slot in the compact exe, so only the funclets' fill matters there; the normal
            # exe has cl's code padded with nops to the slot's end
            placed[address] = dict(row, fill="90", funclet_fill=rewritten[address]["funclet_fill"])
    return placed


def file_ranges(data):
    """(start, end, file offset) of what each section of an executable has in the file."""
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    base = struct.unpack_from("<I", data, pe + 52)[0]
    table = pe + 24 + struct.unpack_from("<H", data, pe + 20)[0]
    ranges = []
    for i in range(count):
        size, address, raw_size, raw = struct.unpack_from("<IIII", data, table + i * 40 + 8)
        ranges.append((base + address, base + address + min(size or raw_size, raw_size), raw))
    return ranges


def file_offset(ranges, address):
    for start, end, raw in ranges:
        if start <= address < end:
            return raw + address - start
    sys.exit(f"{address:x} isn't in the file")


def wanted(target):
    with open(target) as f:
        return f.read().strip()


def read_original():
    """The compact exe, checked, or None where it isn't."""
    if not os.path.exists(ORIGINAL):
        return None
    with open(ORIGINAL, "rb") as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != wanted(TARGET):
        sys.exit(f"{ORIGINAL} isn't the compact exe: its sha256 isn't {os.path.relpath(TARGET, ROOT)}'s")
    return data


def flag_value(flags, i, prefixes):
    """The value of flags[i] if it's one of the options prefixes names, written as /FIpath or as /FI path, with how many
    flags it took, or (None, 1)."""
    for prefix in prefixes:
        if flags[i].startswith(prefix):
            value = flags[i][len(prefix):]
            if value:
                return value, 1
            if i + 1 < len(flags):
                return flags[i + 1], 2
    return None, 1


def local_file(path):
    """A path cl was given, as this side reads it: a Z: path under wine is the Unix one."""
    if not vc7.WINDOWS and re.match(r"^[zZ]:[\\/]", path):
        return path[2:].replace("\\", "/")
    return path


def resolve_flags(extra):
    """Extra flags with each /FI file and /I folder that's there from where the tool was run given as cl's absolute path:
    cl runs in a folder of its own and would look for a relative one there, and under wine takes /FI/tmp/x.h for
    /FI with no argument."""
    flags = list(extra)
    i = 0
    while i < len(flags):
        for prefixes in (FORCED_INCLUDE, INCLUDE_FOLDER):
            value, taken = flag_value(flags, i, prefixes)
            if value is not None and local_file(value) == value and os.path.exists(value):
                flags[i:i + taken] = [flags[i][:len(prefixes[0])] + vc7.winpath(os.path.abspath(value))]
                taken = 1
            if value is not None:
                break
        i += taken
    return flags


def flag_inputs(extra):
    """The files extra flags force in (/FI) and the folders they add to the search (/I), as this side reads them."""
    forced, folders = [], []
    i = 0
    while i < len(extra):
        value, taken = flag_value(extra, i, INCLUDE_FOLDER)
        if value is not None:
            folders.append(os.path.abspath(local_file(value)))
        else:
            value, taken = flag_value(extra, i, FORCED_INCLUDE)
            if value is not None:
                forced.append(local_file(value))
        i += taken
    return forced, folders


def include_tree(source, extra=()):
    """What a compile reads of src/, in a fixed order: the file and the headers it reaches, as the SDKs' don't change, and
    with extra flags each file they force in and the headers it and the folders they add reach. A header is looked for
    as cl looks for one in quotes: next to the file that includes it, next to each file that included that one, in the
    flags' folders and in src/. One that isn't anywhere is left out, as the SDKs' are. Gives (path, contents) for each,
    and (name, None) for a forced file that isn't anywhere."""
    forced, folders = flag_inputs(extra)
    search = tuple(folders) + (INCLUDES[0],)
    seen = set()
    pending = [(os.path.abspath(source), ())]
    for name in reversed(forced):
        # as cl finds a /FI file: where it's given, else in the include folders
        found = [os.path.normpath(os.path.join(folder, name)) for folder in (os.getcwd(),) + search + tuple(INCLUDES[1:])]
        found = next((path for path in found if os.path.isfile(path)), None)
        if found is None:
            yield name, None
        else:
            pending.insert(0, (found, ()))
    while pending:
        path, chain = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        with open(path, "rb") as f:
            text = f.read()
        yield path, text
        chain = (os.path.dirname(path),) + chain
        for name in INCLUDE_LINE.findall(text):
            name = name.decode("utf-8", "replace")
            for folder in chain + search:
                found = os.path.normpath(os.path.join(folder, name))
                if os.path.isfile(found):
                    pending.append((found, chain))
                    break


def inputs_digest(source, extra=()):
    """A digest of what a compile reads of src/ (include_tree). Without extra flags that name files, it's what it was
    before those were looked for, so the cache's keys stay (docs/symptoms/2026-11-15-0251-*)."""
    digest = hashlib.sha256()
    for path, text in include_tree(source, extra):
        if text is None:
            digest.update(b"missing\0" + path.encode() + b"\0")
        else:
            digest.update(os.path.relpath(path, ROOT).encode() + b"\0" + hashlib.sha256(text).digest())
    return digest.digest()


def compile_key(source, nonmatching=False, extra=()):
    """What compile_source compiles a file with, extra flags made absolute (resolve_flags): (toolchain, flags, stem, the
    compile cache's file for it). The cache's name for an object covers the toolchain, the flags, the object's stem and
    everything of src/ the compile reads (inputs_digest), the files extra flags name included."""
    stem = os.path.relpath(os.path.abspath(source), ROOT).replace(os.sep, "_").replace("/", "_").rsplit(".", 1)[0]
    extra = resolve_flags(extra)
    toolchain, flags = compiler(source)
    flags = flags + (["/DNONMATCHING"] if nonmatching else []) + extra
    pch = pch_flags(toolchain, flags, source)
    # the precompiled header by what it is, not where it is, so that a shared cache serves every checkout
    digest = empty_pch_digest(source) if second_pch_header(source) else pch_digest(pch_language(source))
    keyed = flags + ([f"{'/Yc' if '/Yc' in pch else '/Yu'}:{digest[:16]}"] if pch else [])
    key = b"\0".join([os.path.basename(toolchain).encode(), " ".join(keyed).encode(), stem.encode(), inputs_digest(source, extra)])
    return toolchain, flags + pch, stem, cached_path(hashlib.sha256(key).hexdigest())


def cached_path(key):
    return os.path.join(COMPILE_CACHE, key[:2], key + ".obj")


def compiler(source):
    """The toolchain a file of src/ is built with and its flags."""
    relative = os.path.relpath(os.path.abspath(source), ROOT).replace(os.sep, "/")
    if RENDERWARE not in relative.split("/"):
        return vc7.VC7, CL_FLAGS + GAME_FLAGS
    return vc7.VC6, CL_FLAGS + RENDERWARE_FLAGS


def pch_enabled():
    """Whether the game's cl 13 files are compiled with the precompiled header (pch_flags): unless GTASA_PCH is 0."""
    return os.environ.get(PCH_VARIABLE, "1") != "0"


_pch_digest = {}


def pch_language(source):
    return ".c" if source.endswith(".c") else ".cpp"


def uses_pch(source):
    """Whether a game cl 13 file is compiled with the precompiled header: unless it's one of NO_PCH_UNITS (source: a
    path, or one relative to the root)."""
    relative = os.path.relpath(os.path.join(ROOT, source), ROOT).replace(os.sep, "/")
    return relative.lower() not in {unit.lower() for unit in NO_PCH_UNITS}


def uses_empty_pch(source):
    """Whether a game cl 13 file is one of EMPTY_PCH_UNITS, compiled with /Yu of EMPTY_PCH_HEADER instead of
    precompiled.h (source: a path, or one relative to the root)."""
    relative = os.path.relpath(os.path.join(ROOT, source), ROOT).replace(os.sep, "/")
    return relative.lower() in {unit.lower() for unit in EMPTY_PCH_UNITS}


def second_pch_header(source):
    """The header a game cl 13 file is compiled with /Yu of in place of precompiled.h: EMPTY_PCH_HEADER for
    EMPTY_PCH_UNITS, MATHS_PCH_HEADER for MATHS_PCH_UNITS, TLATE_PCH_HEADER for TLATE_PCH_UNITS, PLACEABLE_PCH_HEADER
    for PLACEABLE_PCH_UNITS, SHORT_PCH_HEADER for SHORT_PCH_UNITS, MFIRST_PCH_HEADER for MFIRST_PCH_UNITS,
    VTIMER_PCH_HEADER for VTIMER_PCH_UNITS, ANIM_PCH_HEADER for ANIM_PCH_UNITS, STREAMING_PCH_HEADER for
    STREAMING_PCH_UNITS, else None (source: a path, or one relative to the root)."""
    if uses_empty_pch(source):
        return EMPTY_PCH_HEADER
    relative = os.path.relpath(os.path.join(ROOT, source), ROOT).replace(os.sep, "/")
    if relative.lower() in {unit.lower() for unit in MATHS_PCH_UNITS}:
        return MATHS_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in TLATE_PCH_UNITS}:
        return TLATE_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in PLACEABLE_PCH_UNITS}:
        return PLACEABLE_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in SHORT_PCH_UNITS}:
        return SHORT_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in MFIRST_PCH_UNITS}:
        return MFIRST_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in VTIMER_PCH_UNITS}:
        return VTIMER_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in ANIM_PCH_UNITS}:
        return ANIM_PCH_HEADER
    if relative.lower() in {unit.lower() for unit in STREAMING_PCH_UNITS}:
        return STREAMING_PCH_HEADER
    return None


def pch_text(source):
    """The text of the precompiled header a game cl 13 file is compiled with (pch_flags): second_pch_header's, else
    PCH_HEADER."""
    header = second_pch_header(source)
    if header:
        with open(header) as f:
            return f.read()
    return PCH_HEADER


def is_pch_creator(source):
    return os.path.normcase(os.path.abspath(source)) == os.path.normcase(PCH_CREATOR)


def creator_prefix():
    """PCH_CREATOR's text up to and including its #pragma hdrstop line: what of it goes into the precompiled header."""
    with open(PCH_CREATOR, "rb") as f:
        text = f.read().decode("utf-8", "replace").replace("\r\n", "\n")
    stop = HDRSTOP_LINE.search(text)
    if not stop:
        sys.exit(f"{os.path.relpath(PCH_CREATOR, ROOT)} makes the precompiled header (/Yc) and needs a #pragma hdrstop")
    return text[:stop.end()]


def pch_digest(language=".cpp"):
    """The precompiled header by what it is: its text, everything of src/ its includes reach, and how it's made: for C,
    PCH_UNIT; for C++, PCH_CREATOR's text up to its #pragma hdrstop and what that part includes. The rest of
    PCH_CREATOR isn't in the header (/Yc snapshots the compile at the pragma), so editing it doesn't recompile the game."""
    if language not in _pch_digest:
        made_from = PCH_UNIT if language == ".c" else creator_prefix()
        digest = hashlib.sha256(PCH_HEADER.encode() + made_from.encode())
        for name in re.findall(r'^\s*#\s*include\s+"([^"]+)"', PCH_HEADER, re.M):
            digest.update(inputs_digest(os.path.join(INCLUDES[0], name)))
        if language != ".c":
            for name in re.findall(r'^\s*#\s*include\s+"([^"]+)"', made_from, re.M):
                found = [os.path.join(folder, name) for folder in (os.path.dirname(PCH_CREATOR), INCLUDES[0])]
                digest.update(inputs_digest(next((path for path in found if os.path.isfile(path)), found[0])))
        _pch_digest[language] = digest.hexdigest()
    return _pch_digest[language]


def pch_header():
    """build/pch's copy of PCH_HEADER's text, written if it isn't there or is another's: its path."""
    # the build's header is precompiled.h; an experiment's (GTASA_PCH_FILE) is named by what it is
    name = "precompiled.h" if not os.environ.get("GTASA_PCH_FILE") else f"pch-{hashlib.sha256(PCH_HEADER.encode()).hexdigest()[:16]}.h"
    header = os.path.join(PCH_FOLDER, name)
    with _pch_lock:
        if not os.path.exists(header) or open(header).read() != PCH_HEADER:
            os.makedirs(PCH_FOLDER, exist_ok=True)
            handle, partial = tempfile.mkstemp(prefix=name + ".", dir=PCH_FOLDER)
            with os.fdopen(handle, "w") as f:
                f.write(PCH_HEADER)
            os.replace(partial, header)
    return header


def empty_pch_digest(source):
    """source's second_pch_header by what it is: its text, everything of src/ its includes reach (as pch_digest's) and
    PCH_UNIT, which it's made from."""
    text = pch_text(source)
    if text not in _pch_digest:
        digest = hashlib.sha256(text.encode() + PCH_UNIT.encode())
        for name in re.findall(r'^\s*#\s*include\s+"([^"]+)"', text, re.M):
            digest.update(inputs_digest(os.path.join(INCLUDES[0], name)))
        _pch_digest[text] = digest.hexdigest()
    return _pch_digest[text]


def empty_pch_flags(flags, source):
    """/FI and /Yu of build/pch's copy of source's second_pch_header (EMPTY_PCH_HEADER or MATHS_PCH_HEADER, pch_flags).
    The header is made once per set of flags by /Yc of PCH_UNIT, as C's is (make_c_pch), into build/pch."""
    text = pch_text(source)
    name = os.path.basename(second_pch_header(source))
    header = os.path.join(PCH_FOLDER, name)
    digest = hashlib.sha256(" ".join(list(flags) + [empty_pch_digest(source)]).encode()).hexdigest()[:16]
    pch = os.path.join(PCH_FOLDER, os.path.splitext(name)[0] + "-" + digest + ".pch")
    key = os.path.basename(pch)
    with _pch_lock:
        if key not in _pch:
            if not os.path.exists(header) or open(header).read() != text:
                os.makedirs(PCH_FOLDER, exist_ok=True)
                handle, partial = tempfile.mkstemp(prefix=name + ".", dir=PCH_FOLDER)
                with os.fdopen(handle, "w") as f:
                    f.write(text)
                os.replace(partial, header)
            if not os.path.exists(pch):
                with pch_lock():
                    if not os.path.exists(pch):
                        work = tempfile.mkdtemp(prefix="pch.", dir=PCH_FOLDER)
                        try:
                            make_c_pch(flags, ".cpp", header, pch, work)
                        finally:
                            shutil.rmtree(work, ignore_errors=True)
            _pch[key] = [f"/FI{vc7.winpath(header)}", f"/Yu{vc7.winpath(header)}", f"/Fp{vc7.winpath(pch)}"]
        return list(_pch[key])


def pch_path(flags, language):
    """Where build/pch keeps the precompiled header made with these flags (pch_flags) for this language."""
    key = hashlib.sha256(" ".join(list(flags) + [language, pch_digest(language)]).encode()).hexdigest()[:16]
    return os.path.join(PCH_FOLDER, key + ".pch")


@contextlib.contextmanager
def pch_lock():
    """Held by every compile that makes a precompiled header (PCH_CREATOR's, PCH_UNIT's), by a thread of this process
    and by one process of the worktree at a time (a lock on build/pch/pch.lock, which the system drops if the process
    dies). Under it, a header only goes into build/pch if none is there, so that no two compiles write one .pch path and
    none replaces one that another process's cl has open, which fails on Windows. Take it after _pch_lock, never
    before."""
    with _pch_making:
        os.makedirs(PCH_FOLDER, exist_ok=True)
        with open(os.path.join(PCH_FOLDER, PCH_LOCK), "a+b") as f:
            if vc7.WINDOWS:
                import msvcrt
                f.seek(0)
                while True:
                    try:
                        # LK_LOCK tries for 10 seconds, then fails
                        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError:
                        pass
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if vc7.WINDOWS:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(f, fcntl.LOCK_UN)


def pch_flags(toolchain, flags, source):
    """Unless GTASA_PCH is 0 (build.py --no-pch), what the game's cl 13 files are compiled with on top of flags to use
    the precompiled header, as the original was built with one (#2746: it's what gives a file's .bss the original's
    order): /FI and /Yu of PCH_HEADER's text, made by /Yc with the same flags (cl ignores an /Od that the header wasn't
    made with), once per set of flags and language (a C file can't use C++'s), into build/pch. C++'s is made by
    compiling PCH_CREATOR (compile_source), through its #pragma hdrstop, and C's from PCH_UNIT. PCH_CREATOR itself gets
    /FI and /Yc, into PCH_MADE in the folder cl runs in. They're in the cache key (compile_key). Nothing for
    RenderWare's VC6 files, nor for NO_PCH_UNITS. EMPTY_PCH_UNITS get the second, empty one, and MATHS_PCH_UNITS the
    third (empty_pch_flags)."""
    if not pch_enabled() or toolchain != vc7.VC7 or not uses_pch(source):
        return []
    if second_pch_header(source):
        return empty_pch_flags(flags, source)
    language = pch_language(source)
    header = pch_header()
    if language == ".cpp" and is_pch_creator(source):
        return [f"/FI{vc7.winpath(header)}", "/Yc", f"/Fp{PCH_MADE}"]
    pch = pch_path(flags, language)
    key = os.path.basename(pch)
    with _pch_lock:
        if key not in _pch:
            if not os.path.exists(pch):
                make_pch(flags, language, header, pch)
            _pch[key] = [f"/FI{vc7.winpath(header)}", f"/Yu{vc7.winpath(header)}", f"/Fp{vc7.winpath(pch)}"]
        return list(_pch[key])


def make_pch(flags, language, header, pch):
    """Makes the precompiled header for these flags: C++'s by compiling PCH_CREATOR with them (compile_creator, which
    keeps the object in the compile cache, so that the build's object is that compile's), C's by /Yc of PCH_UNIT."""
    if language == ".cpp":
        # the flags are compiler()'s, NONMATCHING's and the extra ones, in that order (compile_key)
        base = compiler(PCH_CREATOR)[1]
        rest = list(flags[len(base):])
        nonmatching = rest[:1] == ["/DNONMATCHING"]
        extra = rest[1:] if nonmatching else rest
        _, creator_flags, stem, cached = compile_key(PCH_CREATOR, nonmatching, extra)
        work = tempfile.mkdtemp(prefix="pch.", dir=PCH_FOLDER)
        try:
            path = compile_creator(creator_flags, stem, cached, work, True, pch)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if not path or not os.path.exists(pch):
            sys.exit(f"the precompiled header didn't compile: {os.path.relpath(PCH_CREATOR, ROOT)} didn't")
        return
    with pch_lock():
        if os.path.exists(pch):
            # another process made it while this one waited
            return
        work = tempfile.mkdtemp(prefix="pch.", dir=PCH_FOLDER)
        try:
            make_c_pch(flags, language, header, pch, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)


def make_c_pch(flags, language, header, pch, work):
    """C's precompiled header, by /Yc of PCH_UNIT in work, into build/pch (under pch_lock)."""
    with open(os.path.join(work, "empty" + language), "w") as f:
        f.write(PCH_UNIT.format(name=os.path.basename(header)))
    made = os.path.join(work, "empty.pch")
    for _ in range(LAUNCH_ATTEMPTS):
        result = vc7.run("CL.EXE", list(flags) + [f"/I{vc7.winpath(PCH_FOLDER)}"] + [f"/I{vc7.winpath(path)}" for path in INCLUDES]
                         + ["/Yc", f"/Fp{vc7.winpath(made)}", "/Foempty.obj", "empty" + language], work)
        if LAUNCH_FAILURE not in result.stdout + result.stderr:
            break
    if result.returncode or not os.path.exists(made):
        sys.exit(f"the precompiled header didn't compile: {tail(result.stdout, 2000)}")
    os.replace(made, pch)


def compile_creator(flags, stem, cached, output, cache, pch):
    """PCH_CREATOR's compile (/Yc, pch_flags), which makes the C++ precompiled header for its flags (pch, in build/pch)
    and event.obj. It runs under pch_lock, so one at a time in the worktree whatever asks for it (compile_source, or
    make_pch for a /Yu unit), in a folder of its own, and its header goes into build/pch only if none is there yet. The
    object comes from the cache only if the header is there too, else it's compiled again to make it. Returns the
    object's path in output, or None if it didn't compile."""
    path = os.path.join(output, stem + ".obj")
    if os.path.exists(path):
        os.remove(path)
    with pch_lock():
        if cache and os.path.exists(cached) and os.path.exists(pch):
            shutil.copyfile(cached, path)
            return path
        work = tempfile.mkdtemp(prefix="creator.", dir=PCH_FOLDER)
        try:
            includes = [f"/I{vc7.winpath(folder)}" for folder in INCLUDES]
            for _ in range(LAUNCH_ATTEMPTS):
                result = vc7.run("CL.EXE", flags + includes + [f"/Fo{stem}.obj", vc7.winpath(PCH_CREATOR)], work)
                if LAUNCH_FAILURE not in result.stdout + result.stderr:
                    break
            print(tail(result.stdout, 2000), end="")
            made, obj = os.path.join(work, PCH_MADE), os.path.join(work, stem + ".obj")
            if result.returncode or not os.path.exists(obj) or not os.path.exists(made):
                return None
            if not os.path.exists(pch):
                os.replace(made, pch)
            if cache:
                store_in_cache(obj, cached)
            shutil.copyfile(obj, path)
            return path
        finally:
            shutil.rmtree(work, ignore_errors=True)


def compile_folder(kind):
    """Where a compile of this kind goes: build/<kind> for build.py's own link, a folder of this process's own for
    anything else (private_folder)."""
    return os.path.join(BUILD, kind) if SHARED else private_folder(kind)


def compile_source(source, nonmatching=False, extra=(), output=None, cache=True):
    """Compiles a file of src/, with its drafts if nonmatching and any extra flags, into output, else into build/src for
    build.py's link and a folder of the process's own for anything else (compile_folder). Returns its object's path, or
    None if it didn't compile. Without cache, cl compiles it whatever the cache has, and nothing is stored."""
    output = output or compile_folder("src-nonmatching" if nonmatching else "src")
    os.makedirs(output, exist_ok=True)
    if source.endswith(ASM):
        stem = os.path.relpath(os.path.abspath(source), ROOT).replace(os.sep, "_").replace("/", "_").rsplit(".", 1)[0]
        return assemble_source(source, stem, output, nonmatching, resolve_flags(extra))
    toolchain, flags, stem, cached = compile_key(source, nonmatching, extra)
    if f"/Fp{PCH_MADE}" in flags:
        # PCH_CREATOR, which makes the precompiled header (pch_flags)
        base = compiler(source)[1] + (["/DNONMATCHING"] if nonmatching else []) + resolve_flags(extra)
        return compile_creator(flags, stem, cached, output, cache, pch_path(base, ".cpp"))
    includes = [f"/I{vc7.winpath(path)}" for path in INCLUDES]
    path = os.path.join(output, stem + ".obj")
    if cache and os.path.exists(cached):
        shutil.copyfile(cached, path)
        return path
    # what's stored is what this compile made, never an object from before it
    if os.path.exists(path):
        os.remove(path)
    # wine can fail to start it right as another of its programs is ending
    for _ in range(LAUNCH_ATTEMPTS):
        result = vc7.run("CL.EXE", flags + includes + [f"/Fo{stem}.obj", vc7.winpath(source)], output, toolchain)
        if LAUNCH_FAILURE not in result.stdout + result.stderr:
            break
    print(tail(result.stdout, 2000), end="")
    if result.returncode or not os.path.exists(path):
        # an old object would pass for this one
        if os.path.exists(path):
            os.remove(path)
        return None
    if cache:
        store_in_cache(path, cached)
    return path


def assemble_source(source, stem, output, nonmatching=False, extra=()):
    """Hand-written asm of src/, for a function whose original was assembly: assembled by ML as asm/ is, and then each
    function given a section of its own (coff.split_functions), so that it's placed and compared as cl's code is."""
    flags = vc7.ML_FLAGS + (["/DNONMATCHING"] if nonmatching else []) + list(extra)
    path = os.path.join(output, stem + ".obj")
    assembled = os.path.join(output, stem + ".ml.obj")
    for old in (path, assembled):
        if os.path.exists(old):
            os.remove(old)
    for _ in range(LAUNCH_ATTEMPTS):
        result = vc7.run("ML.EXE", flags + [f"/Fo{stem}.ml.obj", vc7.winpath(source)], output)
        if LAUNCH_FAILURE not in result.stdout + result.stderr:
            break
    print(tail(result.stdout, 2000), end="")
    if result.returncode or not os.path.exists(assembled):
        return None
    problems = coff.split_functions(assembled, path)
    os.remove(assembled)
    for problem in problems:
        print(f"{os.path.relpath(source, ROOT)}: {problem}")
    return None if problems else path


def keyed_object(source, path, nonmatching=False, extra=()):
    """A compiled file of src/ read, with keys for the initialisers whose code has nothing to key them by
    (coff.Object.keyless), from the file compiled again at /Od."""
    obj = coff.Object(path)
    if obj.keyless():
        output = UNOPTIMISED_OBJ if SHARED else private_folder("src-od-nonmatching" if nonmatching else "src-od")
        unoptimised = compile_source(source, nonmatching, list(extra) + ["/Od"], output)
        if unoptimised:
            obj.borrow_keys(coff.Object(unoptimised))
    return obj


def frame_table(source, symbol, nonmatching=False, extra=(), output=None):
    """A function's stack frame from cl's listing: (offset, name) lowest first, as locals are negative and arguments aren't.
    The listing is made in output, else in a folder of the process's own."""
    output = output or private_folder("frame")
    os.makedirs(output, exist_ok=True)
    toolchain, flags = compiler(source)
    flags = flags + (["/DNONMATCHING"] if nonmatching else []) + resolve_flags(extra)
    flags = flags + pch_flags(toolchain, flags, source)
    includes = [f"/I{vc7.winpath(path)}" for path in INCLUDES]
    listing = os.path.join(output, "frame.asm")
    if os.path.exists(listing):
        os.remove(listing)
    vc7.run("CL.EXE", flags + includes + ["/FAs", "/Faframe.asm", "/Foframe.obj", vc7.winpath(source)], output, toolchain)
    if not os.path.exists(listing):
        return []
    frame = []
    with open(listing, errors="replace") as f:
        for line in f:
            slot = FRAME_SLOT.match(line)
            if slot:
                frame.append((int(slot[2]), slot[1]))
            elif line.startswith(symbol + "\t") or line.startswith(symbol + " "):
                if " PROC" in line or "\tPROC" in line:
                    return sorted(frame)
            elif line.strip():
                frame = []
    return []


def compile_sources(jobs):
    """Compiles (source, nonmatching) pairs of src/ at the same time, as most of each is wine starting up. Returns their
    objects' paths by pair, None for one that didn't compile."""
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(vc7.JOBS) as pool:
        paths = pool.map(lambda job: compile_source(os.path.join(ROOT, job[0]), job[1]), jobs)
        return dict(zip(jobs, paths))


def section_name(address):
    return f".f{address & 0xffffff:06x}"


def funclet_name(address):
    return f".x{address & 0xffffff:06x}"


def contested_aliases(rows=None):
    """Names with more than one label: a string the original has more than once, in the game and in RenderWare, say."""
    labels = collections.defaultdict(set)
    for row in read_rows(ALIASES) if rows is None else rows:
        labels[row["name"]].add(row["label"])
    return {name for name, found in labels.items() if len(found) > 1}


def ready_object(path, rows, suffix="", aliases=None, nonmatching=False, data=(), source=None, contested=None,
                 aliased=None):
    """Gives each of a compiled object's functions, and each data section config/data/ has (data, its rows), the
    section name the script places it by. A link that places other functions of the file than another link does gives
    its object a suffix of its own. A unit with only data has no rows, and gives its source. Compiles nothing, but for
    keys (keyed_object). contested (contested_aliases) and aliased (the names aliases has) are worked out from aliases
    when not given, for a caller that readies many objects to give them once."""
    aliases = read_rows(ALIASES) if aliases is None else aliases
    contested = contested_aliases(aliases) if contested is None else contested
    aliased = {row["name"] for row in aliases} if aliased is None else aliased
    source = source or rows[0]["source"]
    obj = keyed_object(os.path.join(ROOT, source), path, nonmatching)
    functions = obj.functions()
    # a data section by a symbol of its own, which is then the object's own, as its functions are, or a function's
    # EH table by its function's, as its $T symbols are numbered through the file
    placed_data = {}
    linked = {row["symbol"] for row in rows}
    for row in data:
        if row["symbol"] in functions and row["symbol"] not in linked:
            # a dual or equivalent function's table, in a link that leaves the function out (a trial link's):
            # the script's padding keeps its room, and the link doesn't match anyway
            continue
        if row["symbol"] in functions:
            found = [i for i, s in enumerate(obj.sections) if s["name"] == coff.TABLE
                     and s["parent"] == functions[row["symbol"]]]
        else:
            found = [s["section"] - 1 for s in obj.symbols.values() if s["name"] == row["symbol"] and s["section"] > 0]
            # a C global with no value is a common, which has no section: the script gives it its room where its row
            # says, and the symbol goes there as an alias (config/aliases) sends it to the row's label
            common = [s for s in obj.symbols.values() if s["name"] == row["symbol"] and s["section"] == 0
                      and s["storage"] == coff.EXTERNAL and s["value"]]
            if not found and len(common) == 1:
                if common[0]["value"] > int(row["size"]):
                    sys.exit(f"{row['symbol']} in {row['source']} is a common of {common[0]['value']} bytes, "
                             f"and config/data/ has {row['size']} for it")
                COMMON_ROWS.add((row["source"], row["symbol"]))
                continue
        if len(found) != 1 or obj.sections[found[0]]["flags"] & coff.EXECUTE:
            sys.exit(f"{row['symbol']} isn't in a data section of {row['source']}")
        # a draft can add to a file's own section, which only has to link then
        if len(obj.sections[found[0]]["data"]) > int(row["size"]) and not nonmatching:
            sys.exit(f"{row['symbol']}'s section in {row['source']} is {len(obj.sections[found[0]]['data'])} bytes, "
                     f"and config/data/ has {row['size']} for it")
        placed_data[found[0]] = data_section_name(int(row["address"], 16))
    placed = dict(placed_data)
    for row in rows:
        if row["symbol"] not in functions:
            why = obj.missing(row["symbol"]) or "cl drops a static function nothing here calls"
            sys.exit(f"{row['symbol']} isn't in {row['source']}: {why}")
        section = functions[row["symbol"]]
        address = int(row["address"], 16)
        placed[section] = section_name(address)
        funclets = obj.funclets(section)
        if funclets is not None:
            placed[funclets] = funclet_name(address)
            # the funclets get to the table through a symbol of its section, which the asm's stands in for
            for _, index, _ in obj.sections[funclets]["relocations"]:
                symbol = obj.symbols[index]
                if symbol["section"] > 0 and obj.sections[symbol["section"] - 1]["name"] == coff.TABLE \
                        and symbol["section"] - 1 not in placed_data:
                    obj.externalise(index, f"_eh_funcinfo_{address:x}")
    # a static variable is local to the object, and the asm's copy of it is the one that's used
    for section in placed:
        for _, index, _ in obj.sections[section]["relocations"]:
            symbol = obj.symbols[index]
            if symbol["storage"] == coff.STATIC and symbol["section"] > 0:
                home = symbol["section"] - 1
                if home not in placed and obj.sections[home]["name"] not in (coff.TABLE, coff.FUNCLETS):
                    obj.externalise(index, obj.local_name(symbol["name"]))
                    symbol["storage"] = coff.EXTERNAL
    # what isn't placed can be in other objects too, as strings and inline functions are, or be in the asm under the same name,
    # as C's are. What's used is the asm's, but a draft's constants have nothing else to go to and stay the object's own
    used = {index for section in placed for _, index, _ in obj.sections[section]["relocations"]}
    for index, symbol in obj.symbols.items():
        home = symbol["section"] - 1
        if symbol["storage"] == coff.EXTERNAL and symbol["section"] > 0 and home not in placed:
            if obj.sections[home]["name"] in coff.UNPLACED:
                if symbol["name"] in aliased or (index in used and not symbol["name"].startswith(CONSTANTS)):
                    obj.externalise(index, symbol["name"])
                else:
                    obj.localise(index)
    # which one a contested name means depends on the file, so it can't be left for the script to say
    own = {row["name"]: row["label"] for row in read_file(list_file(ALIASES, source))}
    for index, symbol in obj.symbols.items():
        if symbol["name"] in contested and symbol["name"] in own and symbol["section"] == 0:
            obj.externalise(index, own[symbol["name"]])
    used_sections = {obj.symbols[index]["section"] - 1 for index in used if obj.symbols[index]["section"] > 0}
    for i, section in enumerate(obj.sections):
        if i in placed:
            if i not in placed_data:
                obj.trim(i)
            else:
                # where it goes is its row's address, whatever cl aligns it to
                obj.align(i, coff.ALIGN_1)
            obj.rename(i, placed[i])
        elif section["name"] in coff.UNPLACED:
            if not (nonmatching and section["name"] == ".rdata" and i in used_sections):
                obj.rename(i, coff.UNUSED)
    ready = path[:-4] + suffix + ".ready.obj"
    obj.save(ready)
    return ready


def placement(ready, name, size, fill, align=0):
    """Lines of the script that put a section here, at its original size when that matters. align, when set, aligns
    it before its label, so the label is the section's start: the non-matching build's sections flow, and one whose
    data a 16-byte-aligned SSE load reads (the C runtime's pow tables) lands misaligned without it, while the
    matching build's are at fixed addresses, and need none."""
    base = f"__placed_{name[1:]}"
    lines = [f"    . = ALIGN({align:#x});"] if align else []
    lines += [f"    {base} = .;", f'    "{ready}"({name})']
    if size:
        lines.append(f"    FILL({int(fill, 16) * 0x01010101:#x}); . = {base} + {size}; FILL(0);")
    return lines


def quoted(label):
    """A label for the script, where a bare one can read as a number: aFx is hex af with a suffix, and gets no error."""
    name, _, offset = label.partition(" + ")
    return f'"{name}" + {offset}' if offset else f'"{name}"'


def slot_ends(starts, free):
    """For script_lines: a function of an index i of starts (a section's files' addresses, in link order) giving the
    first later address past starts[i] that free (no library slot covers it) has, else the first later address past
    it at all, else None."""
    if all(a < b for a, b in zip(starts, starts[1:])):
        # in address order, as the files are: the next free file's, else the next file's, worked out back to front
        next_free = [None] * len(starts)
        found = None
        for i in range(len(starts) - 1, -1, -1):
            next_free[i] = found
            if free[i]:
                found = starts[i]
        return lambda i: next_free[i] if next_free[i] is not None else (starts[i + 1] if i + 1 < len(starts) else None)

    def scan(i):
        later = [after for after in starts[i + 1:] if after > starts[i]]
        return next((after for after, ok in zip(starts[i + 1:], free[i + 1:]) if after > starts[i] and ok),
                    later[0] if later else None)
    return scan


def script_lines(files, placed, readies, fixed, padded, aliases, library_objects):
    """The linker script: output sections with their contents in link order, and the names the two worlds call things.
    library_objects has the object of each library slot (libraries.write)."""
    funclet_starts = {int(row["funclets"], 16): row for row in placed.values() if row["funclets"]}
    funclet_files = {
        int(address, 16) for row in placed.values() if row["funclet_files"] for address in row["funclet_files"].split()
    }
    imported = thunks.read()
    thunk_object = os.path.relpath(THUNK_OBJECT, ROOT).replace(os.sep, "/")
    library_rows = linked_library_rows(fixed)
    slots = libraries.slots(library_rows)
    slot_starts = sorted(slots)
    file_starts = sorted(int(os.path.basename(path)[:8], 16) for path in files)
    data = read_data()
    data_starts = sorted(data)
    emitted = set()
    lines = ["SECTIONS", "{"]
    # the non-matching build's sections flow, so each is aligned to 16 before its label, or data a 16-byte-aligned
    # SSE load reads (the C runtime's pow tables) lands misaligned and faults at runtime; the matching build's
    # sections are at fixed addresses, and need none
    align = 0 if fixed else 16
    for name, address, prefixes, inputs in SECTIONS:
        at = f" {address:#x}" if address and (fixed or address == CODE_START) else " ALIGN(0x1000)"
        lines.append(f"  {name}{at} : {{")
        here = [path for path in files if path.startswith(tuple(prefixes))]
        here_starts = [int(os.path.basename(path)[:8], 16) for path in here]
        free = [library_slot(start, slots, slot_starts) is None for start in here_starts]
        ends = slot_ends(here_starts, free)
        for i, path in enumerate(here):
            start = here_starts[i]
            if start in slots:
                # each slot from here to the next file no slot covers, as a library function no file has of its own
                # (IDA took it for part of the one before) still has a section, a section of a member built without
                # /Gy covers files, which then have nothing of their own, and a section can start inside one of those
                # (LIBCMT's exsup3.obj, 8 bytes before __except_handler3, in 87ctran.obj's slot's last file)
                # (check-relocation.py's paddings are 00000000_pad<n>, and say nothing of where the next file is)
                # (the last file of a section stops at the next section's first, as the slots after it are that
                # section's: nomemory.obj's _$E2 is .text's last file, LIBCMT's data starts .rdata)
                end = ends(i)
                if end is None:
                    beyond = bisect.bisect_right(file_starts, start)
                    end = file_starts[beyond] if beyond < len(file_starts) else 1 << 32
                for slot in slot_starts[bisect.bisect_left(slot_starts, start):bisect.bisect_left(slot_starts, end)]:
                    if slot in emitted:
                        continue
                    emitted.add(slot)
                    _, _, section, size, fill, _ = slots[slot]
                    if section == libraries.COMMON:
                        # a library's common, which has no section: its room, which its label in the references is
                        # put on (libraries.labels), in either build, as nothing else gives it any
                        base = f"__placed_{libraries.section_name(slot)[1:]}"
                        lines += [f"    . = ALIGN({align:#x});"] if align else []
                        lines += [f"    {base} = .;", f"    . = {base} + {size};"]
                        continue
                    obj = os.path.relpath(library_objects[slot], ROOT).replace(os.sep, "/")
                    lines += placement(obj, libraries.section_name(slot), size * padded, fill, align)
                continue
            if not free[i]:
                continue
            if start in data:
                # the rows from here to the next file, a data section each, the last of a section's padded by the
                # section's own zeros, as a function's is
                beyond = file_starts[bisect.bisect_right(file_starts, start):]
                end = beyond[0] if beyond else 1 << 32
                rows = [data[a] for a in data_starts[bisect.bisect_left(data_starts, start):bisect.bisect_left(data_starts, end)]]
                for row in rows:
                    if (row["source"], row["symbol"]) in COMMON_ROWS:
                        # a common has no section, so its room is all it has, in either build: the non-matching one
                        # gave it none once, and its labels (config/labels/) then fell on whatever ld put next (#3757)
                        base = f"__placed_{data_section_name(int(row['address'], 16))[1:]}"
                        lines += [f"    . = ALIGN({align:#x});"] if align else []
                        lines += [f"    {base} = .;", f"    . = {base} + {int(row['size'])};"]
                        continue
                    last = path == here[-1] and row is rows[-1] and int(row["fill"], 16) == 0
                    size = 0 if last else int(row["size"]) * padded
                    lines += placement(readies[row["source"]], data_section_name(int(row["address"], 16)), size,
                                       row["fill"], align)
                continue
            if start in placed:
                row = placed[start]
                # zeros at a section's end are left to the section's own, as the file only has those up to its file
                # alignment and the rest is virtual (_rwProcessorForceSinglePrecision's slot runs to 858000, the file's
                # _rwcseg to 857600)
                size = 0 if path == here[-1] and int(row["fill"], 16) == 0 else int(row["size"]) * padded
                lines += placement(readies[row["source"]], section_name(start), size, row["fill"], align)
            elif start in funclet_starts:
                row = funclet_starts[start]
                name = funclet_name(int(row["address"], 16))
                lines += placement(readies[row["source"]], name, int(row["funclet_size"]) * padded, row["funclet_fill"], align)
            elif start in imported:
                row = imported[start]
                lines += placement(thunk_object, thunks.section_name(start), int(row["size"]) * padded, row["fill"], align)
            elif path == RESOURCE_FILE:
                obj = os.path.relpath(RESOURCE_OBJECT, ROOT).replace(os.sep, "/")
                # named as a placed function's start is, which check-relocation.py maps addresses by
                lines += [f"    . = ALIGN({align:#x});"] if align else []
                lines.append("    __placed_resources = .;")
                lines += [f'    "{obj}"({section})' for section in inputs]
            elif start not in funclet_files:
                # the same spelling as the response file's, or ld on Windows loads the object a second time
                obj = os.path.relpath(object_path(path), ROOT).replace(os.sep, "/")
                lines += [f"    . = ALIGN({align:#x});"] if align else []
                lines += [f'    "{obj}"({section})' for section in inputs]
        lines.append("  }")
    if not fixed:
        lines.append("  .idata ALIGN(0x1000) : {")
        lines += [f"    SORT(*)({section})" for section in IMPORT_SECTIONS]
        lines.append("  }")
    lines.append("  /DISCARD/ : { " + " ".join(f"*({section})" for section in DISCARDED) + " }")
    lines.append("}")
    # two files can both use the same name
    contested = contested_aliases(aliases)
    for name, label in sorted({row["name"]: row["label"] for row in aliases}.items()):
        if name not in contested:
            lines.append(f'"{name}" = {quoted(label)};')
    lines.append("__fltused = 0;")
    lines.append("__except_list = 0;")
    # labels of a draft are only there in the builds it's in
    bases = {f"__placed_{section_name(address)[1:]}" for address in placed}
    bases |= {f"__placed_{funclet_name(address)[1:]}" for address in placed}
    bases |= {f"__placed_{data_section_name(address)[1:]}" for address in data}
    for row in read_rows(LABELS):
        if row["base"] in bases:
            lines.append(f'"{row["label"]}" = {row["base"]} + {row["offset"]};')
    lines += libraries.labels(library_rows)
    return lines


def linked_library_rows(fixed):
    """The library rows a link places: in the non-matching build, not the import tables imports.py writes, as ld writes
    its own from the import libraries there (the delay-load ones are still placed, as ld has none)."""
    rows = libraries.read()
    if fixed:
        return rows
    return {address: row for address, row in rows.items()
            if (row["library"], row["member"]) != (imports.LIBRARY, imports.TABLES)}


def draft_compile(rows, fixed):
    """Whether a file is compiled with NONMATCHING defined for a link: for a draft, and in the non-matching build, as
    before, for anything that isn't matching."""
    return any(row["status"] == "nonmatching" or (not fixed and row["status"] != MATCHING) for row in rows)


def link_with_ld(files, output, placed, fixed, padded, extra=(), name="", as_matching=False, run=True):
    """Links with a script made for this link, keeping a map of it next to the output. A link with a name has a script
    and objects of its own, so that it doesn't take another link's. as_matching compiles the files as the matching
    build does, wherever they go. Without run, everything is made but the link, and it returns the script."""
    readies = {}
    with_functions = {row["source"] for row in placed.values()}
    # a unit with only data (data_sources) is linked for its data alone; any other has to have a function placed
    matched = {row["source"] for row in read_rows(MATCHED)}
    data_only = {source for source in data_sources() - with_functions if source not in matched}
    sources = sorted(with_functions | data_only)
    placed_of = collections.defaultdict(list)
    for row in placed.values():
        placed_of[row["source"]].append(row)
    rows_of = {source: placed_of[source] for source in sources}
    data_of = collections.defaultdict(list)
    for row in read_data().values():
        if row["source"] not in rows_of:
            sys.exit(f"{row['source']} has data in config/data/ but no function placed from it")
        data_of[row["source"]].append(row)
    paths = compile_sources([(source, draft_compile(rows_of[source], fixed or as_matching)) for source in sources])
    # read once, as every object would read all of them again
    aliases = read_rows(ALIASES)
    contested = contested_aliases(aliases)
    aliased = {row["name"] for row in aliases}
    for source in sources:
        nonmatching = draft_compile(rows_of[source], fixed or as_matching)
        path = paths[source, nonmatching]
        if not path:
            sys.exit(f"{source} didn't compile")
        suffix = f".{name or 'original'}" if any(row["status"] != MATCHING for row in rows_of[source]) else ""
        ready = ready_object(path, rows_of[source], suffix, aliases, nonmatching or (not fixed),
                             data_of[source], source, contested, aliased)
        readies[source] = os.path.relpath(ready, ROOT).replace(os.sep, "/")
    os.makedirs(OBJ, exist_ok=True)
    library_objects = libraries.write(linked_library_rows(fixed))
    script = SCRIPT[:-3] + (f"_{name}" if name else "") + ".ld"
    with open(script, "w") as f:
        f.write("\n".join(script_lines(files, placed, readies, fixed, padded, aliases, library_objects)) + "\n")
    objects = [os.path.relpath(object_path(path), ROOT).replace(os.sep, "/") for path in asm_files(files, placed)]
    objects.append(os.path.relpath(thunks.write(THUNK_OBJECT), ROOT).replace(os.sep, "/"))
    if RESOURCE_FILE in files:
        objects.append(os.path.relpath(compile_resources(), ROOT).replace(os.sep, "/"))
    objects += sorted({os.path.relpath(path, ROOT).replace(os.sep, "/") for path in library_objects.values()})
    rsp = script[:-3] + ".rsp"
    with open(rsp, "w") as f:
        f.write("\n".join(objects + sorted(readies.values())) + "\n")
    if not run:
        return script
    flags = [script if flag == SCRIPT else flag for flag in LINK_FLAGS]
    result = subprocess.run(
        [LINKER, *flags, "-Map", output[:-4] + ".map", "-o", output, f"@{rsp}", *extra],
        cwd=ROOT, capture_output=True, text=True,
    )
    print(tail(result.stdout, 1500) + tail(result.stderr, 1500), end="")
    if fixed:
        # the map is left as it was, which --accept can't go by
        if result.returncode:
            open(LINK_FAILED, "w").close()
        elif os.path.exists(LINK_FAILED):
            os.remove(LINK_FAILED)
    if result.returncode:
        sys.exit("link failed")


def link(files, placed, linked, output, name="", rewritten=None, compact=None):
    """A matching build: linked, and given what no linker gives by tools/postlink.py's passes (the dump's IAT, the
    SecuROM pass over rewritten's functions, the game's headers, the file's end). Returns why the SecuROM pass couldn't
    rewrite a function, for those it couldn't."""
    import postlink

    if LINK7:
        if name:
            sys.exit(f"--link7 links the matching build only, not {name}'s trial link")
        image, image_map = link_with_link7(files, placed)
        # folders: where the SecuROM pass finds the objects of the functions it rewrites, as LINK's map doesn't name ld's
        return postlink.run(image, image_map, output, rewritten, compact, folders=[SRC_OBJ])
    link_with_ld(files, linked, placed, True, True, ["-s"], name)
    return postlink.run(linked, linked[:-4] + ".map", output, rewritten, compact)


def link_with_link7(files, placed):
    """--link7: the matching link by LINK 7.0 (link7.py) instead of ld, from the script and the objects ld would have
    been given. Returns LINK's exe and its map."""
    import link7

    script = link_with_ld(files, None, placed, True, True, run=False)
    # where ld's map would be, for the tools that read it: before the link, which reads build/obj/gta_sa.map's name
    # for nothing (it's given script_reference), so that a failed link leaves no ld map of an earlier build behind
    left = link7.write_layout(script, REFERENCE_LINK[:-4] + ".map")
    if left:
        sys.exit(f"link7.write_layout couldn't work out {left} of the script's names")
    link7.link(reference=link7.script_reference(script))
    return link7.OUTPUT, link7.OUTPUT[:-4] + ".map"


def link_nonmatching_with_link7():
    """--nonmatching --link7: the non-matching build linked by LINK 7.0 (link7.py --nonmatching), in the object order
    of the matching build's layout (build/obj/gta_sa.map, ld's map or write_layout's). Returns LINK's exe."""
    import link7

    if not os.path.exists(link7.MAP):
        sys.exit(f"{os.path.relpath(link7.MAP, ROOT)} is missing: the non-matching link by LINK takes its object order "
                 "from the matching build's, so run tools/build.py (or build.py --link7) once first")
    link7.link(nonmatching=True)
    return link7.NONMATCHING_OUTPUT


def import_libraries():
    """Makes import libraries for the DLLs no SDK has, and returns what to link against."""
    libraries = []
    for path in sorted(glob.glob(os.path.join(IMPORT_DEFINITIONS, "*.def"))):
        library = os.path.basename(path)[:-4] + ".lib"
        vc7.run("LIB.EXE", ["/NOLOGO", "/MACHINE:X86", f"/DEF:{vc7.winpath(path)}", f"/OUT:{library}"], OBJ)
        if not os.path.exists(os.path.join(OBJ, library)):
            sys.exit(f"no import library for {path}")
        libraries.append(os.path.join(OBJ, library))
    sdk = os.path.join(vc7.VC7, "PLATFORMSDK", "lib")
    found = {name.lower(): name for name in os.listdir(sdk)}
    return libraries + [os.path.join(sdk, found[library]) for library in SDK_LIBRARIES] + [VORBISFILE_LIBRARY, EAX_LIBRARY]


def link_nonmatching(files, output, placed=None, padded=False, as_matching=False):
    placed = read_placed(True) if placed is None else placed
    link_with_ld(files, output, placed, False, padded, ["--disable-reloc-section", *import_libraries()],
                 as_matching=as_matching)
    return output


def compare(output, target, expected):
    """Whether a build is what a target's sha256 says, and if not, where it differs from what expected() gives, which is
    None where the compact exe isn't: it isn't needed to build, it only tells where the difference is."""
    with open(output, "rb") as f:
        got = f.read()
    if hashlib.sha256(got).hexdigest() == wanted(target):
        return True
    print(f"{os.path.relpath(output, ROOT)} doesn't match {os.path.relpath(target, ROOT)}, sha256 {hashlib.sha256(got).hexdigest()}")
    original = expected()
    if original is not None:
        print(f"size {len(got)}, expected {len(original)}")
        different = [i for i in range(min(len(original), len(got))) if original[i] != got[i]]
        print(f"{len(different)} bytes differ, the first at file offsets {[hex(i) for i in different[:8]]}")
        # a file offset isn't an address: .text's is 0x400c00 less than its address, so reading one as an address lands
        # in an earlier function (dat14, 2026-11-21); this says where they are
        for where in describe_offsets(got, different):
            print(f"  {where}")
    return False


def describe_offsets(image, offsets, limit=8):
    """Each differing function (or section) of a PE image, from its file offsets: its address, its name in
    config/functions.csv and how many of the bytes are in it, the first `limit` of them."""
    pe = struct.unpack_from("<I", image, 0x3c)[0]
    count, optional = struct.unpack_from("<H", image, pe + 6)[0], struct.unpack_from("<H", image, pe + 20)[0]
    base = struct.unpack_from("<I", image, pe + 24 + 28)[0]
    sections = []
    for i in range(count):
        at = pe + 24 + optional + 40 * i
        name = image[at:at + 8].rstrip(b"\0").decode("latin-1")
        address, size, raw = struct.unpack_from("<I", image, at + 12)[0], *struct.unpack_from("<II", image, at + 16)
        sections.append((raw, raw + size, base + address, name))
    functions = []
    with open(os.path.join(ROOT, "config", "functions.csv"), newline="") as f:
        for row in csv.DictReader(f):
            functions.append((int(row["address"], 16), int(row["size"]), row["name"]))
    functions.sort()
    starts = [function[0] for function in functions]
    places = collections.OrderedDict()
    for offset in offsets:
        place = "the headers"
        for raw, end, address, name in sections:
            if raw <= offset < end:
                va = address + offset - raw
                i = bisect.bisect_right(starts, va) - 1
                if i >= 0 and va < functions[i][0] + functions[i][1]:
                    place = f"{functions[i][0]:x} {functions[i][2]}"
                else:
                    place = f"{name} {va:x}"
                break
        places[place] = places.get(place, 0) + 1
        if len(places) > limit:
            del places[place]
            break
    return [f"{place}: {n} bytes" for place, n in places.items()]


def main():
    global SHARED, LINK7
    # the link reads build/src and its siblings, which only this compiles into
    SHARED = True
    LINK7 = "--link7" in sys.argv or (LINK7_BY_DEFAULT and "--ld" not in sys.argv)
    if "--no-pch" in sys.argv:
        os.environ[PCH_VARIABLE] = "0"
    problems = missing_prerequisites(ld=not LINK7)
    if problems:
        sys.exit("\n".join(problems + ["the toolchain isn't all there: README.md's \"Getting started\" says where "
                                        "each piece comes from"]))
    nonmatching = "--nonmatching" in sys.argv
    files = nonmatching_sources() if nonmatching else sources()
    if nonmatching:
        placed = read_placed(True)
        if LINK7:
            # LINK links the matching build's objects of asm/ (its layout's), which that build assembled, and
            # link7.py compiles src/ for it
            print(f"built {os.path.relpath(link_nonmatching_with_link7(), ROOT)}")
            return
        if "--link-only" not in sys.argv:
            assemble(asm_files(files, placed))
        print(f"built {link_nonmatching(files, NONMATCHING_OUTPUT, placed)}")
        return
    compact_only = "--compact" in sys.argv
    import securom

    table = securom.read_table()
    problems = securom.stale(table)
    for problem in problems:
        print(problem)
    if problems:
        open(DOESNT_MATCH, "w").close()
        sys.exit("config/securom.csv isn't up to date with config/matched/: run tools/securom.py")
    # SecuROM's sequences and the bytes after a moved function's code come from asm/securom/, not from a game exe
    rewritten = securom.linked(table)
    placed = read_placed(rewritten=rewritten)
    common = asm_files(files, placed)
    missing = [path for path in common if not os.path.exists(os.path.join(ROOT, "asm", path))]
    if missing:
        open(DOESNT_MATCH, "w").close()
        sys.exit(f"{len(missing)} functions have no asm/ file and aren't linked from src/, the first {missing[0]}: a dual "
                 "or equivalent one config/securom.csv refuses needs its source put right, as its asm is gone")
    if "--link-only" not in sys.argv:
        assemble(common)
    compact = read_original()
    failed = link(files, placed, REFERENCE_LINK, REFERENCE, rewritten=rewritten, compact=compact)
    for address, why in sorted(failed.items()):
        print(f"the SecuROM pass can't rewrite {address:x}: {why}")
    matches = compare(REFERENCE, TARGET, read_original) and not failed
    if not matches and rewritten:
        print("if a dual or equivalent function's code changed, tools/securom.py says again which the pass can link")
    shutil.copyfile(REFERENCE, OUTPUT)
    if not compact_only and not normal(rewritten, "--normal-sha256" in sys.argv):
        matches = False
    # try-func.py takes the original's bytes from build/gta_sa_original.exe, which says nothing unless both pass
    if not matches:
        open(DOESNT_MATCH, "w").close()
        sys.exit(1)
    if os.path.exists(DOESNT_MATCH):
        os.remove(DOESNT_MATCH)
    print(f"{os.path.relpath(OUTPUT, ROOT)} matches {os.path.relpath(TARGET, ROOT)} with {len(rewritten)} of "
          f"{len(table)} dual and equivalent functions from src/ through the SecuROM pass "
          f"({sum(bool(row['sequences']) for row in rewritten.values())} with SecuROM's sequences from asm/securom/)"
          + ("" if compact_only else
             f", and {os.path.relpath(NORMAL_OUTPUT, ROOT)} matches {os.path.relpath(NORMAL_TARGET, ROOT)}"))
    print("matches")
    if OBJECT_CACHE:
        store_objects(common)


def normal(rewritten, write=False):
    """The normal exe, from the link the compact exe was made of (ld's or LINK's), with every pass of postlink.py's but
    the SecuROM one, its check against the compact exe (postlink.check_normal) and its sha256. Whether both pass; with
    write, a check that passes writes config/gta_sa_normal.sha256."""
    import postlink

    if LINK7:
        import link7

        image, image_map = link7.OUTPUT, link7.OUTPUT[:-4] + ".map"
    else:
        image, image_map = REFERENCE_LINK, REFERENCE_LINK[:-4] + ".map"
    postlink.run(image, image_map, NORMAL_OUTPUT, None)
    problems, inside, touched = postlink.check_normal(NORMAL_OUTPUT, REFERENCE,
                                                      postlink.securom_slots(image_map, rewritten, [SRC_OBJ]))
    for problem in problems:
        print(problem)
    if problems:
        print(f"{os.path.relpath(NORMAL_OUTPUT, ROOT)} isn't {os.path.relpath(REFERENCE, ROOT)}'s bytes outside the "
              "SecuROM pass's slots")
        return False
    print(f"{os.path.relpath(NORMAL_OUTPUT, ROOT)} is {os.path.relpath(REFERENCE, ROOT)}'s bytes but in {touched} of "
          f"the SecuROM pass's {len(rewritten)} slots ({inside} bytes), with none of the pass")
    if write:
        with open(NORMAL_OUTPUT, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        with open(NORMAL_TARGET, "w") as f:
            f.write(digest + "\n")
        print(f"wrote {os.path.relpath(NORMAL_TARGET, ROOT)}: {digest}")
    if compare(NORMAL_OUTPUT, NORMAL_TARGET, lambda: None):
        return True
    print("the check above passed, so if a dual or equivalent function's code changed, build.py --normal-sha256 writes "
          f"{os.path.relpath(NORMAL_TARGET, ROOT)} again")
    return False


if __name__ == "__main__":
    main()
