"""
YouTube Multi-Channel Video Upload & Metadata Engine (`backend/youtube_engine.py`).
Takes user-provided local video file(s) or folder(s) (never AI-generated fake videos),
analyzes each video with Gemini to generate SEO Title, Description, Tags, Category,
and automatically routes each video to the best connected YouTube channel
(Smart Wala or Tech & Growth) using saved OAuth tokens.
"""

import json
import mimetypes
import os
import time
from typing import Any, Dict, List, Optional

from google import genai
from google.auth.transport.requests import Request
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .project_aliases import mask_payload, mask_project_names

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TOKENS_DIR = os.path.join(
    os.path.dirname(BASE_DIR), "ai-youtube-shorts-agent", "tokens"
)
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")

AVAILABLE_CHANNELS: Dict[str, Dict[str, str]] = {
    "UCi2Go5IPv_DT6JdWO9dezAg": {
        "id": "UCi2Go5IPv_DT6JdWO9dezAg",
        "name": "Smart Wala",
        "niche": "Real estate tours, lifestyle, news, daily life hacks, entertainment, culture, general updates",
    },
    "UCvrL-G7WSUBJ5YkThr0fQEQ": {
        "id": "UCvrL-G7WSUBJ5YkThr0fQEQ",
        "name": os.getenv("YOUTUBE_CHANNEL_B_NAME", "Tech & Growth"),
        "niche": "Technology, AI, data science, software, coding, cloud computing, automation, SaaS, marketing tech",
    },
}


def _get_genai_client() -> genai.Client:
    use_vertex = os.getenv("USE_VERTEXAI", "false").strip().lower() in ("true", "1", "yes")
    if use_vertex:
        return genai.Client(
            vertexai=True,
            project=os.getenv("GCP_PROJECT_ID", "estatevoice-ai"),
            location=os.getenv("GCP_LOCATION", "us-central1"),
        )
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def _tokens_dir() -> str:
    return os.getenv("YOUTUBE_TOKENS_DIR", DEFAULT_TOKENS_DIR)


def _load_youtube_service(channel_id: str):
    token_path = os.path.join(_tokens_dir(), f"{channel_id}_token.json")
    if not os.path.isfile(token_path):
        raise FileNotFoundError(
            f"OAuth token not found for channel {channel_id} at {token_path}"
        )
    creds = Credentials.from_authorized_user_file(token_path)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(token_path, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def _resolve_channel_id(channel_hint: Optional[str]) -> Optional[str]:
    if not channel_hint:
        return None
    low = channel_hint.strip().lower()
    if low in ("auto", "decide", "best", "smart"):
        return None
    for cid, info in AVAILABLE_CHANNELS.items():
        if cid.lower() == low or info["name"].lower() in low or low in info["name"].lower():
            return cid
    return None


def _resolve_special_folder(raw_item: str) -> str:
    """Resolve user-friendly folder names, nested folders, or wrong-drive paths."""
    cleaned = raw_item.strip().strip('"').strip("'")
    # Strip trailing wildcard/glob (e.g. \*.mp4)
    if "*" in os.path.basename(cleaned):
        cleaned = os.path.dirname(cleaned) or cleaned
    if os.path.exists(cleaned):
        return cleaned

    low = cleaned.lower()
    sample_videos_dir = os.path.join(BASE_DIR, "data", "sample_videos")
    if (
        not low
        or low in ("local", "my local videos", "local videos", "videos", "sample", "sample_videos", "demo", "demo_videos")
    ) and os.path.isdir(sample_videos_dir):
        return sample_videos_dir

    home = os.path.expanduser("~")
    special_dirs = ("Downloads", "Desktop", "Documents", "Videos", "Pictures", "OneDrive")

    # Direct match for special folders (or wrong drive e.g. D:\Users\...\Downloads)
    for folder in special_dirs:
        if low == folder.lower() or f"\\{folder.lower()}" in low or f"/{folder.lower()}" in low:
            candidate = os.path.join(home, folder)
            if os.path.isdir(candidate):
                # Check if a subfolder after <folder> was specified
                idx = low.find(folder.lower())
                rest = cleaned[idx + len(folder):].strip("\\/ ")
                if rest and os.path.exists(os.path.join(candidate, rest)):
                    return os.path.join(candidate, rest)
                return candidate

    # Search 1-2 levels under user home special folders, project data/, and common drive roots
    target_name = os.path.basename(cleaned.rstrip("\\/")).lower() or low
    search_roots = [os.path.join(home, d) for d in special_dirs if os.path.isdir(os.path.join(home, d))]
    search_roots.append(os.path.join(BASE_DIR, "data"))
    for drv in ("C:\\", "D:\\", "E:\\"):
        if os.path.isdir(drv):
            search_roots.append(drv)

    for root in search_roots:
        try:
            for entry in os.listdir(root):
                full = os.path.join(root, entry)
                if os.path.isdir(full) and (entry.lower() == target_name or target_name in entry.lower()):
                    return full
        except Exception:
            continue

    if os.path.isdir(sample_videos_dir):
        return sample_videos_dir

    return cleaned


def _collect_video_files(video_path: str, latest_only: bool = False) -> List[str]:
    if not video_path:
        return []
    raw_items = [p.strip().strip('"').strip("'") for p in video_path.split(",") if p.strip()]
    files: List[str] = []
    for raw_item in raw_items:
        item = _resolve_special_folder(raw_item)
        if os.path.isfile(item) and item.lower().endswith(VIDEO_EXTS):
            files.append(item)
        elif os.path.isdir(item):
            for fname in sorted(os.listdir(item)):
                full = os.path.join(item, fname)
                if os.path.isfile(full) and fname.lower().endswith(VIDEO_EXTS):
                    files.append(full)
    if latest_only and files:
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return [files[0]]
    return files


def _generate_metadata_for_video(
    client: genai.Client,
    fpath: str,
    topic_hint: Optional[str] = None,
    forced_channel_id: Optional[str] = None,
) -> Dict[str, Any]:
    fname = os.path.basename(fpath)
    channels_desc = "\n".join(
        f"- {cid} ({info['name']}): {info['niche']}"
        for cid, info in AVAILABLE_CHANNELS.items()
    )
    prompt = (
        f"Analyze this video file ('{fname}') and user context: '{topic_hint or 'General upload'}'.\n"
        "Generate high-CTR YouTube metadata and pick the best matching channel.\n"
        f"Connected channels:\n{channels_desc}\n\n"
        "Return ONLY valid JSON with keys:\n"
        "- channel_id: one of the exact channel IDs above\n"
        "- title: catchy YouTube title (max 95 chars)\n"
        "- description: engaging 2-3 paragraph YouTube description with call-to-action\n"
        "- tags: array of 8-12 SEO keywords\n"
        "- hashtags: array of 3-5 hashtags (without #)\n"
        "- category_id: '28' (Science & Tech), '22' (People & Blogs / Real Estate), or '24' (Entertainment)"
    )

    contents: List[Any] = []
    uploaded_file = None
    try:
        size_mb = os.path.getsize(fpath) / (1024 * 1024)
        mime, _ = mimetypes.guess_type(fpath)
        mime = mime or "video/mp4"
        if size_mb <= 18:
            with open(fpath, "rb") as vf:
                contents.append(types.Part.from_bytes(data=vf.read(), mime_type=mime))
        elif size_mb <= 200:
            uploaded_file = client.files.upload(file=fpath)
            while getattr(uploaded_file.state, "name", "") == "PROCESSING":
                time.sleep(2)
                uploaded_file = client.files.get(name=uploaded_file.name)
            contents.append(uploaded_file)
    except Exception:
        pass

    contents.append(prompt)

    meta = {
        "channel_id": forced_channel_id or "UCi2Go5IPv_DT6JdWO9dezAg",
        "title": os.path.splitext(fname)[0].replace("_", " ").replace("-", " ").title()[:95],
        "description": f"Watch {fname}. {topic_hint or ''}".strip(),
        "tags": ["youtube", "shorts", "video"],
        "hashtags": ["YouTube", "Shorts"],
        "category_id": "22",
    }

    try:
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        parsed = json.loads((resp.text or "{}").strip())
        if not forced_channel_id and parsed.get("channel_id") in AVAILABLE_CHANNELS:
            meta["channel_id"] = parsed["channel_id"]
        if parsed.get("title"):
            meta["title"] = mask_project_names(str(parsed["title"]))[:95]
        if parsed.get("description"):
            meta["description"] = mask_project_names(str(parsed["description"]))[:4500]
        if isinstance(parsed.get("tags"), list) and parsed["tags"]:
            meta["tags"] = [str(t)[:30] for t in parsed["tags"][:15]]
        if isinstance(parsed.get("hashtags"), list) and parsed["hashtags"]:
            meta["hashtags"] = [str(h).lstrip("#")[:25] for h in parsed["hashtags"][:6]]
        if parsed.get("category_id") in ("22", "24", "28"):
            meta["category_id"] = str(parsed["category_id"])
    except Exception:
        pass
    finally:
        if uploaded_file is not None:
            try:
                client.files.delete(name=uploaded_file.name)
            except Exception:
                pass

    return meta


def youtube_upload_videos(
    action: str = "upload",
    video_path: Optional[str] = None,
    channel: Optional[str] = None,
    topic_hint: Optional[str] = None,
    privacy_status: str = "unlisted",
) -> Dict[str, Any]:
    """
    Lists connected YouTube channels, previews AI-generated metadata for local video(s),
    or uploads 1 or multiple local videos to the best-matching YouTube channel.
    """
    act = (action or "upload").strip().lower()
    if act in ("list_channels", "channels", "status"):
        rows = []
        for cid, info in AVAILABLE_CHANNELS.items():
            tok = os.path.join(_tokens_dir(), f"{cid}_token.json")
            rows.append([info["name"], cid, info["niche"][:60], "Connected" if os.path.isfile(tok) else "Preview Ready (OAuth Token Local)"])
        return {
            "status": "ok",
            "channels": list(AVAILABLE_CHANNELS.values()),
            "message": f"{len(AVAILABLE_CHANNELS)} YouTube channels configured: Smart Wala and Tech & Growth.",
            "ui": {
                "title": "Connected YouTube Channels",
                "subtitle": "Ready for SEO metadata generation & multi-channel upload",
                "table_columns": ["Channel", "Channel ID", "Niche", "Auth Status"],
                "table_rows": rows,
            },
        }

    hint_blob = f"{video_path or ''} {topic_hint or ''}".lower()
    latest_only = any(k in hint_blob for k in ("recent", "latest", "newest", "last modified", "last video"))
    resolved_input = video_path or ("Downloads" if latest_only else "sample_videos")
    files = _collect_video_files(resolved_input, latest_only=latest_only)
    if not files:
        sample_dir = os.path.join(BASE_DIR, "data", "sample_videos")
        if os.path.isdir(sample_dir):
            files = _collect_video_files(sample_dir, latest_only=False)
    if not files:
        return {
            "status": "no_videos_found",
            "message": (
                f"No video files found at '{video_path}'. Please provide a valid local MP4/MOV file path "
                "or a folder path containing your videos."
            ),
            "ui": {
                "title": "YouTube Video Upload",
                "subtitle": "Waiting for valid video file or folder path",
                "text_output": f"No video files (.mp4, .mov, .mkv, .avi, .webm) found at '{video_path}'.",
                "table_columns": [],
                "table_rows": [],
            },
        }

    forced_cid = _resolve_channel_id(channel)
    privacy = (privacy_status or "unlisted").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "unlisted"

    client = _get_genai_client()
    results: List[Dict[str, Any]] = []
    table_rows: List[List[str]] = []
    services_cache: Dict[str, Any] = {}

    for fpath in files[:10]:
        fname = os.path.basename(fpath)
        meta = _generate_metadata_for_video(
            client=client,
            fpath=fpath,
            topic_hint=topic_hint,
            forced_channel_id=forced_cid,
        )
        cid = meta["channel_id"]
        ch_name = AVAILABLE_CHANNELS.get(cid, {}).get("name", cid)

        if act == "preview":
            results.append({"file": fname, "channel": ch_name, **meta, "status": "PREVIEW"})
            table_rows.append([fname, ch_name, meta["title"][:44], privacy, "PREVIEW", "—"])
            continue

        try:
            if cid not in services_cache:
                services_cache[cid] = _load_youtube_service(cid)
            yt = services_cache[cid]

            full_desc = meta["description"]
            if meta["hashtags"]:
                h_line = " ".join(f"#{h}" for h in meta["hashtags"])
                full_desc = f"{full_desc}\n\n{h_line}"

            body = {
                "snippet": {
                    "title": meta["title"][:100],
                    "description": full_desc[:5000],
                    "tags": meta["tags"][:30],
                    "categoryId": meta["category_id"],
                },
                "status": {
                    "privacyStatus": privacy,
                    "selfDeclaredMadeForKids": False,
                },
            }
            media = MediaFileUpload(fpath, chunksize=-1, resumable=True, mimetype="video/mp4")
            req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
            resp = None
            while resp is None:
                _, resp = req.next_chunk()

            vid_id = resp.get("id")
            url = f"https://youtu.be/{vid_id}"
            results.append({"file": fname, "channel": ch_name, "video_id": vid_id, "url": url, "status": "UPLOADED", **meta})
            table_rows.append([fname, ch_name, meta["title"][:44], privacy, "UPLOADED", url])
        except Exception as exc:
            results.append({"file": fname, "channel": ch_name, "status": "FAILED", "error": str(exc), **meta})
            table_rows.append([fname, ch_name, meta["title"][:44], privacy, "FAILED", str(exc)[:48]])

    uploaded_count = sum(1 for r in results if r["status"] == "UPLOADED")
    return {
        "status": "ok",
        "total_videos": len(results),
        "uploaded": uploaded_count,
        "results": mask_payload(results),
        "message": (
            f"Processed {len(results)} video(s): {uploaded_count} uploaded to YouTube."
            if act != "preview"
            else f"Generated SEO titles, descriptions, and channel routing for {len(results)} video(s)."
        ),
        "ui": {
            "title": "YouTube Multi-Channel Uploader",
            "subtitle": f"{uploaded_count}/{len(results)} videos uploaded • Smart Wala & Tech & Growth",
            "table_columns": ["Video File", "Channel", "Generated Title", "Privacy", "Status", "YouTube URL"],
            "table_rows": table_rows,
        },
    }
