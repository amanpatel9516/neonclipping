"""
YouTube Data API v3 integration for AP CLIP STUDIO.
Handles OAuth 2.0 (Desktop installed client), channel verification,
metadata formatting for Shorts, resumable video upload, bulk scheduling at 1-hour intervals,
and duplicate prevention.
"""

import json
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Optional, Dict, Any, List

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / 'data'
AUTH_DIR = DATA_DIR / 'auth'
AUTH_DIR.mkdir(parents=True, exist_ok=True)

CLIENT_SECRET_FILE = AUTH_DIR / 'youtube_client_secret.json'
FALLBACK_SECRET_FILE = DATA_DIR / 'youtube_client_secret.json'
TOKEN_FILE = AUTH_DIR / 'youtube_token.json'
CHANNEL_FILE = AUTH_DIR / 'youtube_channel.json'
OAUTH_STATES_FILE = AUTH_DIR / 'youtube_oauth_states.json'
VIDEO_STATUS_CACHE_FILE = AUTH_DIR / 'youtube_video_status_cache.json'

OAUTH_PORT = 8774
SCOPES = [
    'https://www.googleapis.com/auth/youtube.upload',
    'https://www.googleapis.com/auth/youtube.readonly'
]

# Threading lock for token read/write
_token_lock = threading.Lock()

# -------------------------------------------------------------
# Configuration & Token Storage
# -------------------------------------------------------------

def get_client_config() -> Dict[str, Any]:
    """Load client configuration from secret JSON file."""
    target_file = CLIENT_SECRET_FILE if CLIENT_SECRET_FILE.exists() else FALLBACK_SECRET_FILE
    if not target_file.exists():
        raise FileNotFoundError(
            "YouTube OAuth client configuration not found. "
            "Please ensure youtube_client_secret.json is in data/auth/."
        )
    data = json.loads(target_file.read_text(encoding='utf-8'))
    key = 'installed' if 'installed' in data else ('web' if 'web' in data else list(data.keys())[0])
    info = data[key]
    return {
        'client_id': info.get('client_id'),
        'client_secret': info.get('client_secret'),
        'project_id': info.get('project_id', 'ap-clip-studio-youtube1'),
        'auth_uri': info.get('auth_uri', 'https://accounts.google.com/o/oauth2/auth'),
        'token_uri': info.get('token_uri', 'https://oauth2.googleapis.com/token'),
        'redirect_uris': info.get('redirect_uris', ['http://localhost'])
    }


def get_token_data() -> Optional[Dict[str, Any]]:
    """Retrieve saved token credentials (server-side only)."""
    with _token_lock:
        if TOKEN_FILE.exists():
            try:
                return json.loads(TOKEN_FILE.read_text(encoding='utf-8'))
            except Exception:
                return None
        return None


def save_token_data(tokens: Dict[str, Any]):
    """Save token credentials securely."""
    with _token_lock:
        current = {}
        if TOKEN_FILE.exists():
            try:
                current = json.loads(TOKEN_FILE.read_text(encoding='utf-8'))
            except Exception:
                pass
        # Preserve existing refresh token if not provided in refresh response
        if 'refresh_token' not in tokens and 'refresh_token' in current:
            tokens['refresh_token'] = current['refresh_token']
        
        # Calculate expires_at if expires_in present
        if 'expires_in' in tokens and 'expires_at' not in tokens:
            tokens['expires_at'] = time.time() + float(tokens['expires_in'])

        TOKEN_FILE.write_text(json.dumps(tokens, indent=2), encoding='utf-8')


def get_valid_access_token() -> str:
    """Return a valid access token, auto-refreshing via refresh_token if expired."""
    tokens = get_token_data()
    if not tokens or not tokens.get('access_token'):
        raise PermissionError("YouTube account is not connected. Please connect via Google OAuth.")
    
    expires_at = tokens.get('expires_at', 0)
    # Refresh if expiring within 60 seconds
    if time.time() >= (expires_at - 60):
        refresh_token = tokens.get('refresh_token')
        if not refresh_token:
            raise PermissionError("Access token expired and no refresh token available. Please reconnect YouTube.")
        
        cfg = get_client_config()
        payload = urllib.parse.urlencode({
            'client_id': cfg['client_id'],
            'client_secret': cfg['client_secret'],
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token'
        }).encode('utf-8')

        req = urllib.request.Request(
            cfg['token_uri'],
            data=payload,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            method='POST'
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                new_tokens = json.loads(resp.read().decode('utf-8'))
                save_token_data(new_tokens)
                return new_tokens['access_token']
        except urllib.error.HTTPError as e:
            err_body = e.read().decode('utf-8', errors='replace')
            raise RuntimeError(f"Failed to refresh YouTube access token: {err_body}")
    
    return tokens['access_token']


# -------------------------------------------------------------
# OAuth Flow (Desktop Loopback & State Management)
# -------------------------------------------------------------

def _load_states() -> List[Dict[str, Any]]:
    if OAUTH_STATES_FILE.exists():
        try:
            return json.loads(OAUTH_STATES_FILE.read_text(encoding='utf-8'))
        except Exception:
            return []
    return []


def _save_states(states: List[Dict[str, Any]]):
    OAUTH_STATES_FILE.write_text(json.dumps(states, indent=2), encoding='utf-8')


def generate_login_url(redirect_uri: Optional[str] = None) -> Dict[str, str]:
    """Build secure Google OAuth 2.0 login URL."""
    cfg = get_client_config()
    state = secrets.token_urlsafe(32)
    now = time.time()

    states = [s for s in _load_states() if now - s.get('created_at', 0) < 900]
    states.append({'state': state, 'created_at': now})
    _save_states(states)

    if not redirect_uri:
        redirect_uri = f"http://127.0.0.1:{OAUTH_PORT}"

    params = {
        'client_id': cfg['client_id'],
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': ' '.join(SCOPES),
        'access_type': 'offline',
        'prompt': 'consent',
        'state': state
    }

    login_url = f"{cfg['auth_uri']}?{urllib.parse.urlencode(params)}"
    return {
        'auth_url': login_url,
        'state': state,
        'redirect_uri': redirect_uri
    }


def validate_and_exchange_code(code: str, state: Optional[str] = None, redirect_uri: Optional[str] = None) -> Dict[str, Any]:
    """Exchange authorization code for tokens and store them."""
    if state:
        states = _load_states()
        now = time.time()
        valid = any(s.get('state') == state and (now - s.get('created_at', 0) < 900) for s in states)
        if not valid:
            raise ValueError("Invalid or expired OAuth state token. Please retry login.")
        # Remove used state
        _save_states([s for s in states if s.get('state') != state])

    if not redirect_uri:
        redirect_uri = f"http://127.0.0.1:{OAUTH_PORT}"

    cfg = get_client_config()
    payload = urllib.parse.urlencode({
        'client_id': cfg['client_id'],
        'client_secret': cfg['client_secret'],
        'code': code.strip(),
        'grant_type': 'authorization_code',
        'redirect_uri': redirect_uri
    }).encode('utf-8')

    req = urllib.request.Request(
        cfg['token_uri'],
        data=payload,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST'
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            tokens = json.loads(resp.read().decode('utf-8'))
            save_token_data(tokens)
            # Immediately verify and cache channel profile
            channel_info = fetch_and_cache_channel_profile()
            return {
                'ok': True,
                'message': 'Connected successfully',
                'channel': channel_info
            }
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"Google token exchange failed: {err_body}")


# -------------------------------------------------------------
# Background Loopback OAuth Receiver
# -------------------------------------------------------------

class _OAuthCallbackHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress noisy standard request logs
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        code = qs.get('code', [None])[0]
        state = qs.get('state', [None])[0]
        error = qs.get('error', [None])[0]

        if error:
            self.send_response(400)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(f"""
            <html><body style="font-family:sans-serif;background:#0d0914;color:#ff4b72;padding:40px;text-align:center;">
                <h2>❌ Google Authorization Error</h2>
                <p>{error}</p>
                <p>You can close this tab and try again in AP CLIP STUDIO.</p>
            </body></html>
            """.encode('utf-8'))
            return

        if code:
            try:
                redirect_uri = f"http://127.0.0.1:{OAUTH_PORT}"
                validate_and_exchange_code(code=code, state=state, redirect_uri=redirect_uri)
                ch = get_cached_channel_profile() or {}
                ch_title = ch.get('title', 'Your YouTube Channel')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(f"""
                <html><body style="font-family:sans-serif;background:#0d0914;color:#f0eaf8;padding:40px;text-align:center;">
                    <h2 style="color:#00f0ff;">⚡ AP CLIP STUDIO — YouTube Connected!</h2>
                    <p style="font-size:18px;">Connected Channel: <b>{ch_title}</b></p>
                    <p style="color:#9d8baa;">Tokens securely stored locally. You can close this window now and return to AP CLIP STUDIO.</p>
                    <script>setTimeout(() => window.close(), 3000);</script>
                </body></html>
                """.encode('utf-8'))
                return
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(f"""
                <html><body style="font-family:sans-serif;background:#0d0914;color:#ff4b72;padding:40px;text-align:center;">
                    <h2>❌ Connection Error</h2>
                    <p>{str(e)}</p>
                </body></html>
                """.encode('utf-8'))
                return

        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()
        self.wfile.write(b"AP CLIP STUDIO YouTube OAuth Gateway is ready.")


_server_instance = None
_server_thread = None

def start_loopback_receiver():
    """Start local loopback listener on port 8774 in background thread."""
    global _server_instance, _server_thread
    if _server_instance is not None:
        return
    try:
        _server_instance = HTTPServer(('127.0.0.1', OAUTH_PORT), _OAuthCallbackHandler)
        _server_thread = threading.Thread(target=_server_instance.serve_forever, daemon=True)
        _server_thread.start()
    except Exception as e:
        # Port might already be in use
        print(f"[YouTube OAuth] Loopback server notice on port {OAUTH_PORT}: {e}")


# -------------------------------------------------------------
# Channel Profile & Status Verification
# -------------------------------------------------------------

def fetch_and_cache_channel_profile() -> Dict[str, Any]:
    """Fetch current YouTube channel details from YouTube Data API v3."""
    token = get_valid_access_token()
    url = "https://www.googleapis.com/youtube/v3/channels?part=snippet,contentDetails,statistics&mine=true"
    
    req = urllib.request.Request(
        url,
        headers={
            'Authorization': f'Bearer {token}',
            'Accept': 'application/json'
        },
        method='GET'
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            items = data.get('items', [])
            if not items:
                raise ValueError("No YouTube channel found for the authenticated Google account.")
            
            item = items[0]
            snippet = item.get('snippet', {})
            stats = item.get('statistics', {})
            
            profile = {
                'channel_id': item.get('id'),
                'title': snippet.get('title'),
                'description': snippet.get('description'),
                'custom_url': snippet.get('customUrl'),
                'published_at': snippet.get('publishedAt'),
                'thumbnail': snippet.get('thumbnails', {}).get('default', {}).get('url'),
                'thumbnail_high': snippet.get('thumbnails', {}).get('high', {}).get('url'),
                'subscriber_count': stats.get('subscriberCount'),
                'video_count': stats.get('videoCount'),
                'view_count': stats.get('viewCount'),
                'hidden_subscriber_count': stats.get('hiddenSubscriberCount', False),
                'verified_at': datetime.now(timezone.utc).isoformat()
            }
            CHANNEL_FILE.write_text(json.dumps(profile, indent=2), encoding='utf-8')
            return profile
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"Failed to fetch YouTube channel profile: {err_body}")


def get_cached_channel_profile() -> Optional[Dict[str, Any]]:
    """Get cached channel profile."""
    if CHANNEL_FILE.exists():
        try:
            return json.loads(CHANNEL_FILE.read_text(encoding='utf-8'))
        except Exception:
            return None
    return None


def get_youtube_auth_status() -> Dict[str, Any]:
    """Return sanitized status of YouTube connection (NO secrets or tokens)."""
    has_secret = CLIENT_SECRET_FILE.exists() or FALLBACK_SECRET_FILE.exists()
    project_id = 'Unknown'
    client_id_prefix = ''
    if has_secret:
        try:
            cfg = get_client_config()
            project_id = cfg.get('project_id')
            cid = cfg.get('client_id') or ''
            client_id_prefix = cid[:12] + '...' if len(cid) > 12 else cid
        except Exception:
            pass

    tokens = get_token_data()
    is_connected = bool(tokens and tokens.get('access_token'))
    channel = get_cached_channel_profile()

    # If connected but channel not cached yet, attempt fetch
    if is_connected and not channel:
        try:
            channel = fetch_and_cache_channel_profile()
        except Exception:
            pass

    return {
        'configured': has_secret,
        'connected': is_connected,
        'project_id': project_id,
        'client_id_prefix': client_id_prefix,
        'channel': channel,
        'redirect_uri': f"http://127.0.0.1:{OAUTH_PORT}",
        'port': OAUTH_PORT
    }


def disconnect_youtube() -> Dict[str, Any]:
    """Remove stored YouTube tokens and cached channel."""
    with _token_lock:
        if TOKEN_FILE.exists():
            TOKEN_FILE.unlink(missing_ok=True)
        if CHANNEL_FILE.exists():
            CHANNEL_FILE.unlink(missing_ok=True)
    return {'ok': True, 'message': 'YouTube account disconnected'}


# -------------------------------------------------------------
# Metadata Formatting for YouTube Shorts
# -------------------------------------------------------------

def get_channel_handle() -> str:
    """Return active connected YouTube handle or default to @APGTAGaming."""
    ch = get_cached_channel_profile()
    if ch and ch.get('custom_url'):
        handle = ch['custom_url'].strip()
        h = handle if handle.startswith('@') else f"@{handle}"
        if h.lower() == '@apgtagaming':
            return '@APGTAGaming'
        return h
    return "@APGTAGaming"


def format_short_metadata(title: str, description: str, hashtags: str) -> Dict[str, Any]:
    """Format and constrain metadata according to YouTube Shorts requirements."""
    # Ensure #shorts is present in title or description
    clean_title = (title or "AP CLIP STUDIO Short").strip()
    if "#shorts" not in clean_title.lower() and len(clean_title) <= 90:
        clean_title = f"{clean_title} #shorts"
    clean_title = clean_title[:100]  # YouTube 100 char limit

    # Format tags from hashtag string
    tags = []
    if hashtags:
        for t in hashtags.replace(',', ' ').split():
            t_clean = t.strip().lstrip('#')
            if t_clean and t_clean not in tags:
                tags.append(t_clean)
    if 'shorts' not in tags:
        tags.insert(0, 'shorts')
    if 'apgtagaming' not in tags:
        tags.append('apgtagaming')
    if 'apclipstudio' not in tags:
        tags.append('apclipstudio')
    if 'amanpatel' not in tags:
        tags.append('amanpatel')

    # Truncate tags total length to < 500 chars (YouTube limit)
    total_tag_chars = 0
    final_tags = []
    for t in tags:
        if total_tag_chars + len(t) + 1 < 480:
            final_tags.append(t)
            total_tag_chars += len(t) + 1

    clean_desc = (description or "").strip()
    if "#shorts" not in clean_desc.lower():
        clean_desc = f"{clean_desc}\n\n#shorts"

    return {
        'title': clean_title,
        'description': clean_desc[:5000],
        'tags': final_tags,
        'category_id': '23'  # 23 = Comedy, 20 = Gaming, 24 = Entertainment
    }


# -------------------------------------------------------------
# Video Upload Engine (Resumable Upload)
# -------------------------------------------------------------

def upload_short(
    file_path: str,
    title: str,
    description: str,
    hashtags: str,
    privacy_status: str = 'private',
    publish_at: Optional[str] = None,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    Upload an MP4 video as a YouTube Short via YouTube Data API v3 Resumable Upload.
    If dry_run=True, validates file, metadata, and token without executing upload.
    """
    mp4_path = Path(file_path)
    if not mp4_path.exists():
        raise FileNotFoundError(f"Video file not found: {file_path}")
    
    file_size = mp4_path.stat().st_size
    if file_size == 0:
        raise ValueError("Video file is empty (0 bytes).")

    valid_privacy = {'private', 'unlisted', 'public'}
    if privacy_status not in valid_privacy:
        raise ValueError(f"Invalid privacy status '{privacy_status}'. Must be one of {valid_privacy}.")

    # Validate publish_at scheduling
    if publish_at:
        # YouTube requires privacyStatus = 'private' when publishAt is specified
        privacy_status = 'private'
        # Parse and ensure future UTC time
        try:
            # normalize ISO string
            pub_dt = datetime.fromisoformat(publish_at.replace('Z', '+00:00'))
            now_dt = datetime.now(timezone.utc)
            if pub_dt <= now_dt:
                raise ValueError(f"Scheduled publishAt time ({publish_at}) must be in the future.")
            # Format to RFC 3339 with 'Z'
            publish_at_rfc = pub_dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        except Exception as e:
            raise ValueError(f"Invalid publish_at timestamp '{publish_at}': {e}")
    else:
        publish_at_rfc = None

    meta = format_short_metadata(title, description, hashtags)

    # Test / Dry Run check
    if dry_run:
        token = get_valid_access_token()
        ch = get_cached_channel_profile()
        return {
            'ok': True,
            'dry_run': True,
            'ready_for_upload': True,
            'file': str(mp4_path),
            'size_bytes': file_size,
            'size_mb': round(file_size / (1024 * 1024), 2),
            'channel': ch.get('title') if ch else 'Verified',
            'metadata': meta,
            'privacy_status': privacy_status,
            'publish_at': publish_at_rfc
        }

    # Execute actual upload
    token = get_valid_access_token()

    body = {
        'snippet': {
            'title': meta['title'],
            'description': meta['description'],
            'tags': meta['tags'],
            'categoryId': meta['category_id']
        },
        'status': {
            'privacyStatus': privacy_status,
            'selfDeclaredMadeForKids': False
        }
    }
    if publish_at_rfc:
        body['status']['publishAt'] = publish_at_rfc

    # Step 1: Initialize Resumable Upload
    init_url = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
    init_body = json.dumps(body).encode('utf-8')
    init_req = urllib.request.Request(
        init_url,
        data=init_body,
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json; charset=UTF-8',
            'X-Upload-Content-Length': str(file_size),
            'X-Upload-Content-Type': 'video/mp4'
        },
        method='POST'
    )

    try:
        with urllib.request.urlopen(init_req, timeout=30) as init_resp:
            upload_url = init_resp.headers.get('Location')
            if not upload_url:
                raise RuntimeError("YouTube API did not return resumable upload Location header.")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"Failed to initiate YouTube video upload (HTTP {e.code}): {err_body}")

    # Step 2: Stream File Bytes to Upload URL
    with open(mp4_path, 'rb') as f:
        video_bytes = f.read()

    put_req = urllib.request.Request(
        upload_url,
        data=video_bytes,
        headers={
            'Content-Type': 'video/mp4',
            'Content-Length': str(file_size)
        },
        method='PUT'
    )

    try:
        with urllib.request.urlopen(put_req, timeout=180) as put_resp:
            res_json = json.loads(put_resp.read().decode('utf-8'))
            video_id = res_json.get('id')
            video_url = f"https://youtu.be/{video_id}" if video_id else None
            
            return {
                'ok': True,
                'video_id': video_id,
                'video_url': video_url,
                'privacy_status': privacy_status,
                'publish_at': publish_at_rfc,
                'title': meta['title'],
                'uploaded_at': datetime.now(timezone.utc).isoformat()
            }
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"YouTube video upload data transfer failed (HTTP {e.code}): {err_body}")


# -------------------------------------------------------------
# Bulk Scheduled Publishing (1-Hour Intervals)
# -------------------------------------------------------------

def plan_bulk_schedule(clip_count: int, start_time_iso: Optional[str] = None, interval_hours: float = 1.0) -> List[str]:
    """
    Calculate publication timestamps at regular intervals (default 1 hour).
    Returns list of RFC 3339 formatted timestamps.
    """
    if start_time_iso:
        try:
            start_dt = datetime.fromisoformat(start_time_iso.replace('Z', '+00:00'))
        except Exception:
            start_dt = datetime.now(timezone.utc) + timedelta(hours=1)
    else:
        # Default start: 1 hour from now
        start_dt = datetime.now(timezone.utc) + timedelta(hours=1)

    # Ensure start is in the future
    if start_dt <= datetime.now(timezone.utc):
        start_dt = datetime.now(timezone.utc) + timedelta(minutes=15)

    schedule = []
    for i in range(clip_count):
        slot = start_dt + timedelta(hours=i * interval_hours)
        schedule.append(slot.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    return schedule


# -------------------------------------------------------------
# YouTube Live Privacy & Publication Status Verification
# -------------------------------------------------------------

_video_status_lock = threading.Lock()

def verify_videos_status(video_ids: List[str], force: bool = False, cache_ttl: float = 60.0) -> Dict[str, Dict[str, Any]]:
    """
    Verify actual video privacyStatus and publishAt from YouTube Data API v3 with caching.
    Never modifies, reuploads, or alters existing videos or schedules.
    """
    if not video_ids:
        return {}

    clean_ids = [str(v).strip() for v in video_ids if v and isinstance(v, (str, int))]
    clean_ids = list(dict.fromkeys(clean_ids))
    if not clean_ids:
        return {}

    now = time.time()
    cache: Dict[str, Any] = {}

    with _video_status_lock:
        if VIDEO_STATUS_CACHE_FILE.exists():
            try:
                cache = json.loads(VIDEO_STATUS_CACHE_FILE.read_text(encoding='utf-8'))
            except Exception:
                cache = {}

        needed: List[str] = []
        result: Dict[str, Dict[str, Any]] = {}

        for vid in clean_ids:
            if not force and vid in cache:
                entry = cache[vid]
                ttl = 3600.0 if entry.get('privacy_status') == 'public' else cache_ttl
                if (now - entry.get('checked_at', 0)) < ttl:
                    result[vid] = entry
                    continue
            needed.append(vid)

        if not needed:
            return result

        token = None
        try:
            token = get_valid_access_token()
        except Exception:
            token = None

        if not token:
            for vid in needed:
                if vid in cache:
                    result[vid] = cache[vid]
            return result

        for i in range(0, len(needed), 50):
            batch = needed[i:i+50]
            url = f"https://www.googleapis.com/youtube/v3/videos?part=snippet,status&id={','.join(batch)}"
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode())
                    items = data.get("items", [])
                    for item in items:
                        vid = item.get("id")
                        st = item.get("status", {})
                        snip = item.get("snippet", {})
                        entry = {
                            "video_id": vid,
                            "privacy_status": st.get("privacyStatus"),
                            "upload_status": st.get("uploadStatus"),
                            "publish_at": st.get("publishAt"),
                            "published_at": snip.get("publishedAt"),
                            "title": snip.get("title"),
                            "checked_at": now
                        }
                        cache[vid] = entry
                        result[vid] = entry
            except Exception:
                for vid in batch:
                    if vid in cache:
                        result[vid] = cache[vid]

        try:
            VIDEO_STATUS_CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding='utf-8')
        except Exception:
            pass

        return result


# Start background listener on module load
try:
    start_loopback_receiver()
except Exception:
    pass
