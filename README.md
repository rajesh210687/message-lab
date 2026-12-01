# message-lab

Pipeline that drafts compliant pharma sales messages for the fictional drug FictaGlide, checks them against an approved label and claim list, and revises or escalates them.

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
