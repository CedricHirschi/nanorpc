// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#include "nanorpc.h"

#include <errno.h>
#include <string.h>

#include <pb_decode.h>
#include <pb_encode.h>

void nanorpc_batch_init(nanorpc_batch_t *batch, bool stop_on_error, pb_size_t count) {
  batch->stop_on_error = stop_on_error;
  batch->aborted = false;
  batch->status = count == 0 ? nanorpc_Status_EINVAL : nanorpc_Status_OK;
}

bool nanorpc_batch_begin(nanorpc_batch_t *batch, nanorpc_Status *status) {
  if (batch->aborted) {
    *status = nanorpc_Status_ECANCELED;
    return false;
  }

  return true;
}

nanorpc_Status nanorpc_batch_end(nanorpc_batch_t *batch, int rc) {
  nanorpc_Status status = nanorpc_status_from_errno(rc);

  if (status != nanorpc_Status_OK) {
    if (batch->status == nanorpc_Status_OK) {
      batch->status = status;
    }

    if (batch->stop_on_error) {
      batch->aborted = true;
    }
  }

  return status;
}

nanorpc_Status nanorpc_status_from_errno(int rc) {
  // Handlers return -errno, but accept a positive code as well
  int err = rc < 0 ? -rc : rc;

  // Map by name, as errno numbers differ between C libraries
  switch (err) {
  case 0:         return nanorpc_Status_OK;
  case EIO:       return nanorpc_Status_EIO;
  case EAGAIN:    return nanorpc_Status_EAGAIN;
  case ENOMEM:    return nanorpc_Status_ENOMEM;
  case EBUSY:     return nanorpc_Status_EBUSY;
  case ENODEV:    return nanorpc_Status_ENODEV;
  case EINVAL:    return nanorpc_Status_EINVAL;
  case ERANGE:    return nanorpc_Status_ERANGE;
  case EPROTO:    return nanorpc_Status_EPROTO;
  case EBADMSG:   return nanorpc_Status_EBADMSG;
  case EMSGSIZE:  return nanorpc_Status_EMSGSIZE;
  case ENOTSUP:   return nanorpc_Status_ENOTSUP;
  case ETIMEDOUT: return nanorpc_Status_ETIMEDOUT;
  case ECANCELED: return nanorpc_Status_ECANCELED;
  default:        return nanorpc_Status_EIO;
  }
}

int nanorpc_decode(const uint8_t *rx, size_t rx_len, const pb_msgdesc_t *fields, void *msg) {
  pb_istream_t in = pb_istream_from_buffer(rx, rx_len);

  if (!pb_decode(&in, fields, msg)) {
    return -EBADMSG;
  }

  return 0;
}

int nanorpc_encode(uint8_t *tx, size_t tx_cap, size_t *tx_len, const pb_msgdesc_t *fields, const void *msg) {
  pb_ostream_t out = pb_ostream_from_buffer(tx, tx_cap);

  if (!pb_encode(&out, fields, msg)) {
    return -EMSGSIZE;
  }

  *tx_len = out.bytes_written;
  return 0;
}

bool nanorpc_encode_string(pb_ostream_t *stream, const pb_field_t *field, void *const *arg) {
  const char *str = (const char *)*arg;

  // A NULL string leaves the field out
  if (str == NULL) {
    return true;
  }

  return pb_encode_tag_for_field(stream, field) &&
         pb_encode_string(stream, (const pb_byte_t *)str, strlen(str));
}
