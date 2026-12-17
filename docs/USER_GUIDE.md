# Lekhāparīkṣā user guide (version 1.0)

Lekhāparīkṣā checks an NBFC's loan book for a limited review. You load the client's loan
reports, it runs the 208 analytics (142 core A20 checks and 66 advanced A21 analytics), you review and dispose of the exceptions, and it writes
the Excel working papers and a PDF summary with the A27 closure checklist.

Everything runs on your computer. No client data is sent anywhere.

## 1. Install (Windows)

1. Right-click `Lekha-1.0.0-windows-x64.zip`, choose **Properties**, tick **Unblock**, OK.
2. Extract the whole zip (right-click, **Extract All**).
3. Double-click **Install Lekha.cmd**. It copies the app to
   `%LOCALAPPDATA%\Programs\Lekha`, checks that Windows allows every part of it, and puts a
   **Lekha** shortcut on your desktop. No administrator rights are needed.

If it says *Windows is blocking part of the app*, wait a few minutes and run it again.
Smart App Control looks new files up online the first time and then allows them.

To update, close the app, extract the new zip and run **Install Lekha.cmd** again. Your
engagements are not touched. To remove the app, delete `%LOCALAPPDATA%\Programs\Lekha` and
the shortcut.

## 2. Start and stop

Click the **Lekha** icon on your desktop or in the Start menu. The app opens in its own
window (shown by Microsoft Edge, with a profile of its own: none of your browsing). Close the
window to stop the app; the engine stops a few seconds later, or within 3 minutes at most,
and never while a task is still running.

- Clicking the icon again while the app runs opens another window on the same app.
- If nothing opens, run `Start Lekha (troubleshoot).cmd` in the install folder: it shows the
  message. If another program uses port 8502, run it with `--port 8503`.

## 3. A review, step by step

The left menu lists the steps in order; **Overview** shows which are done.

1. **Start.** Create an engagement: one per client per quarter. To try the app first,
   press **Create demo engagement**: it builds a synthetic loan book with planted
   exceptions and runs the analytics (a few minutes).
2. **PII key.** Type the engagement's secret before loading reports with PAN, Aadhaar,
   names, phone or account numbers. These values are replaced by keyed tokens; the key is
   never saved. Use the same key for every load of the engagement (the app warns if it
   differs) and keep it somewhere safe: without it you cannot add more data later.
3. **Load data.** Upload files (CSV, TXT, TSV, XLSX) or pick a folder on this computer
   (subfolders too), and give the tape (as-on) date. The report type and header row are
   detected; when they are not, pick the report and load again. Save `.xls` files as
   `.xlsx` in Excel first.
4. **Column mapping.** Reports with headers to review are listed first. Pick the standard
   column for each header (or ignore it) and save; the data is rebuilt for every tape.
5. **Data readiness.** What was received, rejected rows, and missing required columns.
6. **Find records.** Look up a LAN, customer or any value across every loaded file.
7. **Analytics settings.** Cut-off date, limits and tolerances for this client, review
   periods, risk scoring and sample sizes. **Export configuration** saves these settings and
   your confirmed column mappings to a small `.json` file (never client data); **Import
   configuration** applies such a file to another engagement, for the next quarter, another
   client or a colleague. Set **Materiality** (SA 320: benchmark, overall %, performance
   and clearly-trivial % of overall, and your rationale) and the **Engagement team** here
   too; the draft observations are ranked against materiality.
8. **Run checks.** Runs the analytics with the saved settings: core and advanced together by
   default (untick either group to run only the other). An analytic whose report was not
   received shows *Not run, data not received*. The advanced risk-based sampling analytic
   (DS-05) runs last and picks the loans for file review from everything the run flagged.
9. **Exceptions.** Filter by analytic, severity or status, open a loan's history, and record
   a disposition with your initials and a comment. Dispositions are kept in an append-only
   log.
10. **Charts and MIS.** Management MIS, portfolio quality and audit-risk charts. The Excel
    workbook from Outputs has the same charts, with their data, on the sheet "Charts - MIS and
    risk".
11. **Review and sign-off.** Sign each analytic off as preparer, then as reviewer (a
    different person). Reviewers raise **review notes**; the preparer responds and the
    reviewer clears them, and an analytic with an open note cannot be signed as reviewed.
    A new run marks earlier sign-offs *earlier run* until they are signed again.
    **Draft observations** lists the limited-review points (criteria, condition, examples,
    effect, recommendation) ranked High, Medium or Low against materiality; fraud, control
    and regulatory findings rank High whatever the amount. **RBI and Ind AS schedules**
    recompute the IRACP vs Ind AS 109 comparison (and any Impairment Reserve), the gross NPA
    movement, the Ind AS 107 stage movement, loans by security and the concentration tables
    from the tapes; set the IRACP rates on Analytics settings. **Audit trail** shows every run,
    export, settings change, configuration import, disposition, sign-off and note; it is an
    append-only file in `<engagement>\review\`.
12. **Outputs.** Export the analytics workbook (with a folder of CSVs holding every
    exception) and the PDF summary. The workbook also has the Materiality, Draft
    observations, RBI and Ind AS schedules and Review and sign-off sheets, and the lead sheet shows who prepared and
    reviewed each analytic. Exports are kept in `<engagement>\exports\` and never
    overwritten.

Tools: **SQL workbench** (read-only queries) and **System monitor** (memory, processor and
the engine's limits).

## 4. Large files

Uploads through the browser are limited to 1 GB per file. For larger files, or many files,
use **Load data → Files in a folder on this computer**: the app reads them straight from disk. Large loads take
time and memory; close other heavy programs first. If the computer runs out of memory a
task can stop; start it again after closing other programs.

## 5. Where your data is

| What | Where |
|---|---|
| Engagements (client files, loaded data, results, exports) | `C:\Users\<you>\Lekha\engagements` (you can choose another folder in the app) |
| The app | `%LOCALAPPDATA%\Programs\Lekha` |

Each engagement keeps a read-only copy of every file you loaded, the typed data, every check
run and every export. Nothing is overwritten.

Keep the engagements folder off shared or synced locations you do not control, because it
holds client files. Back it up the way your firm backs up audit files.

## 6. Security notes

- The app listens only on `127.0.0.1` (this computer) and answers only requests that carry
  the key of the current run, so web sites you visit cannot use it.
- On a computer shared with other people, their accounts cannot read your engagements
  folder or the run key (both are in your own user profile). Do not run the app from a
  shared account.
- Excel exports neutralise cell text that would otherwise run as a formula.

## 7. Problems

| You see | Do this |
|---|---|
| *Windows is blocking part of the app* | Wait a few minutes, run **Install Lekha.cmd** again |
| *Not connected to the running app* | Close the window and start the app from the icon |
| *Another program uses that port* | Run `Start Lekha.cmd --port 8503` |
| The browser does not open | Copy the full address (with `?t=...`) from the app's window into your browser |
| *File too large* | Load it from a folder instead of uploading |
| *cannot tell which report ... is* | Pick the report on **Load data** and load again |
| *.xls is not supported* | Open in Excel and save as `.xlsx` |
| A task fails with *MemoryError* | Close other programs (or restart Windows) and run it again |
