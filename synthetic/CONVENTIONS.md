# Conventions in the clean synthetic book

These are the rules the simulator follows. Checks should return nothing on the clean book;
where a check's natural recompute differs from a rule here, set the check's parameter or
tolerance to match.

## Loans and schedules

* EMI = `PMT(roi/12, tenure, principal)` rounded to paise; reducing balance; the last
  instalment absorbs rounding, so scheduled principal sums to the disbursed amount and
  EMI is constant except the last instalment.
* First EMI falls on the due day (5th, 10th or 15th) of the next month, or the month after
  if that is under 20 days away. Gap is at most 50 days (`max_first_emi_gap_days`).
* Maturity = first EMI date + (tenure - 1) months. Interest start date = disbursement date.
* `disbursed_amount = sanction_amount` (single tranche). `net_disbursed_amount = sanction -
  processing fee - insurance - other charges - advance EMI - subvention`. The bank debit and
  the dealer or customer payout equal `net_disbursed_amount`.
* Two-wheeler and CV loans are paid to the dealer's account; others to the customer's.
  Non-dealer loans carry `dealer_code = DIRECT`.
* No disbursements on Sundays, national bank holidays, 2nd/4th Saturdays, or the last day
  of a month.
* Product grid, authority matrix (L1 5 lakh, L2 25 lakh, L3 1 crore, L4 5 crore) and age
  limits are always respected.

## Payments, DPD and NPA

* Receipts are allocated charges, then interest, then principal, oldest instalment first.
* A missed NACH presentation adds a Rs 500 bounce charge, collected with the next receipt;
  `bounce_count` on a receipt is the number of bounce charges it clears.
* DPD at a tape = tape date - due date of the oldest unpaid instalment.
* Stage: NPA -> Stage 3; else DPD 31+ -> Stage 2; else Stage 1.
* NPA date is the first day DPD exceeds 90 (oldest unpaid due date + 91 days while those
  arrears are continuous). NPA is sticky until **all** arrears are paid (IRACP); the receipt
  date that clears them is the `upgrade_date`. A borrower never has an NPA loan and a
  standard loan at the same tape.
* Asset class: STD, SUB (NPA up to 12 months), DBT (up to 4 years), LOSS.
* Cash receipts are under Rs 1.99 lakh, so no customer pays Rs 2 lakh cash in a day.

## Interest

* Within each instalment period, interest accrues straight-line over actual days, and the
  instalment's interest is fully accrued on its due date. So
  `accrued_interest = overdue_interest + accrued_not_due_interest` for standard loans.
* Interest receivable rolls forward exactly:
  `opening_accrued_interest + interest_income - interest_collected - interest_reversed =
  accrued_interest`.
* On the month a loan turns NPA, the opening receivable is reversed (`interest_reversed`)
  and afterwards interest is recognised only on receipt (`interest_income =
  interest_collected`, `accrued_interest = 0`). `overdue_interest` is still shown as a
  memorandum figure.
* For a loan disbursed in the month, the Interest File's `opening_principal` is the disbursed
  amount and `accrual_days` runs from the disbursement date; the EAD's `opening_principal`
  is 0 (principal roll-forward: opening + disbursed - principal collected = closing).
* Booked interest follows the **schedule method** that II-01 allows: for each instalment
  period overlapping the month, `instalment interest x overlap days / period days`. The
  simple `opening principal x ROI x days / 365` differs from it by more than 10% on about
  17% of performing loan-months (principal drops mid-month on the due date, most for short
  loans near maturity, and the first broken period is prorated). II-01 and RR-07 should
  recompute on the schedule method, or they will raise exceptions on clean data.
* In the month a loan is upgraded from NPA, income also includes the interest collected to
  clear the arrears (recognised on receipt).
* Matured loans with arrears accrue no further interest.

## Provisions, EIR, GL

* `provision_amount = ead_amount x scenario-weighted PD(stage, product) x LGD(product)`,
  from the ECL Model (weights 60/15/25 base/upside/downside).
* EIR: monthly IRR of the scheduled EMIs against `disbursed - (processing fee + subvention
  - DSA commission)`; `eir_pct` is that rate x 1200. Unamortised fee = contractual balance -
  amortised cost after the instalments due by the tape date.
* KFS APR: annual XIRR (actual/365) of `disbursed - fee - insurance - other charges` against
  the scheduled EMIs.
* GL/TB by product at each tape: principal (110100) = EAD principal; interest receivable
  (110200) = EAD accrued interest; ECL (119100) = minus EAD provision. Income (410100) is
  financial-year-to-date (from 1 April) and its `credit_total` is the month's income across
  the Interest File, Closed Loan List and Repossession Register, excluding income on
  assigned loans from their assignment date (they are off the book). Credit balances are
  negative in the standard tables and rendered with a `Cr` suffix; `Dr` means positive.
* Journals: one voucher per disbursement, receipt and write-off in the window, plus a
  month-end interest accrual per product; maker and checker always differ and are active
  employees.

## Report scope

* Transaction reports (Disbursement, Collection, Closed Loan List, NACH, Bank Statement,
  Journals, KFS, Penny-check, Event Log) cover the review window only. Loan Master,
  Customer Master, Write-off and Repossession Registers are cumulative.
* The NPA Report holds every loan with DPD above 0, an NPA flag, or an upgrade in the month.
* Loans sold under direct assignment (10% retained) leave the EAD from the assignment date
  (`loan_status = ASSIGNED`); their collections still appear, as the NBFC services them.
* CRILC uses a scaled threshold of Rs 50 lakh aggregate exposure (Rs 5 crore in RBI rules)
  so a small book has entries.
* Floating-rate loans reset each quarter with the benchmark flat at 6.50%, so
  `roi_after = roi_before = benchmark + spread`.
