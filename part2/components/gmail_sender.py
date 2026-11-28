"""Gmail Sender: a Langflow custom component that sends one email through Gmail SMTP.

Built for Tool Mode, so an Agent can call it as a tool named `send_email`.
The agent fills only `to`, `subject` and `body`. The credentials are Langflow
Global Variables (GMAIL_ADDRESS, GMAIL_APP_PASSWORD, DEMO_RECIPIENT) and are
never hardcoded or shown in the result.

The component never raises: every outcome comes back as text starting with
"SUCCESS:" or "FAILURE:", so the agent can tell the user what happened.
"""

import re
import smtplib
import socket
import ssl
from email.message import EmailMessage

from lfx.custom.custom_component.component import Component
from lfx.io import MessageTextInput, MultilineInput, Output, SecretStrInput
from lfx.schema.message import Message

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # implicit SSL (SMTP_SSL), as opposed to 587 + STARTTLS
SMTP_TIMEOUT_SECONDS = 15
MAX_SUBJECT_CHARS = 200

# Deliberately simple: one address, no spaces, something@domain.tld.
# Commas/semicolons are rejected, so the agent can't send to a list of people.
EMAIL_PATTERN = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def _plain(value) -> str:
    """Return a field value as a stripped string.

    Input: a str, a pydantic SecretStr (credential Global Variables arrive
    wrapped this way), or None. Output: the plain text, "" for None.
    """
    if value is None:
        return ""
    if hasattr(value, "get_secret_value"):
        value = value.get_secret_value()
    return str(value).strip()


def _ca_file() -> str | None:
    """Return the path of certifi's CA bundle, or None to use the system default.

    python.org Python on macOS ships without system CA certificates, so TLS
    verification of smtp.gmail.com fails; certifi (installed with Langflow) has them.
    This is a function on purpose: when Langflow loads pasted component code it keeps
    only top-level imports, classes, functions and plain assignments. A top-level
    try/except is dropped, which caused "NameError: CA_FILE" inside Langflow.
    """
    try:
        import certifi
    except ImportError:
        return None
    return certifi.where()


def _is_valid_email(address: str) -> bool:
    """Return True if `address` looks like exactly one email address."""
    return bool(EMAIL_PATTERN.match(address))


class GmailSender(Component):
    """Send a plain-text email from a Gmail account (usable as an agent tool)."""

    display_name = "Gmail Sender"
    # In Tool Mode this text becomes the tool description the agent reads
    # when it decides whether (and how) to call the tool.
    description = (
        "Sends ONE plain-text email from the support team's Gmail account. "
        "Use it only when an email should actually be sent: the user asks to email, notify or "
        "follow up with someone, or confirms that a drafted email should go out. "
        "Do not use it for greetings, questions, or to look up information. "
        "Arguments: `to` = one recipient email address (e.g. john@example.com); "
        "`subject` = short, non-empty subject line; "
        "`body` = the complete, non-empty message text, ready to send. "
        "Returns text starting with 'SUCCESS:' or 'FAILURE:'. On FAILURE the email was NOT sent: "
        "tell the user why and what to do next, and never claim it was sent."
    )
    icon = "mail"
    name = "GmailSender"

    inputs = [
        # Filled by the agent at run time (tool_mode=True makes them tool arguments).
        # required=False on purpose: if the agent omits one, our own check returns a
        # clear FAILURE message instead of a schema validation exception.
        MessageTextInput(
            name="to",
            display_name="To",
            info="Required. Exactly one recipient email address, e.g. john@example.com.",
            tool_mode=True,
        ),
        MessageTextInput(
            name="subject",
            display_name="Subject",
            info="Required. Short subject line for the email.",
            tool_mode=True,
        ),
        MultilineInput(
            name="body",
            display_name="Body",
            info="Required. Full plain-text body of the email, ready to send.",
            tool_mode=True,
        ),
        # Configured by a person in the UI, never by the agent. The default values are
        # Global Variable NAMES; Langflow swaps them for the stored values at run time.
        # Password fields also mask the addresses on screen.
        SecretStrInput(
            name="gmail_address",
            display_name="Gmail Address",
            info="Sender Gmail address. Use the GMAIL_ADDRESS Global Variable.",
            value="GMAIL_ADDRESS",
            required=True,
        ),
        SecretStrInput(
            name="gmail_app_password",
            display_name="Gmail App Password",
            info="16-character Google App Password (not the normal password). "
            "Use the GMAIL_APP_PASSWORD Global Variable.",
            value="GMAIL_APP_PASSWORD",
            required=True,
        ),
        SecretStrInput(
            name="demo_recipient",
            display_name="Demo Recipient",
            info="Optional safety switch. If set, every email goes to this address instead of `to`. "
            "Use the DEMO_RECIPIENT Global Variable; clear the field to send to real recipients.",
            value="DEMO_RECIPIENT",
            required=False,
        ),
    ]

    outputs = [
        # The method name becomes the tool name the agent sees: `send_email`.
        Output(display_name="Result", name="result", method="send_email"),
    ]

    def send_email(self) -> Message:
        """Validate the inputs, send the email, and report the outcome.

        Inputs (component fields): to, subject, body, gmail_address,
        gmail_app_password, demo_recipient.
        Output: a Message whose text starts with "SUCCESS:" or "FAILURE:".
        Never raises, so a failure reaches the agent as a readable result.
        """
        try:
            text = self._send()
        except Exception as exc:  # noqa: BLE001 - last-resort guard; the agent must get text back
            # Only the exception type: raw error text could echo configuration values.
            text = f"FAILURE: unexpected error while sending the email ({type(exc).__name__}). The email was not sent."
        self.status = text
        return Message(text=text)

    def _send(self) -> str:
        """Do the actual work for send_email(); returns the result text."""
        to = _plain(self.to)
        # Header values can't contain line breaks (that would allow header injection).
        subject = " ".join(_plain(self.subject).split())
        body = _plain(self.body)
        sender = _plain(self.gmail_address)
        app_password = re.sub(r"\s+", "", _plain(self.gmail_app_password))  # Google shows it as "abcd efgh ..."
        demo_recipient = _plain(self.demo_recipient)

        # 1. Validate what the agent provided.
        if not to:
            return "FAILURE: no recipient address was provided. Ask the user who the email should go to."
        if not _is_valid_email(to):
            return (
                f"FAILURE: '{to}' is not a valid single email address. "
                "Ask the user for the correct address. The email was not sent."
            )
        if not subject:
            return "FAILURE: the subject is empty. Provide a short subject line. The email was not sent."
        if len(subject) > MAX_SUBJECT_CHARS:
            return f"FAILURE: the subject is longer than {MAX_SUBJECT_CHARS} characters. Shorten it."
        if not body:
            return "FAILURE: the email body is empty. Write the message text first. The email was not sent."

        # 2. Validate the configuration (messages name the variable, never its value).
        if not _is_valid_email(sender):
            return (
                "FAILURE: the sender address is not configured. Set the GMAIL_ADDRESS Global Variable "
                "in Langflow. The email was not sent."
            )
        if not app_password:
            return (
                "FAILURE: the Gmail App Password is not configured. Set the GMAIL_APP_PASSWORD Global "
                "Variable in Langflow. The email was not sent."
            )
        if demo_recipient and not _is_valid_email(demo_recipient):
            # Fail closed: a broken demo setting must never fall back to the real customer.
            return (
                "FAILURE: demo mode is on but DEMO_RECIPIENT is not a valid email address. "
                "Fix the Global Variable or clear the field. The email was not sent."
            )

        # 3. Demo mode: deliver to the demo inbox, keep the intended recipient visible in the email.
        if demo_recipient:
            actual_recipient = demo_recipient
            body = f"[Demo mode: this email was addressed to {to}]\n\n{body}"
        else:
            actual_recipient = to

        message = EmailMessage()
        message["From"] = sender
        message["To"] = actual_recipient
        message["Subject"] = subject
        message.set_content(body)

        # 4. Send, translating each failure into an actionable message.
        try:
            context = ssl.create_default_context(cafile=_ca_file())  # certificate checks stay ON
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS, context=context) as smtp:
                try:
                    smtp.login(sender, app_password)
                except smtplib.SMTPServerDisconnected:
                    # Measured: Gmail answers "535 Username and Password not accepted" and then
                    # closes the connection, so smtplib's retry with another login method fails
                    # with "disconnected" instead of an authentication error.
                    raise smtplib.SMTPAuthenticationError(535, b"Gmail closed the connection during login") from None
                smtp.send_message(message)
        except smtplib.SMTPAuthenticationError:
            return (
                "FAILURE: Gmail rejected the login. Check GMAIL_ADDRESS and GMAIL_APP_PASSWORD "
                "(an App Password is required, and 2-Step Verification must be on). The email was not sent."
            )
        except smtplib.SMTPRecipientsRefused:
            return f"FAILURE: Gmail refused the recipient address '{to}'. The email was not sent."
        except smtplib.SMTPResponseException as exc:
            return f"FAILURE: Gmail returned error code {exc.smtp_code}. The email was not sent."
        except smtplib.SMTPException as exc:
            return f"FAILURE: email sending failed ({type(exc).__name__}). The email was not sent."
        except ssl.SSLError:
            # Checked before OSError (SSLError is a subclass of it), so it isn't reported as "network".
            return (
                "FAILURE: could not open a secure connection to Gmail (TLS/certificate error). "
                "The email was not sent."
            )
        except (socket.gaierror, TimeoutError, ConnectionError, OSError):
            return (
                "FAILURE: could not reach the Gmail server (network error or timeout). "
                "The email was not sent; try again later."
            )

        if demo_recipient:
            return (
                f"SUCCESS: Demo mode: email intended for {to} was delivered to the demo inbox "
                f"(subject: '{subject}')."
            )
        return f"SUCCESS: email sent to {to} (subject: '{subject}')."
