"""Throwaway investors for the RDS-1112 tests. Plain functions, no fixtures or tests."""
import logging
import uuid
from playwright.sync_api import expect
from realbricks.Page.secondary_attestation import SecondaryAttestation
from realbricks.Utils import create_pool_users as pool
from realbricks.conftest import _login
from realbricks.test_data.sign_up_data import _BASE_USER

logger = logging.getLogger(__name__)
SIGNED_TOAST = "Secondary listing agreement has been accepted successfully"


def create_onboarded_user(browser, prefix: str) -> dict:
    """Register, verify and onboard a John Smith user (the only identity staging KYC approves automatically)."""
    user = {**_BASE_USER, "email": f"{prefix}{uuid.uuid4().hex[:6]}@yopmail.com"}
    context = browser.new_context()
    try:
        page = context.new_page()
        token = pool.register(page, user, pool.INDIVIDUAL)
        pool.onboard(page, user, pool.INDIVIDUAL, token)
    finally:
        context.close()
    return user


def sign_secondary_agreement(browser, user: dict) -> None:
    """Complete the Secondary application (ID, details) and sign the agreement. Cannot be undone."""
    context = browser.new_context()   # fresh session: the onboarding page is already signed in
    try:
        page = _login(context.new_page(), user)
        flow = SecondaryAttestation(page)
        flow.open_unlock_modal()
        flow.start_application()
        flow.upload_id_if_asked()
        expect(flow.details_title).to_be_visible()
        flow.fill_required(status="Student")
        flow.continue_button.click()
        expect(flow.agreement_title).to_be_visible(timeout=30000)
        boxes = page.locator(".ant-modal-body").last.get_by_role("checkbox")
        boxes.nth(0).check()
        boxes.nth(1).check()
        flow.agree_button.click()
        expect(page.get_by_text(SIGNED_TOAST)).to_be_visible(timeout=30000)
    finally:
        context.close()


def user_id(db, email: str) -> int:
    row = db.fetch_one('SELECT id FROM public."User" WHERE email = %s', (email,))
    assert row, f"no user with email {email}"
    return int(row["id"] if isinstance(row, dict) else row[0])


def application_row(db, uid: int):
    """The user's SecondaryMarketApplication row, or None when they never signed."""
    return db.fetch_one(
        'SELECT "isAgreementSigned", "isNorthCapitalApproved", "northCapitalApprovedAt", "northCapitalApprovedBy", status '
        'FROM public."SecondaryMarketApplication" WHERE "userId" = %s AND "deletedAt" IS NULL', (uid,))
