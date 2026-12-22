#!/usr/bin/env python3
"""
AI Token Monitor - Lightweight LLM API Proxy
Intercepts and logs metrics for Anthropic/OpenAI compatible API requests
"""

import asyncio
import json
import logging
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from pathlib import Path
from io import StringIO
import csv
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, HTMLResponse, StreamingResponse
from starlette.background import BackgroundTask

# Configuration
DEFAULT_TARGET_URL = os.getenv("TARGET_URL", "http://127.0.0.1:31415")
DEFAULT_PORT = int(os.getenv("PORT", "8090"))
DEFAULT_HOST = os.getenv("HOST", "127.0.0.1")
DATABASE_PATH = os.getenv("DATABASE_PATH", "metrics.db")

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Global httpx client
http_client: Optional[httpx.AsyncClient] = None


def init_database():
    """Initialize SQLite database with metrics table - includes token tracking and request details"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    # Create table if not exists (new schema with all columns)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS request_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            model TEXT,
            status_code INTEGER,
            latency_ms REAL,
            error_message TEXT,
            prompt_tokens INTEGER DEFAULT 0,
            completion_tokens INTEGER DEFAULT 0,
            estimated_cost_usd REAL DEFAULT 0,
            prompt_preview TEXT,
            request_type TEXT DEFAULT 'chat'
        )
    ''')

    # Migration: Add new columns if they don't exist
    cursor.execute("PRAGMA table_info(request_metrics)")
    columns = [row[1] for row in cursor.fetchall()]

    if 'prompt_tokens' not in columns:
        cursor.execute('ALTER TABLE request_metrics ADD COLUMN prompt_tokens INTEGER DEFAULT 0')
    if 'completion_tokens' not in columns:
        cursor.execute('ALTER TABLE request_metrics ADD COLUMN completion_tokens INTEGER DEFAULT 0')
    if 'estimated_cost_usd' not in columns:
        cursor.execute('ALTER TABLE request_metrics ADD COLUMN estimated_cost_usd REAL DEFAULT 0')
    if 'prompt_preview' not in columns:
        cursor.execute('ALTER TABLE request_metrics ADD COLUMN prompt_preview TEXT')
    if 'request_type' not in columns:
        cursor.execute('ALTER TABLE request_metrics ADD COLUMN request_type TEXT DEFAULT "chat"')

    conn.commit()
    conn.close()


def extract_tokens_from_response(response_body: bytes, model: Optional[str] = None) -> tuple:
    """Extract token counts and estimate cost from response body.
    Returns (prompt_tokens, completion_tokens, estimated_cost_usd)
    Supports OpenAI (prompt_tokens, completion_tokens) and Anthropic (input_tokens, output_tokens)
    """
    prompt_tokens = 0
    completion_tokens = 0
    estimated_cost_usd = 0.0

    try:
        body = json.loads(response_body) if response_body else {}

        # Extract usage tokens from both OpenAI and Anthropic formats
        if "usage" in body:
            usage = body["usage"]
            # Support both naming conventions
            prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens") or 0
            completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens") or 0

        # Estimate cost (rough estimates per 1K tokens)
        # OpenAI models (gpt-4, gpt-3.5-turbo, etc.)
        if model and model.startswith("gpt-"):
            if "gpt-4" in model or "gpt4" in model:
                estimated_cost_usd = (prompt_tokens + completion_tokens) * 0.00003  # ~$30/1M tokens
            else:
                estimated_cost_usd = (prompt_tokens + completion_tokens) * 0.000001  # ~$1/1M tokens
        # Anthropic models
        elif model and "claude" in model.lower():
            estimated_cost_usd = (prompt_tokens + completion_tokens) * 0.000003  # ~$3/1M tokens

    except (json.JSONDecodeError, TypeError):
        pass

    return prompt_tokens, completion_tokens, estimated_cost_usd


def extract_prompt_preview(body: dict) -> str:
    """Extract preview text from request body (first 100 chars of combined text content)

    Handles Anthropic /v1/messages format where content can be:
    - A string
    - A list of content blocks (type == "text" items)
    """
    try:
        messages = body.get("messages", [])
        if messages and isinstance(messages, list):
            # Find last user message
            for msg in reversed(messages):
                if isinstance(msg, dict) and msg.get("role") == "user":
                    content = msg.get("content", "")
                    if isinstance(content, str):
                        return content[:100]
                    # Anthropic /v1/messages format: content is a list of blocks
                    if isinstance(content, list):
                        # Combine all text blocks
                        text_parts = []
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text_parts.append(block.get("text", ""))
                        combined_text = "".join(text_parts)
                        return combined_text[:100]
        return ""
    except (TypeError, AttributeError):
        return ""


def extract_request_type(body: dict) -> str:
    """Determine request type based on content"""
    try:
        if "tools" in body and body["tools"]:
            return "tool_call"
        if "system" in body and body.get("system") and len(str(body.get("system", ""))) > 100:
            return "system+chat"
        return "chat"
    except (TypeError, AttributeError):
        return "chat"


def save_metrics(timestamp: str, endpoint: str, model: Optional[str],
                 status_code: int, latency_ms: float, error_message: Optional[str] = None,
                 response_body: bytes = b"", request_body: bytes = b""):
    """Save request metrics to SQLite database with token tracking and request details"""
    prompt_tokens, completion_tokens, estimated_cost_usd = extract_tokens_from_response(response_body, model)

    # Extract request details
    body = {}
    try:
        body = json.loads(request_body) if request_body else {}
    except (json.JSONDecodeError, TypeError):
        pass

    prompt_preview = extract_prompt_preview(body)
    request_type = extract_request_type(body)

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO request_metrics
        (timestamp, endpoint, model, status_code, latency_ms, error_message,
         prompt_tokens, completion_tokens, estimated_cost_usd, prompt_preview, request_type)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (timestamp, endpoint, model, status_code, latency_ms, error_message,
          prompt_tokens, completion_tokens, estimated_cost_usd, prompt_preview, request_type))
    conn.commit()
    conn.close()


def extract_model_from_body(body: dict) -> Optional[str]:
    """Extract model name from request body"""
    if "model" in body:
        return body["model"]
    if "model" in body.get("model", {}):
        return body["model"]["model"]
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown"""
    global http_client

    # Initialize database
    init_database()
    logger.info(f"Database initialized at {DATABASE_PATH}")

    # Create HTTP client
    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(300.0, connect=5.0),
        follow_redirects=True
    )

    yield

    # Cleanup
    if http_client:
        await http_client.aclose()
        logger.info("HTTP client closed")


app = FastAPI(title="AI Token Monitor", lifespan=lifespan)


async def proxy_request(request: Request, endpoint: str) -> Response:
    """Proxy an incoming request to the target URL and log metrics"""
    start_time = time.time()
    timestamp = datetime.utcnow().isoformat() + "Z"

    # Get request body
    body = await request.body()

    # Try to extract model from body
    model = None
    try:
        body_json = json.loads(body) if body else {}
        model = extract_model_from_body(body_json)
    except (json.JSONDecodeError, TypeError):
        pass

    # Build target URL
    target_url = f"{DEFAULT_TARGET_URL}{endpoint}"

    # Prepare headers (remove host header for target)
    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("content-length", None)  # httpx will recalculate

    # Forward the request
    status_code = 0
    error_message = None

    try:
        if request.method == "GET":
            response = await http_client.get(target_url, headers=headers, params=dict(request.query_params))
        elif request.method == "POST":
            response = await http_client.post(
                target_url,
                headers=headers,
                content=body,
                params=dict(request.query_params)
            )
        elif request.method == "PUT":
            response = await http_client.put(
                target_url,
                headers=headers,
                content=body,
                params=dict(request.query_params)
            )
        elif request.method == "DELETE":
            response = await http_client.delete(target_url, headers=headers, params=dict(request.query_params))
        else:
            response = await http_client.request(
                request.method,
                target_url,
                headers=headers,
                content=body,
                params=dict(request.query_params)
            )

        status_code = response.status_code

        # Calculate latency
        latency_ms = (time.time() - start_time) * 1000

        # Handle streaming responses
        if "text/event-stream" in response.headers.get("content-type", ""):
            # Stream response for /v1/messages (Anthropic streaming)
            async def generate():
                try:
                    async for chunk in response.aiter_text():
                        yield chunk
                finally:
                    # Use empty bytes to avoid ResponseNotRead error in streaming mode
                    save_metrics(timestamp, endpoint, model, status_code, latency_ms, error_message, b"", body)

            return StreamingResponse(
                generate(),
                media_type="text/event-stream",
                headers=dict(response.headers)
            )
        else:
            # Regular response - save metrics including token info
            save_metrics(timestamp, endpoint, model, status_code, latency_ms, error_message, response.content, body)

            return Response(
                content=response.content,
                status_code=status_code,
                headers=dict(response.headers)
            )

    except httpx.HTTPStatusError as e:
        status_code = e.response.status_code if e.response else 0
        error_message = str(e)
        latency_ms = (time.time() - start_time) * 1000
        save_metrics(timestamp, endpoint, model, status_code, latency_ms, error_message)
        raise

    except httpx.ConnectError as e:
        status_code = 0
        error_message = f"Baglanti hatasi: Hedef sunucuya (TARGET_URL: {DEFAULT_TARGET_URL}) baglanamadi."
        logger.error(error_message)
        latency_ms = (time.time() - start_time) * 1000
        save_metrics(timestamp, endpoint, model, status_code, latency_ms, "Baglanti basarisiz")
        raise Exception(error_message)

    except httpx.RequestError as e:
        status_code = 0
        # Check for connection refused vs other errors
        if "Connection refused" in str(e):
            error_message = f"Baglanti hatasi: Hedef sunucuya (TARGET_URL: {DEFAULT_TARGET_URL}) baglanamadi. Hedef URL'nin gecerli oldugundan emin olun."
            logger.error(error_message)
        elif "Name or service not known" in str(e) or "getaddrinfo failed" in str(e):
            error_message = f"DNS hatasi: Hedef isim cozulemedi. Target URL kontrol edin: {DEFAULT_TARGET_URL}"
            logger.error(error_message)
        else:
            error_message = f"Baglanti hatasi: {e}"
            logger.error(error_message)
        latency_ms = (time.time() - start_time) * 1000
        save_metrics(timestamp, endpoint, model, status_code, latency_ms, "Baglanti basarisiz")
        raise Exception(error_message)


@app.api_route("/v1/messages", methods=["GET", "POST", "PUT", "DELETE"])
async def messages_route(request: Request):
    """Handle Anthropic /v1/messages endpoint"""
    return await proxy_request(request, "/v1/messages")


@app.api_route("/v1/chat/completions", methods=["GET", "POST", "PUT", "DELETE"])
async def chat_completions_route(request: Request):
    """Handle OpenAI /v1/chat/completions endpoint"""
    return await proxy_request(request, "/v1/chat/completions")


@app.get("/api/stats")
async def get_stats():
    """Get statistics and last 50 requests"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get last 50 requests
    cursor.execute('''
        SELECT * FROM request_metrics
        ORDER BY timestamp DESC
        LIMIT 50
    ''')
    recent_requests = [dict(row) for row in cursor.fetchall()]

    # Get summary statistics
    cursor.execute('SELECT COUNT(*) FROM request_metrics', ())
    total_requests = cursor.fetchone()[0]

    cursor.execute('''
        SELECT status_code, COUNT(*) as count
        FROM request_metrics
        GROUP BY status_code
        ORDER BY status_code
    ''')
    status_code_stats = {str(row[0]): row[1] for row in cursor.fetchall()}

    cursor.execute('SELECT AVG(latency_ms) FROM request_metrics')
    avg_latency = cursor.fetchone()[0] or 0

    cursor.execute('''
        SELECT endpoint, COUNT(*) as count
        FROM request_metrics
        GROUP BY endpoint
    ''')
    endpoint_stats = {row[0]: row[1] for row in cursor.fetchall()}

    # Get unique models
    cursor.execute('''
        SELECT DISTINCT model FROM request_metrics WHERE model IS NOT NULL
    ''')
    models = [row[0] for row in cursor.fetchall()]

    # Model-based token distribution
    cursor.execute('''
        SELECT model,
               SUM(prompt_tokens) as total_prompt_tokens,
               SUM(completion_tokens) as total_completion_tokens,
               SUM(estimated_cost_usd) as total_cost
        FROM request_metrics
        WHERE model IS NOT NULL
        GROUP BY model
        ORDER BY total_prompt_tokens + total_completion_tokens DESC
    ''')
    model_token_distribution = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return JSONResponse({
        "total_requests": total_requests,
        "status_codes": status_code_stats,
        "average_latency_ms": round(avg_latency, 2),
        "endpoints": endpoint_stats,
        "models_used": models,
        "recent_requests": recent_requests,
        "total_prompt_tokens": sum(r.get("prompt_tokens", 0) for r in recent_requests),
        "total_completion_tokens": sum(r.get("completion_tokens", 0) for r in recent_requests),
        "total_estimated_cost_usd": sum(r.get("estimated_cost_usd", 0) for r in recent_requests),
        "model_token_distribution": model_token_distribution
    })


@app.get("/api/export")
async def export_data(format: str = "json"):
    """Export all metrics as JSON or CSV"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM request_metrics ORDER BY timestamp DESC')
    rows = cursor.fetchall()
    conn.close()

    if format == "csv":
        output = StringIO()
        if rows:
            fieldnames = list(rows[0].keys())
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(dict(row))

        csv_content = output.getvalue()
        return Response(
            content=csv_content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=metrics_export.csv"}
        )
    else:
        data = [dict(row) for row in rows]
        return JSONResponse(data)


@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "target_url": DEFAULT_TARGET_URL}


# Get directory containing this script
SCRIPT_DIR = Path(__file__).resolve().parent if "__file__" in dir() else Path.cwd()


@app.get("/")
async def dashboard():
    """Serve the dashboard"""
    dashboard_path = SCRIPT_DIR / "static" / "index.html"
    if dashboard_path.exists():
        return HTMLResponse(
            content=dashboard_path.read_text(encoding="utf-8"),
            media_type="text/html; charset=utf-8"
        )
    return {"error": "Dashboard not found"}


if __name__ == "__main__":
    import uvicorn
    import socket

    logger.info(f"Starting AI Token Monitor proxy on {DEFAULT_HOST}:{DEFAULT_PORT}")
    logger.info(f"Target URL: {DEFAULT_TARGET_URL}")

    # Check if port is already in use
    test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        test_socket.bind((DEFAULT_HOST, DEFAULT_PORT))
        test_socket.close()
    except OSError as e:
        if e.errno == 10048 or e.errno == 98:  # Address already in use
            logger.error(f"HATA: Port {DEFAULT_PORT} zaten kullanımda. Lutfen baska bir port secin.")
            logger.error(f"Duzeltilmis bir port kullanmak icin: PORT=PORT_SAYISI python proxy.py")
        else:
            logger.error(f"Port kontrol hatasi: {e}")
        exit(1)

    try:
        uvicorn.run(
            app,
            host=DEFAULT_HOST,
            port=DEFAULT_PORT,
            log_level="info"
        )
    except OSError as e:
        if e.errno == 10048 or e.errno == 98:
            logger.error(f"HATA: Port {DEFAULT_PORT} zaten kullanımda.")
            logger.error(f"Baska bir port kullanin: PORT=PORT_SAYISI python proxy.py")
        else:
            logger.error(f"Sunucu baslatma hatasi: {e}")
        exit(1)