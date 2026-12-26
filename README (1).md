# Self-Healing Tool-Use Agent

A small demo of an LLM refund agent that validates every tool call before it touches data. Python standard library only; uses the Groq API.

## How it works
1. **Format check.** Malformed JSON or wrong types are sent back to the model, up to 3 attempts.
2. **Business rules.** Unknown order, repeat refund, orders older than 30 days and excessive amounts are rejected in code. The model is not asked to "fix" these, so it cannot change the amount to get past a rule.
3. **Human approval.** A refund that passes the rules runs only after a person types `ha` (yes). Self-correction attempts are reported on screen.
4. **Audit log.** Each request and result is appended to `audit.jsonl`.

## Human control
- The model can only propose a refund or escalate. Any other tool name is refused.
- Model output is parsed as data, never executed, and the program has no path for changing its own code. Changes are made by a person.
- Money moves only after a person approves, and only if that approval was logged.
- Each model reply is written to `audit.jsonl`.

This controls what this program can do. It does not prove anything about how the model, or future AI systems, behave.

## Run
Put your Groq key in `API_KEY`, then run `python self_healing_agent.py`. Never commit the key.

## Limitations
This is a demo: in-memory data, no customer authentication, a simple number-matching check, and one fault is injected on purpose to show recovery. It is not production ready.
