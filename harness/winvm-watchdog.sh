#!/bin/bash
# Stops the VM at the first sign of disk trouble: the disk error counter rising, or / remounted read-only.
# Also a time cap (seconds, default 1800). Logs to memory (/dev/shm), never to the disk under watch.
cd ~/winvm
log=/dev/shm/winvm-watchdog.log
base=$(cat /sys/block/sda/device/ioerr_cnt); cap=$(( SECONDS + ${1:-1800} ))
echo "$(date -Is) start ioerr=$base cap=${1:-1800}s" >> $log
while [ -f qemu.pid ] && kill -0 "$(cat qemu.pid)" 2>/dev/null; do
  e=$(cat /sys/block/sda/device/ioerr_cnt)
  ro=$(awk '$2=="/"{split($4,o,","); print o[1]}' /proc/mounts)
  if [ "$e" != "$base" ] || [ "$ro" != "rw" ] || [ $SECONDS -ge $cap ]; then
    echo "$(date -Is) STOP ioerr=$e root=$ro t=${SECONDS}s" >> $log
    kill "$(cat qemu.pid)"; exit 0
  fi
  echo "$(date -Is) ok ioerr=$e load=$(cut -d" " -f1 /proc/loadavg) availMB=$(( $(awk "/MemAvailable/{print \$2}" /proc/meminfo) / 1024 ))" >> $log
  sleep 5
done
echo "$(date -Is) VM gone, watchdog ends" >> $log
