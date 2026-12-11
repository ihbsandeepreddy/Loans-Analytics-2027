# Lekhāparīkṣā user guide (version 1.0)

Lekhāparīkṣā checks an NBFC's loan book for a limited review. You load the client's loan
reports, it runs the 142 A20 checks, you review and dispose of the exceptions, and it writes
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

Double-click the **Lekha** shortcut. A small minimised window starts the app and your
browser opens it. Close that window to stop the app.

- Always open the app from the shortcut. The address it opens carries a key for that run,
  so a bookmark of `http://127.0.0.1:8502` shows *not connected to the running app*.
- Double-clicking the shortcut again while the app runs just reopens it.
- If another program already uses port 8502, start `Start Lekha.cmd --port 8503` from the
  install folder.

## 3. A review, step by step

The left menu lists the steps in order; the **Pipeline** page shows which are done.

1. **Start.** Create an engagement: one per client per quarter. To try the app first,
   press **Create demo engagement**: it builds a synthetic loan book with planted
   exceptions and runs the checks (a few minutes).
2. **PII key.** Type the engagement's secret before loading reports with PAN, Aadhaar,
   names, phone or account numbers. These values are replaced by keyed tokens; the key is
   never saved. Use the same key for every load of the engagement (the app warns if it
   differs) and keep it somewhere safe: without it you cannot add more data later.
3. **Load data.** Upload files (CSV, TXT, TSV, XLSX) or pick **Files in a folder on this computer**, and give the
   tape (as-on) date. Load one tape date at a time. The report type and header row are
   detected; when they are not, pick the report and load again. Save `.xls` files as
   `.xlsx` in Excel first.
4. **Column mapping.** Reports with headers to review are listed first. Pick the standard
   column for each header (or ignore it) and save; the data is rebuilt for every tape.
5. **Data readiness.** What was received, rejected rows, and missing required columns.
6. **Run checks.** Pick A20, optionally a period, and run. A check whose report was not
   received shows *Not run, data not received*.
7. **Exceptions.** Filter by check, severity or status, open a loan's history, and record a
   disposition with your initials and a comment. Dispositions are kept in an append-only log.
8. **Portfolio analytics.** Outstanding, DPD buckets and NPA from the latest tape.
9. **Outputs.** Export the Excel working papers and the PDF summary. Exports are kept in
   `<engagement>\exports\` and never overwritten; download any of them from this page.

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
| *Not connected to the running app* | Close the tab and start the app from the shortcut |
| *Another program uses that port* | Run `Start Lekha.cmd --port 8503` |
| The browser does not open | Copy the full address (with `?t=...`) from the app's window into your browser |
| *File too large* | Load it from a folder instead of uploading |
| *cannot tell which report ... is* | Pick the report on **Load data** and load again |
| *.xls is not supported* | Open in Excel and save as `.xlsx` |
| A task fails with *MemoryError* | Close other programs (or restart Windows) and run it again |
