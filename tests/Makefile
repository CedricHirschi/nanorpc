# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

BUILD = build
ARM_CC = arm-none-eabi-gcc

NANORPC_PROTOS = suite common
NANORPC_BUILD = $(BUILD)
include ../nanorpc.mk

SRC = $(NANORPC_CORE) $(NANORPC_GEN_C)
CFLAGS = -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all

test: $(BUILD)/test_server $(BUILD)/test_server_short_enums $(BUILD)/rpc_stdio $(NANORPC_GEN_PY)
	$(BUILD)/test_server
	$(BUILD)/test_server_short_enums
	uv run test_generator.py
	uv run test_xmlrpc.py

# ARM bare-metal compilers use the smallest type that fits an enum
$(BUILD)/test_server_short_enums: CFLAGS += -fshort-enums

$(BUILD)/test_server $(BUILD)/test_server_short_enums: test_server.c
$(BUILD)/rpc_stdio: rpc_stdio.c

$(BUILD)/test_server $(BUILD)/test_server_short_enums $(BUILD)/rpc_stdio: $(SRC) $(NANORPC_DIR)/nanorpc.h $(NANORPC_GEN_H)
	gcc $(CFLAGS) -o $@ $(filter %.c,$^) $(NANORPC_INC)

# Only compiles, to catch warnings and missing definitions on bare-metal ARM
arm: $(BUILD)/arm-cortex-m0.o $(BUILD)/arm-cortex-m4.o

$(BUILD)/arm-%.o: $(SRC) $(NANORPC_DIR)/nanorpc.h $(NANORPC_GEN_H)
	$(ARM_CC) -mcpu=$* -mthumb -Os -Wall -Wextra -Werror -r -nostdlib -o $@ $(filter %.c,$^) $(NANORPC_INC)

.PHONY: test arm clean

clean:
	rm -rf $(BUILD)
