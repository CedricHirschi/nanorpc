// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int device_read_register(uint32_t address, uint32_t *value);
int device_write_register(uint32_t address, uint32_t value);
int device_reset(uint32_t code, uint32_t *timestamp, const char **reason);

#ifdef __cplusplus
}
#endif
