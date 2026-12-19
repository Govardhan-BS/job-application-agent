"""Project paths and settings. Other modules import these from here."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

# This file is <root>/src/jobkit/config.py, so parents[2] is <root>.
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
TEMPLATES_DIR = ROOT / "templates"
OUTPUTS_DIR = ROOT / "outputs"
LOGS_DIR = ROOT / "logs"

# Copies .env values into os.environ. Variables already set in the terminal win.
load_dotenv(ROOT / ".env")


def get_api_key() -> str:
    """Return the Claude API key, or explain how to set it.

    This is a function so that features which don't use Claude work without a key.
    """
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return key


def setup_logging() -> Path:
    """Log everything to logs/jobkit.log; only warnings and errors reach the terminal."""
    LOGS_DIR.mkdir(exist_ok=True)
    log_file = LOGS_DIR / "jobkit.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, console], force=True)
    return log_file

# Setup check: python -m jobkit.config
if __name__ == "__main__":
    print(f"Project root: {ROOT}")
    for folder in (DATA_DIR, TEMPLATES_DIR, OUTPUTS_DIR):
        print(f"{folder.name + '/':<12} {'found' if folder.is_dir() else 'MISSING'}")
    try:
        get_api_key()
        print("API key:     set")  # never print the key itself
    except RuntimeError as error:
        print(f"API key:     {error}")
