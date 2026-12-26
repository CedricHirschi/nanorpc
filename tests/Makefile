# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

BUILD = build

NANORPC_PROTOS = suite common
NANORPC_BUILD = $(BUILD)
include ../nanorpc.mk

SRC = test_server.c $(NANORPC_CORE) $(NANORPC_GEN_C)
CFLAGS = -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all

test: $(BUILD)/test_server $(BUILD)/test_server_short_enums
	$(BUILD)/test_server
	$(BUILD)/test_server_short_enums
	uv run test_generator.py

# ARM bare-metal compilers use the smallest type that fits an enum
$(BUILD)/test_server_short_enums: CFLAGS += -fshort-enums

$(BUILD)/test_server $(BUILD)/test_server_short_enums: $(SRC) $(NANORPC_DIR)/nanorpc.h $(NANORPC_GEN_H)
	gcc $(CFLAGS) -o $@ $(SRC) $(NANORPC_INC)

.PHONY: test clean

clean:
	rm -rf $(BUILD)
