#!/bin/bash
# Graceful ACPI shutdown; forced stop after 120 s.
cd ~/winvm
[ -f qemu.pid ] && kill -0 "$(cat qemu.pid)" 2>/dev/null || { echo "not running"; exit 0; }
python3 -c 'import socket,time; s=socket.socket(socket.AF_UNIX); s.connect("monitor.sock"); time.sleep(0.2); s.recv(65536); s.sendall(b"system_powerdown\n"); time.sleep(0.3)'
for i in $(seq 120); do kill -0 "$(cat qemu.pid)" 2>/dev/null || { echo stopped; rm -f qemu.pid; exit 0; }; sleep 1; done
kill "$(cat qemu.pid)"; rm -f qemu.pid; echo "forced stop"
