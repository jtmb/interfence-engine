include_directories(${PROJECT_SOURCE_DIR}/tools/server ${CMAKE_CURRENT_BINARY_DIR})

# server-context containing the core server logic, used by llama-server and CLI

set(TARGET server-context)

add_library(${TARGET} STATIC
    ${PROJECT_SOURCE_DIR}/tools/server/server-chat.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-chat.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-task.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-task.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-queue.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-queue.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-common.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-common.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-decision.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-decision.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-context.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-context.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-realtime.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-realtime.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-stream.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-stream.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-tools.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-tools.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-mcp.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-mcp.h
    ${PROJECT_SOURCE_DIR}/tools/server/server-schema.cpp
    ${PROJECT_SOURCE_DIR}/tools/server/server-schema.h
)

if (BUILD_SHARED_LIBS)
    set_target_properties(${TARGET} PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()

target_include_directories(${TARGET} PRIVATE ${PROJECT_SOURCE_DIR}/tools/mtmd)
target_include_directories(${TARGET} PRIVATE ${PROJECT_SOURCE_DIR})
target_link_libraries(${TARGET} PUBLIC llama-common mtmd ${CMAKE_THREAD_LIBS_INIT})

