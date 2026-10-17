// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#include "device.h"

#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <time.h>

int device_read_register(uint32_t address, uint32_t *value) {
  if (value == NULL) {
    return -EINVAL;
  }

  // Replace with actual hardware access.
  *value = address % 256;
  printf("[DEV] Read 0x%08x: 0x%08x\n", address, *value);

  return 0;
}

int device_write_register(uint32_t address, uint32_t value) {
  // Replace with actual hardware access.
  printf("[DEV] Write 0x%08x: 0x%08x\n", address, value);

  return 0;
}

int device_reset(uint32_t code, uint32_t *timestamp, const char **reason) {
  if (timestamp == NULL || reason == NULL) {
    return -EINVAL;
  }

  // Replace with actual hardware access. Codes match device.ResetCode.
  switch (code) {
  case 1:
    *reason = "soft reset";
    break;
  case 2:
    *reason = "hard reset";
    break;
  default:
    return -EINVAL;
  }

  *timestamp = (uint32_t)time(NULL);
  printf("[DEV] Reset %u: %s\n", code, *reason);

  return 0;
}
