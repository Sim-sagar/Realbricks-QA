"""RDS-1014 (Add Primary Offering to My Assets), web only. Read-only checks: nothing here places an order, so they
are safe on shared staging. Cases that need a Pending primary order live in the 'mutating' tests."""
import pytest
from decimal import Decimal
from playwright.sync_api import Page, expect
from realbricks.Configs.constants import BASE_URL, INITIAL_SHARE_PRICE, SPARE_SECONDARY_USER, PORTFOLIO_URL
from realbricks.Page.login_flow import login_User
from realbricks.Page.my_assets_page import PortfolioAssets, money
from realbricks.Utils.primary_helpers import load_user, login, my_assets_rows, portfolio_card, portfolio_open_orders

pytestmark = [pytest.mark.regression, pytest.mark.ticket("RDS-1014")]


def _rows_by_market(assets, market):
    return [r for r in assets.asset_rows() if r["Market Type"] == market]


class TestOpenOrders:
    def test_open_orders_empty_state(self, logged_in_page: Page):
        """TC-008 - a user with no open orders sees the normal empty state (no stray rows)."""
        assets = PortfolioAssets(logged_in_page).open()
        assert assets.open_orders_empty(), "this user is expected to have no open orders"


class TestMarketTypeColumn:
    def test_market_type_is_right_before_total_value(self, secondary_non_mutating_user: Page):
        """TC-021 - 'Market Type' sits immediately before 'Total Value'."""
        heads = PortfolioAssets(secondary_non_mutating_user).open().headers()
        assert heads.index("Market Type") == heads.index("Total Value") - 1, heads

    def test_columns_stay_aligned_when_scrolled_sideways(self, secondary_non_mutating_user: Page):
        """TC-023 - on a narrow window the Property column stays put and the other columns scroll together."""
        page = secondary_non_mutating_user
        page.set_viewport_size({"width": 800, "height": 900})
        assets = PortfolioAssets(page).open()
        row = assets.asset_rows()[0]["_row"]
        property_before = assets.column_left("Property")
        scroller = assets.assets.locator(".ant-table-content, .ant-table-body").first
        assert scroller.evaluate("e => e.scrollWidth > e.clientWidth"), "table should scroll sideways at this width"
        scroller.evaluate("e => e.scrollLeft = 250")
        page.wait_for_timeout(500)
        assert abs(assets.column_left("Property") - property_before) <= 1, "Property column must stay fixed"
        for header in ("Market Type", "Total Value", "Portfolio Volume"):
            assert abs(assets.column_left(header) - assets.column_left(header, in_row=row)) <= 1, f"{header} misaligned"


class TestTotalRow:
    def test_total_value_and_quantity_equal_the_sum_of_the_rows(self, secondary_non_mutating_user: Page):
        """TC-024 (value) - the Total row equals the sum of every row's Total Value, and its Quantity the sum of Quantity."""
        assets = PortfolioAssets(secondary_non_mutating_user).open()
        rows = assets.asset_rows()
        assert len(rows) >= 3
        total = assets.total_cells()
        assert sum(money(r["Total Value"]) for r in rows) == money(total["Total Value"])
        assert sum(int(r["Quantity"].replace(",", "")) for r in rows) == int(total["Quantity"].replace(",", ""))

    def test_total_row_lines_up_with_its_columns(self, secondary_non_mutating_user: Page):
        """TC-026 - after a sideways scroll the Total label stays under Property and the totals under their columns."""
        page = secondary_non_mutating_user
        page.set_viewport_size({"width": 800, "height": 900})
        assets = PortfolioAssets(page).open()
        scroller = assets.assets.locator(".ant-table-content, .ant-table-body").first
        scroller.evaluate("e => e.scrollLeft = 250")
        page.wait_for_timeout(500)
        summary = assets.assets.locator(".ant-table-summary tr").first.locator("td")
        heads = assets.headers()
        assert abs(summary.nth(0).bounding_box()["x"] - assets.column_left("Property")) <= 1
        for header in ("Total Value", "Quantity"):
            assert abs(summary.nth(heads.index(header)).bounding_box()["x"] - assets.column_left(header)) <= 1, header


class TestEmptyPortfolio:
    def test_new_account_shows_empty_state_and_no_tables(self, empty_portfolio_user: Page):
        """TC-027 / TC-008 - An account with no orders and no assets shows the empty state: $0.00 cards, no Open Orders
        table, no My Assets table (so no Total row) and a Browse properties button."""
        page = empty_portfolio_user
        page.goto(PORTFOLIO_URL, wait_until="domcontentloaded")
        expect(page.get_by_text("Start potentially building your wealth.")).to_be_visible(timeout=30000)
        expect(page.get_by_text("Browse properties", exact=True)).to_be_visible()
        for card in ("Total Account Value", "Last Dividend", "Available Wallet Balance"):
            expect(page.get_by_text(card, exact=True)).to_be_visible()
        expect(page.get_by_text("$0.00", exact=True)).to_have_count(3)   # one per card
        assert page.locator(".ant-table").count() == 0, "no Open Orders / My Assets table expected"
        assert page.locator(".ant-table-summary").count() == 0, "no Total row expected"


class TestSecondaryRowsUnchanged:
    def test_secondary_rows_keep_arrow_trade_and_best_bid(self, secondary_non_mutating_user: Page):
        """TC-033 - Secondary rows keep the details arrow, the Trade button and a real Best Bid."""
        secondary = _rows_by_market(PortfolioAssets(secondary_non_mutating_user).open(), "Secondary")
        assert secondary, "this user is expected to hold secondary assets"
        for r in secondary:
            name = r["Property"]
            assert r["_row"].locator("td").first.locator("svg, img, .anticon").count() > 0, f"{name}: details arrow missing"
            assert r["_row"].get_by_text("Trade").count() == 1, f"{name}: Trade button missing"
            assert money(r["Best Bid"]) is not None, f"{name}: Best Bid should be a price, got {r['Best Bid']!r}"

    def test_primary_rows_have_no_arrow_no_trade_and_na_best_bid(self, secondary_non_mutating_user: Page):
        """TC-018/019/017 - Primary rows: no details arrow, no Trade button, Best Bid 'NA'. (Bonus: same page, free to check.)"""
        primary = _rows_by_market(PortfolioAssets(secondary_non_mutating_user).open(), "Primary")
        assert primary, "this user is expected to hold primary assets"
        for r in primary:
            name = r["Property"]
            assert r["_row"].locator("td").first.locator("svg, img, .anticon").count() == 0, f"{name}: has a details arrow"
            assert r["_row"].get_by_text("Trade").count() == 0, f"{name}: shows a Trade button"
            assert r["Best Bid"] == "NA", f"{name}: Best Bid is {r['Best Bid']!r}, expected 'NA'"


class TestUserIsolation:
    def test_users_only_see_their_own_assets(self, logged_in_page: Page, browser):
        """TC-032 - two users in separate sessions each see only their own holdings and orders."""
        mine = {r["Property"] for r in PortfolioAssets(logged_in_page).open().asset_rows()}
        ctx = browser.new_context()
        try:
            other_page = ctx.new_page()
            login = login_User(other_page, SPARE_SECONDARY_USER)
            login.Open(); login.Login(); login.login_button(); login.OTP()
            theirs = {r["Property"] for r in PortfolioAssets(other_page).open().asset_rows()}
        finally:
            ctx.close()
        assert mine and theirs
        assert mine != theirs, "two different users should not have identical holdings"
        assert "October" in mine and "October" not in theirs, "a holding that belongs to one user leaked to the other"
        assert "Test Property 11" in theirs and "Test Property 11" not in mine


class TestPendingPrimaryOrder:
    """Needs a Pending primary order on the B_T user (a bank-funded buy; it stays Pending until the payment is approved
    in Dwolla). Each test skips itself when there is none, so they are safe to run any time."""

    @staticmethod
    def _pending(page):
        assets = PortfolioAssets(page).open()
        orders = []
        for row in assets.open_order_rows():
            cells = [c.inner_text().strip() for c in row.locator("td").all()]
            orders.append(dict(zip(["Property", "Category", "Date", "Type", "Total Purchase", "Quantity", "Order Price",
                                    "Last Price", "Status"], cells)))
        orders = [o for o in orders if o["Type"] == "IPO"]   # secondary buys can sit in Open Orders too
        if not orders:
            pytest.skip("no Pending primary order on this account right now (approved in Dwolla, or not placed yet)")
        return assets, orders

    def test_pending_primary_order_is_listed(self, user_for_every_transaction: Page):
        """TC-001 - a pending primary order shows in Open Orders with every column filled in."""
        _, orders = self._pending(user_for_every_transaction)
        for o in orders:
            assert o["Category"] == "Purchased" and o["Type"] == "IPO", o
            assert all(o[k] for k in o), f"empty column in {o}"
            assert "% funded" in o["Status"], o

    def test_property_with_only_pending_shares_is_hidden_from_my_assets(self, user_for_every_transaction: Page):
        """TC-012 - a property whose only shares are pending does not appear in My Assets."""
        assets, orders = self._pending(user_for_every_transaction)
        held = {r["Property"] for r in assets.asset_rows()}
        for o in orders:
            assert o["Property"] not in held, f"{o['Property']} is pending but already listed in My Assets"

    def test_total_purchase_is_quantity_times_price_plus_platform_fee(self, user_for_every_transaction: Page):
        """TC-030 - Total purchase = Quantity x Order price + the flat platform fee ($2.50), e.g. 1 x $10.00 -> $12.50."""
        from realbricks.Configs.constants import PLATFORM_FEE
        _, orders = self._pending(user_for_every_transaction)
        for o in orders:
            expected = money(o["Quantity"]) * money(o["Order Price"]) + Decimal(str(PLATFORM_FEE))
            assert money(o["Total Purchase"]) == expected, o

    def test_bank_funded_order_leaves_the_wallet_alone(self, user_for_every_transaction: Page):
        """TC-028 (partial) - a bank-funded order must not take money from the wallet; the balances still add up."""
        from realbricks.Page.balance_transaction import balance_and_transaction
        self._pending(user_for_every_transaction)
        bt = balance_and_transaction(user_for_every_transaction)
        bt.navigation()
        b = bt.account_balances()
        assert money(b["total_account_value"]) == money(b["shares_investments"]) + money(b["wallet_balance"]), b


def test_tc_pm_03_pending_and_completed_orders_in_one_property(page: Page):
    """TC-PM-03 - Completed and pending primary orders in one property: My Assets and the totals count the completed
    shares only, and Open Orders lists only the pending order. Read-only; uses the new primary-test user."""
    user = load_user()
    order = user.get("worked_order")
    if not order:
        pytest.skip("No recorded primary order: run test_primary_buy_new_user first")
    login(page, user)
    name, completed = order["property"], order["shares"]
    pending = [r for r in portfolio_open_orders(page) if r["Property"] == name]
    held = [r for r in my_assets_rows(page) if r["Property"] == name]
    if not pending or not held:
        pytest.skip(f"Needs a settled and a pending order in {name}: pending rows {len(pending)}, held rows {len(held)}")

    assert len(held) == 1, f"expected one My Assets row for {name}, got {len(held)}"
    row = held[0]
    price = money(row["Avg Price Paid"])
    assert int(row["Quantity"]) == completed, f"quantity {row['Quantity']} should be the {completed} completed shares only"
    assert money(row["Total Value"]) == price * completed, f"total value {row['Total Value']} includes more than completed"
    assert str(completed) not in [r["Quantity"] for r in pending], "the completed order is still under Open Orders"

    # Totals count completed shares only: Total Account Value = My Assets total + wallet, without the pending amount
    invested = sum(money(r["Total Value"]) for r in my_assets_rows(page))
    wallet = portfolio_card(page, "Available Wallet Balance")
    assert portfolio_card(page, "Total Account Value") == invested + wallet


# ── Completed primary orders ──
# TC-007, TC-011 and TC-025 need a settled AND a pending order in one property: test_tc_pm_03 above covers them.

def _recorded_order():
    user = load_user()
    order = user.get("worked_order")
    if not order:
        pytest.skip("No recorded primary order: run test_primary_buy_new_user first")
    return user, order


class TestCompletedPrimaryOrder:
    def test_completed_order_moved_from_open_orders_to_my_assets(self, page: Page):
        """TC-002, TC-009, TC-029 (end state only: the settlement itself is done by hand in Dwolla)."""
        user, order = _recorded_order()
        login(page, user)
        assets = PortfolioAssets(page).open()
        name, shares = order["property"], order["shares"]
        if any(r["Property"] == name and int(r["Quantity"]) == shares for r in portfolio_open_orders(page)):
            pytest.skip(f"The order for {name} is still pending: approve it in Dwolla first")
        rows = [r for r in assets.asset_rows() if r["Property"] == name]
        assert len(rows) == 1, f"expected one My Assets row for {name}, got {len(rows)}"
        row = rows[0]
        assert row["Market Type"] == "Primary", row
        assert int(money(row["Quantity"])) == shares, row
        assert money(row["Avg Price Paid"]) == Decimal(str(INITIAL_SHARE_PRICE)), row
        assert money(row["Total Value"]) == Decimal(str(INITIAL_SHARE_PRICE)) * shares, row

    def test_primary_rows_show_zero_total_gain(self, user_for_every_transaction: Page):
        """TC-016 - Total Gain is $0 for primary holdings."""
        rows = _rows_by_market(PortfolioAssets(user_for_every_transaction).open(), "Primary")
        assert rows, "this user is expected to hold primary shares"
        wrong = {r["Property"]: r["Total Gain"] for r in rows if money(r["Total Gain"]) != 0}
        assert not wrong, wrong

    def test_portfolio_volume_adds_up_to_100_percent(self, user_for_every_transaction: Page):
        """TC-014 - Portfolio Volume totals 100%. Each row is rounded to 2 decimals, so allow 0.005 per row."""
        rows = PortfolioAssets(user_for_every_transaction).open().asset_rows()
        total = sum(money(r["Portfolio Volume"]) for r in rows)
        assert abs(total - 100) <= Decimal("0.005") * len(rows), f"{total}% over {len(rows)} rows"

    def test_market_type_pills(self, logged_in_page: Page):
        """TC-022 - each row's pill says Primary or Secondary and uses the matching style."""
        assets = PortfolioAssets(logged_in_page).open()
        column = assets.headers().index("Market Type")
        seen = set()
        for row in assets.asset_rows():
            kind = row["Market Type"]
            assert kind in ("Primary", "Secondary"), row
            pill = row["_row"].locator("td").nth(column).locator(".market-type-tag")
            expect(pill).to_have_class(f"market-type-tag market-type-tag--{kind.lower()}")
            seen.add(kind)
        assert seen == {"Primary", "Secondary"}, f"this user is expected to hold both kinds, saw {seen}"

    def test_each_property_has_one_row(self, logged_in_page: Page):
        """TC-010 (partial) - no property is listed twice. The full case needs one property held in both markets."""
        names = [r["Property"] for r in PortfolioAssets(logged_in_page).open().asset_rows()]
        assert len(names) == len(set(names)), names

    @pytest.mark.xfail(strict=True, raises=AssertionError,
                       reason="TC-020: the asset page of a primary holding shows Sell. To be confirmed with product.")
    def test_primary_asset_page_offers_no_sell(self, page: Page):
        """TC-020 - a primary holding cannot be sold, including by opening its asset page directly. Never submits."""
        user, order = _recorded_order()
        login(page, user)
        PortfolioAssets(page).open()
        page.goto(f"{BASE_URL}/portfolio/assets/{order['property_id']}", wait_until="domcontentloaded")
        expect(page.get_by_text("Investment summary")).to_be_visible(timeout=60_000)
        expect(page.get_by_role("button", name="Sell", exact=True)).to_have_count(0)

    @pytest.mark.skip(reason="TC-015: My Assets has no 'Last Price' column any more (it shows Avg Price Paid)")
    def test_primary_row_last_price_is_offering_price(self):
        """TC-015 - a primary row's Last Price is the offering price."""
