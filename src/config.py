"""Central configuration for message-lab."""

from dotenv import load_dotenv

load_dotenv()  # loads ANTHROPIC_API_KEY from .env

MODEL = "claude-sonnet-5-5"
# Not sent to the API: claude-sonnet-5-5 rejects it ("`temperature` is deprecated for this model").
# Kept so the intended setting is recorded; use it again if the model changes.
TEMPERATURE = 0
MAX_REVISION_ROUNDS = 2
MAX_TOOL_ROUNDS = 6   # most rounds of tool calls in one agent loop
