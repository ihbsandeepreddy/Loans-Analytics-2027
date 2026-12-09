// Synthetic demo values (no client data). Swap these for results of window.lekha.run([...]).
export const STEPS = [
  { id: "start", label: "Start" },
  { id: "load", label: "Load data" },
  { id: "mapping", label: "Column mapping" },
  { id: "readiness", label: "Data readiness" },
  { id: "run", label: "Run checks" },
  { id: "exceptions", label: "Exceptions" },
  { id: "analytics", label: "Portfolio analytics" },
  { id: "outputs", label: "Outputs" },
];

export const ENGAGEMENTS = [
  { name: "Demo book Q2 FY27", tape: "2026-09-30", note: "Synthetic, planted exceptions" },
  { name: "Sample NBFC Q1 FY27", tape: "2026-06-30", note: "Synthetic" },
];

export const HEADERS = [
  { header: "Loan A/c No", options: ["loan_account_no", "Ignore"] },
  { header: "Sanctioned Amt", options: ["sanctioned_amount", "Ignore"] },
  { header: "Disb Date", options: ["disbursement_date", "Ignore"] },
  { header: "ROI %", options: ["interest_rate", "Ignore"] },
  { header: "Branch Remarks", options: ["Ignore", "remarks"] },
];

export const READINESS = [
  { report: "Loan master", rows: 4812, rejected: 3, missing: [], ok: true },
  { report: "Disbursement", rows: 4812, rejected: 0, missing: [], ok: true },
  { report: "Repayment schedule", rows: 96240, rejected: 12, missing: ["installment_due_date"], ok: false },
  { report: "Collateral", rows: 3190, rejected: 0, missing: [], ok: true },
];

export const CHECKS = [
  ["AC-01", "Sanction vs disbursed"], ["AC-02", "Tranche totals"], ["AC-03", "Gross carrying amount"],
  ["AC-04", "LTV check"], ["AC-05", "EMI recompute"], ["AC-06", "ROI consistency"],
  ["AC-07", "Tenure recompute"], ["AC-08", "Upfront fees"], ["AC-09", "Outstanding vs disbursed"],
  ["AC-10", "Amount outliers"], ["AC-11", "Authority matrix"], ["AC-12", "Rate resets"],
  ["AC-13", "APR recompute"], ["AC-14", "IRR / EIR outliers"], ["AC-15", "Collateral consistency"],
].map(([id, name]) => ({ id, name }));

export const EXCEPTIONS = [
  { lan: "LN-100234", check: "Sanction vs disbursed", amount: "12,40,000.00" },
  { lan: "LN-100871", check: "EMI recompute", amount: "8,15,500.00" },
  { lan: "LN-101120", check: "LTV check", amount: "25,00,000.00" },
  { lan: "LN-101498", check: "ROI consistency", amount: "3,72,250.00" },
  { lan: "LN-102006", check: "Rate resets", amount: "6,90,000.00" },
  { lan: "LN-102377", check: "Amount outliers", amount: "48,00,000.00" },
];

export const DPD_BUCKETS = [
  { label: "Current", value: 3920 }, { label: "1-30", value: 410 }, { label: "31-60", value: 188 },
  { label: "61-90", value: 164 }, { label: "90+", value: 130 },
];

export const PRODUCTS = [
  { name: "Home loan", share: 46 }, { name: "Vehicle", share: 28 }, { name: "Business", share: 18 }, { name: "Gold", share: 8 },
];

export const CLOSURE = [
  "Engagement created and PII key recorded", "All tape dates loaded and mapped", "Data readiness gaps explained",
  "A20 checks run on the latest tape", "Every exception dispositioned", "Working papers and PDF exported",
];

export const EXPORTS = [
  { file: "working-papers_run-01.xlsx", kind: "Excel working papers", when: "09 Dec 2026, 10:42" },
  { file: "run-summary_run-01.pdf", kind: "PDF summary with A27", when: "09 Dec 2026, 10:44" },
];
