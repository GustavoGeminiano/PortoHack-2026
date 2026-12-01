"""Interactive script and OAuth 2.0 PKCE callback server for Logcomex MCP authentication.

Allows 1-click authentication: opens the browser at the Logcomex authorization page,
listens on port 16951, receives the authorization code, exchanges it for access_token
and refresh_token, and saves updated tokens for transparent use by DataWave and mcp-remote.
"""
from __future__ import annotations

import html
from http.server import HTTPServer, BaseHTTPRequestHandler
import logging
import sys
import threading
import time
from typing import Optional
import urllib.parse
import webbrowser

from datawave.auth_manager import (
    CALLBACK_PORT,
    DEFAULT_CLIENT_ID,
    exchange_code_for_token,
    generate_authorization_url,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("mcp_auth")

_auth_server: Optional[HTTPServer] = None
_auth_success: bool = False
_error_message: Optional[str] = None


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    code_verifier: str = ""
    expected_state: str = ""
    client_id: str = DEFAULT_CLIENT_ID

    def log_message(self, format: str, *args: tuple) -> None:
        pass  # Silence default HTTP server logs

    def do_GET(self) -> None:
        global _auth_success, _error_message
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == "/oauth/callback":
            params = urllib.parse.parse_qs(parsed_url.query)
            code = params.get("code", [None])[0]
            state = params.get("state", [None])[0]
            error = params.get("error", [None])[0]

            if error:
                _error_message = f"Error reported by authorization server: {error}"
                self._respond_html(400, "Authentication Error", f"<p style='color:red;'>{html.escape(_error_message)}</p>")
                self._stop_server()
                return

            if not code or state != self.expected_state:
                _error_message = "Invalid parameters or state mismatch."
                self._respond_html(400, "Validation Failed", f"<p style='color:red;'>{html.escape(_error_message)}</p>")
                self._stop_server()
                return

            # Exchange authorization code for tokens
            result = exchange_code_for_token(code, self.code_verifier, self.client_id)
            if result and result.get("access_token"):
                _auth_success = True
                self._respond_html(
                    200,
                    "Authentication Complete",
                    """
                    <h2 style='color:#10b981;'>Logcomex AI authentication completed successfully!</h2>
                    <p>The access token and refresh key have been saved.</p>
                    <p>You can close this browser tab and return to the <strong>DataWave</strong> dashboard.</p>
                    """,
                )
            else:
                _error_message = "Could not exchange the authorization code for an access token at Logcomex."
                self._respond_html(500, "Token Error", f"<p style='color:red;'>{html.escape(_error_message)}</p>")

            self._stop_server()
        else:
            self._respond_html(404, "Not Found", "<p>Unrecognized endpoint.</p>")

    def _respond_html(self, status: int, title: str, body: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{title} · DataWave</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #0f172a;
            color: #f8fafc;
            display: flex;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
        }}
        .card {{
            background: #1e293b;
            padding: 32px 40px;
            border-radius: 12px;
            box-shadow: 0 10px 25px rgba(0,0,0,0.5);
            max-width: 500px;
            text-align: center;
            border: 1px solid #334155;
        }}
        h2 {{ margin-top: 0; }}
        p {{ color: #94a3b8; line-height: 1.5; }}
    </style>
</head>
<body>
    <div class="card">
        {body}
    </div>
</body>
</html>"""
        self.wfile.write(html_content.encode("utf-8"))

    def _stop_server(self) -> None:
        def shutdown_thread():
            time.sleep(1)
            global _auth_server
            if _auth_server:
                _auth_server.shutdown()

        threading.Thread(target=shutdown_thread, daemon=True).start()


def run_auth_flow(timeout_seconds: int = 180, open_browser: bool = True) -> bool:
    """Starts the local callback server and opens the browser for user authentication."""
    global _auth_server, _auth_success, _error_message
    _auth_success = False
    _error_message = None

    auth_url, code_verifier, state = generate_authorization_url(DEFAULT_CLIENT_ID)

    OAuthCallbackHandler.code_verifier = code_verifier
    OAuthCallbackHandler.expected_state = state
    OAuthCallbackHandler.client_id = DEFAULT_CLIENT_ID

    try:
        _auth_server = HTTPServer(("127.0.0.1", CALLBACK_PORT), OAuthCallbackHandler)
    except OSError as exc:
        logger.error(f"Port {CALLBACK_PORT} is already in use or unreachable: {exc}")
        return False

    print("\n" + "=" * 70)
    print("STARTING OAUTH AUTHENTICATION FLOW WITH LOGCOMEX AGENT")
    print("=" * 70)
    print("If the browser does not open automatically, open the link below:")
    print(auth_url)
    print("=" * 70 + "\n")

    if open_browser:
        try:
            webbrowser.open(auth_url)
        except Exception:
            pass

    server_thread = threading.Thread(target=_auth_server.serve_forever, daemon=True)
    server_thread.start()

    start = time.time()
    while server_thread.is_alive() and (time.time() - start < timeout_seconds):
        time.sleep(0.5)

    if _auth_server:
        try:
            _auth_server.server_close()
        except Exception:
            pass

    if _auth_success:
        print("\nAuthentication completed successfully! Logcomex Agent ready to use.")
        return True
    else:
        print(f"\nAuthentication incomplete: {_error_message or 'Timeout exceeded'}.")
        return False


if __name__ == "__main__":
    success = run_auth_flow()
    sys.exit(0 if success else 1)
