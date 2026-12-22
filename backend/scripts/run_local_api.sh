#!/usr/bin/env bash
set -euo pipefail
BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SECURE_ENV_FILE="${HOME}/.config/eventlink/backend.env"
PYTHON_BIN="${PYTHON_BIN:-${HOME}/.venvs/eventlink-backend/bin/python}"

if [[ ! -r "${SECURE_ENV_FILE}" ]]; then
  echo "Configuration locale absente : ${SECURE_ENV_FILE}" >&2
  echo "Restaure d'abord le fichier depuis ton environnement local sécurisé." >&2
  exit 1
fi
if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Environnement Python introuvable : ${PYTHON_BIN}" >&2
  exit 1
fi
cd "${BACKEND_DIR}"
exec "${PYTHON_BIN}" -m uvicorn --env-file "${SECURE_ENV_FILE}" app.main:app --host 127.0.0.1 --port 8000
