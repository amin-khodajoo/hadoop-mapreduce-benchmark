#!/usr/bin/env bash
set -euo pipefail

case "$1" in
  namenode)
    # Format only a new metadata volume.
    if [[ ! -f /var/hadoop/name/current/VERSION ]]; then
      hdfs namenode -format -nonInteractive
    fi
    exec hdfs namenode
    ;;
  resourcemanager)
    exec yarn resourcemanager
    ;;
  worker)
    # Each replica owns its local blocks and runs both cluster daemons.
    hdfs datanode &
    dn=$!
    yarn nodemanager &
    nm=$!
    trap 'kill "$dn" "$nm" 2>/dev/null || true' EXIT
    trap 'exit 143' TERM
    # The Hadoop base image ships a Bash version without wait -n.
    while kill -0 "$dn" 2>/dev/null && kill -0 "$nm" 2>/dev/null; do
      sleep 2
    done
    if kill -0 "$dn" 2>/dev/null; then
      wait "$nm"
    else
      wait "$dn"
    fi
    ;;
  *)
    exit 2
    ;;
esac
