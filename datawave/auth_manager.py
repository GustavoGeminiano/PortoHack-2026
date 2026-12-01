"""OAuth 2.0 authentication and token refresh manager for Logcomex MCP.

Supports:
- Structured token reading from mcp_oauth_tokens.json and mcp-remote token cache
- Accurate token expiration checking
- Transparent automatic refresh (refresh_token grant)
- Local PKCE authorization flow on port 16951 for 1-click reauthentication
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_HERE = Path(__file__).resolve().parent
_HOME = Path.home()
PROJECT_TOKENS_FILE = Path(os.getenv("DATAWAVE_MCP_PROJECT_TOKENS", str(_HERE / "data" / "mcp_tokens.json")))
GEMINI_TOKENS_FILE = Path(os.getenv("DATAWAVE_GEMINI_TOKENS_PATH", str(_HOME / ".gemini" / "antigravity" / "mcp_oauth_tokens.json")))
MCP_REMOTE_TOKENS_FILE = Path(os.getenv("DATAWAVE_MCP_TOKENS_PATH", str(_HOME / ".mcp-auth" / "mcp-remote-v1" / "e82823be8b87682c8077bc598edc9e4c_tokens.json")))
CLIENT_INFO_FILE = Path(os.getenv("DATAWAVE_MCP_CLIENT_INFO_PATH", str(_HOME / ".mcp-auth" / "mcp-remote-v1" / "e82823be8b87682c8077bc598edc9e4c_client_info.json")))

MCP_TOKEN_ENDPOINT = "https://mcp.logcomex.ai/token"
MCP_AUTHORIZE_ENDPOINT = "https://mcp.logcomex.ai/authorize"
CALLBACK_PORT = 16951
CALLBACK_URL = f"http://127.0.0.1:{CALLBACK_PORT}/oauth/callback"
DEFAULT_CLIENT_ID = "mcp_lKiShqe9ol8QDDixQUBsuQ"


def load_token_data() -> Dict[str, Any]:
    """Loads consolidated token data from all known sources (portable across machines)."""
    result: Dict[str, Any] = {
        "access_token": None,
        "refresh_token": None,
        "expiry": None,
        "client_id": DEFAULT_CLIENT_ID,
        "source": None,
    }

    # 0. Direct environment variables (Docker, CI/CD, or other machines)
    env_token = os.getenv("LOGCOMEX_ACCESS_TOKEN") or os.getenv("LOGCOMEX_MCP_TOKEN")
    if env_token:
        result["access_token"] = env_token
        result["source"] = "ENV"
        result["refresh_token"] = os.getenv("LOGCOMEX_REFRESH_TOKEN")
        result["client_id"] = os.getenv("LOGCOMEX_CLIENT_ID", DEFAULT_CLIENT_ID)
        return result

    # 1. Portable file in project directory (data/mcp_tokens.json)
    if PROJECT_TOKENS_FILE.exists():
        try:
            data = json.loads(PROJECT_TOKENS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                entry = data.get("https://mcp.logcomex.ai") or data.get("logcomex") or data
                if isinstance(entry, dict):
                    tok_obj = entry.get("token") if isinstance(entry.get("token"), dict) else entry
                    acc = tok_obj.get("access_token")
                    ref = tok_obj.get("refresh_token")
                    exp = tok_obj.get("expiry")
                    cid = entry.get("client_id")
                    if acc:
                        result["access_token"] = acc
                        result["source"] = str(PROJECT_TOKENS_FILE)
                    if ref:
                        result["refresh_token"] = ref
                    if exp:
                        result["expiry"] = exp
                    if cid:
                        result["client_id"] = cid
        except Exception as exc:
            logger.debug(f"Failed to read {PROJECT_TOKENS_FILE}: {exc}")

    # 2. Try Gemini / Antigravity file
    if not result["access_token"] and GEMINI_TOKENS_FILE.exists():
        try:
            data = json.loads(GEMINI_TOKENS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                entry = data.get("https://mcp.logcomex.ai") or data.get("logcomex") or data
                if isinstance(entry, dict):
                    tok_obj = entry.get("token") if isinstance(entry.get("token"), dict) else entry
                    acc = tok_obj.get("access_token")
                    ref = tok_obj.get("refresh_token")
                    exp = tok_obj.get("expiry")
                    cid = entry.get("client_id")
                    if acc:
                        result["access_token"] = acc
                        result["source"] = str(GEMINI_TOKENS_FILE)
                    if ref and not result["refresh_token"]:
                        result["refresh_token"] = ref
                    if exp and not result["expiry"]:
                        result["expiry"] = exp
                    if cid:
                        result["client_id"] = cid
        except Exception as exc:
            logger.debug(f"Failed to read {GEMINI_TOKENS_FILE}: {exc}")

    # 3. Try mcp-remote file
    if not result["access_token"] and MCP_REMOTE_TOKENS_FILE.exists():
        try:
            data = json.loads(MCP_REMOTE_TOKENS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                acc = data.get("access_token")
                ref = data.get("refresh_token")
                exp_in = data.get("expires_in")
                if acc and not result["access_token"]:
                    result["access_token"] = acc
                    result["source"] = str(MCP_REMOTE_TOKENS_FILE)
                if ref and not result["refresh_token"]:
                    result["refresh_token"] = ref
                if exp_in and not result["expiry"]:
                    mtime = MCP_REMOTE_TOKENS_FILE.stat().st_mtime
                    exp_dt = datetime.datetime.fromtimestamp(mtime, datetime.timezone.utc) + datetime.timedelta(seconds=int(exp_in))
                    result["expiry"] = exp_dt.isoformat()
        except Exception as exc:
            logger.debug(f"Failed to read {MCP_REMOTE_TOKENS_FILE}: {exc}")

    # 4. Try mcp-remote client_info
    if CLIENT_INFO_FILE.exists():
        try:
            data = json.loads(CLIENT_INFO_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("client_id"):
                result["client_id"] = data["client_id"]
        except Exception:
            pass

    return result


def is_token_expired(data: Dict[str, Any], margin_seconds: int = 60) -> bool:
    """Checks whether the token has expired or is about to expire."""
    if not data.get("access_token"):
        return True
    expiry_str = data.get("expiry")
    if not expiry_str:
        return False
    try:
        dt_exp = datetime.datetime.fromisoformat(expiry_str.replace("Z", "+00:00"))
        now = datetime.datetime.now(datetime.timezone.utc)
        return (dt_exp - now).total_seconds() < margin_seconds
    except Exception:
        return False


def save_refreshed_tokens(
    access_token: str,
    refresh_token: Optional[str] = None,
    expires_in: int = 3600,
    client_id: Optional[str] = None,
) -> None:
    """Saves new tokens to all recognized environment locations (portable in project)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    expiry_iso = (now + datetime.timedelta(seconds=expires_in)).isoformat()
    cid = client_id or DEFAULT_CLIENT_ID

    # 1. Save to portable project file (data/mcp_tokens.json)
    try:
        PROJECT_TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
        proj_data = {
            "https://mcp.logcomex.ai": {
                "client_id": cid,
                "token": {
                    "access_token": access_token,
                    "token_type": "Bearer",
                    "refresh_token": refresh_token,
                    "expiry": expiry_iso,
                },
                "token_url": MCP_TOKEN_ENDPOINT,
            }
        }
        PROJECT_TOKENS_FILE.write_text(json.dumps(proj_data, indent=2), encoding="utf-8")
        logger.info(f"Tokens updated in project file: {PROJECT_TOKENS_FILE}")
    except Exception as exc:
        logger.debug(f"Error saving to {PROJECT_TOKENS_FILE}: {exc}")

    # 2. Save to Antigravity mcp_oauth_tokens.json
    try:
        GEMINI_TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
        gemini_data = {}
        if GEMINI_TOKENS_FILE.exists():
            try:
                gemini_data = json.loads(GEMINI_TOKENS_FILE.read_text(encoding="utf-8"))
            except Exception:
                gemini_data = {}

        gemini_data["https://mcp.logcomex.ai"] = {
            "client_id": cid,
            "token": {
                "access_token": access_token,
                "token_type": "Bearer",
                "refresh_token": refresh_token,
                "expiry": expiry_iso,
            },
            "token_url": MCP_TOKEN_ENDPOINT,
        }
        GEMINI_TOKENS_FILE.write_text(json.dumps(gemini_data, indent=2), encoding="utf-8")
        logger.info(f"Tokens updated in {GEMINI_TOKENS_FILE}")
    except Exception as exc:
        logger.warning(f"Error saving to {GEMINI_TOKENS_FILE}: {exc}")

    # 3. Save to mcp-remote tokens JSON
    try:
        MCP_REMOTE_TOKENS_FILE.parent.mkdir(parents=True, exist_ok=True)
        remote_data = {
            "access_token": access_token,
            "token_type": "Bearer",
            "refresh_token": refresh_token,
            "expires_in": expires_in,
        }
        MCP_REMOTE_TOKENS_FILE.write_text(json.dumps(remote_data, indent=2), encoding="utf-8")
        logger.info(f"Tokens updated in {MCP_REMOTE_TOKENS_FILE}")
    except Exception as exc:
        logger.warning(f"Error saving to {MCP_REMOTE_TOKENS_FILE}: {exc}")


def refresh_access_token(
    refresh_token: Optional[str] = None,
    client_id: Optional[str] = None,
) -> Optional[str]:
    """Refreshes the access_token using the refresh_token."""
    data = load_token_data()
    rtok = refresh_token or data.get("refresh_token")
    cid = client_id or data.get("client_id") or DEFAULT_CLIENT_ID

    if not rtok:
        logger.warning("No refresh_token available for automatic renewal.")
        return None

    request_body = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": rtok,
        "client_id": cid,
    }).encode("utf-8")

    req = urllib.request.Request(
        MCP_TOKEN_ENDPOINT,
        data=request_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "DataWave-Client/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            response = json.loads(resp.read().decode("utf-8"))
            new_acc = response.get("access_token")
            new_ref = response.get("refresh_token") or rtok
            exp_in = int(response.get("expires_in", 3600))
            if new_acc:
                save_refreshed_tokens(new_acc, new_ref, exp_in, cid)
                logger.info("Logcomex OAuth token refreshed successfully via refresh_token.")
                return new_acc
    except Exception as exc:
        logger.warning(f"Failed to refresh Logcomex OAuth token: {exc}")
        return None
    return None


def get_valid_token(force_refresh: bool = False) -> Tuple[Optional[str], Dict[str, Any]]:
    """Retrieves a valid access token, refreshing if needed without discarding active credentials."""
    data = load_token_data()
    acc = data.get("access_token")

    if not acc:
        return None, {"status": "NO_TOKEN", "message": "No token configured."}

    if force_refresh or is_token_expired(data):
        logger.info("Logcomex MCP token near expiration. Attempting automatic refresh...")
        new_acc = refresh_access_token(data.get("refresh_token"), data.get("client_id"))
        if new_acc:
            return new_acc, {"status": "REFRESHED", "message": "Token refreshed successfully via refresh_token."}
        else:
            # Keep existing access_token for direct validation in HTTP calls
            return acc, {"status": "VALID_EXISTING", "message": "Using existing access_token with transparent fallback."}

    return acc, {"status": "VALID", "message": "Token active and valid."}


def generate_authorization_url(client_id: Optional[str] = None) -> Tuple[str, str, str]:
    """Generates PKCE parameters and URL for browser authorization.

    Returns: (auth_url, code_verifier, state)
    """
    cid = client_id or DEFAULT_CLIENT_ID
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    state = secrets.token_hex(16)

    params = {
        "response_type": "code",
        "client_id": cid,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "redirect_uri": CALLBACK_URL,
        "scope": "mcp:chat:agents mcp:chat:free offline_access",
        "state": state,
        "prompt": "consent",
        "resource": "https://mcp.logcomex.ai/",
    }
    auth_url = f"{MCP_AUTHORIZE_ENDPOINT}?{urllib.parse.urlencode(params)}"
    return auth_url, code_verifier, state


def exchange_code_for_token(
    code: str,
    code_verifier: str,
    client_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Exchanges the authorization code for an OAuth token pair (access_token + refresh_token)."""
    cid = client_id or DEFAULT_CLIENT_ID
    body = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": code_verifier,
        "client_id": cid,
        "redirect_uri": CALLBACK_URL,
    }).encode("utf-8")

    req = urllib.request.Request(
        MCP_TOKEN_ENDPOINT,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "DataWave-Client/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            response = json.loads(resp.read().decode("utf-8"))
            acc = response.get("access_token")
            ref = response.get("refresh_token")
            exp_in = int(response.get("expires_in", 3600))
            if acc:
                save_refreshed_tokens(acc, ref, exp_in, cid)
                return response
    except Exception as exc:
        logger.error(f"Error exchanging code for OAuth token: {exc}")
        return None
    return None
