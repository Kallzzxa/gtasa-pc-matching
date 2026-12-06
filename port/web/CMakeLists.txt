# WebAssembly (Emscripten) port of GTA: San Andreas PC, reusing the 32-bit Linux/SDL2/GLES2 port layer.
# Build with:
#   emcmake cmake -S port/web -B build/web -G Ninja -DCMAKE_BUILD_TYPE=Release
#   cmake --build build/web
cmake_minimum_required(VERSION 3.16)
project(gtasa-web C CXX)

if(NOT EMSCRIPTEN)
  message(FATAL_ERROR "port/web must be configured with emcmake cmake (Emscripten)")
endif()

get_filename_component(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/../.. ABSOLUTE)
set(LINUX_PORT ${ROOT}/port/linux)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

set(GTASA_RW_INCLUDE "${ROOT}/deps/rw36/RW36/Graphics/rwsdk/include/d3d9" CACHE PATH "RenderWare 3.6 SDK headers")
if(NOT EXISTS "${GTASA_RW_INCLUDE}/rwcore.h")
  message(FATAL_ERROR "No rwcore.h in GTASA_RW_INCLUDE (${GTASA_RW_INCLUDE}): fetch deps/ first")
endif()

include(${LINUX_PORT}/platform-units.cmake)

file(GLOB_RECURSE GAME_SOURCES RELATIVE ${ROOT} CONFIGURE_DEPENDS ${ROOT}/src/Game/*.cpp ${ROOT}/src/Game/*.c)
file(GLOB_RECURSE RW_SOURCES RELATIVE ${ROOT} CONFIGURE_DEPENDS ${ROOT}/src/RenderWare/*.c)
foreach(list GAME_SOURCES RW_SOURCES)
  set(kept)
  foreach(source ${${list}})
    list(FIND GTASA_PLATFORM_UNITS ${source} index)
    if(index EQUAL -1)
      list(APPEND kept ${ROOT}/${source})
    endif()
  endforeach()
  set(${list} ${kept})
endforeach()

set(WEB_INCLUDE ${CMAKE_CURRENT_SOURCE_DIR}/include)
set(PORT_INCLUDE ${LINUX_PORT}/include)
add_library(gtasa_port_flags INTERFACE)
target_compile_definitions(gtasa_port_flags INTERFACE PLATFORM_LINUX GTA_PORT NONMATCHING NOASM)
target_compile_options(gtasa_port_flags INTERFACE
  -O2 -pthread -fno-strict-aliasing
  "SHELL:-isystem ${WEB_INCLUDE}" "SHELL:-isystem ${PORT_INCLUDE}" "SHELL:-include ${PORT_INCLUDE}/gtasa_linux_compat.h"
  "SHELL:-sUSE_SDL=2"
  $<$<COMPILE_LANGUAGE:CXX>:-std=gnu++98 -fno-exceptions -fno-rtti -fdelayed-template-parsing -Wno-narrowing>
  $<$<COMPILE_LANGUAGE:C>:-std=gnu99>
  -Wno-format-security -Wno-ignored-attributes)
target_include_directories(gtasa_port_flags INTERFACE ${ROOT}/src)
target_include_directories(gtasa_port_flags SYSTEM INTERFACE ${GTASA_RW_INCLUDE})

function(gtasa_quote_folders)
  foreach(source ${ARGN})
    get_filename_component(folder ${source} DIRECTORY)
    set_property(SOURCE ${source} APPEND PROPERTY COMPILE_OPTIONS "-iquote${folder}")
  endforeach()
endfunction()
gtasa_quote_folders(${GAME_SOURCES} ${RW_SOURCES})

set(GAME_CXX_OPTIONS -funsigned-char -include ${ROOT}/src/Game/precompiled.h)
foreach(source ${GAME_SOURCES})
  if(source MATCHES "/src/Game/")
    if(source MATCHES "\\.cpp$")
      set_property(SOURCE ${source} APPEND PROPERTY COMPILE_OPTIONS ${GAME_CXX_OPTIONS})
    else()
      set_property(SOURCE ${source} APPEND PROPERTY COMPILE_OPTIONS -funsigned-char)
    endif()
  endif()
endforeach()

add_library(gtasa_game OBJECT ${GAME_SOURCES})
target_link_libraries(gtasa_game PRIVATE gtasa_port_flags)
add_library(gtasa_renderware OBJECT ${RW_SOURCES})
target_link_libraries(gtasa_renderware PRIVATE gtasa_port_flags)

# Third-party libraries (libjpeg, zlib, libpng) patched for GTA SA
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(THIRDPARTY_OUT ${CMAKE_CURRENT_BINARY_DIR}/thirdparty)
execute_process(COMMAND ${Python3_EXECUTABLE} ${LINUX_PORT}/tools/thirdparty.py ${THIRDPARTY_OUT}
                RESULT_VARIABLE thirdparty_result)
if(NOT thirdparty_result EQUAL 0)
  message(FATAL_ERROR "tools/thirdparty.py failed (${thirdparty_result})")
endif()
file(GLOB JPEG_SOURCES ${THIRDPARTY_OUT}/jpeg-6b/j*.c)
list(FILTER JPEG_SOURCES EXCLUDE REGEX "/(jmemansi|jmemdos|jmemmac|jmemname)\\.c$")
file(GLOB ZLIB_SOURCES ${THIRDPARTY_OUT}/zlib-1.1.3/*.c)
file(GLOB PNG_SOURCES ${THIRDPARTY_OUT}/libpng-1.0.12/png*.c)
set_source_files_properties(${JPEG_SOURCES} PROPERTIES LANGUAGE CXX COMPILE_OPTIONS "-funsigned-char")
add_library(gtasa_thirdparty OBJECT ${JPEG_SOURCES} ${ZLIB_SOURCES} ${PNG_SOURCES})
target_link_libraries(gtasa_thirdparty PRIVATE gtasa_port_flags)
target_include_directories(gtasa_thirdparty PRIVATE ${THIRDPARTY_OUT}/zlib-1.1.3)
target_compile_definitions(gtasa_thirdparty PRIVATE PNG_USER_MEM_SUPPORTED PNG_NO_STDIO PNG_NO_PROGRESSIVE_READ
                           PNG_NO_WRITE_tIME)
target_compile_options(gtasa_thirdparty PRIVATE -w)

# RWMBR GL ES 2 renderer -> WebGL
set(RENDERER_DIR ${LINUX_PORT}/renderer)
file(GLOB RENDERER_SOURCES
     ${RENDERER_DIR}/RWMBR/SDK/driver/mbr/*.cpp
     ${RENDERER_DIR}/RWMBR/SDK/rq/*.cpp
     ${RENDERER_DIR}/RWMBR/SDK/rq/es2/*.cpp
     ${RENDERER_DIR}/RWMBR/SDK/gl2toes2/*.cpp
     ${RENDERER_DIR}/RWMBR/SDK/world/pipe/p2/mbr/*.cpp
     ${RENDERER_DIR}/RWMBR/SDK/src/pipe/p2/mbr/*.cpp
     ${RENDERER_DIR}/glue/*.cpp)
add_library(gtasa_renderer OBJECT ${RENDERER_SOURCES})
target_link_libraries(gtasa_renderer PRIVATE gtasa_port_flags)
target_include_directories(gtasa_renderer PRIVATE ${RENDERER_DIR} ${ROOT}/src/Game ${ROOT}/src/RenderWare)
set_source_files_properties(${RENDERER_SOURCES} PROPERTIES COMPILE_OPTIONS "-std=gnu++11;-w")
set_property(SOURCE ${RENDERER_DIR}/RWMBR/SDK/gl2toes2/ImplShaderCache.cpp APPEND PROPERTY COMPILE_OPTIONS
             ${GAME_CXX_OPTIONS})

# Platform layer (SDL2 + GLES2 + stubs)
set(PLATFORM_GAME_SOURCES
    ${LINUX_PORT}/platform/osw_linux.cpp
    ${LINUX_PORT}/platform/cdstream_linux.cpp
    ${LINUX_PORT}/platform/aliases.cpp
    ${LINUX_PORT}/platform/window_sdl2.cpp
    ${LINUX_PORT}/stubs/render_null.cpp
    ${LINUX_PORT}/stubs/audio_null.cpp)
set(PLATFORM_SOURCES
    ${LINUX_PORT}/platform/win32.cpp
    ${LINUX_PORT}/platform/crt.c
    ${LINUX_PORT}/platform/paths.cpp
    ${LINUX_PORT}/platform/settings.cpp
    ${LINUX_PORT}/stubs/movie_null.cpp
    ${LINUX_PORT}/stubs/vorbis_null.c
    ${PLATFORM_GAME_SOURCES})
add_library(gtasa_platform OBJECT ${PLATFORM_SOURCES})
target_link_libraries(gtasa_platform PRIVATE gtasa_port_flags)
target_include_directories(gtasa_platform PRIVATE ${ROOT}/src/Game ${ROOT}/src/RenderWare ${LINUX_PORT}/platform)
foreach(source ${PLATFORM_GAME_SOURCES})
  set_property(SOURCE ${source} APPEND PROPERTY COMPILE_OPTIONS ${GAME_CXX_OPTIONS})
endforeach()
set_property(SOURCE ${LINUX_PORT}/stubs/render_null.cpp APPEND PROPERTY COMPILE_DEFINITIONS GTASA_PORT_GLES2)

# Final WebAssembly output: gta_sa.js + gta_sa.wasm (+ gta_sa.worker.js)
add_executable(gta_sa
               $<TARGET_OBJECTS:gtasa_game>
               $<TARGET_OBJECTS:gtasa_renderware>
               $<TARGET_OBJECTS:gtasa_thirdparty>
               $<TARGET_OBJECTS:gtasa_platform>
               $<TARGET_OBJECTS:gtasa_renderer>)
set_target_properties(gta_sa PROPERTIES
  LINKER_LANGUAGE CXX
  SUFFIX ".js")
target_link_libraries(gta_sa PRIVATE gtasa_port_flags)
target_link_options(gta_sa PRIVATE
  -O2
  -pthread
  -sUSE_SDL=2
  -sFULL_ES2=1
  -sMAX_WEBGL_VERSION=2
  -sOFFSCREENCANVAS_SUPPORT=1
  -sPROXY_TO_PTHREAD=1
  -sINVOKE_RUN=0
  -sEXIT_RUNTIME=0
  -sALLOW_MEMORY_GROWTH=1
  -sINITIAL_MEMORY=268435456
  -sMAXIMUM_MEMORY=2147483648
  -sSTACK_SIZE=4194304
  -sPTHREAD_POOL_SIZE=4
  -sFORCE_FILESYSTEM=1
  "-sEXPORTED_RUNTIME_METHODS=['FS','IDBFS','callMain','ENV']"
  -lidbfs.js)
