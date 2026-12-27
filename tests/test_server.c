// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#undef NDEBUG
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

#include "suite.rpc.server.h"

#define MAX_COMMANDS (sizeof(req.commands) / sizeof(req.commands[0]))

static suite_rpc_Suite_workspace ws;
static suite_rpc_SuiteRequest req;
static suite_rpc_SuiteResponse res;
static uint8_t rx[suite_rpc_SuiteRequest_size + 16]; // Room to append raw commands
static size_t rx_len;
static uint8_t tx[256];
static size_t tx_len;
static int calls;

static int echo(void *ctx, const suite_EchoRequest *in, suite_EchoResponse *out) {
  assert(ctx == &calls);
  calls++;
  assert(strcmp(in->text, "hello") == 0);
  assert(strcmp(in->note, "note") == 0);
  out->text.funcs.encode = nanorpc_encode_string;
  out->text.arg = "world";
  return 0;
}

// Answers with the call number and returns the request value as error code
static int run(void *ctx, const common_Value *in, common_Value *out) {
  assert(ctx == &calls);
  out->value = ++calls;
  return in->value;
}

static const suite_rpc_Suite_ops ops = {.echo = echo, .run = run};

static void begin(bool stop_on_error) {
  req = (suite_rpc_SuiteRequest)suite_rpc_SuiteRequest_init_zero;
  req.id = 7;
  req.stop_on_error = stop_on_error;
  req.schema = suite_rpc_SuiteRequest_Schema_CURRENT;
}

static void add_run(int rc) {
  suite_rpc_SuiteCommand *cmd = &req.commands[req.commands_count++];
  cmd->which_op = suite_rpc_SuiteCommand_run_tag;
  cmd->op.run.value = rc;
}

static void encode(void) {
  int rc = nanorpc_encode(rx, sizeof(rx), &rx_len, suite_rpc_SuiteRequest_fields, &req);
  assert(rc == 0);
}

static void append(const uint8_t *data, size_t len) {
  assert(rx_len + len <= sizeof(rx));
  memcpy(rx + rx_len, data, len);
  rx_len += len;
}

static int handle(size_t tx_cap) {
  calls = 0;
  tx_len = 0;
  return suite_rpc_Suite_handle(&ops, &calls, &ws, rx, rx_len, tx, tx_cap, &tx_len);
}

// Handles rx and decodes the response into res
static void respond(size_t tx_cap) {
  int rc = handle(tx_cap);
  assert(rc == 0);
  res = (suite_rpc_SuiteResponse)suite_rpc_SuiteResponse_init_zero;
  rc = nanorpc_decode(tx, tx_len, suite_rpc_SuiteResponse_fields, &res);
  assert(rc == 0);
}

static void check_ok(size_t i, int call) {
  assert(res.results[i].status == nanorpc_Status_OK);
  assert(res.results[i].which_op == suite_rpc_SuiteResult_run_tag);
  assert(res.results[i].op.run.value == call);
}

static void check_error(size_t i, nanorpc_Status status) {
  assert(res.results[i].status == status);
  assert(res.results[i].which_op == 0);
}

static void test_success(void) {
  begin(true);
  add_run(0);
  add_run(0);
  encode();
  respond(sizeof(tx));

  assert(res.id == 7);
  assert(res.stop_on_error);
  assert(res.status == nanorpc_Status_OK);
  assert(res.results_count == 2);
  check_ok(0, 1);
  check_ok(1, 2);
}

static void test_strings(void) {
  // Compared as bytes, which also pins the wire format
  static const uint8_t expected[] = {0x08, 7, 0x22, 9, 0x12, 7, 0x0a, 5, 'w', 'o', 'r', 'l', 'd'};

  begin(false);
  req.commands_count = 1;
  req.commands[0].which_op = suite_rpc_SuiteCommand_echo_tag;
  strcpy(req.commands[0].op.echo.text, "hello");
  strcpy(req.commands[0].op.echo.note, "note");
  encode();
  int rc = handle(sizeof(tx));

  assert(rc == 0);
  assert(calls == 1);
  assert(tx_len == sizeof(expected));
  assert(memcmp(tx, expected, sizeof(expected)) == 0);
}

static void test_continue_on_error(void) {
  begin(false);
  add_run(-EBUSY);
  add_run(0);
  add_run(-ENODEV);
  encode();
  respond(sizeof(tx));

  assert(calls == 3);
  assert(res.status == nanorpc_Status_EBUSY); // The first error
  assert(res.results_count == 3);
  check_error(0, nanorpc_Status_EBUSY);
  check_ok(1, 2);
  check_error(2, nanorpc_Status_ENODEV);
}

static void test_stop_on_error(void) {
  begin(true);
  add_run(0);
  add_run(-EBUSY);
  add_run(0);
  encode();
  respond(sizeof(tx));

  assert(calls == 2);
  assert(res.status == nanorpc_Status_EBUSY);
  assert(res.results_count == 3);
  check_ok(0, 1);
  check_error(1, nanorpc_Status_EBUSY);
  check_error(2, nanorpc_Status_ECANCELED);
}

static void test_unknown_error(void) {
  // -256 would be cut to OK if passed through a one-byte enum
  begin(true);
  add_run(-256);
  add_run(0);
  encode();
  respond(sizeof(tx));

  assert(calls == 1);
  assert(res.status == nanorpc_Status_EIO);
  check_error(0, nanorpc_Status_EIO);
  check_error(1, nanorpc_Status_ECANCELED);
}

static void test_unsupported(void) {
  static const uint8_t unknown_op[] = {0x22, 2, 0x7a, 0}; // Command with field 15

  begin(false);
  req.commands_count = 1;
  req.commands[0].which_op = suite_rpc_SuiteCommand_missing_tag;
  encode();
  append(unknown_op, sizeof(unknown_op));
  respond(sizeof(tx));

  assert(calls == 0);
  assert(res.status == nanorpc_Status_ENOTSUP);
  assert(res.results_count == 2);
  check_error(0, nanorpc_Status_ENOTSUP);
  check_error(1, nanorpc_Status_ENOTSUP);
}

static void test_empty_batch(void) {
  begin(false);
  encode();
  respond(sizeof(tx));

  assert(res.id == 7);
  assert(res.status == nanorpc_Status_EINVAL);
  assert(res.results_count == 0);
}

static void test_bad_request(void) {
  static const uint8_t empty_command[] = {0x22, 0};

  // Cut off inside the last command
  begin(false);
  add_run(0);
  add_run(-EBUSY);
  encode();
  rx_len--;
  respond(sizeof(tx));
  assert(calls == 0);
  assert(res.status == nanorpc_Status_EBADMSG);
  assert(res.results_count == 0);

  // As many commands as fit, then one more
  begin(false);
  while (req.commands_count < MAX_COMMANDS) {
    add_run(0);
  }
  encode();
  respond(sizeof(tx));
  assert(calls == MAX_COMMANDS);
  assert(res.status == nanorpc_Status_OK);

  append(empty_command, sizeof(empty_command));
  respond(sizeof(tx));
  assert(calls == 0);
  assert(res.status == nanorpc_Status_EBADMSG);
  assert(res.results_count == 0);
}

static void check_other_schema(void) {
  respond(sizeof(tx));
  assert(calls == 0);
  assert(res.status == nanorpc_Status_EPROTO);
  assert(res.results_count == 0);
}

static void test_other_schema(void) {
  static const uint8_t bad_command[] = {0x22, 1, 0xff};

  begin(false);
  add_run(0);
  req.schema = suite_rpc_SuiteRequest_Schema_CURRENT ^ 1;
  encode();
  check_other_schema();

  // Still reported if the commands of the other schema can't be decoded
  append(bad_command, sizeof(bad_command));
  check_other_schema();

  req.schema = suite_rpc_SuiteRequest_Schema_MISSING;
  encode();
  check_other_schema();
}

static void test_small_buffer(void) {
  begin(false);
  add_run(0);
  add_run(0);
  encode();

  // Room for id and status only, the commands still run
  respond(4);
  assert(calls == 2);
  assert(res.id == 7);
  assert(res.status == nanorpc_Status_EMSGSIZE);
  assert(res.results_count == 0);

  int rc = handle(3);
  assert(rc == -EMSGSIZE);
}

int main(void) {
  test_success();
  test_strings();
  test_continue_on_error();
  test_stop_on_error();
  test_unknown_error();
  test_unsupported();
  test_empty_batch();
  test_bad_request();
  test_other_schema();
  test_small_buffer();

  printf("test_server: all passed (%zu-byte Status)\n", sizeof(nanorpc_Status));
  return 0;
}
