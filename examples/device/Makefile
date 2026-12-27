# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

BUILD = build
CLIENT = client.py

NANORPC_PROTOS = device
NANORPC_BUILD = $(BUILD)
include ../../nanorpc.mk

SERVER_SRC = server.c device.c $(NANORPC_CORE) $(NANORPC_GEN_C)

all: $(BUILD)/server $(NANORPC_GEN_PY)

run: all
	$(BUILD)/server & pid=$$!; sleep 0.2; uv run $(CLIENT); rc=$$?; kill $$pid; exit $$rc

$(BUILD)/server: $(SERVER_SRC) device.h $(NANORPC_DIR)/nanorpc.h $(NANORPC_GEN_H)
	gcc -Wall -Wextra -o $@ $(SERVER_SRC) -I. $(NANORPC_INC)

.PHONY: all run clean

clean:
	rm -rf $(BUILD)
