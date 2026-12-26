# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# Use with add_subdirectory() or FetchContent. Provides:
#
#   nanorpc_add_library(<target> <proto>... [MAX_COUNT <n>] [PYTHON])
#     Library with the generated code for the service protos and the protos they
#     import, linked to nanorpc and nanopb.
#     MAX_COUNT  maximum number of commands per batch
#     PYTHON     also generate Python modules
#     All files are generated flat in ${CMAKE_CURRENT_BINARY_DIR}/<target>.
#
# Optional variables, set before adding this directory:
#   NANOPB_DIR            path to nanopb
#   NANORPC_GEN, NANORPC_NANOPB_GEN, NANORPC_PROTOC_PY
#                         generator commands as CMake lists, to use installed
#                         tools instead of `uv run`

cmake_minimum_required(VERSION 3.16...4.0)
project(nanorpc LANGUAGES C)

# Stores a setting or its default where nanorpc_add_library() finds it from any
# directory. The default itself is not cached, so it follows when nanorpc moves.
function(_nanorpc_setting name)
  if(NOT ${name})
    set(${name} ${ARGN})
  endif()
  set(_${name} ${${name}} CACHE INTERNAL "")
endfunction()

_nanorpc_setting(NANOPB_DIR ${nanorpc_SOURCE_DIR}/nanopb)
_nanorpc_setting(NANORPC_GEN uv run ${nanorpc_SOURCE_DIR}/nanorpc.py)
_nanorpc_setting(NANORPC_NANOPB_GEN uv run --with=protobuf --with=grpcio-tools ${_NANOPB_DIR}/generator/nanopb_generator.py)
_nanorpc_setting(NANORPC_PROTOC_PY uv run --with=grpcio-tools python -m grpc_tools.protoc)

add_custom_command(
  OUTPUT nanorpc.pb.c nanorpc.pb.h
  COMMAND ${_NANORPC_NANOPB_GEN} -I${nanorpc_SOURCE_DIR} -D ${nanorpc_BINARY_DIR} nanorpc.proto
  DEPENDS nanorpc.proto
  VERBATIM)

add_library(nanorpc STATIC EXCLUDE_FROM_ALL
  nanorpc.c
  ${_NANOPB_DIR}/pb_common.c
  ${_NANOPB_DIR}/pb_decode.c
  ${_NANOPB_DIR}/pb_encode.c
  ${nanorpc_BINARY_DIR}/nanorpc.pb.c
  ${nanorpc_BINARY_DIR}/nanorpc.pb.h)
target_include_directories(nanorpc PUBLIC ${nanorpc_SOURCE_DIR} ${_NANOPB_DIR} ${nanorpc_BINARY_DIR})

function(nanorpc_add_library target)
  cmake_parse_arguments(PARSE_ARGV 1 ARG "PYTHON" "MAX_COUNT" "")
  if(NOT ARG_UNPARSED_ARGUMENTS)
    message(FATAL_ERROR "nanorpc_add_library(${target}): no .proto files given")
  endif()

  set(out ${CMAKE_CURRENT_BINARY_DIR}/${target})
  file(MAKE_DIRECTORY ${out})

  set(max_count)
  if(ARG_MAX_COUNT)
    set(max_count -m ${ARG_MAX_COUNT})
  endif()

  # Protos are named relative to these include paths, so all output lands flat in ${out}
  set(includes -I${out})
  set(inputs)
  foreach(proto IN LISTS ARG_UNPARSED_ARGUMENTS)
    get_filename_component(proto ${proto} ABSOLUTE)
    get_filename_component(dir ${proto} DIRECTORY)
    file(GLOB options CONFIGURE_DEPENDS ${dir}/*.options)
    list(APPEND includes -I${dir})
    list(APPEND inputs ${proto} ${options})
  endforeach()
  list(APPEND includes -I${nanorpc_SOURCE_DIR} -I${_NANOPB_DIR}/generator/proto)
  list(REMOVE_DUPLICATES includes)
  list(REMOVE_DUPLICATES inputs)

  set(sources)
  set(py_protos nanorpc.proto nanopb.proto)
  set(py_outputs ${out}/nanorpc_pb2.py ${out}/nanopb_pb2.py)
  foreach(proto IN LISTS ARG_UNPARSED_ARGUMENTS)
    get_filename_component(proto ${proto} ABSOLUTE)
    get_filename_component(name ${proto} NAME_WLE)

    add_custom_command(
      OUTPUT ${out}/${name}.rpc.proto ${out}/${name}.rpc.options ${out}/${name}.rpc.server.c ${out}/${name}.rpc.server.h
      COMMAND ${_NANORPC_GEN} ${proto} ${includes} ${max_count} -o ${out}
      DEPENDS ${inputs} ${nanorpc_SOURCE_DIR}/nanorpc.py
      VERBATIM)
    add_custom_command(
      OUTPUT ${out}/${name}.pb.c ${out}/${name}.pb.h
      COMMAND ${_NANORPC_NANOPB_GEN} ${includes} -D ${out} ${name}.proto
      DEPENDS ${inputs}
      VERBATIM)
    add_custom_command(
      OUTPUT ${out}/${name}.rpc.pb.c ${out}/${name}.rpc.pb.h
      COMMAND ${_NANORPC_NANOPB_GEN} ${includes} -D ${out} ${name}.rpc.proto
      DEPENDS ${inputs} ${out}/${name}.rpc.proto ${out}/${name}.rpc.options ${nanorpc_SOURCE_DIR}/nanorpc.proto
      VERBATIM)

    foreach(file pb rpc.pb rpc.server)
      list(APPEND sources ${out}/${name}.${file}.c ${out}/${name}.${file}.h)
    endforeach()
    list(APPEND py_protos ${name}.proto ${name}.rpc.proto)
    # protoc maps "device.rpc.proto" to "device/rpc_pb2.py"
    list(APPEND py_outputs ${out}/${name}_pb2.py ${out}/${name}/rpc_pb2.py)
  endforeach()

  if(ARG_PYTHON)
    add_custom_command(
      OUTPUT ${py_outputs}
      COMMAND ${_NANORPC_PROTOC_PY} ${includes} --python_out=${out} --pyi_out=${out} ${py_protos}
      DEPENDS ${sources} ${nanorpc_SOURCE_DIR}/nanorpc.proto
      VERBATIM)
    list(APPEND sources ${py_outputs})
  endif()

  add_library(${target} STATIC ${sources})
  target_include_directories(${target} PUBLIC ${out})
  target_link_libraries(${target} PUBLIC nanorpc)
endfunction()
