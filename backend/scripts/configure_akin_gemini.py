#!/usr/bin/env python3
"""Configure Akin's Gemini key locally without echoing or printing the secret."""

from __future__ import annotations

import os
import tempfile
from getpass import getpass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"
EXAMPLE_FILE = BACKEND_DIR / ".env.example"
MODEL = "gemini-3.5-flash-lite"
SECURE_DIR = Path.home() / ".config" / "eventlink"
SECURE_ENV_FILE = SECURE_DIR / "backend.env"
KEY_FILE = SECURE_DIR / "gemini-api.key"


def set_env_value(lines: list[str], key: str, value: str) -> list[str]:
    result: list[str] = []
    replaced = False
    for line in lines:
        stripped = line.lstrip()
        if not stripped.startswith("#") and "=" in line and line.split("=", 1)[0].strip() == key:
            if not replaced:
                result.append(f"{key}={value}")
                replaced = True
        else:
            result.append(line)
    if not replaced:
        result.append(f"{key}={value}")
    return result


def main() -> int:
    print("Configuration locale du moteur Gemini d'Akin")
    print("Avant de continuer, vérifie dans Google AI Studio que ce projet est")
    print("bien éligible au Free Tier et qu'aucune facturation payante n'est activée.")
    print("Le niveau gratuit peut utiliser les données envoyées pour améliorer les produits Google.")
    confirmation = input("As-tu vérifié ces deux points ? Tape OUI pour continuer : ").strip()
    if confirmation != "OUI":
        print("Configuration annulée. Aucun fichier n'a été modifié.")
        return 1

    key = getpass("Colle ta clé Gemini (saisie masquée) : ").strip()
    if not key or "\n" in key or "\r" in key:
        print("Clé vide ou invalide. Aucun fichier n'a été modifié.")
        return 1

    SECURE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    SECURE_DIR.chmod(0o700)
    if SECURE_ENV_FILE.exists():
        lines = SECURE_ENV_FILE.read_text(encoding="utf-8").splitlines()
    elif EXAMPLE_FILE.exists():
        lines = EXAMPLE_FILE.read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    lines = set_env_value(lines, "AKIN_LLM_PROVIDER", "gemini")
    lines = set_env_value(lines, "AKIN_LLM_MODEL", MODEL)
    lines = set_env_value(lines, "GEMINI_API_KEY", "")
    lines = set_env_value(lines, "GEMINI_API_KEY_FILE", str(KEY_FILE))
    env_payload = "\n".join(lines).rstrip() + "\n"

    key_fd, key_temp_name = tempfile.mkstemp(prefix=".gemini-key.", dir=SECURE_DIR)
    key_temp = Path(key_temp_name)
    try:
        os.fchmod(key_fd, 0o600)
        with os.fdopen(key_fd, "w", encoding="utf-8") as handle:
            handle.write(key + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(key_temp, KEY_FILE)
        KEY_FILE.chmod(0o600)
    finally:
        if key_temp.exists():
            key_temp.unlink()

    env_fd, env_temp_name = tempfile.mkstemp(prefix=".backend-env.", dir=SECURE_DIR)
    env_temp = Path(env_temp_name)
    try:
        os.fchmod(env_fd, 0o600)
        with os.fdopen(env_fd, "w", encoding="utf-8") as handle:
            handle.write(env_payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(env_temp, SECURE_ENV_FILE)
        SECURE_ENV_FILE.chmod(0o600)
    finally:
        if env_temp.exists():
            env_temp.unlink()

    print(f"Configuration enregistrée dans {SECURE_ENV_FILE}")
    print(f"Clé enregistrée séparément dans {KEY_FILE} (saisie masquée, permissions 600).")
    print("Redémarre ensuite l'API via backend/scripts/run_local_api.sh.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
