cmake_minimum_required(VERSION 3.10)
project(kuka_rsi_controller)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(kuka_rsi_controller kuka_rsi_controller.cpp)

if(WIN32)
    target_link_libraries(kuka_rsi_controller ws2_32)
elseif(UNIX)
    # Link pthread for threading support (required for real-time scheduling)
    find_package(Threads REQUIRED)
    target_link_libraries(kuka_rsi_controller Threads::Threads)
    
    # Enable optimizations for release builds
    target_compile_options(kuka_rsi_controller PRIVATE
        $<$<CONFIG:Release>:-O3 -march=native -DNDEBUG>
    )
endif()
