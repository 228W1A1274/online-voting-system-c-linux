#!/bin/bash
set -e
mkdir -p data
make clean
make
./server 8080
