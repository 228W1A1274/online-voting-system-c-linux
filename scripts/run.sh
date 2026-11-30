#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p data
make clean
make
exec ./server "${1:-8080}" "${2:-$(($(date +%s)-60))}" "${3:-$(($(date +%s)+86400))}"
