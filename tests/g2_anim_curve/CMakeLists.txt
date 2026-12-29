# Standalone test for the animation curve maths. Needs no game code or Boost.
# cmake -S tests/g2_anim_curve -B build/g2_anim_curve_test
# cmake --build build/g2_anim_curve_test --config RelWithDebInfo
cmake_minimum_required(VERSION 3.10)
project(g2_anim_curve_test CXX)

set(CMAKE_CXX_STANDARD 11)
add_executable(g2_anim_curve_test main.cpp)
target_include_directories(g2_anim_curve_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../../shared/rd-rend2")
if(MSVC)
	target_compile_options(g2_anim_curve_test PRIVATE /W4)
endif()
