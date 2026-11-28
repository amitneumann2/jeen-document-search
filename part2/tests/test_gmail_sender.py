"""Checks for the Gmail Sender component, without the Langflow UI.

The component is loaded with Langflow's own code loader (as when it is pasted into
a Custom Component node), so these checks cover the code path the flow really runs.

Run with the Langflow venv's Python (it has `lfx` installed):
    ~/jeen-langflow/.venv/bin/python part2/tests/test_gmail_sender.py          # offline, SMTP mocked
    ~/jeen-langflow/.venv/bin/python part2/tests/test_gmail_sender.py --live   # + real Gmail login with fake credentials

No real email is sent and no real credentials are used: every address here is fake.
"""

import argparse
import asyncio
import smtplib
import socket
import ssl
import sys
import uuid
from pathlib import Path
from unittest import mock

from lfx.custom.eval import eval_custom_component_code  # noqa: E402

# Load the component exactly the way Langflow loads pasted code. A plain `import`
# would hide loader-only bugs: Langflow drops top-level try/except blocks, which
# once caused "NameError: CA_FILE" in the flow while a normal import worked.
COMPONENT_CODE = (Path(__file__).resolve().parents[1] / "components" / "gmail_sender.py").read_text()
GmailSender = eval_custom_component_code(COMPONENT_CODE)

FAKE_SENDER = "sender@example.com"
FAKE_DEMO = "demo-inbox@example.com"
GOOD = {"to": "john@example.com", "subject": "Your login issue", "body": "Hi John, we reset your account."}


def run(**fields) -> str:
    """Build the component with the given fields, call send_email(), return the text."""
    params = {"gmail_address": FAKE_SENDER, "gmail_app_password": "abcd efgh ijkl mnop", "demo_recipient": ""}
    params.update(GOOD)
    params.update(fields)
    return GmailSender(**params).send_email().text


def smtp_mock(error=None):
    """Patch smtplib.SMTP_SSL; optionally make login() raise `error`."""
    patcher = mock.patch("smtplib.SMTP_SSL")
    smtp_cls = patcher.start()
    server = smtp_cls.return_value.__enter__.return_value
    if error is not None:
        server.login.side_effect = error
    return patcher, smtp_cls, server


def main() -> int:
    """Run all checks, print PASS/FAIL per case, return the exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="also try a real Gmail login with fake credentials")
    args = parser.parse_args()
    results = []

    def check(name: str, ok: bool, detail: str) -> None:
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:32} {detail}")

    # 1. What the agent sees when the component is in Tool Mode.
    tools = asyncio.run(GmailSender(gmail_address=FAKE_SENDER, gmail_app_password="x").to_toolkit())
    tool = tools[0]
    arg_names = sorted(tool.args_schema.model_json_schema()["properties"])
    check("tool name + args", tool.name == "send_email" and arg_names == ["body", "subject", "to"],
          f"name={tool.name} args={arg_names}")

    # 2. Input validation (returns before any network call).
    for name, fields, expected in [
        ("missing recipient", {"to": ""}, "no recipient"),
        ("invalid recipient", {"to": "john-at-example"}, "not a valid single email"),
        ("two recipients", {"to": "a@example.com, b@example.com"}, "not a valid single email"),
        ("empty subject", {"subject": "  "}, "subject is empty"),
        ("empty body", {"body": ""}, "body is empty"),
        ("sender not configured", {"gmail_address": "GMAIL_ADDRESS"}, "GMAIL_ADDRESS Global Variable"),
        ("app password not configured", {"gmail_app_password": ""}, "GMAIL_APP_PASSWORD Global Variable"),
        ("invalid demo recipient", {"demo_recipient": "DEMO_RECIPIENT"}, "DEMO_RECIPIENT is not a valid"),
    ]:
        with mock.patch("smtplib.SMTP_SSL") as smtp_cls:
            text = run(**fields)
        ok = text.startswith("FAILURE:") and expected in text and not smtp_cls.called
        check(name, ok, text[:90])

    # 3. Sending paths, with the SMTP server mocked.
    patcher, smtp_cls, server = smtp_mock()
    text = run()
    sent = server.send_message.call_args.args[0]
    patcher.stop()
    ok = (text.startswith("SUCCESS: email sent to john@example.com") and sent["To"] == "john@example.com"
          and smtp_cls.call_args.args == ("smtp.gmail.com", 465)
          and server.login.call_args.args == (FAKE_SENDER, "abcdefghijklmnop"))
    check("normal send", ok, text)

    patcher, smtp_cls, server = smtp_mock()
    text = run(demo_recipient=FAKE_DEMO)
    sent = server.send_message.call_args.args[0]
    patcher.stop()
    ok = (sent["To"] == FAKE_DEMO and "Demo mode: email intended for john@example.com" in text
          and FAKE_DEMO not in text and FAKE_SENDER not in text
          and "addressed to john@example.com" in sent.get_content())
    check("demo mode redirect", ok, text)

    for name, error, expected in [
        ("auth error", smtplib.SMTPAuthenticationError(535, b"bad credentials"), "rejected the login"),
        ("auth error (Gmail hangs up)", smtplib.SMTPServerDisconnected("closed"), "rejected the login"),
        ("network error", socket.gaierror("no DNS"), "could not reach the Gmail server"),
        ("timeout", TimeoutError(), "could not reach the Gmail server"),
        ("TLS certificate error", ssl.SSLCertVerificationError("bad cert"), "secure connection"),
        ("recipient refused", smtplib.SMTPRecipientsRefused({}), "refused the recipient"),
        ("unexpected error", RuntimeError("boom"), "unexpected error"),
    ]:
        patcher, _, _ = smtp_mock(error)
        text = run()
        patcher.stop()
        check(name, text.startswith("FAILURE:") and expected in text, text[:90])

    # 4. Optional: real Gmail server, fake account -> must be a clean auth FAILURE.
    if args.live:
        text = run(gmail_address=f"lf-test-{uuid.uuid4().hex[:12]}@gmail.com", gmail_app_password="aaaabbbbccccdddd")
        check("live Gmail, fake credentials", text.startswith("FAILURE:") and "rejected the login" in text, text[:90])

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
