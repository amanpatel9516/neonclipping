"""
Per-Clip Smart Social Media Metadata Generator for AP CLIP STUDIO.
Generates unique, content-driven, viral metadata (Title, Subtitle, IG Caption, Shorts Description, Hashtags, Hook)
tailored to the clip's transcript, mood, creator, and topic.
"""
import re
import hashlib
from pathlib import Path

# --- Content Category Hashtag Banks ---
HASHTAG_BANKS = {
    'standup_comedy': [
        "#standupcomedy", "#harshgujral", "#hindicomedy", "#indiancomedy", "#relatablejokes",
        "#comedyreels", "#standupshow", "#desijokes", "#funnyreels", "#laughter",
        "#jokesfordays", "#indianstandup", "#crowdwork", "#reelsindia", "#apgtagaming", "#apclipstudio", "#amanpatel"
    ],
    'roast_reaction': [
        "#carryminati", "#carryislive", "#roast", "#reaction", "#funnyreaction",
        "#hindimemes", "#desimemes", "#unfiltered", "#creatorclips", "#streamerhighlights",
        "#viralreels", "#trendingmemes", "#bakchodi", "#shorts", "#apgtagaming", "#apclipstudio", "#amanpatel"
    ],
    'gaming': [
        "#gaming", "#gta6", "#gtav", "#gamingclips", "#gameplay",
        "#pcgaming", "#streamer", "#twitchclips", "#clutch", "#gamingcommunity",
        "#stunt", "#gamer", "#viralgaming", "#shorts", "#apgtagaming", "#apclipstudio", "#amanpatel"
    ],
    'podcast_talk': [
        "#podcast", "#lifelessons", "#storytime", "#conversation", "#relatable",
        "#mindset", "#growth", "#indianpodcast", "#deepthoughts", "#inspiration",
        "#interview", "#shorts", "#reels", "#apgtagaming", "#apclipstudio", "#amanpatel"
    ],
    'general_viral': [
        "#viralreels", "#trending", "#foryou", "#fyp", "#explore",
        "#dailymoments", "#unreal", "#mustwatch", "#epic", "#shorts",
        "#reelsindia", "#apgtagaming", "#apclipstudio", "#amanpatel"
    ]
}

def get_active_youtube_handle() -> str:
    """Return verified connected YouTube handle or default to @APGTAGaming."""
    try:
        import youtube_integration
        return youtube_integration.get_channel_handle()
    except Exception:
        return "@APGTAGaming"

def clean_hinglish_text(text: str) -> str:
    """Fix corrupted Hindi/Hinglish text, remove STT artifacts, and normalize punctuation."""
    if not text:
        return ""
    # Remove timestamp markers or frame IDs
    t = re.sub(r'\[\d+[:.]\d+\]', '', str(text))
    t = re.sub(r'^\d+[\s._-]+', '', t)
    # Fix broken Unicode surrogate or junk sequences
    t = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', t)
    # Normalize multiple punctuation
    t = re.sub(r'\?{2,}', '?', t)
    t = re.sub(r'!{2,}', '!', t)
    t = re.sub(r'\.{3,}', '...', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

def clean_transcript(words):
    """Convert word list or string into clean readable transcript text."""
    if not words:
        return ""
    if isinstance(words, str):
        return clean_hinglish_text(words)
    if isinstance(words, list):
        clean_words = []
        for w in words:
            if isinstance(w, dict) and 'text' in w:
                t = str(w['text']).strip()
                if t: clean_words.append(t)
            elif isinstance(w, str):
                t = w.strip()
                if t: clean_words.append(t)
        return clean_hinglish_text(" ".join(clean_words))
    return ""

def detect_category(source_title="", source_url="", project_name="", transcript=""):
    """Accurately detect the content category from metadata and transcript."""
    text = f"{source_title} {project_name} {source_url} {transcript}".lower()
    
    # Standup / Comedy check
    if any(k in text for k in ['harsh gujral', 'zakir', 'standup', 'stand-up', 'comedy special', 'crowd work', 'bassai', 'samay', 'joke', 'girlfriend', 'boyfriend', 'shaadi', 'rishta', 'desi boyfriend']):
        return 'standup_comedy'
    
    # CarryMinati / Roast check
    if any(k in text for k in ['carryminati', 'carryislive', 'ajey nagar', 'roast', 'reaction', 'bakchodi', 'unfiltered']):
        return 'roast_reaction'
    
    # Gaming check
    if any(k in text for k in ['gta', 'gta5', 'gta6', 'gaming', 'gameplay', 'clutch', 'minecraft', 'valorant', 'bgmi', 'pubg', 'kill', 'stunt', 'drift', 'mission']):
        return 'gaming'
    
    # Podcast check
    if any(k in text for k in ['podcast', 'interview', 'beerbiceps', 'ranveer', 'talk show', 'conversation', 'episode']):
        return 'podcast_talk'
    
    return 'general_viral'

def generate_clip_metadata(
    clip_number: int = 1,
    clip_name: str = "",
    words=None,
    features: dict = None,
    source_title: str = "",
    source_url: str = "",
    project_name: str = "",
    existing_hook: str = "",
    clip_id: str = "",
    seed_salt: int = 0
) -> dict:
    """
    Generates rich, intelligent, non-generic metadata per clip.
    Supports dynamic variation via seed_salt for instant fresh regenerations.
    """
    features = features or {}
    transcript = clean_transcript(words)
    category = detect_category(source_title, source_url, project_name, transcript)
    
    # Create deterministic or salted seed
    seed_str = f"{clip_id}_{clip_number}_{project_name}_{transcript[:30]}_{seed_salt}"
    seed_num = int(hashlib.md5(seed_str.encode('utf-8')).hexdigest()[:6], 16)

    # 1. Extract punchy transcript snippet or dialogue
    transcript_snippet = ""
    if transcript:
        sentences = [s.strip() for s in re.split(r'[.!?,\n]+', transcript) if len(s.strip()) > 8]
        if sentences:
            transcript_snippet = sentences[seed_num % len(sentences)]
            transcript_snippet = transcript_snippet[:90]

    # 2. Generate short Subtitle (Topic / Punchline summary)
    subtitles_pool = {
        'standup_comedy': [
            "Relatable Marriage Joke 😂", "When Relatives Give Free Advice 💀", "Desi Dating Struggles 😭",
            "Awkward Family Moments 🤣", "Harsh Gujral Crowd Roasting 🔥", "Unfiltered Truth About Shaadi 💍",
            "Every Middle Class House Ever 🏠", "Desi Parents Logic Explained 🤯"
        ],
        'roast_reaction': [
            "CarryMinati Lost His Mind Here 💀", "Unfiltered Roast Reaction 🔥", "Peak Rage Moment 😡😂",
            "When The Stream Gets Out Of Hand 🚀", "Instant Regret On Live Stream 😭", "Hilarious Streamer Commentary 🎮",
            "Pure Hype & Chaos ⚡", "Nobody Expected Him To Say That 🤯"
        ],
        'gaming': [
            "Insane Police Evasion In GTA 🚓", "Top 1% Clutch In GTA History 🔥", "Impossible Stunt Landing 🚁",
            "When The NPC Breaks Physics 💀", "High Speed Getaway Stunt 🏎️", "Pure Gameplay Perfection ⚡",
            "Wait For The Exact Moment It Fails 😂", "Unreal Reflexes In Action 🎯"
        ],
        'podcast_talk': [
            "Brutally Honest Reality Check 💡", "The Hardest Lesson You Learn 🧠", "Truth Nobody Wants To Hear 🎯",
            "Life Advice That Actually Works 🔑", "Deep Conversation Insight 🎙️", "Why Most People Fail ⚡"
        ],
        'general_viral': [
            "Wait For The Plot Twist 😱", "Did This Really Just Happen?! 🤯", "You Have To See This To Believe It 👀",
            "Pure Viral Gold ✨", "Top Tier Moment Right Here 🔥", "Unbelievable Scene Unfolds ⚡"
        ]
    }
    
    cat_subs = subtitles_pool.get(category, subtitles_pool['general_viral'])
    if transcript_snippet and len(transcript_snippet) < 45 and not transcript_snippet.lower().startswith('activity'):
        smart_subtitle = transcript_snippet.title()
    else:
        smart_subtitle = cat_subs[(seed_num + clip_number) % len(cat_subs)]

    # 3. Generate YouTube Shorts Title
    title_templates = {
        'standup_comedy': [
            f"Harsh Gujral: {smart_subtitle.replace('😂','').strip()} 😂 #shorts",
            f"When She Said THIS To Me 💀 #shorts",
            f"Most Relatable Desi Marriage Joke! 😭 #shorts",
            f"Harsh Gujral Destroyed The Front Row! 🤣 #shorts",
            f"Desi Parents Are Built Different 😂 #shorts",
            f"Nobody Expected This Punchline! 💀 #shorts"
        ],
        'roast_reaction': [
            f"CarryMinati Could NOT Control Himself 💀 #shorts",
            f"When The Rage Mode Takes Over 🔥 #shorts",
            f"Carry's Reaction Is Pure Gold 😂 #shorts",
            f"He Really Said That On Live Stream?! 😱 #shorts",
            f"CarryMinati Instant Regret Moment 😭 #shorts",
            f"Top 1% Funniest Carry Reaction! ⚡ #shorts"
        ],
        'gaming': [
            f"How Did I Survive This Police Chase?! 🚓 #shorts",
            f"The Most Insane Stunt In GTA History! 🔥 #shorts",
            f"Only 1 In 10,000 Players Can Do This! 🎯 #shorts",
            f"Wait For The Drop... 😱 #shorts",
            f"Instant Karma In GTA Gameplay 😂 #shorts",
            f"Top 1% Clutch Evasion! 🏎️ #shorts"
        ],
        'podcast_talk': [
            f"The Truth About Why People Give Up 💡 #shorts",
            f"This Reality Check Hit Hard... 🧠 #shorts",
            f"Listen Carefully To What He Says 🎯 #shorts",
            f"Life Advice That Changes Everything 🔑 #shorts"
        ],
        'general_viral': [
            f"Wait Until You See What Happens! 😱 #shorts",
            f"Did Anyone Else Catch That?! 🤯 #shorts",
            f"This Was Totally Unexpected! 👀 #shorts",
            f"Instant Regret In 4K! 💀 #shorts"
        ]
    }
    
    cat_titles = title_templates.get(category, title_templates['general_viral'])
    yt_title = cat_titles[(seed_num + clip_number * 3) % len(cat_titles)]

    # 4. Generate Instagram Viral Caption
    cta_questions = {
        'standup_comedy': [
            "💬 Have you ever experienced this in real life? Tell me in the comments! 👇",
            "💬 Tag that one friend who acts exactly like this 😂",
            "💬 Would you agree with this or nah? Drop your thoughts below! 👇",
            "💬 Tag someone who needs to hear this right now! 🤣"
        ],
        'roast_reaction': [
            "💬 What would your reaction be in this situation?! Tell me below! 👇",
            "💬 Tag that gamer buddy who rages just like Carry 😂",
            "💬 Rate this reaction from 1 to 10 in the comments! 🔥",
            "💬 Drop a 💀 if this made you laugh out loud!"
        ],
        'gaming': [
            "💬 Rate this escape from 1 to 10 in the comments! 👇",
            "💬 Could you pull off this stunt or would you crash instantly? 😂",
            "💬 Tag your GTA squad who always messes up the heist! 🏎️",
            "💬 What's your craziest escape ever? Tell me below! 👇"
        ],
        'podcast_talk': [
            "💬 Does this change how you look at things? Drop your thoughts below! 👇",
            "💬 Tag someone who needs to see this today! 💡",
            "💬 What is your biggest takeaway from this? 👇"
        ],
        'general_viral': [
            "💬 What would you have done here? Tell me in the comments! 👇",
            "💬 Tag a friend who needs to see this right now! 👀",
            "💬 Rate this moment 1-100 below! 👇"
        ]
    }
    
    cta = cta_questions.get(category, cta_questions['general_viral'])[(seed_num + clip_number) % len(cta_questions.get(category, ['']))]
    quote_line = f'"{transcript_snippet}"' if transcript_snippet else f"{smart_subtitle}"

    ig_caption = f"""{yt_title.replace(' #shorts','')} 😱

{quote_line}

{cta}

📌 Save this reel so you don't lose it!
🚀 Follow @aman_patel7722 for more daily creator clips!
⚡ Powered by AP CLIP STUDIO"""

    # 5. YouTube Shorts Caption / Description
    yt_handle = get_active_youtube_handle()
    yt_cta_map = {
        'gaming': "🎮 Drop a like if you loved this gameplay! Which mission should we do next? 👇",
        'roast_reaction': "🔥 What was your favorite moment here? Drop your thoughts in the comments! 👇",
        'standup_comedy': "😂 Tag someone who relates to this! Drop a like if this made you laugh! 👇",
        'podcast_talk': "💡 Did this perspective hit hard? Drop your thoughts below! 👇",
        'general_viral': "Can we hit 500 likes on this?! Drop a comment with your thoughts! 👇"
    }
    yt_cta = yt_cta_map.get(category, yt_cta_map['general_viral'])

    yt_caption = f"""{yt_title}

{quote_line}

{yt_cta}
🔔 Subscribe to {yt_handle} for daily clips & highlights!
⚡ Created with AP CLIP STUDIO"""

    # 6. Distinct Hashtags
    all_tags = HASHTAG_BANKS.get(category, HASHTAG_BANKS['general_viral'])
    offset = (clip_number * 3) % len(all_tags)
    selected_tags = all_tags[offset:] + all_tags[:offset]
    hashtags = " ".join(selected_tags[:14])

    return {
        "title": yt_title,
        "subtitle": smart_subtitle,
        "instagram_caption": ig_caption.strip(),
        "youtube_caption": yt_caption.strip(),
        "youtube_title": yt_title,
        "hashtags": hashtags,
        "hook": transcript_snippet or smart_subtitle,
        "summary": smart_subtitle,
        "category": category
    }

def generate_social_metadata(title, hook, features, job_id, output_dir, words=None, source_title="", source_url="", project_name="", clip_number=1, clip_name=""):
    """
    Saves all per-clip metadata files to disk and returns metadata dict.
    Preserves backward compatibility with existing callers.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    
    meta = generate_clip_metadata(
        clip_number=clip_number,
        clip_name=clip_name or f"Clip_{clip_number:02d}",
        words=words,
        features=features,
        source_title=source_title or title,
        source_url=source_url,
        project_name=project_name,
        existing_hook=hook,
        clip_id=job_id
    )

    (out / "title.txt").write_text(meta['title'], encoding="utf-8")
    (out / "instagram_caption.txt").write_text(meta['instagram_caption'], encoding="utf-8")
    (out / "youtube_caption.txt").write_text(meta['youtube_caption'], encoding="utf-8")
    (out / "youtube_title.txt").write_text(meta['title'], encoding="utf-8")
    (out / "youtube_description.txt").write_text(meta['youtube_caption'], encoding="utf-8")
    (out / "hashtags.txt").write_text(meta['hashtags'], encoding="utf-8")
    (out / "summary.txt").write_text(meta['subtitle'], encoding="utf-8")

    meta['folder'] = str(out)
    return meta
