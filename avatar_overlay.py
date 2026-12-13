"""Avatar and Mascot overlay management for AP CLIP STUDIO."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"
AVATARS_DIR = ASSETS_DIR / "avatars"
MASCOT_DIR = ASSETS_DIR / "mascot"
CONFIG_FILE = DATA_DIR / "avatar_config.json"
CREATOR_PHOTO = ASSETS_DIR / "creator.jpg"

AVATARS_DIR.mkdir(parents=True, exist_ok=True)
MASCOT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_CONFIG = {
    "zoom": 1.0,
    "pan_x": 0,
    "pan_y": 0,
    "auto_center_x": 508,
    "auto_center_y": 335,
    "base_radius": 360
}

EXPRESSION_THEMES = {
    'happy': {'glow': (255, 0, 127), 'inner': (255, 255, 255), 'label': 'HYPED'},
    'laugh': {'glow': (255, 187, 0), 'inner': (255, 240, 200), 'label': 'LOL'},
    'shocked': {'glow': (0, 240, 255), 'inner': (255, 255, 255), 'label': 'OMG'},
    'serious': {'glow': (138, 43, 226), 'inner': (220, 200, 255), 'label': 'PRO'},
    'intense': {'glow': (255, 59, 48), 'inner': (255, 255, 255), 'label': 'CLUTCH'}
}

def get_avatar_config():
    if CONFIG_FILE.exists():
        try:
            return {**DEFAULT_CONFIG, **json.loads(CONFIG_FILE.read_text(encoding='utf-8'))}
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()

def save_avatar_config(zoom=1.0, pan_x=0, pan_y=0):
    cfg = get_avatar_config()
    cfg['zoom'] = max(0.5, min(2.5, float(zoom)))
    cfg['pan_x'] = max(-150, min(150, int(pan_x)))
    cfg['pan_y'] = max(-150, min(150, int(pan_y)))
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
    regenerate_all_creator_avatars()
    return cfg

def render_avatar_badge(expression='happy', zoom=None, pan_x=None, pan_y=None, out_size=240):
    """
    Renders a centered, safe-fit circular avatar badge from creator.jpg
    with anti-aliased dual-ring border and zero facial cutoff.
    """
    cfg = get_avatar_config()
    z = float(zoom if zoom is not None else cfg.get('zoom', 1.0))
    px = int(pan_x if pan_x is not None else cfg.get('pan_x', 0))
    py = int(pan_y if pan_y is not None else cfg.get('pan_y', 0))

    if not CREATOR_PHOTO.exists():
        return Image.new('RGBA', (out_size, out_size), (0, 0, 0, 0))

    src_img = Image.open(CREATOR_PHOTO).convert('RGBA')
    sw, sh = src_img.size

    cx = cfg.get('auto_center_x', 508) + px
    cy = cfg.get('auto_center_y', 335) + py
    base_r = cfg.get('base_radius', 360)
    effective_r = max(180, min(sw // 2, int(base_r / max(0.4, z))))

    x1, y1 = cx - effective_r, cy - effective_r
    x2, y2 = cx + effective_r, cy + effective_r

    pad_left = max(0, -x1)
    pad_top = max(0, -y1)
    pad_right = max(0, x2 - sw)
    pad_bottom = max(0, y2 - sh)

    if pad_left or pad_top or pad_right or pad_bottom:
        padded = Image.new('RGBA', (sw + pad_left + pad_right, sh + pad_top + pad_bottom), (15, 10, 25, 255))
        padded.paste(src_img, (pad_left, pad_top))
        crop_box = (x1 + pad_left, y1 + pad_top, x2 + pad_left, y2 + pad_top)
        cropped = padded.crop(crop_box)
    else:
        cropped = src_img.crop((x1, y1, x2, y2))

    cropped = cropped.resize((out_size, out_size), Image.Resampling.LANCZOS)

    scale = 4
    high_res_size = out_size * scale
    mask = Image.new('L', (high_res_size, high_res_size), 0)
    dmask = ImageDraw.Draw(mask)
    margin = 12 * scale
    dmask.ellipse((margin, margin, high_res_size - margin, high_res_size - margin), fill=255)
    mask = mask.resize((out_size, out_size), Image.Resampling.LANCZOS)

    avatar = Image.new('RGBA', (out_size, out_size), (0, 0, 0, 0))
    avatar.paste(cropped, (0, 0), mask=mask)

    theme = EXPRESSION_THEMES.get(expression, EXPRESSION_THEMES['happy'])
    glow_col = theme['glow']
    inner_col = theme['inner']

    draw = ImageDraw.Draw(avatar)
    outer_m = 10
    draw.ellipse((outer_m, outer_m, out_size - outer_m, out_size - outer_m), outline=(*glow_col, 240), width=4)
    inner_m = outer_m + 2
    draw.ellipse((inner_m, inner_m, out_size - inner_m, out_size - inner_m), outline=(*inner_col, 200), width=2)

    return avatar

def regenerate_all_creator_avatars():
    """Regenerate all 5 creator expression badges based on saved config."""
    for expr in EXPRESSION_THEMES:
        badge = render_avatar_badge(expression=expr, out_size=240)
        badge.save(AVATARS_DIR / f"{expr}.png", "PNG")
    print("Regenerated all 5 creator avatars with safe-fit framing.")

def pick_overlay(requested='mascot_auto', features=None):
    """
    Returns path to PNG overlay based on user choice ('creator_*', 'mascot_*', 'auto', 'none').
    """
    if not requested or requested == 'none':
        return None, None
    
    features = features or {}
    shout = features.get('shout') or 0
    loud = features.get('loud') or 0
    motion = features.get('motion') or 0
    words = features.get('words') or 0

    # Mascot options
    if requested.startswith('mascot') or requested == 'auto':
        if requested == 'mascot_auto' or requested == 'auto':
            if shout > 0.6 or (loud > 0.6 and motion > 0.5):
                sub = 'shocked'
            elif motion > 0.65 or loud > 0.7:
                sub = 'hype'
            elif words > 0.55:
                sub = 'laugh'
            elif motion < 0.25 and loud < 0.25:
                sub = 'cool'
            else:
                sub = 'happy'
        else:
            sub = requested.replace('mascot_', '')

        p = MASCOT_DIR / f"mascot_{sub}.png"
        if not p.exists():
            p = MASCOT_DIR / "mascot_happy.png"
        if not p.exists():
            p = MASCOT_DIR / "mascot_base.png"
        return str(p) if p.exists() else None, f"mascot_{sub}"

    # Creator (Aman Patel) Avatar options
    if requested.startswith('creator'):
        if requested == 'creator_auto':
            if shout > 0.6 or (loud > 0.6 and motion > 0.5):
                sub = 'shocked'
            elif motion > 0.65 or loud > 0.7:
                sub = 'intense'
            elif words > 0.5:
                sub = 'laugh'
            elif motion < 0.3 and loud < 0.3:
                sub = 'serious'
            else:
                sub = 'happy'
        else:
            sub = requested.replace('creator_', '')

        p = AVATARS_DIR / f"{sub}.png"
        if not p.exists():
            regenerate_all_creator_avatars()
        if not p.exists():
            p = AVATARS_DIR / "happy.png"
        return str(p) if p.exists() else None, f"creator_{sub}"

    return None, None

if __name__ == '__main__':
    regenerate_all_creator_avatars()
