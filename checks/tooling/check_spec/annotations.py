"""Hand-written annotations layered on top of the A20/A21 workbook rows.

The workbook gives ref, group, title, procedure, columns, data source,
assertions, frequency, priority and builds-on. It does not say how a check
is implemented, what entity an exception is raised against, which
thresholds it needs, or whether an auditor's judgment is needed to reach a
conclusion. Those are recorded here, one line per check, and merged by
``generate.py``.

Line format (pipe separated):

    REF | entity | impl kind | automation | reasons | judgment note

automation codes
    F  full          Deterministic rule. Exceptions are unambiguous.
    P  parameterised Deterministic once client policy / materiality values
                     are entered for the engagement.
    A  assisted      Analytics produce candidates or a view, but the auditor
                     must use judgment to conclude (needs_judgment).
    M  manual_heavy  Conclusion depends mostly on evidence outside the data:
                     approvals, agreements, documents, walkthroughs
                     (needs_judgment).

reason codes
    pol policy_threshold        client credit / accounting policy values
    mat materiality             tolerance set from audit materiality
    ext external_evidence       evidence not in the loan data (screens, letters)
    doc documentary_approval    approvals / sign-offs must be inspected
    acc accounting_judgment     Ind AS or IRACP interpretation
    mod model_assumptions       statistical or ECL / EIR model assumptions
    inv investigative_review    flags are leads that must be investigated
    reg regulatory_interpretation  applicability of an RBI / tax rule
"""

ANNOTATIONS = r"""
DCI-00|report|python|M|ext,doc|Extraction must be witnessed and counts agreed to system screens; the app records the extraction log and control totals, the auditor concludes on reliability (SA 500).
DCI-01|report|sql|P|mat|
DCI-02|lan|sql|F||
DCI-03|lan|sql|F||
DCI-04|asset|sql|F||
DCI-05|lan|python|A|inv,ext|Gaps must be adjusted for booking lag and cancelled or rejected applications, which are not in the standard data; the remaining gaps need client support.
DCI-06|lan|sql|P|pol|
DCI-07|lan|sql|P|pol|
DCI-08|lan|sql|F||
DCI-09|report|sql|F||
DCI-10|lan|sql|P|mat|
DCI-11|lan|sql|A|doc,inv|Listing changes is automatic; whether each change was approved and its effect on interest and DPD is acceptable needs review of approvals.
DCI-12|customer|sql|P|reg|
CR-01|lan|sql|F||
CR-02|lan|sql|F||
CR-03|lan|sql|F||
CR-04|lan|sql|F||
CR-05|lan|sql|P|mat|
CR-06|receipt|sql|F||
CR-07|lan|sql|F||
CR-08|lan|sql|F||
CR-09|lan|sql|F||
CR-10|lan|sql|P|pol|
CR-11|lan|sql|F||
CR-12|lan|sql|F||
CR-13|lan|sql|F||
DL-01|lan|sql|P|pol|
DL-02|lan|sql|F||
DL-03|lan|sql|P|pol|
DL-04|lan|sql|P|reg|
DL-05|lan|sql|F||
DL-06|lan|sql|P|pol|
DL-07|lan|sql|F||
DL-08|lan|sql|F||
DL-09|receipt|sql|F||
DL-10|lan|sql|F||
DL-11|lan|sql|F||
DL-12|customer|sql|P|pol|
DL-13|lan|sql|F||
DL-14|lan|sql|F||
DL-15|lan|sql|F||
DL-16|lan|sql|F||
DL-17|lan|sql|F||
DL-18|lan|sql|F||
AC-01|lan|sql|P|mat|
AC-02|lan|sql|P|pol|
AC-03|lan|sql|P|mat|
AC-04|lan|sql|P|pol,reg|
AC-05|lan|sql|P|mat|
AC-06|lan|sql|P|pol|
AC-07|lan|sql|P|pol|
AC-08|lan|sql|A|acc,pol|Which fees form part of the effective interest rate is an Ind AS 109 judgment; the check can only compare fees with policy rates and the deferral actually booked.
AC-09|lan|sql|F||
AC-10|lan|sql|A|inv|Outliers and round amounts are leads, not errors; each needs review against the file.
AC-11|lan|sql|F||
AC-12|lan|sql|A|ext,pol|Benchmark plus spread can be recomputed, but evidence that the customer was informed lies outside the data.
AC-13|lan|python|P|reg,mat|
AC-14|lan|python|A|inv,mod|Statistical outliers on EIR are leads to investigate, not exceptions in themselves.
AC-15|lan|sql|P|pol|
AC-16|lan|sql|P|mat|
RR-01|lan|sql|P|mat|
RR-02|portfolio|sql|F||
RR-03|lan|sql|P|mat|
RR-04|lan|sql|F||
RR-05|gl_account|sql|P|mat|
RR-06|portfolio|sql|P|mat|
RR-07|lan|sql|P|mat|
RR-08|product|sql|P|mat|
RR-09|transaction|sql|F||
RR-10|lan|sql|F||
RR-11|receipt|sql|P|pol|
RR-12|counterparty|sql|P|mat|
RR-13|lan|sql|F||
RR-14|lan|sql|F||
II-01|lan|python|P|mat|
II-02|lan|sql|P|mat|
II-03|lan|sql|F||
II-04|lan|sql|P|pol|
II-05|lan|sql|A|pol,acc|Interest after repossession and the application of sale proceeds depend on policy wording and accounting treatment that must be read and judged.
II-06|lan|sql|F||
II-07|lan|sql|F||
II-08|lan|sql|P|reg|
II-09|lan|python|P|pol|
II-10|product|sql|A|inv|Yield swings and outliers need explanation; the threshold and conclusion are the auditor's.
II-11|lan|sql|P|pol|
II-12|gl_account|sql|A|acc|Whether income sits in the right GL (for example NPA recovery booked as interest) is a classification judgment.
II-13|lan|sql|A|reg,pol|Compliance with the RBI penal-charges circular and the board policy needs interpretation beyond the arithmetic.
II-14|lan|sql|P|pol|
II-15|lan|sql|F||
NP-01|lan|python|F||
NP-02|lan|sql|P|reg|
NP-03|lan|sql|F||
NP-04|portfolio|sql|P|mat|
NP-05|customer|sql|F||
NP-06|lan|python|P|acc|
NP-07|lan|sql|A|acc|Whether a collection on an NPA loan is recovery or income, and its presentation, is an accounting judgment.
NP-08|lan|sql|M|doc,pol|Approval, date and amount must be checked against the write-off policy and approval documents.
NP-09|lan|sql|A|reg,acc|Restructure terms and the resulting DPD / stage treatment need review against the RBI restructuring framework.
NP-10|lan|sql|A|pol,inv|Evergreening patterns are indicative; tracing proceeds and judging intent needs review.
NP-11|lan|sql|A|inv|Direct stage jumps are not necessarily wrong; each needs investigation.
NP-12|segment|sql|A|mod,acc|Comparing coverage with model rates and the IRACP floor (Impairment Reserve) involves model and accounting judgment.
NP-13|portfolio|sql|F||
NP-14|customer|sql|F||
NP-15|customer|sql|P|pol|
NP-16|customer|python|A|inv|Shared identifiers suggest, but do not prove, that two Customer IDs are the same borrower.
NP-17|lan|sql|F||
NP-18|lan|sql|F||
NP-19|lan|sql|A|mod,acc|Zero provision may be justified (full collateral, LGD = 0); the reason must be judged against the ECL policy.
NP-20|lan|sql|F||
NP-21|lan|sql|P|pol|
NP-22|lan|sql|F||
NP-23|lan|sql|F||
NP-24|product|sql|A|mod,acc|A fall in Stage 3 coverage needs an explanation (model change, recoveries, collateral) that the auditor must assess.
CL-01|receipt|sql|F||
CL-02|receipt|sql|F||
CL-03|customer|sql|P|reg|
CL-04|receipt|sql|F||
CL-05|lan|sql|A|doc|Closed loans with a balance are clear exceptions, but shortfalls shown as waiver or write-off need approval evidence.
CL-06|lan|sql|P|reg|
CL-07|lan|sql|M|doc|The approved settlement amount comes from approval documents, not the loan data.
CL-08|lan|sql|A|reg|Whether prepayment charges are barred depends on borrower type, purpose and MSE eligibility, which needs interpretation.
CL-09|lan|sql|F||
CL-10|lan|sql|P|pol|
BR-01|transaction|sql|A|inv|Unknown beneficiaries and many-loans-to-one-account are red flags to investigate.
BR-02|customer|python|A|inv|Shared identifiers across customers are leads; many have innocent explanations (family members, shared office).
BR-03|customer|python|A|doc,inv|Matches must be reviewed for approval and arm's-length terms.
BR-04|lan|sql|P|pol|
BR-05|segment|sql|A|reg,pol|Comparison with internal and regulatory exposure limits needs judgment on group and exposure definitions.
BR-06|dealer|sql|A|inv|Ranking dealers / DSAs by risk is a basis for file review, not a finding.
BR-07|lan|sql|A|inv|Quick closures and period-end spikes are round-tripping indicators that need investigation.
BR-08|lan|sql|P|pol|
BR-09|user|sql|A|inv,doc|Override volumes and timing are indicators; each needs review of the approval trail.
BR-10|lan|sql|P|reg|
BR-11|lan|sql|A|inv|Quick-mortality clusters point to sanction files to review; the conclusion is the auditor's.
CT-01|lan|sql|P|pol|
CT-02|lan|sql|A|acc|Whether the accrual run and EMI presentation at period end are right needs judgment on timing.
CT-03|receipt|sql|P|pol|
CT-04|lan|sql|P|pol|
CT-05|segment|sql|A|inv,mat|Trend swings above a threshold need explanation; the threshold and conclusion are the auditor's.
CT-06|portfolio|python|A|inv,mod|Benford and round-number deviations are indicators only.
CT-07|lan|sql|M|ext,acc|Subsequent events need inquiry and judgment on whether they adjust year-end classification.
CT-08|transaction|sql|A|inv|Backdated entries need review of their purpose and effect.
PB-01|cohort|python|A|inv,mod|Flagging worse cohorts needs a threshold and linking spikes to causes is investigative.
PB-02|segment|python|A|mod|Comparing observed roll and cure rates with ECL-implied rates involves model judgment.
PB-03|cohort|python|A|mod|Chain-ladder projection and comparison with lifetime ECL rest on model assumptions.
PB-04|segment|python|A|mod|Comparison with EIR and ALM prepayment assumptions involves model judgment.
PB-05|segment|python|A|mod,pol|PSI is computed, but whether credit policy and the ECL model were reassessed needs inquiry.
PB-06|segment|python|A|inv,mod|Non-monotonic bands are leads to data quality or policy deviations, needing review.
EC-01|lan|python|P|mod,mat|
EC-02|segment|python|A|mod|Back-test results need interpretation (traffic-light zones, sample size, Gini thresholds).
EC-03|segment|python|A|mod|Realised LGD depends on workout window and recovery assumptions; under-estimates need judgment.
EC-04|lan|python|P|mod|
EC-05|lan|python|P|pol,mod|
EC-06|lan|python|A|pol,mod|Probation compliance is rule based, but a "high" re-default rate is a judgment.
EC-07|scenario|python|M|mod,doc|Macro scenarios, weights and overlays need review of their basis and approvals.
EC-08|segment|python|A|mod|Segment homogeneity tests need statistical judgment on what is acceptable.
EC-09|portfolio|python|A|mod|Sensitivity output informs audit focus and disclosure; it does not produce exceptions.
EC-10|lan|python|A|mod,acc|Large write-offs with low prior ECL indicate possible under-provisioning; needs judgment.
EI-01|lan|python|P|mat|
EI-02|lan|python|P|mat|
EI-03|lan|python|F||
EI-04|lan|python|P|acc,mat|
EI-05|lan|python|A|acc|Whether a modification is substantial (10% test and qualitative factors) and should derecognise is an Ind AS 109 judgment.
EI-06|lan|python|P|acc,mat|
EI-07|gl_account|python|P|acc,mat|
DT-01|pool|python|M|acc,doc|Risks-and-rewards assessment reads the pool agreements; it is an accounting judgment, not a data test.
DT-02|pool|python|A|mod,acc|EIS valuation depends on prepayment, default and discount assumptions.
DT-03|pool|python|P|mat|
DT-04|lan|python|P|reg|
DT-05|lan|python|M|acc,ext|Sale value versus NBV and security receipt valuation need valuation evidence and judgment.
DT-06|lan|python|P|ext|
SA-01|segment|python|A|mat,mod|Substantive analytical procedure: expectation precision and the threshold come from performance materiality, and differences need explanation (SA 520).
SA-02|segment|python|A|mat,mod|Substantive analytical procedure: expectation and threshold set by the auditor (SA 520).
SA-03|portfolio|python|A|mat,acc|Splitting the ECL movement and reconciling to the P&L charge needs judgment on attribution.
SA-04|segment|python|A|mat,mod|Collection-efficiency expectation and shortfall interpretation are the auditor's.
FN-01|cluster|python|A|inv|Network clusters are fraud leads that need review.
FN-02|customer|python|A|inv|Fuzzy matches need confirmation that they are the same person.
FN-03|transaction|python|A|inv|Low name similarity needs review; many have benign causes.
FN-04|lan|python|A|inv,ext|Ghost-loan scores rank loans for confirmation or field verification.
FN-05|lan|python|A|inv|Traced fund flows are recycling leads that need investigation.
FN-06|lan|python|A|inv,mod|Multivariate outliers are leads only.
FN-07|lan|python|A|inv|Location anomalies need review against branch servicing policy.
FN-08|customer|python|A|inv|Velocity bursts are leads that need review.
FN-09|dealer|python|A|inv|Dealer indicators need review of invoices and dealer files.
FN-10|agent|python|A|inv|Agent leakage indicators need review of receipts and deposits.
IP-01|lan|python|A|inv|Path deviations and abnormal cycle times need review against the standard process.
IP-02|user|python|A|inv|Officer outliers against peers are leads for review.
IP-03|user|sql|P|pol|
IP-04|transaction|sql|P|pol|
IP-05|customer|python|A|inv,doc|Employee-linked matches need review for approval and terms.
RE-01|branch|sql|A|inv|Quarter-end improvements need review against receipts reversed after the period.
RE-02|lan|sql|P|pol|
RE-03|lan|sql|A|pol,inv|Generous settlements by approver need judgment beyond the policy grid.
RE-04|segment|sql|A|inv|Bounce spikes need explanation (mandate or processing issues).
RE-05|lan|sql|P|pol,reg|
RG-01|customer|sql|P|reg|
RG-02|portfolio|python|P|reg|
RG-03|portfolio|python|P|reg|
RG-04|customer_group|python|A|reg,inv|Identifying borrower groups from linked attributes needs judgment.
RG-05|return_line|sql|P|mat|
RG-06|lan|python|A|reg,mod|Pricing-model fit and "wide dispersion" need judgment against the board-approved interest rate model.
RG-07|customer|sql|P|reg|
RG-08|portfolio|sql|P|reg|
DS-01|portfolio|sql|P|mat|
DS-02|portfolio|sql|P|mat|
DS-03|portfolio|sql|P|mat|
DS-04|portfolio|sql|P|mat|
DS-05|lan|python|A|mod|Risk scoring weights and sample design are the auditor's choices and must be documented.
"""

# Parameters the checks need. Values come from the workbook text where it
# states them (source: workbook) or from a cited rule (source: regulation).
# Everything else is null and must be set per engagement (source: policy /
# materiality / auditor). A21 note 5 and A20 note 4 require the values used
# to be recorded in the working paper.
#   name: (default, unit, source, note)
_TOL = {"tolerance_abs": (None, "INR", "materiality", "Set from performance materiality.")}

PARAMS = {
    "DCI-01": _TOL,
    "DCI-02": {"mandatory_fields": (None, "list", "dictionary", "A25 columns with Required = Key or Y for the report.")},
    "DCI-06": {
        "lan_pattern": (None, "regex", "policy", "Client LAN length and prefix."),
        "default_dates": (["1900-01-01", "9999-12-31", "1970-01-01"], "date list", "workbook", None),
    },
    "DCI-07": {"roi_cap_pct": (None, "pct", "policy", "Product ROI cap from the Product Master / Rate Grid.")},
    "DCI-10": _TOL,
    "DCI-12": {"kyc_update_years": ({"high": 2, "medium": 8, "low": 10}, "years", "regulation", "Periodic KYC updation by risk category per the RBI KYC Directions; confirm current values.")},
    "CR-05": _TOL,
    "CR-10": {"retained_share_pct": (None, "pct", "policy", "Per assignment / co-lending agreement.")},
    "DL-01": {"stale_sanction_days": (None, "days", "policy", "Sanction validity period.")},
    "DL-03": {"first_emi_gap_max_days": (45, "days", "workbook", "Workbook says about 30 to 45 days; set the product norm.")},
    "DL-04": {"interest_start_basis": ("disbursement_date", "column", "regulation", "RBI SMS paras 7(1)-(4).")},
    "DL-06": {
        "min_valid_date": ("2000-01-01", "date", "workbook", None),
        "product_launch_date": (None, "date", "policy", "From the Product Master."),
    },
    "DL-10": {"npa_dpd_threshold": (90, "days", "regulation", "IRACP: NPA when DPD exceeds 90.")},
    "DL-12": {
        "min_age_years": (18, "years", "workbook", None),
        "max_age_at_maturity_years": (None, "years", "policy", None),
    },
    "AC-01": _TOL,
    "AC-02": {"sanction_validity_days": (None, "days", "policy", None)},
    "AC-03": _TOL,
    "AC-04": {"ltv_cap_pct": (None, "pct", "policy", "Lower of policy cap and RBI cap for the product.")},
    "AC-05": {
        "tolerance_abs": (1.00, "INR", "materiality", "Blueprint example value; set per engagement."),
        "tolerance_pct": (0.5, "pct", "materiality", None),
    },
    "AC-06": {"roi_tolerance_pct": (0.0, "pct points", "policy", None)},
    "AC-07": {"tenure_min_months": (None, "months", "policy", None), "tenure_max_months": (None, "months", "policy", None)},
    "AC-08": {"fee_rates": (None, "table", "policy", "Policy fee rates by product.")},
    "AC-10": {
        "top_pct": (1, "pct", "workbook", None),
        "near_authority_limit_pct": (None, "pct", "auditor", "How close to an authority limit counts as 'just below'."),
    },
    "AC-13": {"apr_tolerance_pct": (None, "pct points", "materiality", None)},
    "AC-14": {"sd_threshold": (3, "std dev", "workbook", None)},
    "AC-16": _TOL,
    "RR-01": _TOL, "RR-03": _TOL, "RR-05": _TOL, "RR-06": _TOL, "RR-08": _TOL, "RR-12": _TOL,
    "RR-07": {"day_count_basis": (365, "days", "workbook", None), **_TOL},
    "RR-11": {"ageing_buckets_days": ([30, 60, 90, 180], "days", "auditor", None)},
    "II-01": {"day_count_basis": (None, "days", "policy", "Per the loan agreement or schedule method."), **_TOL},
    "II-02": _TOL,
    "II-04": {"foreclosure_charge_pct": (None, "pct", "policy", None)},
    "II-08": {"advance_emi_threshold": (1, "EMIs", "workbook", "More than one EMI in advance.")},
    "II-09": {"appropriation_order": (["charges", "interest", "principal"], "list", "workbook", "Confirm against client policy.")},
    "II-10": {"yield_swing_pct": (None, "pct", "auditor", None)},
    "II-11": {"subvention_scheme_pct": (None, "pct", "policy", "By scheme / OEM.")},
    "II-14": {"bounce_charge_rate": (None, "INR", "policy", None)},
    "NP-02": {"stage_bands_dpd": ({"stage_1": [0, 30], "stage_2": [31, 90], "stage_3": [91, None]}, "days", "workbook", None)},
    "NP-04": _TOL,
    "NP-10": {
        "evergreening_period_days": (None, "days", "policy", "A20 note 4."),
        "cooling_period_days": (None, "days", "policy", None),
    },
    "NP-21": {"dpd_drop_days": (30, "days", "workbook", None)},
    "CL-03": {"cash_limit_inr": (200000, "INR", "regulation", "Income-tax Act s.269ST."), "near_limit_band_pct": (None, "pct", "auditor", None)},
    "CL-06": {"document_release_days": (30, "days", "regulation", "RBI responsible business conduct; compensation after 30 days.")},
    "CL-10": {"ageing_buckets_days": ([30, 90, 180, 365], "days", "auditor", None)},
    "BR-04": {"early_default_dpd": (30, "days", "workbook", None), "early_default_window_months": (3, "months", "workbook", None)},
    "BR-05": {"top_n_borrowers": (10, "count", "workbook", None)},
    "BR-07": {"quick_closure_days": (90, "days", "workbook", "Example value in the workbook.")},
    "BR-08": {"credit_policy_cutoffs": (None, "table", "policy", "Bureau score, income and FOIR cut-offs.")},
    "BR-10": {"cash_disbursement_limit_inr": (20000, "INR", "regulation", "Income-tax Act s.269SS; also the RBI product limit.")},
    "BR-11": {"quick_mortality_days": (365, "days", "workbook", None)},
    "CT-01": {"cutoff_window_days": (5, "days", "workbook", None)},
    "CT-03": {"cutoff_window_days": (5, "days", "auditor", None)},
    "CT-04": {"cutoff_window_days": (5, "days", "auditor", None)},
    "CT-05": {"swing_threshold_pct": (None, "pct", "auditor", None)},
    "PB-01": {"mob_points": ([3, 6, 9, 12, 18, 24], "months", "workbook", None), "cohort_threshold_pct": (None, "pct", "auditor", None)},
    "PB-02": {"buckets": (["Current", "1-30", "31-60", "61-90", "91-180", "180+", "Written off", "Closed"], "list", "workbook", None), "averaging_months": (12, "months", "workbook", None)},
    "PB-05": {"psi_significant": (0.25, "index", "workbook", None)},
    "EC-01": _TOL,
    "EC-04": {"ccf": (None, "ratio", "policy", "Credit conversion factor from the ECL model.")},
    "EC-05": {"bureau_score_drop": (None, "points", "policy", "SICR threshold.")},
    "EC-06": {"probation_months": (None, "months", "policy", None), "redefault_window_months": (12, "months", "workbook", None)},
    "EC-09": {"pd_shock_pct": (10, "pct", "workbook", None), "lgd_shock_points": (5, "pct points", "workbook", None)},
    "EI-01": _TOL, "EI-02": _TOL, "EI-04": _TOL, "EI-06": _TOL, "EI-07": _TOL,
    "EI-05": {"substantial_modification_pct": (10, "pct", "workbook", "Ind AS 109 10% test.")},
    "DT-03": _TOL,
    "DT-04": {"min_holding_period_months": (None, "months", "regulation", "By tenure, per the RBI transfer / securitisation Directions."), "mrr_pct": (None, "pct", "regulation", None)},
    "DT-06": {"partner_share_pct": (None, "pct", "policy", "Per the co-lending agreement.")},
    "FN-01": {"min_cluster_size": (None, "count", "auditor", None)},
    "FN-02": {"jaro_winkler_min": (0.9, "score", "workbook", None)},
    "FN-03": {"name_similarity_min": (None, "score", "auditor", None)},
    "FN-05": {"trace_window_days": (None, "days", "auditor", "Workbook says 'a few days'.")},
    "FN-06": {"top_pct": (1, "pct", "workbook", None)},
    "FN-07": {"servicing_radius_km": (None, "km", "policy", None)},
    "FN-08": {"windows_days": ([7, 30], "days", "workbook", None), "burst_threshold": (None, "count", "auditor", None)},
    "FN-10": {"deposit_lag_days": (None, "days", "policy", None)},
    "IP-03": {"generic_user_pattern": (None, "regex", "policy", None)},
    "IP-04": {"business_hours": (None, "time range", "policy", None)},
    "RE-02": {"max_holding_days": (None, "days", "policy", None)},
    "RE-05": {"limitation_years": (3, "years", "workbook", None), "legal_action_days": (None, "days", "policy", None)},
    "RG-01": {"sma_bands_dpd": ({"SMA-0": [1, 30], "SMA-1": [31, 60], "SMA-2": [61, 90]}, "days", "workbook", None), "crilc_threshold_inr": (50000000, "INR", "workbook", "Rs 5 crore.")},
    "RG-02": {"alm_buckets": (None, "list", "regulation", "Per the ALM Directions.")},
    "RG-04": {"concentration_limits": (None, "table", "regulation", "Against Tier 1 capital, Middle and Upper Layer NBFCs.")},
    "RG-05": _TOL,
    "RG-07": {"household_income_limit_inr": (None, "INR", "regulation", "Per the MFI Directions."), "max_obligation_pct": (50, "pct", "workbook", None)},
    "RG-08": {"dlg_cap_pct": (5, "pct", "workbook", None)},
    "DS-01": _TOL, "DS-02": _TOL, "DS-03": _TOL, "DS-04": _TOL,
    "DS-05": {"severity_weights": (None, "table", "auditor", None), "sample_size": (None, "count", "auditor", None)},
}

# Columns named in the workbook that are not A25 standard names.
# Mapped to a standard spelling and a category.
#   derived: computed from other columns, never supplied by the client
#   new:     a client column the dictionary should gain (A21 note 2)
#   selector: a set of columns chosen by type
COLUMN_FIXUPS = {
    "mob": ("mob", "derived"),
    "NPA %": ("npa_pct", "derived"),
    "Collection Efficiency": ("collection_efficiency_pct", "derived"),
    "all date fields": ("type:Date", "selector"),
    "Co-borrower ID": ("co_borrower_id", "new"),
    "collateral_id": ("collateral_id", "new"),
    "collateral_value": ("collateral_value", "new"),
    "covered_amount": ("covered_amount", "new"),
    "uncovered_amount": ("uncovered_amount", "new"),
    "gross_book_value": ("gross_book_value", "new"),
    "future_pos": ("future_pos", "new"),
    "irr_pct": ("irr_pct", "new"),
}

# Data-source strings in A20/A21 mapped to A24 report names and periods.
SOURCE_FIXUPS = {
    "Transaction Log": [("GL Journals / Transaction Log", None)],
    "GL Journals": [("GL Journals / Transaction Log", None)],
    "Product Master": [("Product Master / Rate Grid", None)],
    "Rate Grid": [("Product Master / Rate Grid", None)],
    "HR / Related Party List": [("HR Master", None), ("Related Party List", None)],
    "Exception log from all analytics": [("Exception Log", None)],
    "All reports": [("ALL", None)],
    "EAD / NPA Report (previous and current)": [("EAD", ["previous", "current"]), ("NPA Report", ["previous", "current"])],
}

PERIOD_QUALIFIERS = {
    "monthly history": ["history"],
    "multiple periods": ["history"],
    "previous and current": ["previous", "current"],
    "previous quarter": ["previous"],
    "previous": ["previous"],
}

# Sources that are not A24 reports. Allowed, but flagged for the dictionary
# thread and the judgment review.
NON_A24_SOURCES = {
    "Collateral Register": "Not an A24 report; collateral fields may come from the Loan Master or a separate register.",
    "Pool Agreements": "Documents, not a data extract.",
    "System screens": "Evidence viewed in the client system, not a data extract.",
}
