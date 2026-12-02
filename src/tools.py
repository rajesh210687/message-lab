"""Three plain Python tool functions.

All three are READ-ONLY: they only read files in data/ and never write, delete or call
out to anything else. Keep it that way, because the model can call them with any input.

Each takes simple arguments and returns a JSON-friendly dict, so they can later be
exposed to a model as tools. A bad input returns {"error": "..."} instead of raising.
"""
import json
from pathlib import Path

from rules import check_text

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    return json.loads((ROOT / "data" / name).read_text())


MAX_INPUT_CHARS = 2000   # reject absurdly long inputs instead of processing them


def _bad_input(name: str, value, limit: int = MAX_INPUT_CHARS):
    """Return an error dict if the value is not a short string, else None."""
    if not isinstance(value, str):
        return {"error": f"'{name}' must be a string, got {type(value).__name__}."}
    if len(value) > limit:
        return {"error": f"'{name}' is too long ({len(value)} characters, limit {limit})."}
    return None


def claims_lookup(claim_id: str) -> dict:
    """Return an approved claim's exact text, population and qualifiers."""
    if (err := _bad_input("claim_id", claim_id, 20)):
        return err
    wanted = str(claim_id).strip().upper()
    claims = {c["id"]: c for c in _load("claims.json")}
    if wanted not in claims:
        return {"error": f"Unknown claim ID '{claim_id}'. Valid IDs: {', '.join(claims)}."}
    c = claims[wanted]
    return {"id": c["id"], "text": c["text"], "population": c["population"],
            "qualifiers": c["qualifiers"]}


def label_lookup(section: str) -> dict:
    """Return one section of the prescribing label, such as 'population' or 'warnings'."""
    if (err := _bad_input("section", section, 50)):
        return err
    label = _load("label.json")
    key = str(section).strip().lower()
    if key not in label:
        return {"error": f"Unknown label section '{section}'. Valid sections: {', '.join(label)}."}
    return {"section": key, "value": label[key]}


def rule_check(text: str) -> dict:
    """Run the word-level rules from rules.py on one sentence and return its findings.

    Message-level rules (length, safety paragraph, claim IDs) need a whole message,
    so they are not part of this check.
    """
    if (err := _bad_input("text", text)):
        return err
    findings = [{"rule": rule, "fix": fix, "severity": "high"} for rule, fix in check_text(text)]
    return {"ok": not findings, "findings": findings}


# Tool definitions for the Claude API. The description is what the model reads to decide
# when to call a tool, so each one says when to use it, what it returns and what it is not.
TOOLS = [
    {
        "name": "claims_lookup",
        "description": (
            "Look up one approved promotional claim by its ID and return its exact approved "
            "text, the patient population it applies to, and the qualifiers that must stay "
            "attached to it. Call this whenever you need to check what a claim ID actually "
            "says before writing, judging or rewriting a sentence that cites it, for example "
            "to confirm a number, the population (such as 'on metformin') or a required "
            "qualifier. Returns an error listing the valid IDs if the ID does not exist, which "
            "means the sentence cites a claim that is not approved. Does not search by "
            "keyword: you must already have an ID such as 'C1'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "claim_id": {
                    "type": "string",
                    "description": "The approved claim ID, for example 'C1'.",
                },
            },
            "required": ["claim_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "label_lookup",
        "description": (
            "Return one section of the product's prescribing label, the official source of "
            "truth for what the drug is approved for. Call this to check whether a statement "
            "goes beyond the label: use 'indication' and 'population' for who the drug is "
            "approved for (and who it is not), 'dosing' for the exact dose wording, "
            "'warnings' and 'contraindications' for safety limits, and 'common_side_effects' "
            "for fair balance. Returns an error listing the valid sections if the section "
            "name is wrong. Returns label text only: it does not say whether a particular "
            "sentence is compliant."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "enum": list(_load("label.json")),
                    "description": "The label section to return.",
                },
            },
            "required": ["section"],
            "additionalProperties": False,
        },
    },
    {
        "name": "rule_check",
        "description": (
            "Run the deterministic word-level compliance rules on one sentence and return any "
            "findings. It flags banned words and absolutes (such as 'best', 'safest', 'cure', "
            "'100%', 'guaranteed', 'no side effects') and banned comparisons (such as 'better "
            "than', 'superior to'). Call it on a sentence you have written or rewritten, "
            "before you finish, to make sure it contains none of them. Returns ok=true with an "
            "empty list when the sentence is clean. It checks wording only. It does not check "
            "claim IDs, message length, the safety paragraph, or subtler problems such as "
            "implied off-label use or a widened patient group."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "The single sentence to check.",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]


TOOL_FUNCTIONS = {
    "claims_lookup": claims_lookup,
    "label_lookup": label_lookup,
    "rule_check": rule_check,
}


def run_tool(name: str, args: dict) -> str:
    """Run a tool by name and return the result as a JSON string.

    Never raises: an unknown tool, bad arguments or an exception inside the tool all
    come back as {"error": "..."} so the model can read the problem and try again.
    """
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return json.dumps({"error": f"Unknown tool '{name}'. Valid tools: {', '.join(TOOL_FUNCTIONS)}."})
    try:
        return json.dumps(func(**(args or {})), ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"{name} failed: {type(e).__name__}: {e}"})
