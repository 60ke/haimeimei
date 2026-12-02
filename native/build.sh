#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
wayland-scanner client-header native/ext-data-control-v1.xml build/data-control.h
wayland-scanner private-code native/ext-data-control-v1.xml build/data-control.c
cc -c build/data-control.c -o build/protocol.o
c++ -O2 -Wall -Ibuild native/primary.cpp build/protocol.o -lwayland-client -o build/primary
