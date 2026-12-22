#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose config -q
docker compose build prefect
docker compose up -d --no-build
bash verificar.sh
