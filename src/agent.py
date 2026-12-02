"""Tool loop: let Claude call the tools in tools.py until it has an answer."""
import json
import time

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MAX_TOOL_ROUNDS, MODEL
from log import log_call
from tools import TOOLS, run_tool

load_dotenv()
client = Anthropic()


def call_with_tools(system: str, user: str, tools: list = TOOLS, brief_id=None) -> dict:
    """Call Claude with tools, run every tool it asks for, and repeat until it answers.

    Stops when Claude finishes (stop_reason is not "tool_use") or after MAX_TOOL_ROUNDS
    rounds of tool calls. Returns:
        text         the final answer
        tool_calls   every call made, as {"name", "input", "result"}
        rounds       how many rounds of tool calls ran
        stop_reason  Claude's last stop reason, or "max_tool_rounds" if the cap was hit
        input_tokens, output_tokens   totals over every call in the loop
    """
    allowed = {t["name"] for t in tools}   # only tools offered in this call may run
    messages = [{"role": "user", "content": user}]
    tool_calls = []
    rounds = 0
    in_tok = out_tok = 0
    while True:
        start = time.time()
        kwargs = {"system": system} if system else {}
        resp = client.messages.create(model=MODEL, max_tokens=4000, tools=tools,
                                      messages=messages, **kwargs)
        text = "".join(b.text for b in resp.content if b.type == "text")
        in_tok += resp.usage.input_tokens
        out_tok += resp.usage.output_tokens
        log_call("agent", brief_id=brief_id, model=MODEL, prompt=user, response=text,
                 input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                 latency_s=round(time.time() - start, 2), stop_reason=resp.stop_reason,
                 tools_requested=[b.name for b in resp.content if b.type == "tool_use"])

        if resp.stop_reason != "tool_use":
            return {"text": text, "tool_calls": tool_calls, "rounds": rounds,
                    "stop_reason": resp.stop_reason, "input_tokens": in_tok, "output_tokens": out_tok}
        if rounds >= MAX_TOOL_ROUNDS:
            return {"text": text, "tool_calls": tool_calls, "rounds": rounds,
                    "stop_reason": "max_tool_rounds", "input_tokens": in_tok, "output_tokens": out_tok}

        # Send Claude's whole reply back (including any thinking blocks), then the results.
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                if block.name in allowed:
                    result = run_tool(block.name, block.input)
                else:
                    result = json.dumps({"error": f"Tool '{block.name}' is not available here. "
                                                  f"Available: {', '.join(sorted(allowed))}."})
                tool_calls.append({"name": block.name, "input": block.input, "result": result})
                log_call("tool_call", brief_id=brief_id, model=MODEL, tool_name=block.name, tool_args=block.input,
                         tool_result=result, round=rounds + 1)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
        messages.append({"role": "user", "content": results})
        rounds += 1


if __name__ == "__main__":
    out = call_with_tools(
        system="You answer questions about an approved drug. Use the tools to check facts "
               "instead of answering from memory.",
        user="What population is C3 approved for?")
    for c in out["tool_calls"]:
        print("tool:", c["name"], c["input"], "->", c["result"])
    print("answer:", out["text"])
    print("rounds:", out["rounds"], "| stop_reason:", out["stop_reason"])
