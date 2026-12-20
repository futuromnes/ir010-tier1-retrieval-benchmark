"""Read the Anthropic key from the founder's .env file. Never prints, logs or writes the key."""
from pathlib import Path

ENV = Path("<home>/<private folder>/.env")


def load_key():
    for line in ENV.read_text().splitlines():
        line = line.strip()
        if line.startswith("ANTHROPIC_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("ANTHROPIC_API_KEY not found in the .env file")
