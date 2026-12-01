# message-lab

Experiments with the Anthropic API.

## Layout
- `data/` input data
- `prompts/` prompt templates
- `src/` source code
- `evals/` evaluations
- `logs/` run logs (git-ignored)

## Setup
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
Put your key in `.env` as `ANTHROPIC_API_KEY=...` (git-ignored).
