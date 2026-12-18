"""RDS-1112, admin side: the Trading Approve action that records North Capital's approval for a Secondary investor.

Cases follow RDS-1112-Secondary-Approval-Test-Cases.md (C-*, plus the investor seeing the gate lift).
Everything runs on two throwaway @yopmail.com investors created here (one signed, one not). The approval cannot be
undone, so the tests are marked mutating. They run in file order: the signed investor is approved by the LAST admin test.
Observed on staging 2026-12-18 and asserted as the rule: unsigned = "Not Accepted" and no application row;
signed = "Pending"; approved = "Approved" with isNorthCapitalApproved, northCapitalApprovedAt and northCapitalApprovedBy set.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
import pytest
from playwright.sync_api import expect
from realbricks.DB.db_connector import DBConnector
from realbricks.Page.admin_users_page import ADMIN_UI, AdminUsersPage
from realbricks.Page.secondary_attestation import SecondaryAttestation
from realbricks.Page.secondary_market_flow import S_buy_flow
from realbricks.Configs.constants import BASE_URL
from realbricks.Utils.secondary_approval_helpers import (
    application_row, create_onboarded_user, sign_secondary_agreement, user_id)
from realbricks.Utils.secondary_helpers import admin_ui_login
from realbricks.conftest import _login

pytestmark = [pytest.mark.ticket("RDS-1112"), pytest.mark.mutating]
logger = logging.getLogger(__name__)

POPUP_TEXT = "Has North Capital approved this investor?"
APPROVED_TOAST = "Secondary Market trading approved"
PENDING_TITLE = "Secondary Market approval pending"
FIRST_INVESTMENT_RULE = "You must complete your first investment on the initial offerings marketplace"


@pytest.fixture(scope="module")
def db():
    conn = DBConnector()
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def admin_context(browser, db):
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    admin_ui_login(ctx, db)
    yield ctx
    ctx.close()


@pytest.fixture(scope="module")
def unsigned(browser, db) -> dict:
    user = create_onboarded_user(browser, "unsigned")
    return {**user, "id": user_id(db, user["email"])}


@pytest.fixture(scope="module")
def signed(browser, db) -> dict:
    user = create_onboarded_user(browser, "signed")
    sign_secondary_agreement(browser, user)
    return {**user, "id": user_id(db, user["email"])}


class AdminUserDetail:
    """/users/<id> in the admin UI."""

    def __init__(self, ctx, uid: int):
        self.page = ctx.new_page()
        self.page.goto(f"{ADMIN_UI}/users/{uid}")
        self.approve = self.page.get_by_role("button", name="TRADING APPROVE")
        self.approve.wait_for(timeout=30000)
        self.page.wait_for_timeout(1500)   # the status is filled in after the buttons render

    def reload(self):
        self.page.reload()
        self.approve.wait_for(timeout=30000)
        self.page.wait_for_timeout(1500)

    def agreement_status(self) -> str:
        text = re.sub(r"\s+", " ", self.page.locator("body").inner_text())
        m = re.search(r"Secondary Listing Agreement:\s*(.+?)\s*Subscribe For SMS", text)
        assert m, "no 'Secondary Listing Agreement' line on the user detail page"
        return m.group(1)

    def close(self):
        self.page.close()


def _trading_approved_in_list(ctx, email: str) -> str:
    page = ctx.new_page()
    try:
        users = AdminUsersPage(page)
        users.open()
        users.search(email)
        assert users.emails() == [email], f"expected one row for {email}, got {users.emails()}"
        return users.column("TRADING APPROVED")[0]
    finally:
        page.close()


# ── C-01 / C-02: what the admin sees before approval ──

def test_c01_status_is_not_accepted_before_signing_and_pending_after(admin_context, db, unsigned, signed):
    for who, expected_text, has_row in ((unsigned, "Not Accepted", False), (signed, "Pending", True)):
        detail = AdminUserDetail(admin_context, who["id"])
        try:
            assert detail.agreement_status() == expected_text, f"{who['email']}: {detail.agreement_status()!r}"
        finally:
            detail.close()
        row = application_row(db, who["id"])
        assert (row is not None) == has_row, f"{who['email']}: application row present={row is not None}, expected {has_row}"
        if row:
            assert row["isAgreementSigned"] is True and row["isNorthCapitalApproved"] is False


def test_c02_trading_approve_is_enabled_only_after_signing(admin_context, unsigned, signed):
    d = AdminUserDetail(admin_context, unsigned["id"])
    try:
        expect(d.approve).to_be_disabled()
    finally:
        d.close()
    d = AdminUserDetail(admin_context, signed["id"])
    try:
        expect(d.approve).to_be_enabled()
    finally:
        d.close()


# ── C-03: confirmation popup ──

def test_c03_popup_asks_for_confirmation_and_cancel_changes_nothing(admin_context, db, signed):
    d = AdminUserDetail(admin_context, signed["id"])
    try:
        d.approve.click()
        expect(d.page.get_by_text(POPUP_TEXT)).to_be_visible()
        expect(d.page.get_by_text("Confirming will enable Secondary Market trading for this user.")).to_be_visible()
        expect(d.page.get_by_role("button", name=re.compile("YES, APPROVE", re.I))).to_be_visible()
        d.page.get_by_role("button", name=re.compile("CANCEL", re.I)).click()
        expect(d.page.get_by_text(POPUP_TEXT)).to_be_hidden()
        d.reload()
        assert d.agreement_status() == "Pending"
        expect(d.approve).to_be_enabled()
    finally:
        d.close()
    assert application_row(db, signed["id"])["isNorthCapitalApproved"] is False, "Cancel still recorded an approval"
    assert _trading_approved_in_list(admin_context, signed["email"]) == "No"


# ── C-04 / C-05 / C-07 / D: approve (last, it cannot be undone) ──

def test_c04_c05_c07_approve_records_who_and_when_and_cannot_be_repeated(admin_context, db, signed):
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    d = AdminUserDetail(admin_context, signed["id"])
    try:
        d.approve.click()
        d.page.get_by_role("button", name=re.compile("YES, APPROVE", re.I)).click()
        expect(d.page.get_by_text(APPROVED_TOAST).first).to_be_visible(timeout=15000)
        d.reload()
        assert d.agreement_status() == "Approved"          # C-04
        expect(d.approve).to_be_disabled()                  # C-07: nothing left to click, so no duplicate approval from the UI
    finally:
        d.close()
    row = application_row(db, signed["id"])
    assert row["isNorthCapitalApproved"] is True
    assert row["northCapitalApprovedBy"], "approval recorded without the approving admin"   # C-04: who
    at = row["northCapitalApprovedAt"]
    assert at is not None and started <= at <= datetime.now(timezone.utc) + timedelta(seconds=5), f"approval time {at} is not 'now'"   # C-04: when
    assert _trading_approved_in_list(admin_context, signed["email"]) == "Yes"   # C-05


def test_d_after_approval_the_pending_message_is_gone_and_the_next_rule_applies(page, signed):
    """The approved investor no longer gets 'Secondary Market approval pending'. A new investor is then stopped by the
    older first-investment rule, which is the next gate. (A full trade needs an account past the 60-day hold.)"""
    _login(page, signed)
    page.wait_for_url(lambda url: "/login" not in url, timeout=30000)
    page.goto(BASE_URL, wait_until="domcontentloaded")
    S_buy_flow(page, SecondaryAttestation(page).property_name).open_buy_form()
    expect(page.get_by_text(FIRST_INVESTMENT_RULE)).to_be_visible(timeout=15000)
    assert page.get_by_text(PENDING_TITLE).count() == 0, "still shows the approval-pending message after admin approval"
