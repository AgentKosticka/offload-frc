#!/usr/bin/env bash
set -euo pipefail
host=$1
sdk=$2
[[ $host != -* && -n $host && -d $sdk/roborio && -d $sdk/maven ]]
tar -czf - -C "$PWD/environments/2026" Dockerfile -C "$(realpath "$sdk")" roborio maven |
  ssh -T "$host" 'docker build -t offload-frc:2026 -'
digest=$(ssh -T "$host" 'docker image inspect offload-frc:2026 --format "{{.Id}}"')
offload extension bind frc "$digest"
