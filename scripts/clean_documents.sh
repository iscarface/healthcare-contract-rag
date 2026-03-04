#!/usr/bin/env bash
set -euo pipefail

docker exec -it vbc-backend python scripts/clean_documents.py
