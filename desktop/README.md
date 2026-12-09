# Lekhāparīkṣā desktop (React + Electron)

Desktop UI for the review workflow: Pipeline home plus the eight steps (Start, Load data,
Column mapping, Data readiness, Run checks, Exception explorer, Portfolio analytics, Outputs).

```bash
cd desktop
npm install
npm run dev      # browser preview at the Vite URL
npm start        # build, then open the Electron window
```

- The screens currently use synthetic demo values from `src/data.js` (no client data).
- `electron/preload.cjs` exposes `window.lekha.run([...])`, which runs `python -m lekha <args>`
  for an allow-listed set of commands (set `LEKHA_PYTHON` to pick the interpreter). Wire the
  screens to it to replace the demo data.
