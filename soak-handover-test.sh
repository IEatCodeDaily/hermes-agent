#!/usr/bin/env bash
# Live blue-green handover test on the soak unit.
set -u
BLUE=$(systemctl --user show hermes-soak -p MainPID --value)
echo "BLUE=$BLUE"
kill -USR1 "$BLUE"
echo "USR1 sent at $(date +%H:%M:%S)"
for i in $(seq 1 30); do
  sleep 2
  GREEN=$(systemctl --user show hermes-soak -p MainPID --value)
  S=$(systemctl --user show hermes-soak -p ActiveState --value)
  if [ "$GREEN" != "$BLUE" ] || [ "$S" != "active" ]; then
    echo "t=$((i*2))s MainPID=$GREEN state=$S"
  fi
  [ "$GREEN" != "$BLUE" ] && [ "$S" = "active" ] && break
done
echo "== final =="
systemctl --user show hermes-soak -p MainPID -p ActiveState -p SubState -p NRestarts
ps -p "$BLUE" -o pid,stat --no-headers 2>/dev/null || echo "blue $BLUE exited"
GREEN2=$(systemctl --user show hermes-soak -p MainPID --value)
ps -p "$GREEN2" -o pid,etime,cmd --no-headers 2>/dev/null || echo "GREEN NOT RUNNING"
echo "== handover journal =="
journalctl --user -u hermes-soak --no-pager --since "-3 min" | grep -iE "handover|MAINPID|successor|standby|blue|green|drain" | tail -14
