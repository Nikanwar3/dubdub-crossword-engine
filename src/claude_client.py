"""Thin wrapper around the headless `claude -p` CLI, used as the LLM backend
for both agents. No Anthropic API key needed -- runs under the caller's
existing Claude Code login. Every call is a fresh, non-resumed invocation
(no --continue/--resume), which is what gives the player agent its
"no memory between puzzles" property for free.
"""
import json
import subprocess

DEFAULT_MODEL = "claude-sonnet-5"


class ClaudeCallError(Exception):
    pass


def call(prompt, model=DEFAULT_MODEL, allowed_tools=None, json_schema=None,
         timeout=240, effort=None, max_retries=2):
    """Returns the structured_output dict when json_schema is given, else the
    plain text result string. Raises ClaudeCallError if every attempt fails."""
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "json",
           "--no-session-persistence"]
    if allowed_tools:
        cmd += ["--allowedTools", ",".join(allowed_tools)]
    if json_schema is not None:
        cmd += ["--json-schema", json.dumps(json_schema)]
    if effort:
        cmd += ["--effort", effort]

    last_err = None
    for _attempt in range(max_retries + 1):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            last_err = f"timed out after {timeout}s"
            continue

        if proc.returncode != 0:
            last_err = f"exit {proc.returncode}: {proc.stderr.strip()[:800]}"
            continue

        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            last_err = f"non-JSON stdout: {proc.stdout[:800]}"
            continue

        if data.get("is_error"):
            last_err = f"claude reported an error: {str(data.get('result'))[:800]}"
            continue

        if json_schema is not None:
            out = data.get("structured_output")
            if out is None:
                last_err = f"no structured_output in response: {str(data)[:800]}"
                continue
            return out

        return data.get("result", "")

    raise ClaudeCallError(last_err)
