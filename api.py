import os
import asyncio
import uuid

# Add FFmpeg to PATH for Windows
ffmpeg_path = r"C:\ffmpeg\bin"
if ffmpeg_path not in os.environ["PATH"]:
    os.environ["PATH"] += os.pathsep + ffmpeg_path
from fastapi import FastAPI, HTTPException, Request, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from yt_dlp import YoutubeDL
from typing import Optional, List

app = FastAPI(title="Video Downloader API")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    print(f"DEBUG: Request: {request.method} {request.url}")
    response = await call_next(request)
    return response

DOWNLOAD_PATH = os.path.join(os.path.expanduser("~"), "Downloads")
if not os.path.exists(DOWNLOAD_PATH):
    os.makedirs(DOWNLOAD_PATH)

app.mount("/f", StaticFiles(directory=DOWNLOAD_PATH), name="downloads")

# Global task storage
tasks = {}

import re

def clean_ansi(text):
    if not text: return ""
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    return ansi_escape.sub('', text)

def progress_hook(d, task_id):
    if d['status'] == 'downloading':
        # Try to get percentage from string first (washing ANSI)
        p_str = clean_ansi(d.get('_percent_str', '0%')).replace('%', '').strip()
        
        try:
            percentage = float(p_str)
        except:
            # Fallback to byte calculation
            total = d.get('total_bytes') or d.get('total_bytes_estimate')
            downloaded = d.get('downloaded_bytes', 0)
            if total:
                percentage = (downloaded / total) * 100
            else:
                percentage = 0
            
        tasks[task_id] = {
            "status": "downloading",
            "progress": round(percentage, 1),
            "eta": clean_ansi(d.get('_eta_str', 'Starting...')),
            "speed": clean_ansi(d.get('_speed_str', 'Calculating...'))
        }
    elif d['status'] == 'finished':
        # Ensure we don't overwrite if already success
        if tasks.get(task_id, {}).get('status') != 'success':
            tasks[task_id]["status"] = "processing"
            tasks[task_id]["progress"] = 100

class AnalyzeRequest(BaseModel):
    url: str

class DownloadRequest(BaseModel):
    url: Optional[str] = None
    quality: Optional[str] = "best"
    platform: Optional[str] = None
    playlist: Optional[bool] = False

def detect_platform(url: str):
    if "youtube.com" in url or "youtu.be" in url:
        return "YouTube"
    elif "instagram.com" in url:
        return "Instagram"
    elif "tiktok.com" in url:
        return "TikTok"
    elif "facebook.com" in url or "fb.watch" in url:
        return "Facebook"
    elif "twitter.com" in url or "x.com" in url:
        return "Twitter / X"
    elif "reddit.com" in url:
        return "Reddit"
    elif "pinterest.com" in url or "pin.it" in url:
        return "Pinterest"
    elif "snapchat.com" in url:
        return "Snapchat"
    elif "twitch.tv" in url:
        return "Twitch"
    else:
        return "Unknown platform"

@app.get("/health")
async def health_check():
    return {"status": "ok", "message": "Backend version 3.0 (PROGRESS SUPPORTED)"}

@app.get("/status/{task_id}")
async def get_status(task_id: str):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    return tasks[task_id]


@app.post("/analyze")
async def analyze_video(request: AnalyzeRequest):
    try:
        # Improved headers and opts for social platforms (especially Instagram)
        ydl_opts = {
            'quiet': True, 
            'no_warnings': True,
            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
            "js_runtimes": {"node": {}},
            "extractor_args": {
                "youtube": {
                    "player_client": ["android", "ios", "web"],
                },
                "instagram": {
                    "player_client": ["android"]
                }
            },
            "headers": {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
                "X-Ig-App-Id": "1217981644879628", # More standard Instagram App ID
                "Referer": "https://www.instagram.com/",
                "Origin": "https://www.instagram.com",
            },
        }
        
        with YoutubeDL(ydl_opts) as ydl:
            print(f"DEBUG: Analyzing URL: {request.url}")
            info = ydl.extract_info(request.url, download=False)
            
            platform = detect_platform(request.url)
            title = info.get('title', 'Unknown Title')
            thumbnail = info.get('thumbnail', '')
            duration = info.get('duration', 0)
            
            # Simple quality list for the UI
            qualities = [
                {"id": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "label": "Best Available"},
                {"id": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/b", "label": "1080p"},
                {"id": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b", "label": "720p"},
                {"id": "bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480][ext=mp4]/b", "label": "480p"},
                {"id": "ba[ext=m4a]/ba/b", "label": "Audio Only (MP3)"}
            ]
            
            return {
                "platform": platform,
                "title": title,
                "thumbnail": thumbnail,
                "duration": duration,
                "qualities": qualities
            }
    except Exception as e:
        print(f"ERROR: Analysis failed: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/download")
async def download_video(payload: DownloadRequest, request: Request):
    task_id = str(uuid.uuid4())
    
    url = payload.url
    download_quality = payload.quality or "best"
    
    base_url = str(request.base_url)
    if base_url.endswith("/"): base_url = base_url[:-1]
    
    if not url:
        raise HTTPException(status_code=400, detail="url field is required")
    
    tasks[task_id] = {"status": "starting", "progress": 0}

    ydl_opts = {
        "outtmpl": os.path.join(DOWNLOAD_PATH, "%(title)s.%(ext)s"),
        "format": download_quality,
        "merge_output_format": "mp4",
        "progress_hooks": [lambda d: progress_hook(d, task_id)],
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
        "referer": "https://www.google.com/",
        "socket_timeout": 30,
        "retries": 10,
        "nocheckcertificate": True,
        "force_ipv4": True,
        "js_runtimes": {"node": {}},
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "ios", "web"],
            },
            "instagram": {
                "player_client": ["android"]
            }
        },
        "headers": {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
            "X-Ig-App-Id": "1217981644879628",
            "Referer": "https://www.instagram.com/",
            "Origin": "https://www.instagram.com",
        },
    }

    if "audio" in download_quality:
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]

    async def run_download():
        try:
            loop = asyncio.get_event_loop()
            def do_work():
                with YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    return info.get('title', 'Video')
            
            title = await loop.run_in_executor(None, do_work)
            
            # Since we don't know the exact filename easily without extra steps, 
            # we'll look for the most recently created file in DOWNLOAD_PATH that starts with the title
            # and use that as the filename for the static link.
            import glob
            files = glob.glob(os.path.join(DOWNLOAD_PATH, "*"))
            files.sort(key=os.path.getmtime, reverse=True)
            
            filename = os.path.basename(files[0]) if files else f"{title}.mp4"
            
            import urllib.parse
            encoded_filename = urllib.parse.quote(filename)
            
            download_url = f"{base_url}/f/{encoded_filename}"

            tasks[task_id] = {
                "status": "success",
                "progress": 100,
                "title": title,
                "download_url": download_url
            }
        except Exception as e:
            tasks[task_id] = {"status": "error", "detail": str(e)}

    # Start in background
    asyncio.create_task(run_download())
    
    return {"task_id": task_id}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
