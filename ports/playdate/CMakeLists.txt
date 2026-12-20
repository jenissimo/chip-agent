# Add this directory from a Playdate game after setting PLAYDATE_SDK_PATH.
add_library(proc_music_playdate STATIC pm_playdate.c pm_playdate_pd.c ../../native/pm.c)
target_include_directories(proc_music_playdate PUBLIC ${CMAKE_CURRENT_LIST_DIR} ${CMAKE_CURRENT_LIST_DIR}/../../native)
target_compile_definitions(proc_music_playdate PRIVATE PM_PLAYDATE_LUA)
if(DEFINED ENV{PLAYDATE_SDK_PATH})
    target_include_directories(proc_music_playdate PRIVATE "$ENV{PLAYDATE_SDK_PATH}/C_API")
endif()

# The standalone sample uses the same adapter but registers no Lua functions.
add_executable(proc_music_playdate_demo demo_main.c pm_playdate.c ../../native/pm.c)
target_include_directories(proc_music_playdate_demo PRIVATE ${CMAKE_CURRENT_LIST_DIR}/../../native)

# The studio, encoders and Node.js run on the host. Only link playback on device.
set(GBM_CORE "${CMAKE_CURRENT_LIST_DIR}/../../pmusic/gbm_core/core")
add_library(proc_music_gbm STATIC EXCLUDE_FROM_ALL
    gbm_playdate.c ${GBM_CORE}/chip.c ${GBM_CORE}/gbm.c ${GBM_CORE}/gbapu.c
    ${GBM_CORE}/vox.c ${GBM_CORE}/bank_codec.c)
target_include_directories(proc_music_gbm PUBLIC ${GBM_CORE} ${CMAKE_CURRENT_LIST_DIR})
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(proc_music_gbm PRIVATE -ffp-contract=off)
endif()
