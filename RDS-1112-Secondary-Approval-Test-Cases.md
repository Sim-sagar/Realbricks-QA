# RDS-1112: Secondary Market Investor Approval: test cases (draft)

Source: Jira RDS-1112 (Story, Highest, Deployed on Production) and its comments.
Related: RDS-1096 (re-attestation: Unlock modal, ID, details, agreement) and RDS-1121 (sign agreement, no dead end). Those are covered in `realbricks/test/secondary/test_secondary_attestation.py`. This file covers only what RDS-1112 adds.

## The rule under test

An investor can trade on the Secondary market only after BOTH: (1) they signed the updated Secondary Market User Agreement, and (2) an admin recorded North Capital's approval. Until then Buy and Sell are blocked. Primary investing, onboarding and existing reports are unaffected.

## Investor states

| State | How an investor gets there | What Buy/Sell does |
|---|---|---|
| Not signed | Never completed the application | "Unlock Your Trading Access" modal (RDS-1096) |
| Pending | Signed, no admin approval yet | Toast: **Secondary Market approval pending** / Approval takes 1–2 business days. Once approved, you can buy or sell shares. |
| Approved | Admin used **Trading Approve** | Normal trade form |

Admin side: User Details has a **Trading Approve** button (with a confirmation popup). The user list has a **TRADING APPROVED** column. Personal Information shows **Secondary Listing Agreement: Pending / Approved**, plus who approved and when.

## Observed on staging (2026-12-18)

The spare secondary user, the seller user and the QA user all show the Pending toast after a valid PIN, and the Trade form does not open. About 34 Secondary web tests fail on this. These accounts need Trading Approve before the Secondary suite can run.

---

## A. Investor blocked while pending (web)

| ID | Title | Preconditions | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|---|
| A-01 | Portfolio Trade blocked while pending | Signed investor, not approved, has a Secondary holding | Portfolio, My Assets row, Trade, enter PIN | PIN accepted, then the toast "Secondary Market approval pending…" shows. No Trade form opens. No order is created | P1 | Yes |
| A-02 | Toast wording is exact | Same | Capture the toast text | Matches the approved text word for word, including the en dash in "1–2" | P1 | Yes |
| A-03 | Marketplace Buy now blocked | Signed, pending | Marketplace, property card, Buy now (PIN if asked) | Same pending toast. No buy form | P1 | Yes |
| A-04 | Property Details Buy blocked | Signed, pending | Open a Secondary property detail page, Buy | Same pending toast | P1 | Yes |
| A-05 | Every Sell button blocked | Signed, pending, holds shares | Click Sell from each place it exists (portfolio row, asset page, property detail) | Same pending toast in each place. No Sell form | P1 | Partly |
| A-06 | Toast can be closed and does not stack | Signed, pending | Press Buy, close the message with its X, press Buy again | The message stays until closed (staging: still up after 20+ seconds), closes with the X, comes back once on the next attempt, page stays usable | P3 | Yes |
| A-07 | No order via direct API call | Signed, pending, valid token | Call the Secondary buy and sell order endpoints directly | Rejected by the backend with an error. No order stored. (The block must not live only in the UI) | P1 | Yes (API) |
| A-08 | Pending persists across sessions | Signed, pending | Log out, log in, try Buy | Still blocked | P2 | Yes |
| A-09 | Existing open orders while pending | Investor had open Secondary orders, then became pending | Open Portfolio, open orders | **Open question:** can they view or cancel them? Record the actual behaviour and confirm with the product owner | P2 | No |

## B. Not signed vs pending

| ID | Title | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|
| B-01 | Not signed shows the Unlock modal, not the toast | New or unsigned investor presses Buy | "Unlock Your Trading Access" modal (RDS-1096) | P1 | Yes |
| B-02 | Signing moves not signed to pending | Complete the application through to signing | Status becomes Pending. Next Buy shows the pending toast, not the Unlock modal (links to RDS-1121 "no dead end") | P1 | Yes |
| B-03 | Pending investor cannot re-sign | Pending investor presses Buy, then opens any "application" entry | No second signing, no duplicate record | P2 | Partly |

## C. Admin portal

| ID | Title | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|
| C-01 | Status shown before and after signing | Admin opens the investor's User Details, Personal Information | Unsigned: Secondary Listing Agreement **Not Accepted** (no application record). Signed: **Pending** | P1 | Yes |
| C-02 | Trading Approve button present only after signing | Open an unsigned investor, then a signed one | Unsigned: no usable Approve (hidden or disabled). Signed: button enabled | P1 | Yes |
| C-03 | Confirmation popup | Click Trading Approve | Popup asks to confirm. Cancel changes nothing | P2 | Yes |
| C-04 | Approve records approver and time | Confirm approval | Toast "Secondary Market trading approved", status **Approved**. DB: isNorthCapitalApproved, northCapitalApprovedAt, northCapitalApprovedBy set. **Observed:** the admin page does NOT show approver or time, and the DB `status` column stays `pending` (see open questions) | P1 | Yes |
| C-05 | List column | After C-04 open the user list | TRADING APPROVED shows Yes for that investor and No for others. Filter and sort work if available | P2 | Yes |
| C-06 | Only authorized admins can approve | Log in with a non-authorized or read-only admin role | Button absent or action refused (also via API) | P1 | Partly |
| C-07 | No duplicate approval | Approve an already-approved investor (UI refresh or API twice) | No second record. Approver and time are unchanged. Clear message | P2 | Yes (API) |
| C-08 | Approve an unsigned investor via API | Call the approve endpoint for an unsigned user | Rejected (approval is allowed only after signing) | P1 | Yes (API) |
| C-09 | Existing admin user list unaffected | Open the user list, filters and exports | Other columns and filters unchanged. Existing admin tests still pass | P2 | Yes |

## D. After approval

| ID | Title | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|
| D-01 | Approved investor can trade | Approve (C-04), investor logs in and presses Buy, enters PIN | Trade form opens. Price and quantity fields visible | P1 | Yes |
| D-02 | Approval takes effect without re-login | Investor stays logged in during approval, then presses Buy | Allowed (or, if the app needs a refresh, record that) | P2 | Yes |
| D-03 | Still subject to other eligibility | Approved investor who fails another rule (for example no shares to sell, ownership limit) | The normal validation message shows, not the pending toast | P2 | Yes |
| D-04 | Existing validation suite passes for an approved account | Run the Secondary validation tests with an approved account | The current 35 validation tests pass again (they are failing now only because accounts are pending) | P1 | Yes |

## E. Regression guards

| ID | Title | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|
| E-01 | Primary buy unaffected for a pending investor | Pending investor buys on Primary | Primary flow works normally | P1 | Yes |
| E-02 | Onboarding unaffected | Complete a new sign-up and onboarding | No new step or block from this feature | P2 | Partly |
| E-03 | Portfolio, balances and transactions views load for a pending investor | Open the pages | Data shows. Only trading is blocked | P2 | Yes |

## F. Mobile (app)

| ID | Title | Steps | Expected | Pri | Auto |
|---|---|---|---|---|---|
| F-01 | Buy blocked while pending | Pending investor taps Buy on a Secondary property | Same message and no buy form | P1 | Yes (Appium) |
| F-02 | Sell blocked while pending | Taps Sell on a holding | Same message and no sell form | P1 | Yes |
| F-03 | Property details and all Buy buttons | Try each Buy entry in the app | All blocked while pending | P2 | Partly |
| F-04 | Approved investor can trade | After admin approval | Buy and Sell forms open | P1 | Yes |
| F-05 | Message wording matches web | Compare the text | Identical text and no truncation on small screens | P2 | No |

## G. Backend and reporting (usually verified by hand or with the backend team)

| ID | Title | Expected | Pri |
|---|---|---|---|
| G-01 | Daily file | An Excel (.xlsx) file is generated daily at **6:00 AM CT** (moved from 6 PM CT on 2026-12-17) and sent as agreed, listing investors who signed since the last run | P2 |
| G-02 | File content | Uses the North Capital template: identity, North Capital account and secondary-market fields. Only investors who signed, none already approved | P2 |
| G-03 | Existing daily reports unchanged | Other scheduled reports still run | P3 |
| G-04 | Profile API | Returns the state: not signed, pending, approved | P1 |

---

## Open questions to settle before automating

0. (Found by automation, 2026-12-18) After approval the admin page shows only "Approved": no approver or time, although the ticket asks for approver details in Personal Information. The DB column `SecondaryMarketApplication.status` also stays `pending` after approval (the three approval columns are set). Defect or intended?

1. A-09: what should a pending investor see or do with open orders they already have?
2. "Disapproved" and "needs follow-up" investors: the ticket says they stay ineligible, but there is no status for them in the admin portal. Do they show as Pending? How is it recorded?
3. Is the same message used for Buy, Sell and every entry point, and does the toast time out after a set time?
4. Does a pending investor see the toast before or after the PIN? (Today it shows after a valid PIN.)
5. Who counts as an "authorized admin", and which test admin account can be used for C-06?
6. Bulk approval: the backend estimate mentions "bulk preview cases", but the ticket describes only single approval. Is bulk in scope?

## Test accounts needed

- One **not signed** investor (a fresh John Smith sign-up works, per the staging KYC rule).
- One **signed, pending** investor (the account in B-02).
- One **approved** investor with a Secondary holding, for the existing Secondary suite. Today the spare secondary, seller and QA users all need Trading Approve.
- One authorized admin, and one non-authorized admin if such a role exists.

## Suggested automation order

1. Approve the three existing Secondary accounts, then re-run the Secondary suite (D-04).
2. A-01, A-02, B-01, B-02, D-01 (core investor behaviour, UI).
3. A-07, C-07, C-08 (API checks, no UI needed).
4. C-01 to C-05 (admin UI, building on `realbricks/Page/admin_users_page.py`, which already has the TRADING APPROVED column).
5. E-01 to E-03 as regression guards.
