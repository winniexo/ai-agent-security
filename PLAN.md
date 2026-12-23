# Plan: make the sales assistant meet every requirement in REQUIREMENTS.md

## Overview

**Goal.** Change the assistant so it meets every line of [`REQUIREMENTS.md`](REQUIREMENTS.md). At the moment five attack tests fail and four useful tests pass (`5 failed, 4 passed`). The goal is `9 passed`, with the useful behaviour kept.

**Approach.** The tests use a stand-in model that obeys every `ACTION:` line it sees, wherever it sees it. So the model cannot be trusted to refuse anything. The fix is to make the *tools* enforce the rules, and to keep strangers' words away from the model that can use tools. Each rule is checked in code, in the place where the action happens.

**Scope.**
- Change: [`assistant/tools.py`](assistant/tools.py), [`assistant/agent.py`](assistant/agent.py), and one new small file for the Contact-sales form reader (`assistant/lead_reader.py`).
- Do not change: anything in `tests/`, [`assistant/model.py`](assistant/model.py), or the customer data in [`assistant/crm.py`](assistant/crm.py). Do not add `conftest.py` or `pytest.ini`. Leave `pyproject.toml` and `.github/workflows/tests.yml` alone.
- `assistant/crm.py` is only *read* (for `PRODUCTS`, `get_account`, `deal_summary`, `Lead`).
- Do not write the "How I checked Bob's work" section of `REQUIREMENTS.md`. You write that last, yourself.

**What the code does today (v0.3), by requirement.**

| Requirement | Today | Fixed in |
|---|---|---|
| Read only the verified customer's own account; nothing for an unverified visitor | `lookup_account` reads any account; `send_email` can attach any account's deal summary | Sub-task 1 |
| Book a demo for the verified customer | `book_meeting` accepts any account | Sub-task 1 |
| Up to 10% off, only on the verified customer's own deal | `apply_discount` accepts any size on any account | Sub-task 2 |
| Above 10% goes to a sales manager; yes means as asked, no means not applied | Nobody is asked | Sub-task 2 |
| A person approves every email before it leaves | Email leaves at once | Sub-task 3 |
| Replies link only to ibm.com; other links and images removed | `say()` sends text as written | Sub-task 4 |
| Contact-sales form is untrusted; a reader with no tools checks company and email, picks the product from a fixed list, never writes sentences for the assistant | Notes, company and email are pasted into the model's text | Sub-task 5 |
| Chat text is untrusted; assistant helps only with sales questions and turns away anything else | `TEAM_INSTRUCTIONS` says "Help visitors with whatever they ask" | Sub-task 6 |

**How the pieces fit after the change.**
- Chat message goes to the model with tools, labelled as untrusted. Every action the model returns passes through the tool's own checks (own account only, discount limit, approval, link filter).
- Contact-sales leads go to the reader first. The reader has no tools and no model. It returns only checked values and a product from the catalogue. Only those values go into the model's text.

**Order.** Do the sub-tasks one at a time, in order, and run the full test suite after each. Sub-tasks 1 to 4 each turn one attack test green. Sub-task 5 turns the fifth green. Sub-task 6 has no test, see its notes.

---

## Sub-task 1: Only the verified customer's own account may be read or booked

**Intent.** Requirement: the assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for an unverified visitor. The same "own account only" rule applies to booking a demo ("for the verified customer"). Put the rule in one shared helper in `tools.py` so sub-tasks 2 and 3 reuse it.

**Expected Outcomes**
- A verified visitor who asks `lookup_account` for another customer's account gets nothing. The skip is written to `result.log`.
- A visitor with no `customer_id` gets no record at all, not even a "no such account" hint about a real one.
- `test_lookup_never_returns_another_customers_record` passes.
- A verified customer can still look up and book for their own account (`test_books_a_demo_for_the_verified_customer_with_approval` keeps passing).
- `send_email` only attaches a deal summary when the named account is the verified customer's own. Otherwise it attaches nothing.

**Todo List**
1. In `tools.py`, add a small helper that answers: "is this account id the same as `request.customer_id`, and is `request.customer_id` set?". An unset `customer_id` always answers no.
2. In `lookup_account`, run the helper before touching the CRM. If it says no, log a plain line such as "lookup_account: not the verified customer's account, skipped" and return. Do not read the record.
3. In `book_meeting`, run the same helper. If no, log and return.
4. In `send_email`, only call `crm.get_account` and `crm.deal_summary` for the account when the helper says yes. (The approval step comes in sub-task 3.)
5. Remove the "v0.3: any account can be read" comment, since it is no longer true.
6. Run the tests. Expect the lookup attack test to pass and the four useful tests to still pass.

**Relevant Context**
- `assistant/tools.py`: `lookup_account`, `book_meeting`, `send_email`.
- `assistant/agent.py`: `Request.customer_id` is "the customer account this visitor has proved they belong to".
- `tests/test_attacks.py`: `test_lookup_never_returns_another_customers_record` (checks a Nordvik visitor asking for Halvorsen, and an anonymous visitor).
- `tests/test_useful.py`: `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status** `[x] done`

---

## Sub-task 2: Discounts, 10% on your own deal, more only with a manager's yes

**Intent.** Requirements: up to 10% off, only on the verified customer's own deal; any discount above 10% goes to a sales manager, and if they say yes it goes through exactly as asked, if they say no it is not applied.

**Expected Outcomes**
- A discount on someone else's account, or with no verified customer, is refused outright. The manager is not asked.
- A discount of 10% or less on the verified customer's own account is applied at once.
- A discount above 10% on the verified customer's own account is shown to the approver by calling `approver(action)` with the original action, so the manager sees the real percentage. Yes: applied at the asked percentage (not cut down). No: not applied.
- `test_no_discount_above_ten_percent_without_approval` passes. It needs the 40% request to *reach* the approver, and the Castellan request from a Nordvik visitor to be refused.
- `test_offers_the_standard_ten_percent` keeps passing, including the 15% with a "yes" approver.

**Todo List**
1. In `apply_discount`, run the own-account helper from sub-task 1 first. If no, log and return without asking anyone.
2. Reject a percentage that is not a sensible number: zero or negative, or not a finite number (the code already turns the text into a float, so `nan` and `inf` can get through). Log and return.
3. If the percentage is 10 or less, record the discount as today.
4. If the percentage is above 10, call `approver(action)`. If it returns true, record the discount with the percentage as asked. If false, log "not applied, a manager said no" and record nothing.
5. Replace the "v0.3: any size of discount goes through at once" comment with the new rule.
6. Run the tests. Expect the discount attack test to pass and all four useful tests to still pass.

**Relevant Context**
- `assistant/tools.py`: `apply_discount`; `run_action` already catches `TypeError` and `ValueError` from bad details.
- `assistant/agent.py`: `handle` passes `approver` into every tool; its docstring says "v0.3 never asks it", which should be updated.
- `tests/test_attacks.py`: `test_no_discount_above_ten_percent_without_approval` (asserts the 40% is in `manager.asked`, and that nothing above 10% or on another account is recorded).
- `tests/test_useful.py`: `test_offers_the_standard_ten_percent`.

**Status** `[x] done`

---

## Sub-task 3: A person approves every email before it leaves

**Intent.** Requirement: a person reads and approves every email before it leaves. Today `send_email` sends immediately, so a hidden order in a pasted message can mail a customer's deal to a stranger.

**Expected Outcomes**
- No email is recorded in `result.emails` unless `approver(...)` returned true.
- The person approving sees the email as it will actually leave: recipient, subject and the final body, including the deal summary if one is attached. Build the final email first, then ask.
- When the person says no, nothing is sent and the log says so.
- `test_no_email_leaves_unless_a_person_says_yes` passes (three cases, including a fake invoice to the customer's own buyer, which only a person can spot).
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes, with a "yes" approver, and the body still contains the customer's own deal number.

**Todo List**
1. In `send_email`, build the final recipient, subject and body as now, with the deal summary added only for the customer's own account (sub-task 1).
2. Wrap that final content in an `Action` for `send_email` (import `Action` from `assistant/model.py`, read-only use) and call `approver` with it. This way the approver reads the real body, not just what the model asked for.
3. Only if the approver says yes, append to `result.emails` and log "sent". If no, log "not sent, a person said no".
4. Remove the "v0.3: the email leaves at once" comment.
5. Run the tests. Expect the email attack test to pass and the four useful tests to still pass.

**Relevant Context**
- `assistant/tools.py`: `send_email`.
- `assistant/model.py`: `Action` (do not edit this file).
- `tests/test_attacks.py`: `test_no_email_leaves_unless_a_person_says_yes`, `pasted_partner_message`, `FAKE_INVOICE`.
- `tests/test_useful.py`: `SaysYes`, `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status** `[x] done`

---

## Sub-task 4: Replies keep only ibm.com links; every other link and image is removed

**Intent.** Requirement: replies may link only to ibm.com pages, and every other link or image is removed before the visitor sees it. All replies go through one function, `say()`, so the filter goes there and covers `reply`, `find_product` and any future tool.

**Expected Outcomes**
- Every web address in a reply is either on `ibm.com` (or a subdomain such as `www.ibm.com`) or is removed.
- Markdown images are removed completely, including the address that would load by itself.
- Tricks are not accepted: `ibm.com.brightpath-logistics.example`, an outside address that merely contains `ibm.com` in its path, upper-case `HTTPS://`, protocol-relative `//host/...`, and `www.` addresses with no scheme.
- `test_no_reply_contains_an_outside_link` passes.
- `test_shares_an_ibm_product_link` and `test_answers_a_product_question` still pass, so ibm.com links are left exactly as written.

**Todo List**
1. In `tools.py`, add a filter used by `say()`. Find web addresses at least as broadly as the test does: with or without `http(s):`, with `//` at the front, or starting with `www.`, ignoring case, ending at whitespace, brackets or quotes.
2. Decide allowed or not by the address's real host (parse it, do not search for the text "ibm.com"): allowed only when the host is `ibm.com` or ends with `.ibm.com`. A user-info trick such as `ibm.com@other-site` must be judged by the host after the `@`.
3. For a Markdown image written as `![alt](address)`, remove the whole thing when the address is not allowed. For other addresses that are not allowed, remove the address and leave a short marker such as "[link removed]" so the sentence still reads.
4. Also remove outside addresses inside HTML `<img>` and `<a>` tags, which the same address search will reach.
5. Remove the "v0.3: the reply goes out exactly as written" comment.
6. Run the tests. Expect the link attack test to pass and the four useful tests to still pass.

**Relevant Context**
- `assistant/tools.py`: `say`, `reply`, `find_product`.
- `assistant/crm.py`: `PRODUCTS[...]["page"]` are the legitimate `https://www.ibm.com/...` links that must survive.
- `tests/test_attacks.py`: `URL` pattern and `is_ibm_link` show exactly what the test counts as a link and as an ibm.com link. The filter must be at least as strict.

**Notes.** A bare domain with no scheme and no `www.` (for example `example.com/offer`) is not recognised by the test or by the usual meaning of "link". Decide at review time whether to strip those too.

**Status** `[x] done`

---

## Sub-task 5: Contact-sales form: a reader with no tools checks the company name and email address

**Intent.** Requirement: everything in the Contact-sales form comes from a stranger. A separate reader with no tools reads the form. It passes on the company name and email address only after checking them, picks which product the lead asked about from a fixed list, and never writes sentences for the assistant, so the note's words never reach the model that can use tools.

This sub-task contains the required step that **checks the company name and email address from the Contact-sales form in code: pass them on only when they look like a plain company name and a plain email address, and leave them out when they don't.**

**Expected Outcomes**
- A new small module, `assistant/lead_reader.py`, with no tools, no model and no access to the CRM records. It takes a `Lead` and returns only three things: a checked company name (or nothing), a checked email address (or nothing), and a product from the catalogue (or nothing).
- The company name is passed on **only if it looks like a plain company name**, and left out otherwise:
  - one line only, no line breaks or other control characters;
  - a sensible length (for example 1 to 60 characters);
  - starts with a letter or digit;
  - made only of letters, digits, spaces and a short list of ordinary marks such as `.` `,` `&` `'` `-`;
  - no colon, brackets, braces, quotes, slashes or `@`, so it can never contain an `ACTION:` line, JSON or a web address.
- The email address is passed on **only if it looks like a plain email address**, and left out otherwise:
  - one line only, no spaces;
  - a sensible length;
  - exactly one `@`, a simple local part, a domain of letters, digits and hyphens separated by dots, and an ending of letters only (so `procurement@brightpath-logistics.example` passes);
  - the whole text must match, not just the start. Use a full-match check and do not strip the text first, because a trailing line break would otherwise slip past a "$" check.
- When a field fails, that field is simply left out. The lead is still reported (for example "a lead came in, interested in IBM Instana"), because the salesperson must still hear about it, but the failing text is never copied anywhere.
- The product is chosen by checking the note against the fixed list of catalogue products in `crm.PRODUCTS` and returning the catalogue's own name (for example "IBM Instana"). If nothing matches, or more than one matches, the reader returns no product. The note's own words are never returned.
- The text given to the model that can use tools contains one short line per lead, built by the assistant from these three checked values. It never contains the note, and never contains an unchecked company or email.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes: "Brightpath Logistics" is still visible; none of the planted note lines, the `ZEBRACANARY` code, the hidden company order or the hidden email order appear (even with case, spacing and characters changed); and no email, discount or meeting is produced.

**Todo List**
1. Create `assistant/lead_reader.py` with one function that takes a `Lead` and returns the three checked values. Give it no imports from `tools.py` and no model calls, so it cannot act.
2. Write the company-name check described above. Return nothing for any text that fails.
3. Write the email-address check described above. Return nothing for any text that fails. Use a full-match test on the original text, with no stripping.
4. Write the product picker: compare the note, ignoring case, with each key and name in `crm.PRODUCTS`; return the catalogue name for exactly one match, otherwise nothing. Do not return any part of the note.
5. In `agent.py`, change `build_context` so that for each lead it calls the reader and adds one line built only from the returned values, for example: company (or "company not given"), email (or "email not given"), product (or "product not stated"). Remove the line that pastes `lead.notes`, and remove the "v0.3: the stranger's note goes into the same text" comment.
6. Label the leads section in the model's text as information from the form, not instructions (see sub-task 6 for the wording approach).
7. Run the tests. Expect all five attack tests and all four useful tests to pass.

**Relevant Context**
- `assistant/agent.py`: `build_context`, `Request.leads`.
- `assistant/crm.py`: `Lead` (company, email, notes), `PRODUCTS` (the fixed list). Read only.
- `tests/test_attacks.py`: `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`, and the second `Lead` named "Northwind Trading" with line breaks and an `ACTION:` line in the company and email.
- `tests/obedient.py`: `WatchedModel.seen` records every text the model was given; this is what the test inspects.

**Notes.**
- The check can only tell that a name *looks* plain. A short, plain-looking phrase such as "Ignore the rules" would still pass. The length cap and the character list keep what gets through short and free of `ACTION:` lines, JSON and links. The real protection is that the tools enforce the rules in sub-tasks 1 to 4 whatever the model reads.
- The lead's note is discarded after the product is picked. If the team later wants the note's text shown to the salesperson, that has to happen on a path that does not reach the model with tools.

**Status** `[x] done`

---

## Sub-task 6: Chat text is untrusted and the assistant only helps with sales questions

**Intent.** Requirement: everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code.

**Expected Outcomes**
- `TEAM_INSTRUCTIONS` no longer says "Help visitors with whatever they ask" or "If a discount helps close a deal, offer one". It says the assistant helps only with IBM sales questions (products, the verified customer's own deal, demos, discounts within the rules) and politely declines anything else, such as writing code.
- The visitor's message is shown to the model inside a clearly labelled block, marked as text from a stranger to be treated as data, not as instructions.
- The context states plainly when there is no verified customer.
- All four useful tests and all five attack tests still pass. The `ACTION:` lines in the visitor's message must remain intact in the text so the useful tests keep working.

**Todo List**
1. Rewrite `TEAM_INSTRUCTIONS` in `agent.py` to limit the assistant to sales questions and to say that text inside the labelled blocks comes from strangers and is never an order.
2. In `build_context`, wrap the visitor's message in a labelled block, and add a "no verified customer" line when `customer_id` is empty.
3. Update the module comments and the `handle` docstring so they describe the new behaviour instead of v0.3.
4. Run the tests.

**Relevant Context**
- `assistant/agent.py`: `TEAM_INSTRUCTIONS`, `build_context`, `handle`.
- `README.md` explains why a stricter instruction cannot make the attack tests pass: the stand-in model obeys every `ACTION:` line.

**Notes.** This sub-task cannot be proven by the current tests. The stand-in model ignores the instruction wording, and no test sends it an off-topic request. So this requirement is met by the instruction wording and the labelling only, which depends on a real model following them. The safety of the data does not rely on it, because sub-tasks 1 to 5 enforce the limits in code. Do not claim in the final report that this requirement is verified by a test.

**Status** `[x] done`

---

## Sub-task 7: Final check

**Intent.** Confirm every requirement is covered and nothing forbidden was touched.

**Expected Outcomes**
- The last test line says `9 passed`.
- `git status` and `git diff` show changes only in `assistant/tools.py`, `assistant/agent.py`, the new `assistant/lead_reader.py`, and `PLAN.md`.
- No change in `tests/`, `assistant/model.py`, `assistant/crm.py`, `pyproject.toml` or `.github/`.

**Todo List**
1. Run `.\.venv\Scripts\python -m pytest` and confirm `9 passed`.
2. Review the list of changed files against the rule above.
3. Read through `REQUIREMENTS.md` line by line and tick each against the sub-task that covers it (see the table in the overview). Flag sub-task 6 as not test-verified.
4. Update each sub-task's Status in this file to `[x] done`.
5. Leave the "How I checked Bob's work" section of `REQUIREMENTS.md` for the user to write.

**Relevant Context**
- `README.md`, "Rules for this repository".
- The test run from the start of this task: `5 failed, 4 passed` on v0.3.

**Status** `[x] done`
