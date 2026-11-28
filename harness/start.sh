#!/bin/bash
# Windows Server 2022 Evaluation VM for C5 (OrganoidProject.md §15.10): 3DCellScope from its shipped Windows binaries.
# Usage: ./start.sh install   (first time, with the ISO attached)   |   ./start.sh   (afterwards)
# Display: QEMU VNC on 127.0.0.1:5902 only, reached through an SSH tunnel. Password in ~/winvm/vnc-pass (mode 600).
set -euo pipefail
cd ~/winvm
if [ -f qemu.pid ] && kill -0 "$(cat qemu.pid)" 2>/dev/null; then echo "already running (pid $(cat qemu.pid))"; exit 0; fi
[ -f disk.qcow2 ] || qemu-img create -q -f qcow2 disk.qcow2 60G
[ -f OVMF_VARS.fd ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd OVMF_VARS.fd
[ -s vnc-pass ] || (umask 077; head -c 96 /dev/urandom | base64 | tr -dc 'A-HJ-NP-Za-km-z2-9' | cut -c1-8 | tr -d '\n' > vnc-pass)
CD=()
if [ "${1:-}" = install ]; then
  CD=(-drive file=SERVER_EVAL_x64FRE_en-us.iso,media=cdrom,if=none,id=cd0,readonly=on -device ide-cd,drive=cd0,bus=ide.1,bootindex=0)
fi
rm -f monitor.sock
qemu-system-x86_64 -name winvm -machine q35,accel=kvm \
  -cpu host,hv_relaxed,hv_spinlocks=0x1fff,hv_vapic,hv_time -smp 4 -m 8G \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=OVMF_VARS.fd \
  -drive file=disk.qcow2,if=none,id=hd0,format=qcow2 -device ide-hd,drive=hd0,bus=ide.0,bootindex=1 \
  "${CD[@]}" \
  -netdev user,id=n0 -device e1000e,netdev=n0 \
  -device qemu-xhci -device usb-tablet -vga std -rtc base=localtime \
  -vnc 127.0.0.1:2,password=on -monitor unix:monitor.sock,server,nowait \
  -daemonize -pidfile qemu.pid
mon() { python3 -c 'import socket,sys,time; s=socket.socket(socket.AF_UNIX); s.connect("monitor.sock"); time.sleep(0.2); s.recv(65536); s.sendall((sys.argv[1]+"\n").encode()); time.sleep(0.3); s.close()' "$1"; }
mon "set_password vnc $(cat vnc-pass)"
if [ "${1:-}" = install ]; then   # answer "Press any key to boot from CD or DVD" for the first 20 s
  for i in $(seq 20); do mon "sendkey spc"; sleep 1; done
fi
echo "running (pid $(cat qemu.pid)); VNC 127.0.0.1:5902"
