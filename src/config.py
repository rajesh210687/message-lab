"""Central configuration for message-lab."""

from dotenv import load_dotenv

load_dotenv()  # loads ANTHROPIC_API_KEY from .env

MODEL = "claude-sonnet-5-5"
TEMPERATURE = 0
MAX_REVISION_ROUNDS = 2
