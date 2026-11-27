"""Configuration: loads secrets from the .env file and shared constants."""

import os
from pathlib import Path

from dotenv import load_dotenv

from src.errors import ConfigError

# .env sits in the project root (one level above src/), so the scripts work
# no matter which directory they are run from.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Vector size stored in the DB; must match output_dimensionality sent to Gemini.
EMBEDDING_DIM = 768


def get_setting(name: str) -> str:
    """Return the value of a required environment variable.

    Args:
        name: Variable name, e.g. "POSTGRES_URL".
    Returns:
        The variable's value (never printed or logged).
    Raises:
        ConfigError: if the variable is missing or empty. The message names the
        variable, never its value.
    """
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"Missing environment variable {name}. Set it in the .env file (see .env.example).")
    return value
