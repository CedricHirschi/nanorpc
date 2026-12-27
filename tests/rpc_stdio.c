// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

// Answers one request from stdin on stdout, for test_xmlrpc.py

#include <stdio.h>

#include "suite.rpc.server.h"

static int echo(void *ctx, const suite_EchoRequest *in, suite_EchoResponse *out) {
  (void)ctx;
  out->text.funcs.encode = nanorpc_encode_string;
  out->text.arg = (void *)in->text;
  return 0;
}

// Returns negative values as error code
static int run(void *ctx, const common_Value *in, common_Value *out) {
  (void)ctx;
  out->value = in->value;
  return in->value < 0 ? in->value : 0;
}

// Leaves item out if number is 0
static int convert(void *ctx, const suite_Everything *in, suite_Everything *out) {
  (void)ctx;
  *out = *in;
  out->has_item = in->number != 0;
  return 0;
}

static int ping(void *ctx, const suite_Empty *in, suite_Empty *out) {
  (void)ctx;
  (void)in;
  (void)out;
  return 0;
}

int main(void) {
  static const suite_rpc_Suite_ops ops = {.echo = echo, .run = run, .convert = convert, .ping = ping};
  static suite_rpc_Suite_workspace ws;
  static uint8_t rx[suite_rpc_SuiteRequest_size + 64];
  static uint8_t tx[512];

  size_t rx_len = fread(rx, 1, sizeof(rx), stdin);
  size_t tx_len = 0;
  if (suite_rpc_Suite_handle(&ops, NULL, &ws, rx, rx_len, tx, sizeof(tx), &tx_len) != 0) {
    return 1;
  }
  return fwrite(tx, 1, tx_len, stdout) == tx_len ? 0 : 1;
}
