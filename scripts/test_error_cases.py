"""Trigger each required error case through the real CLIs and check how it is handled.

For every case it checks: non-zero exit code, no Python traceback, and that no value
from .env (API key, DB URL, DB password) appears in the output.

Side effects (all undone at the end): briefly stops the `jeen-pgvector` container
(DB-down case) and creates/drops a temporary empty database `jeen_empty`.
Each failure is simulated with an environment override for that one command; .env is
never modified (python-dotenv does not override variables that are already set).

Usage (from the project root, with the DB running and both sample docs indexed):
    python scripts/test_error_cases.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from docx import Document
from dotenv import dotenv_values
from pypdf import PdfWriter

REPO = Path(__file__).resolve().parent.parent
CONTAINER = "jeen-pgvector"


def run(label: str, args: list[str], secrets: dict, env_extra: dict | None = None) -> bool:
    """Run one CLI command, print its output, and return True if it was handled correctly."""
    env = {**os.environ, **(env_extra or {})}
    p = subprocess.run([sys.executable, *args], cwd=REPO, env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    leaked = [name for name, value in secrets.items() if value in out]
    # The last line must be OUR message. Checking only for "Traceback" is not enough:
    # a SyntaxError in a script is printed without that word.
    clean_message = out.splitlines()[-1].startswith("Error: ") if out else False
    ok = p.returncode == 1 and clean_message and "Traceback" not in out and not leaked
    status = "PASS" if ok else f"FAIL (exit={p.returncode}, clean_message={clean_message}, leaked={leaked})"
    print(f"\n[{label}] {status}\n$ python {' '.join(args)}\n{out}")
    return ok


def psql(sql: str) -> None:
    """Run one SQL statement inside the DB container (used to create/drop the empty test DB)."""
    subprocess.run(["docker", "exec", CONTAINER, "psql", "-U", "jeen", "-d", "jeen_docs", "-qc", sql],
                   check=True, capture_output=True)


def main() -> None:
    """Run all error cases and exit 1 if any of them was not handled correctly."""
    env_file = {k: v for k, v in dotenv_values(REPO / ".env").items() if v}
    url = urlsplit(env_file["POSTGRES_URL"])
    secrets = {**env_file, "DB password in URL": url.password}
    empty_db_url = urlunsplit(url._replace(path="/jeen_empty"))
    wrong_pw_url = urlunsplit(url._replace(netloc=f"{url.username}:wrong-password@{url.hostname}:{url.port}"))

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        blank_pdf, empty_docx = Path(tmp) / "blank_scanned_like.pdf", Path(tmp) / "empty.docx"
        writer = PdfWriter()
        writer.add_blank_page(612, 792)  # a page with no text layer, like a scanned image
        writer.write(blank_pdf)
        Document().save(empty_docx)

        results += [
            run("1 missing file", ["index_documents.py", "--file", "docs/does_not_exist.pdf"], secrets),
            run("2 unsupported file type", ["index_documents.py", "--file", "requirements.txt"], secrets),
            run("3a no extractable text (blank PDF)", ["index_documents.py", "--file", str(blank_pdf)], secrets),
            run("3b no extractable text (empty DOCX)", ["index_documents.py", "--file", str(empty_docx)], secrets),
        ]

    results += [
        # troubleshooting_guide.docx is not indexed, so the run gets past the duplicate check to Gemini.
        run("4a embedding failure: invalid API key",
            ["index_documents.py", "--file", "docs/troubleshooting_guide.docx"], secrets,
            {"GEMINI_API_KEY": "invalid-key-for-testing"}),
        run("4b embedding failure: network unreachable", ["search.py", "--query", "login issue"], secrets,
            {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}),
        run("4c missing GEMINI_API_KEY", ["search.py", "--query", "login issue"], secrets, {"GEMINI_API_KEY": ""}),
        run("5a DB connection failure: wrong password",
            ["index_documents.py", "--file", "docs/billing_policy.docx"], secrets, {"POSTGRES_URL": wrong_pw_url}),
    ]

    subprocess.run(["docker", "stop", CONTAINER], check=True, capture_output=True)
    try:
        results.append(run("5b DB connection failure: database stopped",
                           ["search.py", "--query", "login issue"], secrets))
    finally:
        subprocess.run(["docker", "start", CONTAINER], check=True, capture_output=True)
        # wait until Postgres accepts connections again
        subprocess.run(["docker", "exec", CONTAINER, "sh", "-c",
                        "until pg_isready -U jeen -d jeen_docs -q; do sleep 1; done"], check=True)

    psql("CREATE DATABASE jeen_empty")
    try:
        results.append(run("6a empty results: nothing indexed", ["search.py", "--query", "login issue"],
                           secrets, {"POSTGRES_URL": empty_db_url}))
    finally:
        psql("DROP DATABASE jeen_empty")
    results.append(run("6b empty results: nothing above threshold",
                       ["search.py", "--query", "best pasta recipe with tomatoes"], secrets))

    print(f"\n{sum(results)}/{len(results)} error cases handled correctly")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
