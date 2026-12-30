The web console uses React, TypeScript, Vite, and a local FastAPI adapter. The existing CLI and Streamlit entry points remain available. Install the web Python dependencies independently with `requirements-web.txt`.

From the repository root, use two PowerShell terminals.

```powershell
python -m venv .venv-web
.\.venv-web\Scripts\python.exe -m pip install -r .\requirements-web.txt
.\.venv-web\Scripts\python.exe -m uvicorn foundry_web:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location .\frontend
npm.cmd ci
npm.cmd run dev -- --port 5173 --strictPort
```

Open http://127.0.0.1:5173. Node.js 22 or later must be available on PATH. This checkout also has a portable verification runtime. If Node.js is unavailable, run this from the repository root before the frontend commands.

```powershell
$env:Path = "$PWD\.tools\node-v22.14.0-win-x64;$env:Path"
```

The API loads the same `.env` configuration as `foundry_live.py`, including project checkpoint storage, Google model settings, and Docker sandbox settings. It uses one uvicorn worker. Run submission returns promptly and preserves its request identity across retries. GET requests only read persisted state. They never invoke `run`, `resume`, or model providers. Review submission checks the exact saved interrupt identity before calling the existing runner review method.

Temporary provider, connection, agent timeout, or Docker infrastructure errors leave the graph checkpoint unfinished. The web API presents these requests as `paused` with `can_resume=true` and preserves the underlying `workflow_status` separately. Choose **Resume run** after restoring the service. The API resumes the pending graph node with the same request ID. Completed graph stages are preserved. Work within an interrupted node that was never checkpointed can run again. If initialization failed before any checkpoint was created, Resume run retries initialization using the original submission identity. There are no automatic paid retries or approvals. Failed verification, nonzero sandbox check exits, sandbox workload timeouts, rejected review, and invalid generated code retain their existing failure semantics. Previously terminal failed requests are unchanged.

Submission metadata is stored beside project checkpoints in `web-submissions.sqlite`. After an API restart, checkpoint artifacts remain readable. An interrupted job is reported with a recovery message and is never resumed by opening its URL. Provider exceptions are replaced with a generic error. Submitted content and artifact strings are redacted for configured credentials before being returned to the browser.

Terminal execution failures now offer **Recover this run**. Select an eligible saved stage and choose **Retry selected stage**. This forks execution from an ancestor checkpoint within the same request thread, retaining checkpoint history and the outputs preceding that stage. Later stage outputs are regenerated and may incur model usage. Human review rejection and completed runs do not offer this action. No retry runs on page load. Existing float contracts remain unchanged until an explicit architecture retry generates a replacement. Python formal verification currently supports pure integer functions, and generated architectures are checked for compatible numeric annotations before coding.

Failed sandbox checks with actionable file feedback feed the existing bounded coder repair loop. A repaired artifact must pass verification, security, and all sandbox checks again before human review. The existing repair budget and progress checks remain enforced. Infrastructure errors pause execution and never enter this code repair path. Initialization completion is inferred from the persisted transition out of the initialization stage.

To check the frontend, run `npm.cmd run typecheck` and `npm.cmd run build` in `frontend/`. The production bundle is emitted to `frontend/dist/`. Vite's development proxy forwards `/api` to port 8000.

Browser regression tests use installed Google Chrome, a deterministic generation node with the real runner review methods, and isolated SQLite storage. They make no paid provider calls. Start the fixture API from the repository root with `python -m uvicorn web_fixture:app --app-dir tests --host 127.0.0.1 --port 8000`, start Vite, then run `npm.cmd run test:e2e` in `frontend/`. Stop the normal API before starting this fixture. Test storage defaults to `.tools/web-test/` and never touches project checkpoints.
