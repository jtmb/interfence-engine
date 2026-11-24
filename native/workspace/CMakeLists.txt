cmake_minimum_required(VERSION 3.14...3.28) # for add_link_options and implicit target directories.
project("llama.cpp" C CXX)
include(CheckIncludeFileCXX)

### llama.cpp version
set(LLAMA_VERSION_MAJOR 0)
set(LLAMA_VERSION_MINOR 8)
set(LLAMA_VERSION_PATCH 0)
set(LLAMA_VERSION_BASE "${LLAMA_VERSION_MAJOR}.${LLAMA_VERSION_MINOR}.${LLAMA_VERSION_PATCH}")

# whether this is a development/nightly build
# set this to OFF when making a release from a release tag (vX.Y.Z)
# ref: https://github.com/ggml-org/ggml/discussions/1579
option(LLAMA_BUILD_IS_DEV "llama: dev build" ON)

if (LLAMA_BUILD_IS_DEV)
    set(LLAMA_VERSION "${LLAMA_VERSION_BASE}-dev")
else()
    # TODO: check that the current commit is tagged correctly according to the version specified above
    set(LLAMA_VERSION "${LLAMA_VERSION_BASE}")
endif()

message(STATUS "llama.cpp version: ${LLAMA_VERSION}")

#set(CMAKE_WARN_DEPRECATED YES)
set(CMAKE_WARN_UNUSED_CLI YES)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if (NOT XCODE AND NOT MSVC AND NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
    set_property(CACHE CMAKE_BUILD_TYPE PROPERTY STRINGS "Debug" "Release" "MinSizeRel" "RelWithDebInfo")
endif()

message("CMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE}")

# Add path to modules
list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake/")

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)

if (CMAKE_SOURCE_DIR STREQUAL CMAKE_CURRENT_SOURCE_DIR)
    set(LLAMA_STANDALONE ON)

    include(git-vars)
else()
    set(LLAMA_STANDALONE OFF)
endif()

option(LLAMA_USE_SYSTEM_GGML "Use system libggml" OFF)

option(LLAMA_WASM_MEM64 "llama: use 64-bit memory in WASM builds" ON)

if (EMSCRIPTEN)
    set(BUILD_SHARED_LIBS_DEFAULT OFF)

    # Use 64-bit memory to support backend_get_memory queries
    # TODO: analyze performance impact, see https://spidermonkey.dev/blog/2025/01/15/is-memory64-actually-worth-using
    if (LLAMA_WASM_MEM64)
      add_compile_options("-sMEMORY64=1")
      add_link_options("-sMEMORY64=1")
    endif()
    add_link_options("-sALLOW_MEMORY_GROWTH=1")

    option(LLAMA_WASM_SINGLE_FILE "llama: embed WASM inside the generated llama.js" OFF)
    option(LLAMA_BUILD_HTML "llama: build HTML file" ON)
    if (LLAMA_BUILD_HTML)
        set(CMAKE_EXECUTABLE_SUFFIX ".html")
    endif()
else()
    if (MINGW)
        set(BUILD_SHARED_LIBS_DEFAULT OFF)
    else()
        set(BUILD_SHARED_LIBS_DEFAULT ON)
    endif()
endif()

option(BUILD_SHARED_LIBS "build shared libraries" ${BUILD_SHARED_LIBS_DEFAULT})

if (WIN32)
    add_compile_definitions(_CRT_SECURE_NO_WARNINGS)
endif()

if (MSVC)
    add_compile_options("$<$<COMPILE_LANGUAGE:C>:/utf-8>")
    add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:/utf-8>")
    add_compile_options("$<$<COMPILE_LANGUAGE:C>:/bigobj>")
    add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:/bigobj>")
endif()

if (LLAMA_STANDALONE)
    # enable parallel builds for msbuild
    list(APPEND CMAKE_VS_GLOBALS UseMultiToolTask=true)
    list(APPEND CMAKE_VS_GLOBALS EnforceProcessCountAcrossBuilds=true)
endif()

if (CMAKE_SYSTEM_NAME STREQUAL "iOS")
    set(LLAMA_TOOLS_INSTALL_DEFAULT OFF)
else()
    set(LLAMA_TOOLS_INSTALL_DEFAULT ${LLAMA_STANDALONE})
endif()

# subprocess spawning isn't a supported/sandbox-friendly operation on mobile OSes or in WASM
if (CMAKE_SYSTEM_NAME STREQUAL "iOS" OR CMAKE_SYSTEM_NAME STREQUAL "Android" OR ANDROID
        OR CMAKE_SYSTEM_NAME STREQUAL "Emscripten" OR EMSCRIPTEN OR CMAKE_SYSTEM_NAME STREQUAL "WASI")
    set(LLAMA_SUBPROCESS_DEFAULT OFF)
else()
    set(LLAMA_SUBPROCESS_DEFAULT ON)
endif()

#
# option list
#

# debug
option(LLAMA_ALL_WARNINGS           "llama: enable all compiler warnings"                   ON)
option(LLAMA_ALL_WARNINGS_3RD_PARTY "llama: enable all compiler warnings in 3rd party libs" OFF)

# build
option(LLAMA_FATAL_WARNINGS "llama: enable -Werror flag" OFF)

# sanitizers
option(LLAMA_SANITIZE_THREAD    "llama: enable thread sanitizer"    OFF)
option(LLAMA_SANITIZE_ADDRESS   "llama: enable address sanitizer"   OFF)
option(LLAMA_SANITIZE_UNDEFINED "llama: enable undefined sanitizer" OFF)

# utils
option(LLAMA_BUILD_COMMON "llama: build common utils library" ${LLAMA_STANDALONE})

# extra artifacts
option(LLAMA_BUILD_TESTS     "llama: build tests"                                                                ${LLAMA_STANDALONE})
option(LLAMA_BUILD_TOOLS     "llama: build tools"                                                                ${LLAMA_STANDALONE})
option(LLAMA_BUILD_EXAMPLES  "llama: build examples"                                                             ${LLAMA_STANDALONE})
option(LLAMA_BUILD_SERVER    "llama: build server example"                                                       ${LLAMA_STANDALONE})
option(LLAMA_BUILD_APP       "llama: build the unified binary"                                                   ${LLAMA_STANDALONE})
option(LLAMA_BUILD_UI        "llama: build the embedded Web UI for server"                                       OFF)
option(LLAMA_USE_PREBUILT_UI "llama: use prebuilt UI from HF Bucket when available" ON)
option(LLAMA_CONNECT         "llama: include the llama-connect tool (downloads a prebuilt binary)"               OFF)

option(LLAMA_TOOLS_INSTALL "llama: install tools" ${LLAMA_TOOLS_INSTALL_DEFAULT})
option(LLAMA_TESTS_INSTALL "llama: install tests" ON)

# 3rd party libs
option(LLAMA_OPENSSL    "llama: use openssl to support HTTPS" ON)
option(LLAMA_SUBPROCESS "llama-common: use subprocess, required by server tools and server router mode" ${LLAMA_SUBPROCESS_DEFAULT})
option(LLAMA_LLGUIDANCE "llama-common: include LLGuidance library for structured output in common utils" OFF)


# Required for relocatable CMake package
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/build-info.cmake)
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/common.cmake)

if (NOT DEFINED LLAMA_BUILD_NUMBER)
    set(LLAMA_BUILD_NUMBER        ${BUILD_NUMBER})
endif()
if (NOT DEFINED LLAMA_BUILD_COMMIT)
    set(LLAMA_BUILD_COMMIT        ${BUILD_COMMIT})
endif()

# override ggml options
set(GGML_ALL_WARNINGS   ${LLAMA_ALL_WARNINGS})
set(GGML_FATAL_WARNINGS ${LLAMA_FATAL_WARNINGS})

# change the default for these ggml options
if (NOT DEFINED GGML_LLAMAFILE)
    set(GGML_LLAMAFILE_DEFAULT ON)
endif()

if (NOT DEFINED GGML_CUDA_GRAPHS)
    set(GGML_CUDA_GRAPHS_DEFAULT ON)
endif()

# transition helpers
function (llama_option_depr TYPE OLD)
    if (${OLD})
        set(NEW "${ARGV2}")
        if(NEW)
            message(${TYPE} "${OLD} is deprecated, use ${NEW} instead")
            set(${NEW} ON PARENT_SCOPE)
        else()
            message(${TYPE} "${OLD} is deprecated and will be ignored")
        endif()
    endif()
endfunction()

llama_option_depr(FATAL_ERROR LLAMA_CUBLAS              GGML_CUDA)
llama_option_depr(WARNING     LLAMA_CUDA                GGML_CUDA)
llama_option_depr(WARNING     LLAMA_METAL               GGML_METAL)
llama_option_depr(WARNING     LLAMA_METAL_EMBED_LIBRARY GGML_METAL_EMBED_LIBRARY)
llama_option_depr(WARNING     LLAMA_NATIVE              GGML_NATIVE)
llama_option_depr(WARNING     LLAMA_RPC                 GGML_RPC)
llama_option_depr(WARNING     LLAMA_SYCL                GGML_SYCL)
llama_option_depr(WARNING     LLAMA_SYCL_F16            GGML_SYCL_F16)
llama_option_depr(WARNING     LLAMA_CANN                GGML_CANN)
llama_option_depr(WARNING     LLAMA_CURL)

include("cmake/license.cmake")
license_add_file("llama.cpp" "LICENSE")

#
# compile options
#

# clang stores the modification time of the precompiled header sources inside the
# header and rejects it when they differ, so the timestamp is left out of it
add_compile_options(
    "$<$<COMPILE_LANG_AND_ID:C,Clang,IntelLLVM>:SHELL:-Xclang -fno-pch-timestamp>"
    "$<$<COMPILE_LANG_AND_ID:CXX,Clang,IntelLLVM>:SHELL:-Xclang -fno-pch-timestamp>")

#
# 3rd-party
#

if (LLAMA_USE_SYSTEM_GGML)
    message(STATUS "Using system-provided libggml, skipping ggml build")
    find_package(ggml REQUIRED)
    add_library(ggml ALIAS ggml::ggml)
endif()

if (NOT TARGET ggml AND NOT LLAMA_USE_SYSTEM_GGML)
    set(GGML_BUILD_NUMBER ${LLAMA_BUILD_NUMBER})
    set(GGML_BUILD_COMMIT ${LLAMA_BUILD_COMMIT})
    add_subdirectory(ggml)
    # ... otherwise assume ggml is added by a parent CMakeLists.txt
endif()

#
# build the library
#

add_subdirectory(src)

#
# utils, programs, examples and tests
#

add_subdirectory(vendor)

if (LLAMA_BUILD_COMMON)
    add_subdirectory(common)
endif()

if (LLAMA_BUILD_COMMON AND LLAMA_BUILD_TESTS AND NOT CMAKE_JS_VERSION)
    include(CTest)
    add_subdirectory(tests)
endif()

if (LLAMA_BUILD_COMMON AND LLAMA_BUILD_EXAMPLES)
    add_subdirectory(examples)
    add_subdirectory(pocs)
endif()

if (LLAMA_BUILD_COMMON AND LLAMA_BUILD_TOOLS)
    add_subdirectory(tools)
endif()

if (LLAMA_BUILD_APP)
    add_subdirectory(app)
endif()

# Standalone libmtmd build without pulling in the rest of the tools/ tree.
# Useful when packaging just the mtmd library for language bindings (e.g. an
# Apple XCFramework, or a WASM build). When the full tools build is enabled,
# mtmd is already built by the tools/ subdirectory above; this hook only fires
# when LLAMA_BUILD_TOOLS is OFF to avoid double-adding the target.
option(LLAMA_BUILD_MTMD "llama: build tools/mtmd library standalone" OFF)
if (LLAMA_BUILD_MTMD AND NOT (LLAMA_BUILD_COMMON AND LLAMA_BUILD_TOOLS))
    add_subdirectory(tools/mtmd)
endif()

#
# install
#

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

set(LLAMA_INCLUDE_INSTALL_DIR ${CMAKE_INSTALL_INCLUDEDIR} CACHE PATH "Location of header  files")
set(LLAMA_LIB_INSTALL_DIR     ${CMAKE_INSTALL_LIBDIR}     CACHE PATH "Location of library files")
set(LLAMA_BIN_INSTALL_DIR     ${CMAKE_INSTALL_BINDIR}     CACHE PATH "Location of binary  files")

set(LLAMA_PUBLIC_HEADERS
    ${CMAKE_CURRENT_SOURCE_DIR}/include/llama.h
    ${CMAKE_CURRENT_SOURCE_DIR}/include/llama-cpp.h)

set_target_properties(llama
    PROPERTIES
        PUBLIC_HEADER "${LLAMA_PUBLIC_HEADERS}")

install(TARGETS llama LIBRARY PUBLIC_HEADER)

if (LLAMA_BUILD_COMMON)
    install(TARGETS llama-common LIBRARY)
endif()

configure_package_config_file(
        ${CMAKE_CURRENT_SOURCE_DIR}/cmake/llama-config.cmake.in
        ${CMAKE_CURRENT_BINARY_DIR}/llama-config.cmake
    INSTALL_DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/llama
    PATH_VARS LLAMA_INCLUDE_INSTALL_DIR
              LLAMA_LIB_INSTALL_DIR
              LLAMA_BIN_INSTALL_DIR )

write_basic_package_version_file(
        ${CMAKE_CURRENT_BINARY_DIR}/llama-config-version.cmake
        VERSION ${LLAMA_VERSION}
    COMPATIBILITY SameMajorVersion)

install(FILES ${CMAKE_CURRENT_BINARY_DIR}/llama-config.cmake
              ${CMAKE_CURRENT_BINARY_DIR}/llama-config-version.cmake
        DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/llama)

configure_file(cmake/llama.pc.in
        "${CMAKE_CURRENT_BINARY_DIR}/llama.pc"
        @ONLY)

install(FILES "${CMAKE_CURRENT_BINARY_DIR}/llama.pc"
        DESTINATION ${CMAKE_INSTALL_LIBDIR}/pkgconfig)

add_executable(native-workspace-policy-test native-workspace-policy-test.cpp)
target_include_directories(native-workspace-policy-test PRIVATE ggml/src/ggml-vulkan)
target_compile_features(native-workspace-policy-test PRIVATE cxx_std_17)
add_executable(native-workspace-probe native-workspace-probe.cpp)
target_link_libraries(native-workspace-probe PRIVATE ggml-base ggml)
target_compile_features(native-workspace-probe PRIVATE cxx_std_17)

add_executable(native-sparse-kv-probe native-sparse-kv-probe.cpp)
target_link_libraries(native-sparse-kv-probe PRIVATE ggml-base ggml)
target_compile_features(native-sparse-kv-probe PRIVATE cxx_std_17)
add_executable(sparse-kv-ranges-test sparse-kv-ranges-test.cpp)
target_include_directories(sparse-kv-ranges-test PRIVATE ggml/src/ggml-vulkan)
target_compile_features(sparse-kv-ranges-test PRIVATE cxx_std_17)

add_executable(native-sparse-q8-probe native-sparse-q8-probe.cpp)
target_link_libraries(native-sparse-q8-probe PRIVATE ggml-base ggml)
target_compile_features(native-sparse-q8-probe PRIVATE cxx_std_17)

add_executable(native-llama-cache-probe native-llama-cache-probe.cpp)
target_link_libraries(native-llama-cache-probe PRIVATE ggml ggml-base llama)
target_compile_features(native-llama-cache-probe PRIVATE cxx_std_17)

add_executable(native-scheduler-cache-probe native-scheduler-cache-probe.cpp)
target_link_libraries(native-scheduler-cache-probe PRIVATE ggml ggml-base llama)
target_compile_features(native-scheduler-cache-probe PRIVATE cxx_std_17)

add_executable(native-rotation-cache-probe native-rotation-cache-probe.cpp)
target_link_libraries(native-rotation-cache-probe PRIVATE ggml ggml-base llama)
target_compile_features(native-rotation-cache-probe PRIVATE cxx_std_17)

if (NOT TARGET mtmd)
  add_subdirectory(tools/mtmd)
endif()
include(tools/server/request-pressure-components.cmake)
add_executable(request-pressure-fixture request-pressure-fixture.cpp)
target_include_directories(request-pressure-fixture PRIVATE tools/server tools/mtmd vendor/cpp-httplib)
target_link_libraries(request-pressure-fixture PRIVATE server-context vendor::cpp-httplib)
if (WIN32)
  target_link_libraries(server-context PUBLIC psapi)
  target_link_libraries(request-pressure-fixture PRIVATE ws2_32)
endif()
target_compile_features(request-pressure-fixture PRIVATE cxx_std_17)

if (STRATA_REQUEST_NATIVE_STATE_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Native-state fixture requires CPU static build")
  endif()
  add_executable(request-launch-fixture request-launch-fixture.cpp)
  target_include_directories(request-launch-fixture PRIVATE src tools/server tools/mtmd vendor/cpp-httplib)
  target_link_libraries(request-launch-fixture PRIVATE server-context vendor::cpp-httplib)
  target_compile_features(request-launch-fixture PRIVATE cxx_std_17)
  if (WIN32)
    target_link_libraries(request-launch-fixture PRIVATE ws2_32 psapi)
  endif()
endif()

if (STRATA_NATIVE_SAMPLER_OWNER_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Sampler owner fixture requires CPU static build")
  endif()
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_SAMPLER_OWNER_FIXTURE=1)
  target_include_directories(llama-common PRIVATE ${PROJECT_SOURCE_DIR}/src ${PROJECT_SOURCE_DIR}/tools/server)
  add_executable(sampler-owner-fixture sampler-owner-fixture.cpp)
  target_link_libraries(sampler-owner-fixture PRIVATE llama-common)
  target_compile_features(sampler-owner-fixture PRIVATE cxx_std_17)
endif()

if (STRATA_NATIVE_SLOT_OWNER_FIXTURE)
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_SLOT_OWNER_FIXTURE=1)
  target_compile_definitions(server-context PRIVATE STRATA_NATIVE_SLOT_OWNER_FIXTURE=1)
  target_link_libraries(sampler-owner-fixture PRIVATE server-context vendor::cpp-httplib)
endif()

if (STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "MTP control checkpoint fixture requires CPU static build")
  endif()
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_MTP_CONTROL_CHECKPOINT_FIXTURE=1)
  add_executable(mtp-control-checkpoint-fixture mtp-control-checkpoint-fixture.cpp)
  target_link_libraries(mtp-control-checkpoint-fixture PRIVATE server-context vendor::cpp-httplib)
  target_compile_features(mtp-control-checkpoint-fixture PRIVATE cxx_std_17)
endif()

# Clone callbacks can throw through the C API; keep C++ owner unwinding enabled.
if (MSVC)
  target_compile_options(llama PRIVATE /EHc-)
  target_compile_options(llama-common PRIVATE /EHc-)
endif()

if (STRATA_CONTEXT_PARTIAL_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN)
    message(FATAL_ERROR "Partial context fixture requires CPU static build")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_CONTEXT_PARTIAL_FIXTURE=1)
  add_executable(context-partial-fixture context-partial-fixture.cpp)
  target_compile_features(context-partial-fixture PRIVATE cxx_std_17)
  target_link_libraries(context-partial-fixture PRIVATE llama)
endif()

if (STRATA_CONTEXT_PARTIAL_FIXTURE)
  target_compile_definitions(llama-common PRIVATE STRATA_CONTEXT_GROUP_FIXTURE=1)
  target_link_libraries(context-partial-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()

if (STRATA_NATIVE_MTP_PROCESS_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_CONTEXT_PARTIAL_FIXTURE)
    message(FATAL_ERROR "MTP processing fixture requires existing CPU/static context fixture")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_NATIVE_MTP_PROCESS_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_NATIVE_MTP_PROCESS_FIXTURE=1)
  add_executable(mtp-processing-fixture mtp-processing-fixture.cpp)
  target_compile_features(mtp-processing-fixture PRIVATE cxx_std_17)
  target_link_libraries(mtp-processing-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()

if (STRATA_VULKAN_BRIDGE_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR GGML_BACKEND_DL OR NOT GGML_CPU)
    message(FATAL_ERROR "Bridge fixture must reuse static CPU libraries, not rebuild the Vulkan backend")
  endif()
  add_executable(vulkan-bridge-fixture vulkan-bridge-fixture.cpp)
  target_include_directories(vulkan-bridge-fixture PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
  target_compile_features(vulkan-bridge-fixture PRIVATE cxx_std_17)
  target_link_libraries(vulkan-bridge-fixture PRIVATE ggml ggml-cpu)
endif()

if (STRATA_GPU_MTP_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_NATIVE_MTP_PROCESS_FIXTURE)
    message(FATAL_ERROR "GPU MTP fixture requires static CPU build and explicit pinned dynamic backend")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_GPU_MTP_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_GPU_MTP_FIXTURE=1)
  add_executable(gpu-mtp-fixture gpu-mtp-fixture.cpp)
  target_compile_features(gpu-mtp-fixture PRIVATE cxx_std_17)
  target_link_libraries(gpu-mtp-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()

if (STRATA_GPU_CHECKPOINT_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_GPU_MTP_FIXTURE)
    message(FATAL_ERROR "Quiescent checkpoint fixture requires owned static CPU build and pinned dynamic Vulkan")
  endif()
  target_compile_definitions(llama PRIVATE STRATA_GPU_CHECKPOINT_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_GPU_CHECKPOINT_FIXTURE=1)
  add_executable(gpu-checkpoint-fixture gpu-checkpoint-fixture.cpp)
  target_compile_features(gpu-checkpoint-fixture PRIVATE cxx_std_17)
  target_link_libraries(gpu-checkpoint-fixture PRIVATE llama-common server-context vendor::cpp-httplib)
endif()

if (STRATA_SERVER_COMPUTE_OWNER_FIXTURE)
  if (BUILD_SHARED_LIBS OR GGML_VULKAN OR NOT STRATA_GPU_CHECKPOINT_FIXTURE)
    message(FATAL_ERROR "Server owner probe reuses the owned static CPU fixture build")
  endif()
  target_compile_definitions(server-context PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
  target_compile_definitions(llama-common PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
  target_include_directories(server-context PRIVATE ${PROJECT_SOURCE_DIR}/src ${PROJECT_SOURCE_DIR}/common)
  add_executable(server-compute-owner-fixture server-compute-owner-fixture.cpp)
  target_include_directories(server-compute-owner-fixture PRIVATE ${PROJECT_SOURCE_DIR})
  target_compile_features(server-compute-owner-fixture PRIVATE cxx_std_17)
  target_link_libraries(server-compute-owner-fixture PRIVATE server-context llama-common vendor::cpp-httplib)
endif()

target_compile_definitions(llama PRIVATE STRATA_SERVER_COMPUTE_OWNER_FIXTURE=1)
