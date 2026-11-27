"""Generate the two synthetic sample documents used for the demo.

The company ("Fluxboard") and all policies are fictional. The documents mix headings,
one-line paragraphs, medium paragraphs, numbered steps and a few long paragraphs, so the
fixed / sentence / paragraph chunking strategies produce visibly different chunks.

Usage:
    python scripts/make_sample_docs.py [--out-dir docs]
"""

import argparse
from pathlib import Path

from docx import Document

# Each document is a list of (kind, text) blocks.
# kind: "title" | "h1" | "h2" | "p" | "step" (numbered list item) | "bullet"

BILLING_POLICY = [
    ("title", "Fluxboard Subscription & Billing Policy"),
    ("p", "Fluxboard is a fictional project-management SaaS product. This document is synthetic and was created for a software demo."),
    ("p", "Last updated: March 2026. Applies to all customers on Starter, Team and Business plans."),

    ("h1", "1. Subscription Plans"),
    ("p", "Category: Subscription."),
    ("p", "Fluxboard offers three paid plans. Every plan is billed per active user (a \"seat\"), either monthly or annually. Annual billing is paid upfront and includes a 15% discount compared with paying monthly for twelve months."),
    ("bullet", "Starter: up to 10 seats, $8 per seat per month, email support only."),
    ("bullet", "Team: up to 100 seats, $14 per seat per month, email and chat support."),
    ("bullet", "Business: unlimited seats, $22 per seat per month, priority support with a 4-hour response target, SSO and audit logs."),
    ("p", "All new workspaces start with a 14-day free trial of the Team plan. No credit card is required to start a trial."),
    ("p", "When the trial ends, the workspace is automatically moved to a read-only Free tier unless the owner chooses a paid plan. Nothing is deleted: projects, tasks and files remain visible, but new tasks cannot be created and integrations are paused. The owner can upgrade at any time from Settings > Billing, and the workspace becomes fully editable again within a minute of the first successful payment."),

    ("h1", "2. Upgrades, Downgrades and Seat Changes"),
    ("p", "Category: Subscription."),
    ("p", "Upgrades take effect immediately."),
    ("p", "When a customer upgrades to a higher plan or adds seats in the middle of a billing period, Fluxboard charges a prorated amount for the remaining days of the current period. For example, if a Team customer on monthly billing adds five seats halfway through the month, they pay for five seats for half a month on that day, and the full amount for all seats is included on the next regular invoice. Proration is calculated per day, not per hour, and the prorated charge appears as a separate line item on the invoice so finance teams can reconcile it easily. Removing seats works differently: seat reductions and downgrades to a lower plan take effect at the start of the next billing period, and no partial credit is issued for the unused days of the current period. This avoids situations where a workspace downgrades, loses features such as SSO in the middle of a working day, and then has to upgrade again to restore access for its users. If a customer reduces seats below the number of currently active members, the change is blocked until an admin deactivates enough members, so nobody loses access unexpectedly. Switching from monthly to annual billing is treated as an upgrade and takes effect immediately, with the unused part of the current month credited toward the first annual payment; switching from annual to monthly takes effect only when the paid year ends."),
    ("p", "Only workspace owners and billing admins can change the plan or the number of seats."),

    ("h1", "3. Payment Methods and Invoices"),
    ("p", "Category: Billing."),
    ("p", "We accept Visa, Mastercard and American Express on all plans. Business customers paying annually for 50 seats or more can also pay by bank transfer against an invoice with 30-day payment terms."),
    ("p", "Invoices are emailed to the billing contact on the day of each charge and are always available under Settings > Billing > Invoice history. Each invoice lists the plan, the number of seats, any prorated charges, applicable taxes and the payment method used."),
    ("p", "To add a VAT number or change the company name and address shown on invoices, edit the billing profile before the next charge. Fluxboard cannot reissue invoices that have already been paid with different company details."),
    ("p", "Prices are shown without sales tax or VAT. Tax is calculated from the billing address."),

    ("h1", "4. Failed Payments"),
    ("p", "Category: Billing."),
    ("p", "If a card payment fails, Fluxboard retries the charge automatically three times over the following seven days: after one day, after three days and after seven days. The workspace owner and billing admins receive an email after each failed attempt with a direct link to update the payment method."),
    ("p", "If all retries fail, the workspace is suspended. A suspended workspace cannot be opened by any user until the outstanding balance is paid, but data is kept for 60 days. After 60 days of suspension, the workspace and all of its data are permanently deleted. Paying the outstanding invoice at any point during those 60 days restores the workspace immediately, with all projects, tasks, comments and files exactly as they were."),
    ("p", "Common reasons for failed payments are an expired card, insufficient funds, or the bank blocking an international transaction. Contacting the bank usually resolves the last case."),

    ("h1", "5. Refunds and Cancellation"),
    ("p", "Category: Billing."),
    ("p", "Monthly subscriptions are not refundable."),
    ("p", "Annual subscriptions can be refunded in full within 14 days of the first annual payment. After 14 days, annual subscriptions are not refunded, but the customer keeps full access until the end of the paid year. Refunds are returned to the original payment method and typically appear on the card statement within 5 to 10 business days, depending on the bank."),
    ("p", "To cancel, the workspace owner opens Settings > Billing and selects Cancel subscription. Cancellation stops future renewals; it does not delete the workspace. The workspace remains on its current plan until the end of the paid period and then moves to the read-only Free tier described in section 1."),
    ("p", "Duplicate charges caused by a billing error on our side are always refunded in full, regardless of plan or timing. To report a duplicate charge, contact billing support with the invoice numbers involved."),

    ("h1", "6. Contacting Billing Support"),
    ("p", "Billing questions are handled by the billing team, not by technical support. Use the Billing category when opening a ticket, and include the workspace URL and the invoice number. Billing support replies within one business day. For security reasons, the billing team will never ask for a full card number by email or chat."),
]

TROUBLESHOOTING_GUIDE = [
    ("title", "Fluxboard Troubleshooting Guide: Login, Account Access and Technical Support"),
    ("p", "Fluxboard is a fictional project-management SaaS product. This document is synthetic and was created for a software demo."),
    ("p", "This guide helps users and workspace admins solve the most common problems before contacting support."),

    ("h1", "1. Login Issues"),
    ("p", "Category: Login Issue."),
    ("h2", "1.1 Forgotten password"),
    ("p", "On the sign-in page, click Forgot password and enter the email address of your Fluxboard account. A password reset link is sent within a few minutes."),
    ("p", "The reset link expires after 30 minutes and can only be used once. If the email does not arrive, check the spam or junk folder and make sure you typed the same email address you use to sign in. Company email filters sometimes hold messages from new senders; ask your IT team to allow emails from no-reply@fluxboard.example."),
    ("h2", "1.2 \"Incorrect email or password\" error"),
    ("p", "This error appears when the email and password do not match an account. Passwords are case-sensitive, so check that Caps Lock is off. If your company signs in with single sign-on (SSO), you will not have a Fluxboard password at all: click Sign in with SSO instead and use your company credentials."),
    ("h2", "1.3 Account locked after failed attempts"),
    ("p", "After 5 failed sign-in attempts in a row, the account is locked for 15 minutes to protect it from password-guessing attacks."),
    ("p", "Wait 15 minutes and try again, or reset your password to unlock the account immediately. Support agents cannot unlock an account manually, because doing so would bypass this protection."),
    ("h2", "1.4 Login page keeps loading or redirects in a loop"),
    ("p", "A login page that never finishes loading, or that sends you back to the sign-in screen right after you enter your password, is almost always caused by stored browser data rather than by your account. Fluxboard keeps your session in a cookie, and if an old or damaged cookie is present, the browser keeps presenting it and the server keeps rejecting it. To fix this, first try signing in from a private or incognito window. If that works, clear cookies and cached files for fluxboard.example in your normal browser and sign in again. Browser extensions that block cookies or scripts, such as strict privacy or ad-blocking extensions, can cause the same loop, so temporarily disable them if clearing the cache does not help. Finally, make sure the date and time on your computer are set automatically: a clock that is several minutes off can make secure session tokens look expired, which also produces a redirect loop. If the loop only happens on a company laptop, a corporate proxy or security tool may be stripping cookies from the response; in that case the same account will usually work on a personal device or mobile network, and your IT team should add fluxboard.example to the proxy's allow list. If none of these steps help, open a Login Issue ticket and mention which browsers and networks you tried."),

    ("h1", "2. Account Access"),
    ("p", "Category: Account Access."),
    ("h2", "2.1 Two-factor authentication (2FA)"),
    ("p", "Fluxboard supports two-factor authentication with an authenticator app. When 2FA is turned on, you enter a 6-digit code from the app after your password."),
    ("p", "If you lose your phone, use one of the ten recovery codes you saved when you enabled 2FA. Each recovery code works once. If you have no recovery codes left, a workspace admin can reset 2FA for your account from Admin > Members; after the reset you will be asked to set up 2FA again on your next sign-in."),
    ("h2", "2.2 Invitations and joining a workspace"),
    ("p", "Invitation links are valid for 7 days. If an invitation has expired, ask a workspace admin to send a new one."),
    ("p", "If you accept an invitation while signed in with a different email address, you may end up in the wrong workspace or see \"You don't have access to this workspace\". Sign out, open the invitation link again and sign in or register with the exact email address the invitation was sent to."),
    ("h2", "2.3 Changing your email address"),
    ("p", "You can change the email address of your account in Profile > Account. Fluxboard sends a confirmation link to the new address, and the change only takes effect after you click it. If your workspace uses SSO, your email is managed by your company's identity provider and cannot be changed in Fluxboard."),
    ("h2", "2.4 Deactivated accounts"),
    ("p", "When an admin removes a member, that person's account is deactivated in the workspace. Their tasks and comments are kept. Only a workspace admin can reactivate the account; support cannot reactivate it on the admin's behalf."),

    ("h1", "3. Technical Support"),
    ("p", "Category: Technical Support."),
    ("h2", "3.1 Supported browsers"),
    ("p", "Fluxboard supports the latest two versions of Chrome, Firefox, Safari and Edge. Internet Explorer is not supported."),
    ("h2", "3.2 Slow performance"),
    ("p", "If boards load slowly, first check the Fluxboard status page for ongoing incidents. Very large boards with thousands of open tasks can also be slow; archiving completed tasks and splitting big boards into several smaller ones usually helps."),
    ("h2", "3.3 File uploads failing"),
    ("p", "The maximum size for a single attachment is 100 MB on Starter and Team plans and 250 MB on the Business plan."),
    ("p", "If an upload stops at 0% or fails without an error, a company firewall or VPN may be blocking uploads to our storage servers. Try again from a different network, or ask your IT team to allow uploads to files.fluxboard.example. Uploads also fail if the file name contains characters such as slashes or emoji; renaming the file usually fixes it."),
    ("h2", "3.4 Integrations stopped syncing"),
    ("p", "If the Slack, Google Drive or GitHub integration stops syncing, open Settings > Integrations and click Reconnect. Integrations stop when the person who connected them leaves the workspace or changes their password in the connected service, because the stored access token is no longer valid."),
    ("h2", "3.5 Contacting technical support"),
    ("p", "If none of the steps above solves the problem, open a ticket from Help > Contact support and choose the category that best matches your problem: Login Issue, Account Access, Technical Support, Billing or Subscription. Choosing the right category routes the ticket to the right team and speeds up the answer."),
    ("p", "Include the following information in the ticket:"),
    ("step", "Your workspace URL and the email address of the affected account."),
    ("step", "What you were trying to do, and what happened instead."),
    ("step", "The exact error message, or a screenshot of it."),
    ("step", "Your browser and operating system, and whether the problem also happens in a private window."),
    ("p", "Technical support replies within one business day on Starter and Team plans, and within 4 hours on the Business plan."),
]


def build_docx(blocks: list[tuple[str, str]], path: Path) -> None:
    """Write a list of (kind, text) blocks to a .docx file.

    Args:
        blocks: Content blocks; kind is one of title/h1/h2/p/step/bullet.
        path: Output file path.
    """
    doc = Document()
    for kind, text in blocks:
        if kind == "title":
            doc.add_heading(text, level=0)
        elif kind == "h1":
            doc.add_heading(text, level=1)
        elif kind == "h2":
            doc.add_heading(text, level=2)
        elif kind == "step":
            doc.add_paragraph(text, style="List Number")
        elif kind == "bullet":
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)
    doc.save(path)


def main() -> None:
    """Parse arguments and generate both sample documents."""
    parser = argparse.ArgumentParser(description="Generate synthetic sample .docx documents.")
    parser.add_argument("--out-dir", default="docs", help="Output directory (default: docs)")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, blocks in [("billing_policy.docx", BILLING_POLICY),
                         ("troubleshooting_guide.docx", TROUBLESHOOTING_GUIDE)]:
        path = out_dir / name
        build_docx(blocks, path)
        words = sum(len(text.split()) for _, text in blocks)
        print(f"Wrote {path} ({len(blocks)} blocks, ~{words} words)")


if __name__ == "__main__":
    main()
