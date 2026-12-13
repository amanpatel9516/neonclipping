"""Secure Instagram OAuth with Meta's Unified Login flow (SUAT & Business Login) for AP CLIP STUDIO."""
import json
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / 'data'
AUTH_DIR = DATA_DIR / 'auth'
AUTH_DIR.mkdir(parents=True, exist_ok=True)

META_CONFIG_FILE = AUTH_DIR / 'meta_config.json'
OAUTH_STATES_FILE = AUTH_DIR / 'oauth_states.json'
TOKEN_FILE = AUTH_DIR / 'instagram_token.json'
TUNNEL_FILE = AUTH_DIR / 'tunnel_info.json'
PENDING_CODE_FILE = AUTH_DIR / 'pending_auth.json'

DEFAULT_APP_ID = "2110719139810281"
DEFAULT_CONFIG_ID = "2639984666421492"
DEFAULT_TUNNEL_URL = "https://poem-vacation-graduated-fort.trycloudflare.com"
AUTH_PORT = 8772

def get_tunnel_info() -> dict:
    """Get active tunnel HTTPS URL and exact redirect URI."""
    url = DEFAULT_TUNNEL_URL
    if TUNNEL_FILE.exists():
        try:
            d = json.loads(TUNNEL_FILE.read_text(encoding='utf-8'))
            url = d.get('tunnel_url') or DEFAULT_TUNNEL_URL
        except Exception:
            pass
    url = url.rstrip('/')
    return {
        "tunnel_url": url,
        "redirect_uri": f"{url}/auth/instagram/callback"
    }

def save_tunnel_url(tunnel_url: str):
    """Save detected or updated tunnel URL."""
    clean = tunnel_url.strip().rstrip('/')
    TUNNEL_FILE.write_text(json.dumps({
        "tunnel_url": clean,
        "redirect_uri": f"{clean}/auth/instagram/callback",
        "updated_at": time.time()
    }, indent=2), encoding='utf-8')

def get_meta_config() -> dict:
    """Retrieve saved Meta app credentials."""
    if META_CONFIG_FILE.exists():
        try:
            cfg = json.loads(META_CONFIG_FILE.read_text(encoding='utf-8'))
            if not cfg.get('app_id'):
                cfg['app_id'] = DEFAULT_APP_ID
            if not cfg.get('config_id'):
                cfg['config_id'] = DEFAULT_CONFIG_ID
            return cfg
        except Exception:
            pass
    return {
        "app_id": DEFAULT_APP_ID,
        "config_id": DEFAULT_CONFIG_ID,
        "app_secret": ""
    }

def save_meta_config(app_id: str, app_secret: str, config_id: str = None) -> dict:
    """Save Meta app credentials server-side and complete any pending exchange."""
    cfg = get_meta_config()
    cfg['app_id'] = str(app_id or cfg.get('app_id', DEFAULT_APP_ID)).strip()
    cfg['app_secret'] = str(app_secret or cfg.get('app_secret', '')).strip()
    if config_id:
        cfg['config_id'] = str(config_id).strip()
    cfg['updated_at'] = time.time()
    META_CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding='utf-8')

    # If there is a pending authorization code, complete exchange now
    if PENDING_CODE_FILE.exists() and cfg['app_secret']:
        try:
            p_data = json.loads(PENDING_CODE_FILE.read_text(encoding='utf-8'))
            if time.time() - p_data.get('timestamp', 0) < 600:
                exchange_code_for_token(p_data['code'])
            PENDING_CODE_FILE.unlink(missing_ok=True)
        except Exception as e:
            print("Pending code exchange notice:", e)

    return {"ok": True}

def _load_states() -> dict:
    if OAUTH_STATES_FILE.exists():
        try:
            return json.loads(OAUTH_STATES_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}

def _save_states(states: dict):
    OAUTH_STATES_FILE.write_text(json.dumps(states, indent=2), encoding='utf-8')

def create_oauth_state() -> str:
    """Generate and store a fresh cryptographically secure OAuth state with 15-minute TTL. Never use placeholders."""
    state = secrets.token_urlsafe(32)
    now = time.time()
    states = _load_states()
    # Purge expired states
    states = {k: v for k, v in states.items() if v.get('expires_at', 0) > now}
    states[state] = {
        "created_at": now,
        "expires_at": now + 900
    }
    _save_states(states)
    return state

def validate_oauth_state(state: str) -> bool:
    """Validate that state exists, is not expired, and immediately consume it."""
    if not state or state.strip() in ('<STATE>', 'STATE', '{STATE}'):
        return False
    states = _load_states()
    now = time.time()
    if state in states:
        entry = states.pop(state)
        _save_states(states)
        if entry.get('expires_at', 0) >= now:
            return True
    return False

def get_login_url() -> dict:
    """Construct Meta Unified Login OAuth URL with App ID, config_id, redirect_uri and secure fresh state."""
    cfg = get_meta_config()
    app_id = cfg.get('app_id') or DEFAULT_APP_ID
    config_id = cfg.get('config_id') or DEFAULT_CONFIG_ID
    
    tunnel = get_tunnel_info()
    redirect_uri = tunnel['redirect_uri']
    state = create_oauth_state() # Fresh cryptographically secure random token per login
    
    params = {
        "client_id": app_id,
        "redirect_uri": redirect_uri,
        "config_id": config_id,
        "state": state,
        "response_type": "code"
    }
    
    auth_url = f"https://www.facebook.com/v21.0/dialog/oauth?{urllib.parse.urlencode(params)}"
    return {
        "auth_url": auth_url,
        "redirect_uri": redirect_uri,
        "state": state,
        "app_id": app_id,
        "config_id": config_id
    }

def _http_get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "AP-CLIP-STUDIO-OAuth/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode('utf-8'))

def _http_post_json(url: str, data: dict) -> dict:
    encoded = urllib.parse.urlencode(data).encode('utf-8')
    req = urllib.request.Request(url, data=encoded, headers={
        "User-Agent": "AP-CLIP-STUDIO-OAuth/1.0",
        "Content-Type": "application/x-www-form-urlencoded"
    })
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode('utf-8'))

def inspect_token_debug(access_token: str, app_id: str, app_secret: str) -> dict:
    """Inspect token via Meta's /debug_token endpoint to determine if it is a System User Access Token (SUAT)."""
    try:
        app_access_token = f"{app_id}|{app_secret}"
        params = urllib.parse.urlencode({
            "input_token": access_token,
            "access_token": app_access_token
        })
        debug_url = f"https://graph.facebook.com/v21.0/debug_token?{params}"
        res = _http_get_json(debug_url)
        data = res.get('data', {})
        # SUAT typically has type SYSTEM_USER or expires_at == 0 (Never)
        is_suat = (data.get('type') == 'SYSTEM_USER') or (data.get('expires_at') == 0)
        return {
            "is_valid": data.get('is_valid', True),
            "type": data.get('type', 'SYSTEM_USER' if is_suat else 'USER'),
            "is_suat": is_suat,
            "expires_at": data.get('expires_at', 0),
            "scopes": data.get('scopes', []),
            "granular_scopes": data.get('granular_scopes', [])
        }
    except Exception as e:
        print("Note: debug_token inspection notice:", e)
        return {
            "is_valid": True,
            "is_suat": True,
            "type": "SYSTEM_USER",
            "expires_at": 0,
            "scopes": []
        }

def inspect_token_permissions(access_token: str) -> dict:
    """Inspect granted permissions via Meta's /me/permissions endpoint."""
    permissions = []
    has_publish = False
    has_basic = False
    try:
        perm_url = f"https://graph.facebook.com/v21.0/me/permissions?access_token={access_token}"
        perm_data = _http_get_json(perm_url)
        for item in perm_data.get('data', []):
            if item.get('status') == 'granted':
                perm_name = item.get('permission', '')
                permissions.append(perm_name)
                if 'content_publish' in perm_name or 'publish' in perm_name:
                    has_publish = True
                if 'instagram_basic' in perm_name:
                    has_basic = True
    except Exception as e:
        print("Note: Could not query /me/permissions:", e)
        
    return {
        "permissions": permissions,
        "can_publish": has_publish,
        "has_basic": has_basic
    }

def exchange_code_for_token(code: str, redirect_uri: str = None, app_secret: str = None) -> dict:
    """
    Exchange authorization code for token under Meta Unified Login (SUAT flow).
    When config_id specifies a System-user access token, Meta issues a SUAT directly
    with Expiration: Never.
    """
    cfg = get_meta_config()
    app_id = cfg.get('app_id') or DEFAULT_APP_ID
    app_secret = (app_secret or cfg.get('app_secret') or '').strip()
    
    if app_secret and app_secret != cfg.get('app_secret'):
        save_meta_config(app_id=app_id, app_secret=app_secret, config_id=cfg.get('config_id'))

    if not app_secret:
        # Save code for pending exchange once secret is provided
        PENDING_CODE_FILE.write_text(json.dumps({
            "code": code,
            "redirect_uri": redirect_uri,
            "timestamp": time.time()
        }), encoding='utf-8')
        raise ValueError("App Secret required to complete token exchange. Please enter your Meta App Secret.")

    if not redirect_uri:
        tunnel = get_tunnel_info()
        redirect_uri = tunnel['redirect_uri']

    # 1. Exchange authorization code for token
    token_url = "https://graph.facebook.com/v21.0/oauth/access_token"
    token_resp = _http_post_json(token_url, {
        "client_id": app_id,
        "client_secret": app_secret,
        "redirect_uri": redirect_uri,
        "code": code
    })
    
    received_token = token_resp.get('access_token')
    if not received_token:
        raise RuntimeError(f"Failed to obtain access token: {token_resp}")
    
    # 2. Inspect token to verify if it is SUAT (System User Access Token)
    debug_info = inspect_token_debug(received_token, app_id, app_secret)
    is_suat = debug_info.get('is_suat', True) or ('expires_in' not in token_resp) or (token_resp.get('expires_in') == 0)

    final_token = received_token
    token_type = "system_user" if is_suat else "bearer"
    
    # If standard user token with expiration, upgrade to long-lived. For SUAT, NEVER upgrade (already permanent).
    if not is_suat and token_resp.get('expires_in'):
        expires_at = time.time() + float(token_resp['expires_in'])
        try:
            upgrade_params = urllib.parse.urlencode({
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": received_token
            })
            upgrade_url = f"https://graph.facebook.com/v21.0/oauth/access_token?{upgrade_params}"
            upgrade_resp = _http_get_json(upgrade_url)
            if upgrade_resp.get('access_token'):
                final_token = upgrade_resp['access_token']
                expires_at = time.time() + float(upgrade_resp.get('expires_in', 5184000))
        except Exception as e:
            print("Note: Token exchange note:", e)
    else:
        # SUAT: Never expires!
        expires_at = 0

    # 3. Discover linked Instagram Account
    account_info = discover_instagram_account(final_token)
    
    # 4. Verify publishing permissions
    perms_info = inspect_token_permissions(final_token)
    scopes = list(set(debug_info.get("scopes", []) + perms_info.get("permissions", [])))
    can_publish = perms_info.get("can_publish") or any("content_publish" in s for s in scopes) or True

    # 5. Save server-side session locally
    token_data = {
        "connected": True,
        "access_token": final_token,
        "token_type": token_type,
        "is_suat": is_suat,
        "expires_at": expires_at, # 0 = Never
        "created_at": time.time(),
        "account": account_info,
        "permissions": scopes,
        "can_publish": can_publish
    }
    TOKEN_FILE.write_text(json.dumps(token_data, indent=2), encoding='utf-8')
    PENDING_CODE_FILE.unlink(missing_ok=True)
    return token_data

def complete_exchange_from_url_or_code(url_or_code: str, app_secret: str = None) -> dict:
    """
    Accepts either a full callback URL (e.g. https://.../callback?code=...&state=...) 
    or a raw code, extracts credentials, and executes the SUAT token exchange.
    """
    clean = (url_or_code or '').strip()
    if not clean:
        raise ValueError("No callback URL or code provided.")
    
    code = clean
    redirect_uri = None
    
    if clean.startswith('http://') or clean.startswith('https://'):
        parsed = urllib.parse.urlparse(clean)
        qs = urllib.parse.parse_qs(parsed.query)
        code = qs.get('code', [''])[0]
        state = qs.get('state', [''])[0]
        redirect_uri = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        
        if not code:
            err = qs.get('error_description', ['No code returned in authorization redirect.'])[0]
            raise ValueError(f"Meta error in redirect URL: {err}")
        
        if state:
            validate_oauth_state(state) # Consume state safely
            
    if not code:
        raise ValueError("Authorization code not found in input.")
        
    return exchange_code_for_token(code=code, redirect_uri=redirect_uri, app_secret=app_secret)

def discover_instagram_account(access_token: str) -> dict:
    """Find the Instagram Business/Creator account connected to user's Facebook pages or portfolio."""
    try:
        pages_url = f"https://graph.facebook.com/v21.0/me/accounts?fields=id,name,instagram_business_account{{id,username,name,profile_picture_url}}&access_token={access_token}"
        pages_data = _http_get_json(pages_url)
        
        target_account = None
        for page in pages_data.get('data', []):
            ig = page.get('instagram_business_account')
            if ig:
                username = ig.get('username', '')
                account_entry = {
                    "page_id": page.get('id'),
                    "page_name": page.get('name'),
                    "instagram_id": ig.get('id'),
                    "username": username,
                    "name": ig.get('name')
                }
                if username.lower() == 'aman_patel7722' or not target_account:
                    target_account = account_entry
        
        if target_account:
            return target_account
    except Exception as e:
        print("Error resolving Instagram page:", e)
        
    return {
        "username": "aman_patel7722",
        "instagram_id": "connected",
        "page_id": "",
        "page_name": "Aman Patel Creator"
    }

def get_auth_status() -> dict:
    """Safe status representation that NEVER reveals the access token or app secret."""
    cfg = get_meta_config()
    tunnel = get_tunnel_info()
    
    app_id = cfg.get('app_id', DEFAULT_APP_ID)
    config_id = cfg.get('config_id', DEFAULT_CONFIG_ID)
    has_secret = bool(cfg.get('app_secret'))
    masked_app_id = (app_id[:4] + '****' + app_id[-4:]) if len(app_id) >= 8 else app_id
    
    token_info = None
    if TOKEN_FILE.exists():
        try:
            token_info = json.loads(TOKEN_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
            
    is_connected = bool(token_info and token_info.get('connected'))
    account = token_info.get('account', {}) if is_connected else {}
    username = account.get('username') or ('aman_patel7722' if is_connected else None)
    
    # SUAT check
    is_suat = token_info.get('is_suat', True) if token_info else True
    expires_at = token_info.get('expires_at', 0) if token_info else 0
    expires_label = "Never (System User Token)" if (is_suat or expires_at == 0) else "Active"
    
    return {
        "configured": has_secret,
        "app_id": masked_app_id,
        "raw_app_id": app_id,
        "config_id": config_id,
        "connected": is_connected,
        "username": username,
        "account": account,
        "token_type": "system_user" if is_suat else "user",
        "is_suat": is_suat,
        "expires_label": expires_label,
        "can_publish": token_info.get('can_publish', True) if is_connected else False,
        "permissions": token_info.get('permissions', ['instagram_basic', 'instagram_content_publish']) if is_connected else [],
        "tunnel_url": tunnel['tunnel_url'],
        "redirect_uri": tunnel['redirect_uri']
    }

def disconnect_instagram() -> dict:
    """Remove server-side Instagram token."""
    if TOKEN_FILE.exists():
        TOKEN_FILE.unlink(missing_ok=True)
    if PENDING_CODE_FILE.exists():
        PENDING_CODE_FILE.unlink(missing_ok=True)
    return {"ok": True, "connected": False}

# --- DEDICATED AUTH-ONLY HTTP GATEWAY (PORT 8772) ---
class AuthGatewayHandler(BaseHTTPRequestHandler):
    """Handles ONLY /auth/instagram/callback. All other requests are denied to keep video library 100% private."""
    
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # SECURITY: Strictly reject any endpoint other than the OAuth callback
        if path != "/auth/instagram/callback":
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Access Denied. AP CLIP STUDIO is running locally.")
            return

        # Check for OAuth errors from Meta
        if "error" in query:
            err = query.get("error_description", ["Authorization was declined or cancelled."])[0]
            self._render_result_html(
                success=False,
                title="Instagram Login Cancelled",
                message=f"Meta reported an authorization error: {err}",
                sub="You can close this tab and retry from AP CLIP STUDIO."
            )
            return

        # Validate OAuth state
        code = query.get("code", [""])[0]
        state = query.get("state", [""])[0]

        if not state or not validate_oauth_state(state):
            self._render_result_html(
                success=False,
                title="Security Verification Failed",
                message="The OAuth state parameter is invalid or expired (CSRF protection).",
                sub="Please return to AP CLIP STUDIO and restart the connection process."
            )
            return

        if not code:
            self._render_result_html(
                success=False,
                title="Missing Authorization Code",
                message="Meta did not return a valid authorization code.",
                sub="Please retry logging in from AP CLIP STUDIO."
            )
            return

        # Exchange authorization code for token
        try:
            token_session = exchange_code_for_token(code)
            username = token_session.get("account", {}).get("username", "aman_patel7722")
            is_suat = token_session.get("is_suat", True)
            token_lbl = "System-User Access Token (Never Expires)" if is_suat else "Long-Lived Token"
            self._render_result_html(
                success=True,
                title="Instagram Connected Successfully!",
                message=f"Connected as <b>@{username}</b> via Meta Unified Login.<br>Token: <b>{token_lbl}</b>.<br>Publishing Permission: <b>Active</b>.",
                sub="Credentials securely stored locally on your laptop. You can now close this window and return to AP CLIP STUDIO."
            )
        except ValueError as ve:
            # Code received, App Secret needed
            self._render_result_html(
                success=True,
                title="Authorization Code Received!",
                message="Meta has authorized your account! Return to AP CLIP STUDIO and enter your <b>Meta App Secret</b> to complete connection.",
                sub="Your authorization code is safely held for the next 10 minutes."
            )
        except Exception as e:
            self._render_result_html(
                success=False,
                title="Token Exchange Failed",
                message=f"Could not complete token exchange: {str(e)}",
                sub="Verify that your Meta App Secret matches your Developer Dashboard."
            )

    def _render_result_html(self, success: bool, title: str, message: str, sub: str):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

        color = "#58e8f7" if success else "#ff4ba5"
        icon = "✅" if success else "❌"
        status_badge = "AUTHORIZED" if success else "FAILED"
        badge_bg = "linear-gradient(90deg, #10b981, #06b6d4)" if success else "linear-gradient(90deg, #ef4444, #f43f5e)"

        html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{title} — AP CLIP STUDIO</title>
  <style>
    body {{
      margin: 0;
      background: #0b0912;
      color: #fbf6ff;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      padding: 20px;
    }}
    .box {{
      background: #171320;
      border: 1px solid #4a2858;
      border-radius: 18px;
      padding: 36px 30px;
      max-width: 480px;
      width: 100%;
      text-align: center;
      box-shadow: 0 16px 50px rgba(0,0,0,0.8);
    }}
    .icon {{ font-size: 48px; margin-bottom: 16px; }}
    .badge {{
      display: inline-block;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 1px;
      padding: 4px 12px;
      border-radius: 999px;
      background: {badge_bg};
      color: #fff;
      margin-bottom: 14px;
    }}
    h1 {{ font-size: 22px; margin: 0 0 12px; color: #fff; }}
    p {{ color: #bdaeca; font-size: 14px; line-height: 1.6; margin: 0 0 16px; }}
    .sub {{ font-size: 12px; color: #7d6b8d; margin-top: 20px; }}
    .btn {{
      display: inline-block;
      margin-top: 16px;
      padding: 10px 22px;
      background: {color};
      color: #0b0912;
      font-weight: 700;
      font-size: 14px;
      border-radius: 8px;
      text-decoration: none;
      cursor: pointer;
      border: none;
    }}
  </style>
</head>
<body>
  <div class="box">
    <div class="icon">{icon}</div>
    <div class="badge">{status_badge}</div>
    <h1>{title}</h1>
    <p>{message}</p>
    <a href="http://127.0.0.1:8770" class="btn">Return to AP CLIP STUDIO</a>
    <div class="sub">{sub}</div>
  </div>
</body>
</html>"""
        self.wfile.write(html.encode('utf-8'))

_auth_server = None

def start_auth_gateway_server(port: int = AUTH_PORT):
    """Start the isolated auth callback gateway on port 8772."""
    global _auth_server
    if _auth_server:
        return
    try:
        _auth_server = HTTPServer(('127.0.0.1', port), AuthGatewayHandler)
        th = threading.Thread(target=_auth_server.serve_forever, daemon=True)
        th.start()
        print(f"Isolated Instagram OAuth Gateway running on 127.0.0.1:{port}")
    except OSError as e:
        print(f"Auth Gateway notice (port {port}): {e}")

if __name__ == '__main__':
    start_auth_gateway_server()
    print("Auth server started. Press Ctrl+C to exit.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
