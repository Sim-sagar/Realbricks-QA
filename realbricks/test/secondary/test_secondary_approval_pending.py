"""RDS-1112 on the web: an investor who signed the Secondary Market agreement but has no North Capital approval recorded
by an admin yet ("pending") must not be able to trade.

Cases follow RDS-1112-Secondary-Approval-Test-Cases.md (section letters in the test names).

Needs ONE dedicated pending account in .env (the tests never change it, but nobody may approve it):
    PENDING_SECONDARY_USER_EMAIL / PENDING_SECONDARY_USER_PASSWORD
It must already pass every other Secondary rule (first Primary investment held 60 days, agreement signed) and must NOT
have Trading Approve in the admin portal. A fresh sign-up cannot be used: it is stopped earlier by "You must complete
your first investment ... hold for 60 days". Without the variables the tests skip, saying why.

Not covered here (need an admin login, which needs the DB for its OTP, or an approved account): the Trading Approve
action (C-*), the approved investor trading (D-*), a pending investor with a holding (A-01, A-05, A-09).
"""
import logging
import os
import re
import pytest
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import BASE_URL, DEFAULT_PIN
from realbricks.Page.secondary_attestation import SecondaryAttestation
from realbricks.Page.secondary_market_flow import S_buy_flow
from realbricks.conftest import _login

pytestmark = pytest.mark.ticket("RDS-1112")   # read-only: presses Buy and a PIN, never places an order

logger = logging.getLogger(__name__)

# Wording approved on the ticket (Shelby Coffey, 2026-12-08)
PENDING_TITLE = "Secondary Market approval pending"
PENDING_BODY = "Approval takes 1–2 business days. Once approved, you can buy or sell shares."
ORDER_CALL = re.compile(r"/(orders?|trades?|matched?)\b", re.I)   # any request that would place or change an order


@pytest.fixture(scope="module")
def pending_user() -> dict:
    email, password = os.getenv("PENDING_SECONDARY_USER_EMAIL"), os.getenv("PENDING_SECONDARY_USER_PASSWORD")
    if not (email and password):
        pytest.skip("Set PENDING_SECONDARY_USER_EMAIL and PENDING_SECONDARY_USER_PASSWORD to an account that signed the "
                    "Secondary agreement, passes the 60-day rule and is NOT approved (see this file's docstring)")
    return {"email": email, "password": password, "pin": DEFAULT_PIN}


def _press_buy_on_marketplace(page: Page) -> list:
    """Buy now on the Woodside card, then the PIN. Returns the API calls (method, path) sent while doing it."""
    calls = []
    page.on("request", lambda r: calls.append((r.method, r.url.split("/api/v1")[-1])) if "/api/" in r.url else None)
    page.wait_for_url(lambda url: "/login" not in url, timeout=30000)
    page.goto(BASE_URL, wait_until="domcontentloaded")
    S_buy_flow(page, SecondaryAttestation(page).property_name).open_buy_form()
    return calls


def _assert_blocked_with_pending_message(page: Page, calls: list) -> None:
    # A-02: the toast carries the approved wording, word for word
    toast = page.get_by_text(PENDING_TITLE)
    expect(toast).to_be_visible(timeout=15000)
    expect(page.get_by_text(PENDING_BODY)).to_be_visible()
    # A-03: no trade form opened, and the signed investor is not sent back to the application
    page.wait_for_timeout(1500)
    assert page.locator("#share").count() == 0 and page.locator("#limit").count() == 0, "a trade form opened for a pending investor"
    assert page.locator('text="Unlock Your Trading Access" >> visible=true').count() == 0, \
        "Unlock modal shown to an investor who already signed (should be the pending message)"
    # A-03: nothing that places or changes an order was sent
    order_calls = [c for c in calls if c[0] in ("POST", "PUT", "PATCH") and ORDER_CALL.search(c[1])]
    assert not order_calls, f"order request sent for a pending investor: {order_calls}"


def test_a02_a03_b02_pending_investor_is_blocked_with_the_approved_message(page: Page, pending_user):
    """After signing, Buy now + a valid PIN shows 'Secondary Market approval pending' (exact wording), opens no trade
    form, shows no Unlock modal and sends no order request."""
    _login(page, pending_user)
    calls = _press_buy_on_marketplace(page)
    _assert_blocked_with_pending_message(page, calls)


def test_a08_pending_message_still_shows_after_logging_in_again(browser, pending_user):
    """The block belongs to the account, not the session: a brand new browser session gets the same message."""
    context = browser.new_context()
    try:
        page = _login(context.new_page(), pending_user)
        calls = _press_buy_on_marketplace(page)
        _assert_blocked_with_pending_message(page, calls)
    finally:
        context.close()


def test_a06_message_can_be_closed_and_comes_back_on_the_next_attempt(page: Page, pending_user):
    """The message stays until closed (staging: still up after 20+ seconds), closes with its X, leaves the page usable,
    and pressing Buy again shows it again, one message at a time."""
    _login(page, pending_user)
    _press_buy_on_marketplace(page)
    notice = page.locator(".ant-notification-notice").filter(has_text=PENDING_TITLE)
    expect(notice).to_have_count(1, timeout=15000)
    notice.locator(".ant-notification-notice-close").click()
    expect(notice).to_have_count(0, timeout=10000)
    expect(page.get_by_role("link", name="Portfolio")).to_be_visible()   # the page is still usable
    S_buy_flow(page, SecondaryAttestation(page).property_name).open_buy_form()
    expect(notice).to_have_count(1, timeout=15000)   # exactly one, not stacked
