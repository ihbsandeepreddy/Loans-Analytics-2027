# Lekhāparīkṣā desktop (React)

The review workflow in the desktop design: Pipeline home plus the eight steps (Start, Load
data, Column mapping, Data readiness, Run checks, Exception explorer, Portfolio analytics,
Outputs). Every screen shows the engagement's real data from the local Python engine
(`python -m lekha desktop`, module `lekha.api`); nothing leaves the computer.

## Use it

```bash
cd desktop
npm install
npm run build            # once, and after pulling changes to desktop/
cd ..
python -m lekha desktop  # opens http://127.0.0.1:8502 in your browser
```

On Windows, double-click `start-lekha-desktop.bat` in the repository folder: it builds the
screens the first time and starts the engine with `.venv\Scripts\python.exe` (works with
Smart App Control).

Electron window instead of a browser tab: `npm start` (builds, then starts the engine with
the repository's `.venv` Python, or `LEKHA_PYTHON`).

## Develop

```bash
python -m lekha desktop --no-browser --token dev     # engine on :8502
VITE_LEKHA_TOKEN=dev npm run dev                    # Vite proxies /api to the engine
```

The API calls are in `src/api.js` and documented in `docs/INTERFACES.md` (section 5c).
