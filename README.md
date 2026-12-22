# AI Token Monitor

[Read in Turkish](README.tr.md)

AI Token Monitor is a lightweight local proxy that intercepts Anthropic- and OpenAI-compatible API requests to monitor token usage, latency, and estimated costs in real time. Built with FastAPI and SQLite, it includes a clean web dashboard with live charts and one-click JSON/CSV export.

![AI Token Monitor Dashboard](assets/dashboard.png?v=2)

## Features

- **Async Proxy** — Non-blocking FastAPI + httpx proxy supporting Anthropic (`/v1/messages`) and OpenAI (`/v1/chat/completions`) endpoints.
- **Live Token & Cost Tracking** — Automatically extracts input/output token counts and estimates USD cost per model in SQLite (`metrics.db`).
- **Real-Time Charts** — Interactive Chart.js visualizations for request latency and HTTP status code distribution.
- **Streaming (SSE) Support** — Passes through `text/event-stream` responses smoothly for real-time assistant output.
- **JSON & CSV Export** — One-click export of all recorded metrics from the dashboard or via `/api/export`.
- **TR / EN Interface** — Built-in Turkish and English dashboard localization saved in `localStorage`.

## Quick Start

### Windows

Double-click `start.bat` to start the proxy on `http://127.0.0.1:8090` and open the dashboard automatically.

### macOS / Linux (or Manual)

```bash
pip install -r requirements.txt
python proxy.py
```

Open `http://127.0.0.1:8090/` in your browser to view the dashboard.

## Connect Claude Code

Route Claude Code requests through AI Token Monitor from PowerShell:

```powershell
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:8090"
claude
```

> **Note:** Use `claude` directly rather than `fcc-claude`, as `fcc-claude` routes traffic to port `8082` instead of `8090`.

## Configuration

Copy `.env.example` to `.env` or pass environment variables directly when starting `proxy.py`:

| Variable | Default | Description |
|---|---|---|
| `TARGET_URL` | `http://127.0.0.1:31415` | Upstream LLM API server URL |
| `PORT` | `8090` | Port for the local proxy and dashboard |
| `HOST` | `127.0.0.1` | Bind address for the proxy server |
| `DATABASE_PATH` | `metrics.db` | Path to the SQLite metrics database |

## Security

AI Token Monitor is designed strictly for **local (`127.0.0.1`) use**. The `/api/stats` and `/api/export` endpoints do **not** include authentication, and `metrics.db` stores short prompt previews (`prompt_preview`). Do not expose this service to the public internet without adding authentication and TLS. See [SECURITY.md](SECURITY.md) for details.

## License

This project is licensed under the [MIT License](LICENSE).
