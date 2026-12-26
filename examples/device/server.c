// SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
//
// SPDX-License-Identifier: Zlib

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>

#include "device.rpc.server.h"

#include "device.h"


static int read_register(void *ctx, const device_ReadRegisterRequest *req,
                         device_ReadRegisterResponse *res) {
  (void)ctx;
  return device_read_register(req->address, &res->value);
}

static int write_register(void *ctx, const device_WriteRegisterRequest *req,
                          device_WriteRegisterResponse *res) {
  (void)ctx;
  (void)res;
  return device_write_register(req->address, req->value);
}

static int reset(void *ctx, const device_ResetRequest *req,
                 device_ResetResponse *res) {
  (void)ctx;
  const char *reason = NULL;

  int rc = device_reset(req->code, &res->inner.timestamp, &reason);
  if (rc == 0) {
    res->has_inner = true;
    res->inner.code = req->code;
    // ResetInner.reason has no max_size, so nanopb encodes it through a callback
    res->inner.reason.funcs.encode = nanorpc_encode_string;
    res->inner.reason.arg = (void *)reason;
  }

  return rc;
}

static const device_rpc_Device_ops ops = {
    .read_register = read_register,
    .write_register = write_register,
    .reset = reset,
};

static device_rpc_Device_workspace ws;

int main(void) {
  // Start TCP server
  int server_fd = socket(AF_INET, SOCK_STREAM, 0);
  if (server_fd < 0) {
    perror("socket");
    return -1;
  }

  // Allow address reuse
  int opt = 1;
  if (setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt)) < 0) {
    perror("setsockopt");
    return -1;
  }

  struct sockaddr_in server_addr;
  server_addr.sin_family = AF_INET;
  server_addr.sin_addr.s_addr = INADDR_ANY;
  server_addr.sin_port = htons(12345);

  if (bind(server_fd, (struct sockaddr *)&server_addr, sizeof(server_addr)) < 0) {
    perror("bind");
    return -1;
  }

  if (listen(server_fd, 5) < 0) {
    perror("listen");
    return -1;
  }

  printf("[SRV] Listening on 12345\n");

  while (1) {
    struct sockaddr_in client_addr;
    socklen_t client_addr_len = sizeof(client_addr);
    int client_fd = accept(server_fd, (struct sockaddr *)&client_addr, &client_addr_len);
    if (client_fd < 0) {
      perror("accept");
      continue;
    }

    printf("[SRV] Accepted %s:%d\n",
           inet_ntoa(client_addr.sin_addr),
           ntohs(client_addr.sin_port));

    // Read request from client. TCP may split it, so read until the client
    // shuts down its sending side or the buffer is full
    uint8_t request_payload[device_rpc_DeviceRequest_size];
    size_t request_payload_length = 0;
    ssize_t n;
    while ((n = read(client_fd, request_payload + request_payload_length,
                     sizeof(request_payload) - request_payload_length)) > 0) {
      request_payload_length += n;
    }
    if (n < 0) {
      perror("read");
      close(client_fd);
      continue;
    }

    printf("[SRV] RPC request: %zu\n",
           request_payload_length);

    // No device_rpc_DeviceResponse_size, as the reason string has no max_size
    uint8_t response_payload[1024];
    size_t response_payload_length = 0;

    int status = device_rpc_Device_handle(&ops, NULL, &ws,
                                          request_payload, request_payload_length,
                                          response_payload, sizeof(response_payload),
                                          &response_payload_length);

    if (status != 0) {
      fprintf(stderr, "RPC handle failed with status %d\n", status);
    }
    if (status == 0) {
      printf("[SRV] RPC response: %zu\n",
             response_payload_length);

      ssize_t bytes_sent =
          write(client_fd, response_payload, response_payload_length);
      if (bytes_sent < 0) {
        perror("write");
      }
    }

    // Handle client connection in a separate function or thread
    // For simplicity, we'll just close the connection here
    close(client_fd);
  }
  close(server_fd);


  return 0;
}
