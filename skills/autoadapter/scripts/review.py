#!/usr/bin/env python3
"""Run the review of loop step 4: `harbor adapter review` with an agent through the model gateway.

Usage:
    python skills/autoadapter/scripts/review.py --check
    uv run --no-project --python 3.12 --with "harbor[daytona,adapter]==X" \\
        python skills/autoadapter/scripts/review.py -p src/<adapter> \\
        -o src/<adapter>/review/round-<N>.md [--fork <folder of the fork>] [--agent antigravity]

Reviewers (--agent), both with the key and the address of the gateway
(OPENAI_API_KEY, OPENAI_BASE_URL), which are read from the environment and never printed:

- codex (default): the Codex CLI, model gpt-6-astra, reasoning effort xhigh.
- antigravity: the Antigravity CLI (`agy`), model gemini-4-argon-high. The second reviewer,
  for an adapter that the provider of the first one refuses to read.

Other options: -m/--model, --effort (Codex), --minutes (default 120).

What this adds to `harbor adapter review -a codex`:

- The gateway. The reviewer gets a configuration folder of its own for this call, which
  names the gateway as the model provider. The folder is private and is removed at the
  end. A login of this computer (ChatGPT, Google) is not used or changed.
- The reviewer runs its commands without its own sandbox and without questions: that
  sandbox does not start on every computer, and nobody answers.
- Time. Harbor stops the review agent after 10 minutes. Here the limit is --minutes.
- The result, on the last line: "AI review: done" (exit code 0), or
  "AI review: not completed: <what the reviewer reported>" (exit code 3). For Codex, the
  line before it has the token counts of the review. A stop from outside (SIGTERM, for
  example from `timeout`) gives "AI review: not completed: stopped from outside." and
  exit code 143.
- Antigravity. Harbor can start only Codex or Claude Code, so a small command named
  `codex` in the private folder passes Harbor's prompt to `agy`. The header of the saved
  review then still says "agent: codex".

--check sends one short request to each reviewer in the same way. It tests the tools, the
gateway and the models before a run, and needs no Harbor. With --agent it tests that one.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

NOT_COMPLETED = 3
STOPPED = 143
MODELS = {"codex": "gpt-6-astra", "antigravity": "gemini-4-argon-high"}
TOOLS = {"codex": "codex", "antigravity": "agy"}
INSTALL = {
    "codex": "npm install -g @openai/codex",
    "antigravity": "see https://antigravity.google/docs/install",
}

CODEX_CONFIG = """\
model = {model}
model_provider = "gateway"
model_reasoning_effort = {effort}
sandbox_mode = "danger-full-access"
approval_policy = "never"

[model_providers.gateway]
name = "Model gateway"
base_url = {base_url}
env_key = "OPENAI_API_KEY"
wire_api = "responses"

[analytics]
enabled = false
"""

# Harbor runs `codex exec --model <model> "<prompt>"`. This stand-in gives the prompt to `agy`.
# The key and the address stay in the environment.
AGY_STAND_IN = """\
#!/bin/bash
for prompt; do :; done
gateway="${{OPENAI_BASE_URL%/}}"; gateway="${{gateway%/v1}}"
export HOME={home} AGY_CLI_DISABLE_AUTO_UPDATE=true
export GEMINI_API_KEY="$OPENAI_API_KEY" GOOGLE_GEMINI_BASE_URL="$gateway"
unset GOOGLE_API_KEY GOOGLE_CLOUD_PROJECT
exec {agy} -p "$prompt" --model {model} --dangerously-skip-permissions --print-timeout {seconds}s
"""


class Stopped(BaseException):
    """A stop from outside (SIGTERM). Not a SystemExit: Harbor's command line raises that when it ends."""


def stop(*_):
    raise Stopped


def quote(text):
    return "'" + str(text).replace("'", "'\\''") + "'"


def prepare(agent, model, effort, minutes):
    """Make the private folder of one reviewer and point this process at it. Returns (folder, tool path)."""
    for name in ("OPENAI_BASE_URL", "OPENAI_API_KEY"):
        if not os.environ.get(name):
            sys.exit(f"{name} is not set in this shell.")
    tool = shutil.which(TOOLS[agent])
    if tool is None:
        return None, None
    home = tempfile.mkdtemp(prefix="autoadapter-review-")
    if agent == "codex":
        config = CODEX_CONFIG.format(
            model=json.dumps(model),
            effort=json.dumps(effort),
            base_url=json.dumps(os.environ["OPENAI_BASE_URL"].rstrip("/")),
        )
        Path(home, "config.toml").write_text(config)
        os.environ["CODEX_HOME"] = home
    else:
        settings = Path(home, ".gemini", "antigravity-cli", "settings.json")
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"modelProvider": "gemini", "showTips": False, "showFeedbackSurvey": False}))
        stand_in = Path(home, "bin", "codex")
        stand_in.parent.mkdir()
        stand_in.write_text(
            AGY_STAND_IN.format(home=quote(home), agy=quote(tool), model=quote(model), seconds=minutes * 60)
        )
        stand_in.chmod(0o700)
        os.environ["PATH"] = str(stand_in.parent) + os.pathsep + os.environ["PATH"]
    return home, tool


def remove(home):
    # A reviewer can still write into the folder for a moment after it ends.
    for _ in range(5):
        shutil.rmtree(home, ignore_errors=True)
        time.sleep(1)
        if not os.path.exists(home):
            break


def reason(result):
    """What the reviewer reported: its last ERROR line, or its last line. The gateway address and the key are masked."""
    lines = [line.strip() for line in (result.stderr + "\n" + result.stdout).splitlines() if line.strip()]
    errors = [line for line in lines if line.startswith("ERROR")]
    text = (errors or lines or [f"exit code {result.returncode}, no output"])[-1]
    base_url = os.environ["OPENAI_BASE_URL"].rstrip("/")
    for secret in (base_url, urlsplit(base_url).netloc, os.environ["OPENAI_API_KEY"]):
        if secret:
            text = text.replace(secret, "<masked>")
    return text


def token_line(home):
    """The token counts of the newest Codex session in `home`."""
    sessions = sorted(Path(home, "sessions").rglob("*.jsonl"), key=lambda f: f.stat().st_mtime)
    if not sessions:
        return "Tokens: no record."
    for line in reversed(sessions[-1].read_text(errors="replace").splitlines()):
        try:
            payload = json.loads(line).get("payload") or {}
        except ValueError:
            continue
        if payload.get("type") == "token_count" and payload.get("info"):
            use = payload["info"]["total_token_usage"]
            return (
                f"Tokens: input {use['input_tokens']:,} (cached {use['cached_input_tokens']:,}), "
                f"output {use['output_tokens']:,}."
            )
    return "Tokens: no record."


def check(agent, model, effort):
    """One short request to one reviewer. Returns True if it answered."""
    label = "Review tool" if agent == "codex" else "Second reviewer"
    path_before = os.environ["PATH"]
    home, tool = prepare(agent, model, effort, minutes=5)
    if home is None:
        print(f"{label}: none (the `{TOOLS[agent]}` command is not on PATH; {INSTALL[agent]}).")
        return False
    try:
        result = subprocess.run(
            ["codex", "exec", "--skip-git-repo-check", "--model", model, "Reply with the word OK."],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if result.returncode != 0 or not result.stdout.strip():
            print(f"{label}: failed: " + reason(result))
            return False
        version = subprocess.run([tool, "--version"], capture_output=True, text=True).stdout.strip()
        if not version[:1].isalpha():
            version = f"{TOOLS[agent]} {version}"
        detail = f", reasoning effort {effort}" if agent == "codex" else ""
        print(f"{label}: ok ({version}, {model}{detail}, through the gateway).")
        return True
    finally:
        os.environ["PATH"] = path_before
        remove(home)


def review(args, model):
    home, tool = prepare(args.agent, model, args.effort, args.minutes)
    if home is None:
        sys.exit(f"The `{TOOLS[args.agent]}` command is not on PATH ({INSTALL[args.agent]}).")
    agent_calls = []
    run = subprocess.run

    def run_with_limit(*a, **kw):
        cmd = a[0] if a else kw.get("args")
        is_agent = (
            isinstance(cmd, (list, tuple))
            and len(cmd) > 1
            and Path(str(cmd[0])).name == "codex"
            and cmd[1] == "exec"
        )
        if is_agent and kw.get("timeout"):
            kw["timeout"] = args.minutes * 60
        if is_agent and "input" not in kw and kw.get("stdin") is None:
            # `codex exec` reads a piped stdin to its end first; an open stdin would hold it forever.
            kw["stdin"] = subprocess.DEVNULL
        result = run(*a, **kw)
        if is_agent:
            agent_calls.append(result)
        return result

    subprocess.run = run_with_limit
    from harbor.cli.main import app

    argv = ["adapter", "review", "-p", str(args.path), "-a", "codex", "-m", model, "-o", str(args.output)]
    if args.fork:
        argv += ["--original-fork-repo", str(args.fork)]
    stopped = False
    try:
        try:
            app(args=argv)
        except SystemExit:
            pass
        except Stopped:
            stopped = True
        except subprocess.TimeoutExpired:
            print(f"AI review: not completed: no answer after {args.minutes} minutes.")
            return NOT_COMPLETED
        if args.agent == "codex":
            print(token_line(home))
        if stopped:
            print("AI review: not completed: stopped from outside.")
            return STOPPED
        if not agent_calls:
            print("AI review: not completed: Harbor did not start the reviewer (see its messages above).")
            return NOT_COMPLETED
        result = agent_calls[-1]
        if result.returncode != 0 or not result.stdout.strip():
            print("AI review: not completed: " + reason(result))
            return NOT_COMPLETED
        print("AI review: done")
        return 0
    finally:
        remove(home)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="test the tools, the gateway and the models")
    ap.add_argument("-p", "--path", type=Path, help="adapter folder, src/<adapter>")
    ap.add_argument("-o", "--output", type=Path, help="Markdown file for the review")
    ap.add_argument("--fork", type=Path, help="local folder of the fork of the original")
    ap.add_argument("--agent", choices=sorted(MODELS), help="default: codex")
    ap.add_argument("-m", "--model", help="default: " + ", ".join(f"{m} ({a})" for a, m in MODELS.items()))
    ap.add_argument("--effort", default="xhigh", help="reasoning effort of Codex")
    ap.add_argument("--minutes", type=int, default=120)
    args = ap.parse_args()
    # A stop from outside (for example `timeout`) still removes the private folder.
    signal.signal(signal.SIGTERM, stop)

    if args.check:
        agents = [args.agent] if args.agent else list(MODELS)
        answers = [check(a, args.model if args.agent and args.model else MODELS[a], args.effort) for a in agents]
        return 0 if answers[0] else 1
    if not (args.path and args.output):
        ap.error("give --check, or -p and -o")
    args.agent = args.agent or "codex"
    return review(args, args.model or MODELS[args.agent])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stopped:
        sys.exit(STOPPED)
