#!/usr/bin/env bash
# Second handover: green (200850) must itself be able to hand over.
set -u
CUR=$(systemctl --user show hermes-soak -p MainPID --value)
echo "current=$CUR uptime=$(ps -p "$CUR" -o etime= 2>/dev/null | tr -d ' ')"
kill -USR1 "$CUR"
for i in $(seq 1 15); do
  sleep 2
  NEW=$(systemctl --user show hermes-soak -p MainPID --value)
  [ "$NEW" != "$CUR" ] && break
done
S=$(systemctl --user show hermes-soak -p ActiveState --value)
echo "after2: old=$CUR new=$NEW state=$S NRestarts=$(systemctl --user show hermes-soak -p NRestarts --value)"
journalctl --user -u hermes-soak --no-pager --since "-1 min" | grep -iE "handover|standing by" | tail -3
