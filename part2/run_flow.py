"""Run the Langflow flow over HTTP POST (the API equivalent of a Playground message).

Usage (from the repo root, with the project venv active):
    python part2/run_flow.py --flow-id <flow-id> "Hi"
    python part2/run_flow.py --flow-id <flow-id> --session-id demo-1 "What is the status of John Smith's request?"

Reads LANGFLOW_API_KEY from .env and never prints it. Prints only the HTTP
status, the session ID and the flow's reply text.

Each run starts a NEW conversation unless --session-id is given. Without a session
ID, Langflow would reuse the flow's default session (the flow ID), which holds the
old Playground history; on 2026-11-28 that history made the Orchestrator copy the
format of earlier (leaked) replies and answer with its internal handoff text.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_URL = "http://localhost:7860"
DEFAULT_TIMEOUT_SECONDS = 300  # agents with tool calls can take a while


def parse_args() -> argparse.Namespace:
    """Read the command-line arguments."""
    parser = argparse.ArgumentParser(description="Send one chat message to a Langflow flow via HTTP POST.")
    parser.add_argument("message", nargs="?", default="Hi", help='message to send (default: "Hi")')
    parser.add_argument("--flow-id", required=True, help="flow ID (from the flow's URL or API access panel)")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"Langflow base URL (default: {DEFAULT_URL})")
    parser.add_argument("--session-id", help="continue an existing conversation (default: a new session per run)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS, help="seconds to wait for the reply")
    return parser.parse_args()


def extract_reply(result: dict) -> str:
    """Return the chat reply text from Langflow's /run response, or '' if none.

    Input: the parsed JSON body. Output: the text of the first chat output.
    """
    try:
        return result["outputs"][0]["outputs"][0]["results"]["message"]["text"]
    except (KeyError, IndexError, TypeError):
        return ""


def main() -> int:
    """Send the message and print the HTTP status and reply. Returns the exit code."""
    args = parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    api_key = os.getenv("LANGFLOW_API_KEY", "").strip()
    if not api_key:
        print("Error: LANGFLOW_API_KEY is not set in .env", file=sys.stderr)
        return 1

    session_id = args.session_id or f"http-{uuid.uuid4().hex[:8]}"
    payload = {"input_value": args.message, "input_type": "chat", "output_type": "chat", "session_id": session_id}
    request = urllib.request.Request(
        f"{args.url.rstrip('/')}/api/v1/run/{args.flow_id}?stream=false",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "x-api-key": api_key},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            status, body = response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        # Error bodies don't contain the key, but scrub it anyway before printing.
        detail = exc.read().decode(errors="replace").replace(api_key, "***")[:500]
        print(f"HTTP {exc.code}")
        print(f"Error: {detail}", file=sys.stderr)
        return 1
    except TimeoutError:
        print(f"Error: no reply within {args.timeout}s (the flow may still be running in Langflow)", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Error: could not reach Langflow at {args.url} ({exc.reason})", file=sys.stderr)
        return 1

    print(f"HTTP {status}")
    print(f"Session: {session_id}")
    reply = extract_reply(json.loads(body))
    print(f"Reply: {reply}" if reply else "Reply: (no chat output in the response)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
