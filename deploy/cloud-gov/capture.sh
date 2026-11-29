#!/usr/bin/env bash
# Shows what each server does with a request that arrives for a real hostname.
# Each request is the MCP initialize call, sent as a POST.
# Start the three servers first (see README.md in this directory), then run:
#   ./capture.sh 2>&1 | tee capture.txt
HOSTNAME=datagov-catalog-mcp.app.cloud.gov
BODY='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'

call() {  # call <port> [extra curl arguments]
  local port=$1; shift
  local shown=""
  [ $# -gt 0 ] && shown=" -H '$2'"
  echo "\$ curl -i http://127.0.0.1:$port/mcp -H 'Host: $HOSTNAME'$shown -d '{an MCP initialize request}'"
  curl -s -i --max-time 5 --retry 15 --retry-connrefused --retry-delay 1 "http://127.0.0.1:$port/mcp" \
    -H "Host: $HOSTNAME" \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    "$@" -d "$BODY" | tr -d '\r' | grep -v -i '^mcp-session-id' | cut -c1-110 | head -12
  echo
}

echo "### 1. Base branch (tier1-catalog), port 8101. No Host or Origin check."
echo "###    A request from a web page on another site is accepted."
call 8101 -H 'Origin: https://evil.example'

echo "### 2. This branch, port 8102, MCP_ALLOWED_HOSTS not set."
echo "###    The hostname is not on the allowlist, so the request is refused."
call 8102

echo "### 3. This branch, port 8103, MCP_ALLOWED_HOSTS=$HOSTNAME."
echo "###    The hostname is served."
call 8103

echo "### 4. Same server as 3. A web page on another site is refused."
call 8103 -H 'Origin: https://evil.example'
