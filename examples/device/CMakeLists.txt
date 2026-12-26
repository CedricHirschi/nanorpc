# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

cmake_minimum_required(VERSION 3.16)
project(device C)

add_subdirectory(../.. nanorpc)

nanorpc_add_library(device_rpc device.proto PYTHON)

add_executable(server server.c device.c)
target_link_libraries(server PRIVATE device_rpc)
