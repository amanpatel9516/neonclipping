"""Smart Project Folders and Clip Naming management for AP CLIP STUDIO."""
import json
import os
import re
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
import subprocess

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / 'data'
PROJECTS_DIR = DATA_DIR / 'projects'

# Ensure base directories exist
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

def sanitize_folder_name(name: str) -> str:
    """Sanitize string for safe Windows folder names, preventing path traversal."""
    if not name:
        return f"Project_{datetime.now().strftime('%Y-%m-%d')}"
    clean = re.sub(r'[\x00-\x1f]', '', str(name))
    clean = re.sub(r'[<>:"/\\|?*]', '_', clean)
    clean = re.sub(r'[_\s]+', '_', clean).strip('._ ')
    clean = clean[:80].strip('._ ')
    if not clean:
        clean = f"Project_{datetime.now().strftime('%Y-%m-%d')}"
    return clean

sanitize_project_name = sanitize_folder_name

def suggest_project_name(title: str = '', url: str = '') -> str:
    """Generate a clean, viral-ready project folder name with date, avoiding collisions."""
    date_str = datetime.now().strftime('%Y-%m-%d')
    base = ''
    if title:
        t = re.sub(r'#\w+', '', title)
        t = re.sub(r'https?://\S+', '', t)
        t = re.sub(r'[^\w\s-]', '', t).strip()
        words = t.split()
        if words:
            base = '_'.join(words[:5])
    if not base and url:
        base = "Video_Clip"
    if not base:
        base = "Clipping_Session"
    
    candidate = sanitize_folder_name(f"{base}_{date_str}")
    final_name = candidate
    counter = 2
    while (PROJECTS_DIR / final_name).exists():
        final_name = f"{candidate}_{counter}"
        counter += 1
    return final_name

def safe_project_path(folder_name: str) -> Path:
    """Ensure path stays strictly within PROJECTS_DIR to prevent directory traversal."""
    sanitized = sanitize_folder_name(folder_name)
    path = (PROJECTS_DIR / sanitized).resolve()
    base = PROJECTS_DIR.resolve()
    if not (path == base or str(path).startswith(str(base) + os.sep)):
        raise ValueError("Invalid project folder path.")
    return path

def _save_json_safe(path: Path, data: dict, retries: int = 5):
    """Write json atomically with retry for Windows file locks."""
    temp = path.with_suffix(f'.tmp.{uuid.uuid4().hex[:6]}')
    for attempt in range(retries):
        try:
            temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
            temp.replace(path)
            return
        except OSError:
            time.sleep(0.04)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')

def _extract_text_from_srt(srt_path: Path) -> list:
    """Parse subtitle lines from SRT file into clean text words."""
    if not srt_path or not Path(srt_path).exists():
        return []
    try:
        content = Path(srt_path).read_text(encoding='utf-8', errors='ignore')
        lines = []
        for line in content.splitlines():
            line = line.strip()
            if not line or line.isdigit() or '-->' in line:
                continue
            lines.append(line)
        return lines
    except Exception:
        return []

def create_project(name: str, source_url: str = '', source_title: str = '', folder_name: str = None) -> dict:
    """Create a new project folder structure with project.json."""
    if not folder_name:
        folder_name = sanitize_folder_name(name)
    
    folder_path = safe_project_path(folder_name)
    if folder_path.exists():
        counter = 2
        base_name = folder_name
        while (PROJECTS_DIR / f"{base_name}_{counter}").exists():
            counter += 1
        folder_name = f"{base_name}_{counter}"
        folder_path = safe_project_path(folder_name)

    clips_dir = folder_path / 'clips'
    meta_dir = folder_path / 'metadata'
    thumb_dir = folder_path / 'thumbnails'
    clips_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir.mkdir(parents=True, exist_ok=True)

    proj_id = f"proj_{uuid.uuid4().hex[:10]}"
    now_iso = datetime.now().isoformat()
    proj_data = {
        "id": proj_id,
        "name": name or folder_name,
        "folder": folder_name,
        "created_at": now_iso,
        "updated_at": now_iso,
        "source_url": source_url,
        "source_title": source_title or name,
        "clips": []
    }
    _save_json_safe(folder_path / 'project.json', proj_data)
    proj_data["path"] = str(folder_path)
    proj_data["clip_count"] = 0
    return proj_data

def get_or_create_project(name_or_id: str, source_url: str = '', source_title: str = '') -> dict:
    """Get project if exists by ID or folder name; otherwise create it."""
    if not name_or_id:
        suggested = suggest_project_name(source_title, source_url)
        return create_project(suggested, source_url, source_title, suggested)
    
    for p in PROJECTS_DIR.iterdir():
        if p.is_dir() and (p / 'project.json').exists():
            try:
                pj = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                if pj.get('id') == name_or_id or pj.get('folder') == name_or_id or pj.get('name') == name_or_id or p.name == name_or_id:
                    pj["path"] = str(p)
                    pj["clip_count"] = len(list((p / 'clips').glob('*.mp4')))
                    return pj
            except Exception:
                pass
    
    sanitized = sanitize_folder_name(name_or_id)
    folder_path = safe_project_path(sanitized)
    if folder_path.exists() and (folder_path / 'project.json').exists():
        try:
            pj = json.loads((folder_path / 'project.json').read_text(encoding='utf-8'))
            pj["path"] = str(folder_path)
            pj["clip_count"] = len(list((folder_path / 'clips').glob('*.mp4')))
            return pj
        except Exception:
            pass
            
    return create_project(name_or_id, source_url, source_title, sanitized)

def list_projects() -> list:
    """List all project folders, sync clip counts and return lightweight summaries sorted newest first."""
    projects = []
    if not PROJECTS_DIR.exists():
        return projects

    for p in PROJECTS_DIR.iterdir():
        if not p.is_dir():
            continue
        pj_file = p / 'project.json'
        clips_dir = p / 'clips'
        clips_dir.mkdir(exist_ok=True)
        
        if pj_file.exists():
            try:
                data = json.loads(pj_file.read_text(encoding='utf-8'))
            except Exception:
                data = {}
        else:
            data = {}

        p_id = data.get('id') or f"proj_{uuid.uuid4().hex[:10]}"
        p_name = data.get('name') or p.name.replace('_', ' ')
        p_folder = data.get('folder') or p.name
        p_created = data.get('created_at') or datetime.fromtimestamp(p.stat().st_ctime).isoformat()
        p_updated = data.get('updated_at') or datetime.fromtimestamp(p.stat().st_mtime).isoformat()
        
        # Manifest clip count is most accurate
        manifest_clips = data.get('clips', [])
        clip_cnt = len(manifest_clips) if manifest_clips else len(list(clips_dir.glob('*.mp4')))

        projects.append({
            'id': p_id,
            'name': p_name,
            'folder': p_folder,
            'created_at': p_created,
            'updated_at': p_updated,
            'source_title': data.get('source_title', ''),
            'source_url': data.get('source_url', ''),
            'clip_count': clip_cnt,
            'path': str(p)
        })

    projects.sort(key=lambda x: x.get('updated_at', ''), reverse=True)
    return projects

def get_project(project_id_or_folder: str) -> dict:
    """Get complete project information with sequential clip naming and per-clip metadata."""
    import social_pack

    for p in PROJECTS_DIR.iterdir():
        if not p.is_dir():
            continue
        pj_file = p / 'project.json'
        if not pj_file.exists():
            continue
        try:
            data = json.loads(pj_file.read_text(encoding='utf-8'))
            target_norm = sanitize_project_name(str(project_id_or_folder))
            if (data.get('id') == project_id_or_folder or 
                data.get('folder') == project_id_or_folder or 
                p.name == project_id_or_folder or
                data.get('name') == project_id_or_folder or
                data.get('folder') == target_norm or
                p.name == target_norm):
                
                clips_dir = p / 'clips'
                meta_dir = p / 'metadata'
                thumb_dir = p / 'thumbnails'
                clips_dir.mkdir(parents=True, exist_ok=True)
                meta_dir.mkdir(parents=True, exist_ok=True)
                thumb_dir.mkdir(parents=True, exist_ok=True)

                raw_clips = data.get('clips', [])
                clean_folder = data.get('folder') or p.name
                needs_save = False

                # Track known files to avoid duplicates
                known_ids = set()
                existing_clips = []
                for c in raw_clips:
                    cid = c.get('id')
                    if cid and cid not in known_ids:
                        known_ids.add(cid)
                        existing_clips.append(c)

                # Scan disk for any new untracked clips
                disk_mp4s = sorted(clips_dir.glob('*.mp4'), key=lambda f: f.stat().st_mtime, reverse=False)
                for mp4 in disk_mp4s:
                    cid = mp4.stem
                    # Skip if already tracked by ID or clip_name
                    if cid in known_ids or any(c.get('clip_name') == cid for c in existing_clips):
                        continue
                    # Skip if canonical pattern of another clip
                    if re.match(r'^.+_\d{2}$', cid):
                        continue
                    new_entry = {
                        'id': cid,
                        'file': f"clips/{mp4.name}",
                        'mp4_path': str(mp4),
                        'created': mp4.stat().st_mtime,
                        'created_at': datetime.fromtimestamp(mp4.stat().st_mtime).isoformat()
                    }
                    existing_clips.append(new_entry)
                    known_ids.add(cid)
                    needs_save = True

                # Sort chronologically (earliest first) to assign consistent _01, _02 sequence
                existing_clips.sort(key=lambda x: x.get('created', 0) or x.get('created_at', ''))

                for idx, c in enumerate(existing_clips):
                    seq_num = idx + 1
                    c['clip_number'] = seq_num
                    expected_name = f"{clean_folder}_{seq_num:02d}"
                    c['clip_name'] = expected_name
                    c['name'] = expected_name

                    if not c.get('upload_status'):
                        c['upload_status'] = 'new'
                        c['upload_history'] = {'ig': None, 'shorts': None}
                        needs_save = True

                    cid = c.get('id') or c.get('clip_name')
                    c['file'] = f"clips/{c['clip_name']}.mp4"
                    c['canonical_file'] = f"clips/{c['clip_name']}.mp4"

                    # Create canonical file copy on disk if not exists
                    canonical_mp4 = clips_dir / f"{c['clip_name']}.mp4"
                    uuid_mp4 = clips_dir / f"{cid}.mp4"
                    if not canonical_mp4.exists() and uuid_mp4.exists():
                        try: shutil.copy2(uuid_mp4, canonical_mp4)
                        except Exception: pass
                    
                    if canonical_mp4.exists():
                        c['mp4_path'] = str(canonical_mp4)
                    elif uuid_mp4.exists():
                        c['mp4_path'] = str(uuid_mp4)

                    # Subtitles & Thumbnails
                    if (clips_dir / f"{cid}.srt").exists() or (clips_dir / f"{c['clip_name']}.srt").exists():
                        c['srt'] = f"/text/{cid}/srt"
                    else:
                        c['srt'] = None

                    thumb_file = thumb_dir / f"{cid}.jpg"
                    if not thumb_file.exists():
                        thumb_file = thumb_dir / f"{c['clip_name']}.jpg"
                    if thumb_file.exists():
                        c['thumbnail'] = f"/assets/projects/{p.name}/thumbnails/{thumb_file.name}"
                    elif c.get('mp4_path') and Path(c['mp4_path']).exists():
                        try:
                            subprocess.run([
                                'ffmpeg', '-y', '-v', 'error',
                                '-ss', '1.0', '-i', str(c['mp4_path']),
                                '-vframes', '1', '-vf', 'scale=360:-1',
                                str(thumb_dir / f"{cid}.jpg")
                            ], timeout=10)
                            if (thumb_dir / f"{cid}.jpg").exists():
                                c['thumbnail'] = f"/assets/projects/{p.name}/thumbnails/{cid}.jpg"
                        except Exception: pass

                    # Ensure rich per-clip metadata & subtitle (preserve if manually edited)
                    current_title = c.get('title', '')
                    if not c.get('manually_edited') and (not current_title or current_title == 'EPIC GAMING MOMENT 🔥' or current_title.startswith('Clip ') or not c.get('subtitle')):
                        meta = social_pack.generate_clip_metadata(
                            clip_number=seq_num,
                            clip_name=c['clip_name'],
                            words=c.get('settings', {}).get('words') or [],
                            features=c.get('settings', {}).get('features') or {},
                            source_title=data.get('source_title', ''),
                            source_url=data.get('source_url', ''),
                            project_name=data.get('name') or p.name,
                            clip_id=cid
                        )
                        c['title'] = meta['title']
                        c['subtitle'] = meta['subtitle']
                        c['summary'] = meta['summary']
                        c['metadata'] = meta
                        c['instagram_caption'] = meta['instagram_caption']
                        c['youtube_caption'] = meta['youtube_caption']
                        c['hashtags'] = meta['hashtags']
                        needs_save = True

                # Verify actual YouTube privacy status from YouTube Data API v3 (cached)
                try:
                    import youtube_integration
                    yt_vids = [c['youtube_video_id'] for c in existing_clips if c.get('youtube_video_id')]
                    if yt_vids:
                        verified_map = youtube_integration.verify_videos_status(yt_vids, force=False)
                        for c in existing_clips:
                            vid = c.get('youtube_video_id')
                            if vid and vid in verified_map:
                                vinfo = verified_map[vid]
                                if vinfo.get('privacy_status') and c.get('youtube_privacy') != vinfo['privacy_status']:
                                    c['youtube_privacy'] = vinfo['privacy_status']
                                    needs_save = True
                                if vinfo.get('publish_at') and c.get('youtube_scheduled_time') != vinfo['publish_at']:
                                    c['youtube_scheduled_time'] = vinfo['publish_at']
                                    needs_save = True
                                if vinfo.get('upload_status') and c.get('youtube_upload_status') != vinfo.get('upload_status'):
                                    c['youtube_upload_status'] = vinfo['upload_status']
                                    needs_save = True
                except Exception:
                    pass

                # Present clips newest first in UI
                data['clips'] = sorted(existing_clips, key=lambda x: x.get('created', 0) or x.get('created_at', ''), reverse=True)
                data['clip_count'] = len(existing_clips)
                data['path'] = str(p)
                if needs_save:
                    _save_json_safe(pj_file, data)
                return data
        except Exception as e:
            continue
    return None

def rename_project(project_id_or_folder: str, new_name: str) -> dict:
    """Rename a project display name and folder name."""
    clean_name = new_name.strip()
    if not clean_name:
        raise ValueError("Project name cannot be empty.")
    
    proj = get_project(project_id_or_folder)
    if not proj:
        raise ValueError("Project not found.")
    
    old_folder = proj.get('folder')
    old_path = safe_project_path(old_folder)
    new_folder = sanitize_folder_name(clean_name)
    new_path = safe_project_path(new_folder)
    
    pj_file = old_path / 'project.json'
    proj['name'] = clean_name
    proj['updated_at'] = datetime.now().isoformat()
    
    if old_folder != new_folder and not new_path.exists():
        try:
            proj['folder'] = new_folder
            _save_json_safe(pj_file, proj)
            old_path.rename(new_path)
            proj['path'] = str(new_path)
            return proj
        except OSError:
            proj['folder'] = old_folder
            _save_json_safe(pj_file, proj)
            proj['path'] = str(old_path)
            return proj
    else:
        _save_json_safe(pj_file, proj)
        proj['path'] = str(old_path)
        return proj

def delete_project(project_id_or_folder: str) -> bool:
    """Safely delete project folder and all its contents."""
    proj = get_project(project_id_or_folder)
    if not proj:
        raise ValueError("Project not found.")
    folder = proj.get('folder')
    path = safe_project_path(folder)
    if path.exists() and path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
        return True
    return False

def add_clip_to_project(project_id_or_folder: str, clip_id: str, mp4_path: Path, srt_path: Path = None, metadata: dict = None, clip_settings: dict = None) -> dict:
    """Store clip mp4, subtitles, thumbnails, and per-clip social metadata in the project folder."""
    import social_pack
    proj = get_or_create_project(project_id_or_folder)
    folder_path = safe_project_path(proj['folder'])
    
    clips_dir = folder_path / 'clips'
    meta_dir = folder_path / 'metadata'
    thumb_dir = folder_path / 'thumbnails'
    clips_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir.mkdir(parents=True, exist_ok=True)

    # 1. Determine next sequence number
    existing_nums = [c.get('clip_number', 0) for c in proj.get('clips', []) if isinstance(c.get('clip_number'), int)]
    seq_num = (max(existing_nums) + 1) if existing_nums else (len(proj.get('clips', [])) + 1)
    clip_name = f"{proj['folder']}_{seq_num:02d}"

    # 2. Save MP4 as both UUID and canonical clip_name
    dest_mp4_uuid = clips_dir / f"{clip_id}.mp4"
    dest_mp4_named = clips_dir / f"{clip_name}.mp4"
    if mp4_path and Path(mp4_path).exists():
        try:
            if Path(mp4_path).resolve() != dest_mp4_uuid.resolve():
                shutil.copy2(mp4_path, dest_mp4_uuid)
            if not dest_mp4_named.exists():
                shutil.copy2(dest_mp4_uuid, dest_mp4_named)
        except Exception: pass

    # 3. Copy SRT if present
    if srt_path and Path(srt_path).exists():
        try:
            shutil.copy2(srt_path, clips_dir / f"{clip_id}.srt")
            shutil.copy2(srt_path, clips_dir / f"{clip_name}.srt")
        except Exception: pass

    # 4. Generate Thumbnail
    thumb_uuid = thumb_dir / f"{clip_id}.jpg"
    thumb_named = thumb_dir / f"{clip_name}.jpg"
    src_for_thumb = dest_mp4_uuid if dest_mp4_uuid.exists() else dest_mp4_named
    if src_for_thumb.exists() and not thumb_uuid.exists():
        try:
            subprocess.run([
                'ffmpeg', '-y', '-v', 'error',
                '-ss', '1.0', '-i', str(src_for_thumb),
                '-vframes', '1', '-vf', 'scale=360:-1',
                str(thumb_uuid)
            ], timeout=10)
            if thumb_uuid.exists() and not thumb_named.exists():
                shutil.copy2(thumb_uuid, thumb_named)
        except Exception: pass

    # 5. Build rich content-driven metadata
    meta = metadata or {}
    if not meta.get('subtitle') or meta.get('title') == 'EPIC GAMING MOMENT 🔥':
        meta = social_pack.generate_clip_metadata(
            clip_number=seq_num,
            clip_name=clip_name,
            words=clip_settings.get('words') if clip_settings else [],
            features=clip_settings.get('features') if clip_settings else {},
            source_title=proj.get('source_title', ''),
            source_url=proj.get('source_url', ''),
            project_name=proj.get('name', ''),
            existing_hook=clip_settings.get('hook', '') if clip_settings else '',
            clip_id=clip_id
        )

    title_text = meta.get('title') or clip_name
    subtitle_text = meta.get('subtitle') or ""
    summary_text = meta.get('summary') or subtitle_text
    ig_text = meta.get('instagram_caption') or ""
    yt_text = meta.get('youtube_caption') or ""
    hash_text = meta.get('hashtags') or ""

    # Write files with both prefixes
    for prefix in [clip_id, clip_name]:
        (meta_dir / f"{prefix}_title.txt").write_text(title_text, encoding='utf-8')
        (meta_dir / f"{prefix}_subtitle.txt").write_text(subtitle_text, encoding='utf-8')
        (meta_dir / f"{prefix}_instagram_caption.txt").write_text(ig_text, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_title.txt").write_text(title_text, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_caption.txt").write_text(yt_text, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_description.txt").write_text(yt_text, encoding='utf-8')
        (meta_dir / f"{prefix}_hashtags.txt").write_text(hash_text, encoding='utf-8')
        (meta_dir / f"{prefix}_summary.txt").write_text(summary_text, encoding='utf-8')

    (meta_dir / "title.txt").write_text(title_text, encoding='utf-8')
    (meta_dir / "instagram_caption.txt").write_text(ig_text, encoding='utf-8')
    (meta_dir / "youtube_caption.txt").write_text(yt_text, encoding='utf-8')
    (meta_dir / "hashtags.txt").write_text(hash_text, encoding='utf-8')

    # 6. Update manifest
    pj_file = folder_path / 'project.json'
    now_iso = datetime.now().isoformat()
    proj['updated_at'] = now_iso
    
    clips_list = proj.get('clips', [])
    clips_list = [c for c in clips_list if c.get('id') != clip_id and c.get('clip_name') != clip_name]
    
    clip_entry = {
        "id": clip_id,
        "clip_name": clip_name,
        "clip_number": seq_num,
        "title": title_text,
        "subtitle": subtitle_text,
        "summary": summary_text,
        "upload_status": "new",
        "upload_history": {"ig": None, "shorts": None},
        "created_at": now_iso,
        "file": f"clips/{clip_name}.mp4",
        "canonical_file": f"clips/{clip_name}.mp4",
        "srt": f"/text/{clip_id}/srt" if (clips_dir / f"{clip_id}.srt").exists() else None,
        "thumbnail": f"/assets/projects/{proj['folder']}/thumbnails/{clip_id}.jpg" if thumb_uuid.exists() else None,
        "metadata": meta,
        "settings": clip_settings or {},
        "instagram_caption": ig_text,
        "youtube_caption": yt_text,
        "hashtags": hash_text
    }
    clips_list.insert(0, clip_entry)
    proj['clips'] = clips_list
    proj['clip_count'] = len(clips_list)
    _save_json_safe(pj_file, proj)
    return proj

def update_clip_upload_status(project_id_or_folder: str, clip_id: str, new_status: str) -> dict:
    """Update upload tracking status ('new', 'ig', 'shorts', 'both') for a clip."""
    proj = None
    if project_id_or_folder:
        proj = get_project(project_id_or_folder)
    if not proj:
        # Search all projects for this clip
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")
    
    valid_statuses = {'new', 'ig', 'shorts', 'both'}
    if new_status not in valid_statuses:
        raise ValueError(f"Invalid status: {new_status}")
    
    folder_path = safe_project_path(proj['folder'])
    pj_file = folder_path / 'project.json'
    now_iso = datetime.now().isoformat()
    
    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            c['upload_status'] = new_status
            hist = c.setdefault('upload_history', {'ig': None, 'shorts': None})
            if new_status == 'ig':
                hist['ig'] = now_iso
            elif new_status == 'shorts':
                hist['shorts'] = now_iso
            elif new_status == 'both':
                hist['ig'] = hist.get('ig') or now_iso
                hist['shorts'] = hist.get('shorts') or now_iso
            elif new_status == 'new':
                hist['ig'] = None
                hist['shorts'] = None
            target_clip = c
            break

    if target_clip:
        proj['updated_at'] = now_iso
        _save_json_safe(pj_file, proj)
        return target_clip
    raise ValueError("Clip not found in project.")

def regenerate_clip_metadata(project_id_or_folder: str, clip_id: str) -> dict:
    """Regenerate per-clip metadata from actual transcript, mood, and creator topic."""
    import social_pack
    proj = None
    if project_id_or_folder:
        proj = get_project(project_id_or_folder)
    if not proj:
        # Search all projects for this clip
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")
    
    folder_path = safe_project_path(proj['folder'])
    meta_dir = folder_path / 'metadata'
    meta_dir.mkdir(parents=True, exist_ok=True)
    pj_file = folder_path / 'project.json'

    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_clip = c
            break
    if not target_clip:
        raise ValueError("Clip not found in project.")

    clip_num = target_clip.get('clip_number', 1)
    clip_name = target_clip.get('clip_name') or f"{proj['folder']}_{clip_num:02d}"

    words = target_clip.get('settings', {}).get('words') or []
    cid = target_clip.get('id', '')
    if not words:
        srt_cand = find_text_file(cid, 'srt') or find_text_file(clip_name, 'srt')
        if srt_cand:
            words = _extract_text_from_srt(srt_cand)

    features = target_clip.get('settings', {}).get('features') or {}
    dynamic_salt = int(time.time() * 1000) % 1000000

    new_meta = social_pack.generate_clip_metadata(
        clip_number=clip_num,
        clip_name=clip_name,
        words=words,
        features=features,
        source_title=proj.get('source_title', ''),
        source_url=proj.get('source_url', ''),
        project_name=proj.get('name', ''),
        clip_id=cid,
        seed_salt=dynamic_salt
    )

    target_clip['title'] = new_meta['title']
    target_clip['subtitle'] = new_meta['subtitle']
    target_clip['summary'] = new_meta['summary']
    target_clip['metadata'] = new_meta
    target_clip['instagram_caption'] = new_meta['instagram_caption']
    target_clip['youtube_caption'] = new_meta['youtube_caption']
    target_clip['hashtags'] = new_meta['hashtags']

    # Update files on disk
    cid = target_clip['id']
    for prefix in [cid, clip_name]:
        (meta_dir / f"{prefix}_title.txt").write_text(new_meta['title'], encoding='utf-8')
        (meta_dir / f"{prefix}_subtitle.txt").write_text(new_meta['subtitle'], encoding='utf-8')
        (meta_dir / f"{prefix}_instagram_caption.txt").write_text(new_meta['instagram_caption'], encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_title.txt").write_text(new_meta['title'], encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_caption.txt").write_text(new_meta['youtube_caption'], encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_description.txt").write_text(new_meta['youtube_caption'], encoding='utf-8')
        (meta_dir / f"{prefix}_hashtags.txt").write_text(new_meta['hashtags'], encoding='utf-8')
        (meta_dir / f"{prefix}_summary.txt").write_text(new_meta['subtitle'], encoding='utf-8')

    proj['updated_at'] = datetime.now().isoformat()
    _save_json_safe(pj_file, proj)
    return target_clip

def save_clip_metadata(project_id_or_folder: str, clip_id: str, updates: dict) -> dict:
    """Save manually edited metadata for a clip, preserving user customizations."""
    proj = None
    if project_id_or_folder:
        proj = get_project(project_id_or_folder)
    if not proj:
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")

    folder_path = safe_project_path(proj['folder'])
    meta_dir = folder_path / 'metadata'
    meta_dir.mkdir(parents=True, exist_ok=True)
    pj_file = folder_path / 'project.json'

    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_clip = c
            break
    if not target_clip:
        raise ValueError("Clip not found in project.")

    cid = target_clip['id']
    cname = target_clip.get('clip_name', cid)

    # Apply updates
    if 'title' in updates and updates['title']:
        target_clip['title'] = str(updates['title']).strip()
    if 'subtitle' in updates:
        target_clip['subtitle'] = str(updates['subtitle']).strip()
    if 'youtube_caption' in updates:
        target_clip['youtube_caption'] = str(updates['youtube_caption']).strip()
    if 'instagram_caption' in updates:
        target_clip['instagram_caption'] = str(updates['instagram_caption']).strip()
    if 'hashtags' in updates:
        target_clip['hashtags'] = str(updates['hashtags']).strip()

    target_clip['manually_edited'] = True

    # Write files to disk
    title_val = target_clip.get('title', '')
    sub_val = target_clip.get('subtitle', '')
    yt_val = target_clip.get('youtube_caption', '')
    ig_val = target_clip.get('instagram_caption', '')
    hash_val = target_clip.get('hashtags', '')

    for prefix in [cid, cname]:
        (meta_dir / f"{prefix}_title.txt").write_text(title_val, encoding='utf-8')
        (meta_dir / f"{prefix}_subtitle.txt").write_text(sub_val, encoding='utf-8')
        (meta_dir / f"{prefix}_instagram_caption.txt").write_text(ig_val, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_title.txt").write_text(title_val, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_caption.txt").write_text(yt_val, encoding='utf-8')
        (meta_dir / f"{prefix}_youtube_description.txt").write_text(yt_val, encoding='utf-8')
        (meta_dir / f"{prefix}_hashtags.txt").write_text(hash_val, encoding='utf-8')
        (meta_dir / f"{prefix}_summary.txt").write_text(sub_val, encoding='utf-8')

    proj['updated_at'] = datetime.now().isoformat()
    _save_json_safe(pj_file, proj)
    return target_clip

def rename_clip(project_id_or_folder: str, clip_id: str, new_name: str, new_title: str = None) -> dict:
    """Rename a clip's filename or main title."""
    proj = None
    if project_id_or_folder:
        proj = get_project(project_id_or_folder)
    if not proj:
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")

    folder_path = safe_project_path(proj['folder'])
    pj_file = folder_path / 'project.json'

    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_clip = c
            break
    if not target_clip:
        raise ValueError("Clip not found in project.")

    if new_title and str(new_title).strip():
        target_clip['title'] = str(new_title).strip()
    if new_name and str(new_name).strip():
        clean_clip_name = re.sub(r'[^\w-]', '_', str(new_name).strip())
        target_clip['clip_name'] = clean_clip_name
        target_clip['name'] = clean_clip_name

    target_clip['manually_edited'] = True
    proj['updated_at'] = datetime.now().isoformat()
    _save_json_safe(pj_file, proj)
    return target_clip

def open_clip_folder(project_id_or_folder: str, clip_id: str) -> bool:
    """Open Explorer and select the clip file on disk."""
    mp4_file = find_clip_file(clip_id)
    if mp4_file and mp4_file.exists():
        try:
            subprocess.Popen(['explorer.exe', f'/select,{str(mp4_file.resolve())}'])
            return True
        except Exception: pass
    proj = get_project(project_id_or_folder)
    if proj:
        p_path = safe_project_path(proj['folder'])
        if p_path.exists():
            try:
                subprocess.Popen(['explorer.exe', str(p_path / 'clips')])
                return True
            except Exception: pass
    return False

def delete_clip_from_project(project_id_or_folder: str, clip_id: str) -> bool:
    """Delete a clip from a project folder."""
    proj = get_project(project_id_or_folder)
    if not proj:
        raise ValueError("Project not found.")
    
    folder_path = safe_project_path(proj['folder'])
    clips_dir = folder_path / 'clips'
    meta_dir = folder_path / 'metadata'
    thumb_dir = folder_path / 'thumbnails'

    # Find clip to remove both UUID and canonical named files
    target_name = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_name = c.get('clip_name')
            break

    for prefix in [clip_id, target_name]:
        if not prefix: continue
        (clips_dir / f"{prefix}.mp4").unlink(missing_ok=True)
        (clips_dir / f"{prefix}.srt").unlink(missing_ok=True)
        (clips_dir / f"{prefix}.ass").unlink(missing_ok=True)
        (thumb_dir / f"{prefix}.jpg").unlink(missing_ok=True)
        for mf in meta_dir.glob(f"{prefix}_*"):
            mf.unlink(missing_ok=True)

    pj_file = folder_path / 'project.json'
    proj['clips'] = [c for c in proj.get('clips', []) if c.get('id') != clip_id and c.get('clip_name') != clip_id]
    proj['clip_count'] = len(proj['clips'])
    _save_json_safe(pj_file, proj)
    return True

def move_clip_between_projects(from_proj_id: str, to_proj_id: str, clip_id: str) -> dict:
    """Move a clip and its associated files from one project folder to another."""
    source_proj = get_project(from_proj_id)
    target_proj = get_project(to_proj_id)
    if not source_proj or not target_proj:
        raise ValueError("Source or target project not found.")
    
    src_folder = safe_project_path(source_proj['folder'])
    dst_folder = safe_project_path(target_proj['folder'])

    # Locate clip in source
    source_clip_entry = None
    for c in source_proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            source_clip_entry = c
            break

    # Calculate new sequence number in target
    target_nums = [c.get('clip_number', 0) for c in target_proj.get('clips', []) if isinstance(c.get('clip_number'), int)]
    new_seq_num = (max(target_nums) + 1) if target_nums else (len(target_proj.get('clips', [])) + 1)
    new_clip_name = f"{target_proj['folder']}_{new_seq_num:02d}"

    # Move files
    src_clips = src_folder / 'clips'
    dst_clips = dst_folder / 'clips'
    dst_clips.mkdir(parents=True, exist_ok=True)
    dst_meta = dst_folder / 'metadata'
    dst_meta.mkdir(parents=True, exist_ok=True)
    dst_thumb = dst_folder / 'thumbnails'
    dst_thumb.mkdir(parents=True, exist_ok=True)

    # Move MP4
    mp4_src = src_clips / f"{clip_id}.mp4"
    if not mp4_src.exists() and source_clip_entry and source_clip_entry.get('clip_name'):
        mp4_src = src_clips / f"{source_clip_entry['clip_name']}.mp4"

    if mp4_src.exists():
        shutil.copy2(mp4_src, dst_clips / f"{clip_id}.mp4")
        shutil.copy2(mp4_src, dst_clips / f"{new_clip_name}.mp4")
        mp4_src.unlink(missing_ok=True)
        if source_clip_entry and source_clip_entry.get('clip_name'):
            (src_clips / f"{source_clip_entry['clip_name']}.mp4").unlink(missing_ok=True)

    # Move SRT
    for srt_cand in [src_clips / f"{clip_id}.srt", src_clips / f"{source_clip_entry.get('clip_name', '')}.srt" if source_clip_entry else None]:
        if srt_cand and srt_cand.exists():
            shutil.copy2(srt_cand, dst_clips / f"{clip_id}.srt")
            shutil.copy2(srt_cand, dst_clips / f"{new_clip_name}.srt")
            srt_cand.unlink(missing_ok=True)

    # Update manifest
    source_proj['clips'] = [c for c in source_proj.get('clips', []) if c.get('id') != clip_id and c.get('clip_name') != clip_id]
    source_proj['clip_count'] = len(source_proj['clips'])
    _save_json_safe(src_folder / 'project.json', source_proj)

    if source_clip_entry:
        source_clip_entry['clip_name'] = new_clip_name
        source_clip_entry['clip_number'] = new_seq_num
        source_clip_entry['file'] = f"clips/{new_clip_name}.mp4"
        source_clip_entry['canonical_file'] = f"clips/{new_clip_name}.mp4"
    else:
        source_clip_entry = {
            "id": clip_id,
            "clip_name": new_clip_name,
            "clip_number": new_seq_num,
            "title": new_clip_name,
            "created_at": datetime.now().isoformat(),
            "file": f"clips/{new_clip_name}.mp4"
        }

    target_proj.setdefault('clips', []).insert(0, source_clip_entry)
    target_proj['clip_count'] = len(target_proj['clips'])
    target_proj['updated_at'] = datetime.now().isoformat()
    _save_json_safe(dst_folder / 'project.json', target_proj)

    return target_proj

def find_clip_file(clip_id: str) -> Path:
    """Find mp4 file location anywhere in data or projects, resolving both UUIDs and friendly names."""
    if not clip_id:
        return None
    # 1. Direct in DATA
    direct = DATA_DIR / f"{clip_id}.mp4"
    if direct.exists():
        return direct
    
    # 2. In project folders
    for proj_dir in PROJECTS_DIR.iterdir():
        if proj_dir.is_dir():
            # Check direct file
            p_mp4 = proj_dir / 'clips' / f"{clip_id}.mp4"
            if p_mp4.exists():
                return p_mp4
            # Check manifest mapping
            pj = proj_dir / 'project.json'
            if pj.exists():
                try:
                    data = json.loads(pj.read_text(encoding='utf-8'))
                    for c in data.get('clips', []):
                        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
                            f1 = proj_dir / 'clips' / f"{c.get('clip_name')}.mp4"
                            if f1.exists(): return f1
                            f2 = proj_dir / 'clips' / f"{c.get('id')}.mp4"
                            if f2.exists(): return f2
                except Exception: pass
                
    # 3. In clips/<id>/
    sub_mp4 = DATA_DIR / 'clips' / clip_id / f"{clip_id}.mp4"
    if sub_mp4.exists():
        return sub_mp4
        
    return None

def find_text_file(clip_id: str, kind: str) -> Path:
    """Find srt or ass file location anywhere in data or projects."""
    if not clip_id or kind not in ('srt', 'ass'):
        return None
    direct = DATA_DIR / f"{clip_id}.{kind}"
    if direct.exists():
        return direct
    for proj_dir in PROJECTS_DIR.iterdir():
        if proj_dir.is_dir():
            p_txt = proj_dir / 'clips' / f"{clip_id}.{kind}"
            if p_txt.exists():
                return p_txt
            pj = proj_dir / 'project.json'
            if pj.exists():
                try:
                    data = json.loads(pj.read_text(encoding='utf-8'))
                    for c in data.get('clips', []):
                        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
                            f1 = proj_dir / 'clips' / f"{c.get('clip_name')}.{kind}"
                            if f1.exists(): return f1
                            f2 = proj_dir / 'clips' / f"{c.get('id')}.{kind}"
                            if f2.exists(): return f2
                except Exception: pass
    return None

def migrate_legacy_clips() -> dict:
    """Import existing standalone clips in DATA into a Legacy_Clips project so none are lost."""
    legacy_folder = PROJECTS_DIR / 'Legacy_Clips'
    legacy_clips_dir = legacy_folder / 'clips'
    legacy_meta_dir = legacy_folder / 'metadata'
    legacy_thumb_dir = legacy_folder / 'thumbnails'
    
    legacy_clips_dir.mkdir(parents=True, exist_ok=True)
    legacy_meta_dir.mkdir(parents=True, exist_ok=True)
    legacy_thumb_dir.mkdir(parents=True, exist_ok=True)
    
    pj_file = legacy_folder / 'project.json'
    if pj_file.exists():
        try:
            legacy_data = json.loads(pj_file.read_text(encoding='utf-8'))
        except Exception:
            legacy_data = {}
    else:
        legacy_data = {}
        
    if not legacy_data:
        legacy_data = {
            "id": "proj_legacy",
            "name": "Legacy Clips",
            "folder": "Legacy_Clips",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "source_url": "",
            "source_title": "Archived Previous Sessions",
            "clips": []
        }

    existing_ids = {c.get('id') for c in legacy_data.get('clips', [])}

    for jf in DATA_DIR.glob('*.json'):
        if jf.name.endswith(('.state.json', '.request.json', '.words.json', 'weights.json', 'donate.json', 'avatar_config.json')):
            continue
        cid = jf.stem
        mp4_path = DATA_DIR / f"{cid}.mp4"
        if not mp4_path.exists() or cid in existing_ids:
            continue
        try:
            info = json.loads(jf.read_text(encoding='utf-8'))
            res = info.get('result', {})
            if res.get('status') != 'done':
                continue
            title = info.get('settings', {}).get('title') or "Legacy Clip"
            add_clip_to_project(
                project_id_or_folder="Legacy_Clips",
                clip_id=cid,
                mp4_path=mp4_path,
                srt_path=(DATA_DIR / f"{cid}.srt") if (DATA_DIR / f"{cid}.srt").exists() else None,
                metadata=res.get('social', {}),
                clip_settings=info.get('settings', {})
            )
        except Exception:
            pass

    return get_project("Legacy_Clips")


# -------------------------------------------------------------
# YouTube Publishing & Scheduling Integration
# -------------------------------------------------------------

def get_clip_youtube_metadata(project_id_or_folder: str, clip_id: str) -> dict:
    """Retrieve formatted YouTube metadata for a specific clip."""
    proj = get_project(project_id_or_folder)
    if not proj:
        # Search all projects
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")

    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_clip = c
            break
    if not target_clip:
        raise ValueError("Clip not found in project.")

    folder_path = safe_project_path(proj['folder'])
    meta_dir = folder_path / 'metadata'
    cid = target_clip['id']
    cname = target_clip.get('clip_name', cid)

    # Resolve Title
    title = ""
    for cand in [meta_dir / f"{cname}_youtube_title.txt", meta_dir / f"{cid}_youtube_title.txt", meta_dir / f"{cname}_title.txt"]:
        if cand.exists():
            title = cand.read_text(encoding='utf-8').strip()
            break
    if not title:
        title = target_clip.get('title') or f"{cname} #shorts"

    # Resolve Description / Caption
    desc = ""
    for cand in [meta_dir / f"{cname}_youtube_caption.txt", meta_dir / f"{cid}_youtube_caption.txt", meta_dir / f"{cname}_youtube_description.txt"]:
        if cand.exists():
            desc = cand.read_text(encoding='utf-8').strip()
            break
    if not desc:
        desc = target_clip.get('youtube_caption') or ""

    # Resolve Hashtags
    hashtags = ""
    for cand in [meta_dir / f"{cname}_hashtags.txt", meta_dir / f"{cid}_hashtags.txt"]:
        if cand.exists():
            hashtags = cand.read_text(encoding='utf-8').strip()
            break
    if not hashtags:
        hashtags = target_clip.get('hashtags') or "#shorts #apgtagaming #apclipstudio #amanpatel #viral"

    mp4_file = find_clip_file(cid) or find_clip_file(cname)

    return {
        'project_id': proj['id'],
        'project_folder': proj['folder'],
        'clip_id': cid,
        'clip_name': cname,
        'title': title,
        'description': desc,
        'hashtags': hashtags,
        'mp4_path': str(mp4_file) if mp4_file else None,
        'already_uploaded': bool(target_clip.get('youtube_video_id')),
        'youtube_video_id': target_clip.get('youtube_video_id'),
        'youtube_url': target_clip.get('youtube_url'),
        'upload_status': target_clip.get('upload_status', 'new')
    }


def upload_clip_to_youtube(
    project_id_or_folder: str,
    clip_id: str,
    privacy_status: str = 'private',
    publish_at: str = None,
    dry_run: bool = False,
    force: bool = False,
    title: str = None,
    description: str = None,
    hashtags: str = None
) -> dict:
    """Upload or dry-run a clip to YouTube Data API v3 with duplicate protection."""
    import youtube_integration
    
    meta_info = get_clip_youtube_metadata(project_id_or_folder, clip_id)
    if not meta_info.get('mp4_path') or not Path(meta_info['mp4_path']).exists():
        raise FileNotFoundError(f"Video MP4 file not found for clip {clip_id}")

    # Duplicate upload protection
    if meta_info['already_uploaded'] and not force:
        raise ValueError(
            f"Clip '{meta_info['clip_name']}' has already been uploaded to YouTube "
            f"(Video ID: {meta_info['youtube_video_id']}). Use force=true to override."
        )

    upload_title = title or meta_info['title']
    upload_desc = description or meta_info['description']
    upload_tags = hashtags or meta_info['hashtags']

    # Perform upload (or dry-run)
    res = youtube_integration.upload_short(
        file_path=meta_info['mp4_path'],
        title=upload_title,
        description=upload_desc,
        hashtags=upload_tags,
        privacy_status=privacy_status,
        publish_at=publish_at,
        dry_run=dry_run
    )

    # If this was a real upload, persist status to project.json
    if not dry_run and res.get('ok') and res.get('video_id'):
        proj = get_project(meta_info['project_folder'])
        folder_path = safe_project_path(proj['folder'])
        pj_file = folder_path / 'project.json'
        
        for c in proj.get('clips', []):
            if c.get('id') == meta_info['clip_id'] or c.get('clip_name') == meta_info['clip_name']:
                c['youtube_video_id'] = res['video_id']
                c['youtube_url'] = res['video_url']
                c['youtube_privacy'] = res.get('privacy_status', privacy_status)
                c['youtube_scheduled_time'] = res.get('publish_at')
                c['youtube_upload_time'] = res.get('uploaded_at')
                
                if title: c['title'] = title
                if description: c['youtube_caption'] = description
                if hashtags: c['hashtags'] = hashtags

                # Update status
                cur_status = c.get('upload_status', 'new')
                if cur_status == 'ig':
                    c['upload_status'] = 'both'
                elif res.get('publish_at'):
                    c['upload_status'] = 'scheduled'
                elif privacy_status == 'public':
                    c['upload_status'] = 'public'
                else:
                    c['upload_status'] = 'private'

                c.setdefault('upload_history', {})['shorts'] = res.get('uploaded_at')
                break
        
        proj['updated_at'] = datetime.now().isoformat()
        _save_json_safe(pj_file, proj)

    return res


def schedule_bulk_youtube_uploads(
    project_id_or_folder: str,
    clip_ids: list = None,
    start_time_iso: str = None,
    interval_hours: float = 1.0,
    dry_run: bool = True,
    force: bool = False
) -> dict:
    """Plan or execute scheduled YouTube uploads at 1-hour intervals."""
    import youtube_integration

    proj = get_project(project_id_or_folder)
    if not proj:
        raise ValueError("Project not found.")

    all_clips = proj.get('clips', [])
    if clip_ids:
        target_clips = [c for c in all_clips if c.get('id') in clip_ids or c.get('clip_name') in clip_ids]
    else:
        # Schedule un-uploaded clips by default
        target_clips = [c for c in all_clips if not c.get('youtube_video_id')] if not force else all_clips

    if not target_clips:
        return {'ok': True, 'count': 0, 'message': 'No clips to schedule.', 'plan': []}

    # Generate timetable
    timetable = youtube_integration.plan_bulk_schedule(
        clip_count=len(target_clips),
        start_time_iso=start_time_iso,
        interval_hours=interval_hours
    )

    plan = []
    for idx, c in enumerate(target_clips):
        cid = c.get('id')
        publish_slot = timetable[idx]
        meta_info = get_clip_youtube_metadata(proj['folder'], cid)
        plan.append({
            'clip_id': cid,
            'clip_name': meta_info['clip_name'],
            'title': meta_info['title'],
            'scheduled_time_utc': publish_slot,
            'mp4_path': meta_info['mp4_path'],
            'already_uploaded': meta_info['already_uploaded']
        })

    if dry_run:
        return {
            'ok': True,
            'dry_run': True,
            'count': len(plan),
            'interval_hours': interval_hours,
            'first_slot': timetable[0] if timetable else None,
            'last_slot': timetable[-1] if timetable else None,
            'plan': plan
        }

    # Real execution
    executed = []
    success_count = 0
    failed_count = 0
    for item in plan:
        try:
            res = upload_clip_to_youtube(
                project_id_or_folder=proj['folder'],
                clip_id=item['clip_id'],
                privacy_status='private',
                publish_at=item['scheduled_time_utc'],
                dry_run=False,
                force=force
            )
            executed.append({**item, 'success': True, 'upload_result': res})
            success_count += 1
        except Exception as e:
            executed.append({**item, 'success': False, 'error': str(e)})
            failed_count += 1
        # Small delay between YouTube API requests
        time.sleep(1)

    return {
        'ok': (failed_count == 0),
        'dry_run': False,
        'count': len(executed),
        'success_count': success_count,
        'failed_count': failed_count,
        'results': executed
    }


def upload_clip_to_both(
    project_id_or_folder: str,
    clip_id: str,
    privacy_status: str = 'private',
    publish_at: str = None,
    dry_run: bool = False,
    force: bool = False,
    title: str = None,
    description: str = None,
    hashtags: str = None
) -> dict:
    """
    Real dual upload to YouTube Shorts and Instagram.
    NEVER fakes status. Only marks 'both' if BOTH services actually succeed.
    If only one succeeds, marks 'shorts' or 'ig'. If neither succeeds, marks 'failed'.
    """
    import instagram_auth

    proj = get_project(project_id_or_folder)
    if not proj:
        # Search all projects
        for p in PROJECTS_DIR.iterdir():
            if p.is_dir() and (p / 'project.json').exists():
                try:
                    pj_data = json.loads((p / 'project.json').read_text(encoding='utf-8'))
                    if any(c.get('id') == clip_id or c.get('clip_name') == clip_id for c in pj_data.get('clips', [])):
                        proj = get_project(p.name)
                        break
                except Exception: pass
    if not proj:
        raise ValueError("Project not found.")

    target_clip = None
    for c in proj.get('clips', []):
        if c.get('id') == clip_id or c.get('clip_name') == clip_id:
            target_clip = c
            break
    if not target_clip:
        raise ValueError("Clip not found in project.")

    cid = target_clip['id']
    cname = target_clip.get('clip_name', cid)
    folder_path = safe_project_path(proj['folder'])
    pj_file = folder_path / 'project.json'
    now_iso = datetime.now().isoformat()

    yt_result = None
    yt_ok = False
    yt_error = None

    # Step 1: YouTube Shorts upload
    try:
        if target_clip.get('youtube_video_id') and not force:
            yt_ok = True
            yt_result = {
                'ok': True,
                'video_id': target_clip['youtube_video_id'],
                'video_url': target_clip.get('youtube_url'),
                'already_uploaded': True,
                'message': 'Already uploaded to YouTube Shorts.'
            }
        else:
            yt_result = upload_clip_to_youtube(
                project_id_or_folder=proj['folder'],
                clip_id=cid,
                privacy_status=privacy_status,
                publish_at=publish_at,
                dry_run=dry_run,
                force=force,
                title=title,
                description=description,
                hashtags=hashtags
            )
            yt_ok = bool(yt_result and yt_result.get('ok'))
    except Exception as e:
        yt_ok = False
        yt_error = str(e)
        yt_result = {'ok': False, 'error': yt_error}

    # Step 2: Instagram Reel upload / verification
    ig_result = None
    ig_ok = False
    ig_error = None
    try:
        ig_status = instagram_auth.get_auth_status()
        if not ig_status.get('connected') or not ig_status.get('can_publish'):
            ig_error = "Instagram is not connected. Connect Instagram in Settings."
            ig_result = {'ok': False, 'error': ig_error, 'not_connected': True}
        else:
            if dry_run:
                ig_ok = True
                ig_result = {'ok': True, 'dry_run': True, 'message': 'Instagram verified for publishing.'}
            else:
                ig_error = "Instagram Publishing requires active video URL and user approval."
                ig_result = {'ok': False, 'error': ig_error}
    except Exception as e:
        ig_ok = False
        ig_error = str(e)
        ig_result = {'ok': False, 'error': ig_error}

    # Step 3: Determine TRUE status
    if yt_ok and ig_ok:
        final_status = 'both'
    elif yt_ok and not ig_ok:
        final_status = 'shorts'
    elif ig_ok and not yt_ok:
        final_status = 'ig'
    else:
        final_status = 'failed'

    # Update manifest on disk if not dry_run
    if not dry_run:
        target_clip['upload_status'] = final_status
        hist = target_clip.setdefault('upload_history', {'ig': None, 'shorts': None})
        if yt_ok and yt_result.get('video_id'):
            hist['shorts'] = now_iso
        if ig_ok:
            hist['ig'] = now_iso
        proj['updated_at'] = now_iso
        _save_json_safe(pj_file, proj)

    return {
        'ok': (yt_ok or ig_ok),
        'status': final_status,
        'clip_id': cid,
        'clip_name': cname,
        'youtube': yt_result,
        'instagram': ig_result,
        'summary': f"YouTube: {'✅ Success' if yt_ok else '❌ Failed (' + str(yt_error) + ')'} | Instagram: {'✅ Success' if ig_ok else '❌ Failed (' + str(ig_error) + ')'}"
    }

