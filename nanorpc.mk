# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# This is an include file for Makefiles. It provides rules for generating
# nanorpc services out of .proto files, as well as the path to nanorpc core.
#
# Set before including:
#   NANORPC_PROTOS  service .proto files and the ones they import, in the current directory, without extension
#   NANORPC_BUILD   output directory for generated files (default: build)
#
# Provides:
#   NANORPC_CORE    nanorpc and nanopb core sources
#   NANORPC_GEN_C   generated C sources (nanopb messages and server stubs)
#   NANORPC_GEN_H   generated C headers
#   NANORPC_GEN_PY  generated Python modules
#   NANORPC_INC     compiler include flags for all of the above

# Path to the nanorpc root directory
NANORPC_DIR := $(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST))))

# Provides NANOPB_DIR and NANOPB_CORE
NANOPB_DIR ?= $(NANORPC_DIR)/nanopb
include $(NANOPB_DIR)/extra/nanopb.mk

NANORPC_BUILD ?= build

NANORPC_CORE = $(NANORPC_DIR)/nanorpc.c $(NANOPB_CORE)
NANORPC_GEN_C = $(NANORPC_BUILD)/nanorpc.pb.c $(foreach p,$(NANORPC_PROTOS),$(NANORPC_BUILD)/$(p).pb.c $(NANORPC_BUILD)/$(p).rpc.pb.c $(NANORPC_BUILD)/$(p).rpc.server.c)
NANORPC_GEN_H = $(NANORPC_GEN_C:.c=.h)
NANORPC_GEN_PY = $(NANORPC_BUILD)/nanorpc_pb2.py $(NANORPC_BUILD)/nanopb_pb2.py $(foreach p,$(NANORPC_PROTOS),$(NANORPC_BUILD)/$(p)_pb2.py $(NANORPC_BUILD)/$(p)/rpc_pb2.py)
NANORPC_INC = -I$(NANORPC_DIR) -I$(NANOPB_DIR) -I$(NANORPC_BUILD)

# Protos are named relative to these include paths, so all output lands flat in $(NANORPC_BUILD)
NANORPC_PROTO_INC = -I$(NANORPC_BUILD) -I$(NANORPC_DIR) -I$(NANOPB_DIR)/generator/proto -I.
NANORPC_GEN ?= uv run $(NANORPC_DIR)/nanorpc.py
NANORPC_NANOPB_GEN ?= uv run --with=protobuf --with=grpcio-tools $(NANOPB_DIR)/generator/nanopb_generator.py
NANORPC_PROTOC_PY ?= uv run --with=grpcio-tools python -m grpc_tools.protoc

vpath nanorpc.proto $(NANORPC_DIR)
vpath nanopb.proto $(NANOPB_DIR)/generator/proto

# Pattern rules (not explicit ones) so multiple targets run the recipe once
$(NANORPC_BUILD)/%.rpc.proto $(NANORPC_BUILD)/%.rpc.options $(NANORPC_BUILD)/%.rpc.server.h $(NANORPC_BUILD)/%.rpc.server.c: %.proto $(NANORPC_DIR)/nanorpc.py
	$(NANORPC_GEN) $< $(NANORPC_PROTO_INC) -o $(NANORPC_BUILD)

$(NANORPC_BUILD)/%.rpc.pb.h $(NANORPC_BUILD)/%.rpc.pb.c: $(NANORPC_BUILD)/%.rpc.proto $(NANORPC_BUILD)/%.rpc.options nanorpc.proto $(wildcard *.options)
	$(NANORPC_NANOPB_GEN) $(NANORPC_PROTO_INC) -D $(NANORPC_BUILD) $*.rpc.proto

$(NANORPC_BUILD)/%.pb.h $(NANORPC_BUILD)/%.pb.c: %.proto $(wildcard *.options)
	@mkdir -p $(NANORPC_BUILD)
	$(NANORPC_NANOPB_GEN) $(NANORPC_PROTO_INC) -D $(NANORPC_BUILD) $*.proto

# protoc maps "device.rpc.proto" to "device/rpc_pb2.py" (import as `from device import rpc_pb2`)
$(NANORPC_BUILD)/%/rpc_pb2.py $(NANORPC_BUILD)/%/rpc_pb2.pyi: $(NANORPC_BUILD)/%.rpc.proto nanorpc.proto
	$(NANORPC_PROTOC_PY) $(NANORPC_PROTO_INC) --python_out=$(NANORPC_BUILD) --pyi_out=$(NANORPC_BUILD) $*.rpc.proto

$(NANORPC_BUILD)/%_pb2.py $(NANORPC_BUILD)/%_pb2.pyi: %.proto
	@mkdir -p $(NANORPC_BUILD)
	$(NANORPC_PROTOC_PY) $(NANORPC_PROTO_INC) --python_out=$(NANORPC_BUILD) --pyi_out=$(NANORPC_BUILD) $*.proto

# Keep intermediate generated files (.rpc.proto, .options) for inspection
.SECONDARY: $(foreach p,$(NANORPC_PROTOS),$(NANORPC_BUILD)/$(p).rpc.proto $(NANORPC_BUILD)/$(p).rpc.options)
