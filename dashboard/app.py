from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from dashboard import services


APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"

app = FastAPI(title="TomcatBot Dashboard", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _require_write_token(x_dashboard_token: str | None) -> None:
    expected = os.getenv("DASHBOARD_WRITE_TOKEN", "").strip()
    if not expected:
        return
    if str(x_dashboard_token or "").strip() != expected:
        raise HTTPException(status_code=403, detail="Invalid dashboard write token.")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return "<h1>Dashboard static files missing.</h1>"
    return index_path.read_text(encoding="utf-8")


@app.get("/api/overview")
def api_overview() -> Dict[str, Any]:
    return services.get_dashboard_snapshot()


@app.get("/api/signals")
def api_signals(limit: int = Query(default=100, ge=1, le=2000)) -> Dict[str, Any]:
    rows = services.list_recent_signals(limit=limit)
    return {"count": len(rows), "rows": rows}


@app.get("/api/trades/open")
def api_trades_open(limit: int = Query(default=200, ge=1, le=2000)) -> Dict[str, Any]:
    rows = services.list_open_trades(limit=limit)
    return {"count": len(rows), "rows": rows}


@app.get("/api/trades/recent")
def api_trades_recent(limit: int = Query(default=200, ge=1, le=2000)) -> Dict[str, Any]:
    rows = services.list_recent_trades(limit=limit)
    return {"count": len(rows), "rows": rows}


@app.get("/api/trades/history")
def api_trades_history(
    range: str = Query(default="daily"),
    limit: int = Query(default=300, ge=10, le=5000),
) -> Dict[str, Any]:
    return services.get_broker_trade_history(range_key=range, limit=limit)


@app.get("/api/logs/tail")
def api_logs_tail(
    lines: int = Query(default=250, ge=10, le=5000),
    source: str = Query(default="auto"),
) -> Dict[str, Any]:
    return services.read_logs_tail(lines=lines, source=source)


@app.get("/api/logs/sources")
def api_logs_sources() -> Dict[str, Any]:
    return services.get_log_sources()


async def _sse_log_stream(source: str = "auto"):
    src_name, src_path = services.resolve_log_source(source)
    last_pos = 0
    file_missing_notified = False
    while True:
        try:
            if str(source).strip().lower() == "auto":
                auto_name, auto_path = services.resolve_log_source("auto")
                if auto_path != src_path:
                    src_name, src_path = auto_name, auto_path
                    last_pos = 0
                    msg = {
                        "type": "source_changed",
                        "source": src_name,
                        "source_path": str(src_path),
                    }
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"

            if not src_path.exists():
                if not file_missing_notified:
                    msg = {
                        "type": "status",
                        "source": src_name,
                        "source_path": str(src_path),
                        "message": "log file not found",
                    }
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                    file_missing_notified = True
                await asyncio.sleep(1.0)
                continue

            file_missing_notified = False
            try:
                size_now = src_path.stat().st_size
            except OSError:
                size_now = 0

            if last_pos == 0:
                # Follow-from-now mode; tail is already loaded via /api/logs/tail.
                last_pos = size_now

            if size_now < last_pos:
                last_pos = 0
                msg = {
                    "type": "status",
                    "source": src_name,
                    "source_path": str(src_path),
                    "message": "log rotated/truncated; stream reset",
                }
                yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"

            try:
                with src_path.open("r", encoding="utf-8", errors="ignore") as fh:
                    fh.seek(last_pos)
                    chunk = fh.read()
                    last_pos = fh.tell()
            except OSError:
                chunk = ""

            if chunk:
                for line in chunk.splitlines():
                    payload = {
                        "type": "line",
                        "source": src_name,
                        "source_path": str(src_path),
                        "line": line,
                    }
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            else:
                ping = {"type": "ping", "source": src_name}
                yield f"event: ping\ndata: {json.dumps(ping, ensure_ascii=False)}\n\n"

            await asyncio.sleep(0.8)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            payload = {
                "type": "error",
                "source": src_name,
                "source_path": str(src_path),
                "message": str(exc),
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(1.2)


@app.get("/api/logs/live")
async def api_logs_live(source: str = Query(default="auto")):
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }
    return StreamingResponse(_sse_log_stream(source=source), media_type="text/event-stream", headers=headers)


@app.get("/api/config")
def api_config() -> Dict[str, Any]:
    cfg = services.read_config_dict()
    return {"config": cfg}


@app.get("/api/config/text")
def api_config_text() -> Dict[str, Any]:
    return {"yaml": services.read_config_text()}


@app.get("/api/config/form")
def api_config_form() -> Dict[str, Any]:
    return services.get_config_form_view()


@app.put("/api/config/text")
def api_config_text_put(
    payload: Dict[str, Any],
    x_dashboard_token: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_write_token(x_dashboard_token)
    yaml_text = str(payload.get("yaml") or "")
    if not yaml_text.strip():
        raise HTTPException(status_code=400, detail="Empty yaml payload.")
    ok, message = services.write_config_text(yaml_text)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "backup_path": message}


@app.put("/api/config/form")
def api_config_form_put(
    payload: Dict[str, Any],
    x_dashboard_token: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_write_token(x_dashboard_token)
    updates = payload.get("updates")
    if not isinstance(updates, dict) or not updates:
        raise HTTPException(status_code=400, detail="Empty updates payload.")
    ok, message = services.apply_config_form_updates(updates)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "backup_path": message}


@app.get("/api/control/status")
def api_control_status() -> Dict[str, Any]:
    return services.get_robot_control_status()


@app.post("/api/control/set")
def api_control_set(
    payload: Dict[str, Any],
    x_dashboard_token: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_write_token(x_dashboard_token)
    if "enabled" not in payload:
        raise HTTPException(status_code=400, detail="Missing 'enabled' in payload.")
    enabled = bool(payload.get("enabled"))
    reason = payload.get("reason")
    mode = payload.get("mode")
    if mode is not None:
        mode = str(mode).strip().lower()
        if mode not in ("live", "shadow"):
            raise HTTPException(status_code=400, detail="Invalid mode. Allowed: live, shadow.")
    return services.set_robot_enabled(
        enabled,
        updated_by="dashboard_ui",
        reason=str(reason) if reason else None,
        mode=mode,
    )


@app.get("/api/backtest/options")
def api_backtest_options() -> Dict[str, Any]:
    return services.get_backtest_options()


@app.get("/api/backtest/status")
def api_backtest_status() -> Dict[str, Any]:
    return services.get_backtest_job_status()


@app.get("/api/backtest/runs")
def api_backtest_runs(limit: int = Query(default=40, ge=1, le=300)) -> Dict[str, Any]:
    return services.list_backtest_runs(limit=limit)


@app.get("/api/backtest/run/{run_id}")
def api_backtest_run_details(run_id: str) -> Dict[str, Any]:
    return services.get_backtest_run_details(run_id=run_id)


@app.post("/api/backtest/run")
def api_backtest_run_start(
    payload: Dict[str, Any],
    x_dashboard_token: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_write_token(x_dashboard_token)
    return services.start_backtest_job(payload=payload or {})


@app.post("/api/backtest/cancel")
def api_backtest_cancel(
    x_dashboard_token: str | None = Header(default=None),
) -> Dict[str, Any]:
    _require_write_token(x_dashboard_token)
    return services.cancel_backtest_job()


def main() -> None:
    parser = argparse.ArgumentParser(description="TomcatBot Dashboard")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()

    import uvicorn

    uvicorn.run("dashboard.app:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
