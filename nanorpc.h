// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <pb.h>

#include "nanorpc.pb.h"

#ifdef __cplusplus
extern "C" {
#endif

// Batch policy shared by all generated services
typedef struct {
  bool stop_on_error;
  bool aborted;
  nanorpc_Status status; // First error in the batch, OK if none
} nanorpc_batch_t;

// An empty batch starts with status EINVAL
void nanorpc_batch_init(nanorpc_batch_t *batch, bool stop_on_error, pb_size_t count);

// Returns false if the command must be skipped, *status is then ECANCELED
bool nanorpc_batch_begin(nanorpc_batch_t *batch, nanorpc_Status *status);

// Records a handler result (0 or -errno) and returns it as a Status
nanorpc_Status nanorpc_batch_end(nanorpc_batch_t *batch, int rc);

// Maps 0 or -errno to a Status, codes not in the enum become EIO
nanorpc_Status nanorpc_status_from_errno(int rc);

// Return 0 or -EBADMSG / -EMSGSIZE
int nanorpc_decode(const uint8_t *rx, size_t rx_len, const pb_msgdesc_t *fields, void *msg);
int nanorpc_encode(uint8_t *tx, size_t tx_cap, size_t *tx_len, const pb_msgdesc_t *fields, const void *msg);

// For string fields without max_size: set .funcs.encode to this and .arg to the string.
// The string must stay valid and unchanged until the generated handle() returns
bool nanorpc_encode_string(pb_ostream_t *stream, const pb_field_t *field, void *const *arg);

#ifdef __cplusplus
}
#endif
