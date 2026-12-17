#!/usr/bin/env bash
# Soak boot: transient user unit for the catchup tree (rehearsal pattern).
set -u
mkdir -p /home/rpw/soak/home
cat > /home/rpw/soak/home/config.yaml <<'CFG'
gateway:
  api_server_port: 18642
  blue_green_restart: true
  systemd_watchdog_seconds: 30
agent:
  blue_green_restart: true
  restart_drain_timeout: 120
compression:
  idle_compact_after_seconds: 900
tools:
  tool_search:
    enabled: auto
CFG
cat /home/rpw/soak/home/config.yaml
rm -rf /home/rpw/soak/venv 2>/dev/null
systemctl --user stop hermes-soak 2>/dev/null
systemctl --user reset-failed hermes-soak 2>/dev/null
rm -f /home/rpw/soak/home/gateway.handover-standby.*.tmp 2>/dev/null
systemd-run --user --unit=hermes-soak \
  -p Type=notify -p NotifyAccess=main -p WatchdogSec=30s \
  -p WorkingDirectory=/home/rpw/soak/hermes-agent \
  -p Restart=no \
  /bin/bash /home/rpw/soak/launch.sh
for i in $(seq 1 16); do
  sleep 2.5
  S=$(systemctl --user show hermes-soak -p ActiveState --value)
  [ "$S" = "active" ] && break
done
echo "== unit state =="
systemctl --user show hermes-soak -p MainPID -p ActiveState -p SubState
