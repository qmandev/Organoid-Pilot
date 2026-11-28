#!/bin/bash
# Runs a command under a disk guard: stops it (its whole process group) at the first rise of the disk error
# counter or a read-only remount, or after a time cap. Logs to memory (/dev/shm), never to the disk under watch.
# Usage: guard.sh <cap-seconds> <log-name> <command...>
cap=$1; name=$2; shift 2
log=/dev/shm/$name.log
base=$(cat /sys/block/sda/device/ioerr_cnt); end=$(( SECONDS + cap ))
echo "$(date -Is) start ioerr=$base cap=${cap}s cmd=$*" >> $log
setsid "$@" > /dev/shm/$name.out 2>&1 &
pid=$!
while kill -0 $pid 2>/dev/null; do
  e=$(cat /sys/block/sda/device/ioerr_cnt)
  ro=$(awk '$2=="/"{split($4,o,","); print o[1]}' /proc/mounts)
  if [ "$e" != "$base" ] || [ "$ro" != "rw" ] || [ $SECONDS -ge $end ]; then
    echo "$(date -Is) STOP ioerr=$e root=$ro t=${SECONDS}s" >> $log; kill -- -$pid; exit 2
  fi
  echo "$(date -Is) ok ioerr=$e load=$(cut -d" " -f1 /proc/loadavg)" >> $log
  sleep 2
done
wait $pid; rc=$?
echo "$(date -Is) done rc=$rc ioerr=$(cat /sys/block/sda/device/ioerr_cnt)" >> $log
