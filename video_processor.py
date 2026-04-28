import asyncio
import subprocess
import json
import os
import re
from pathlib import Path

DOWNLOADS_DIR = Path("./downloads")
SHORTS_DIR = Path("./shorts")
DOWNLOADS_DIR.mkdir(exist_ok=True)
SHORTS_DIR.mkdir(exist_ok=True)


async def download_video(youtube_url: str) -> tuple[str, dict]:
    """تحميل الفيديو بـ yt-dlp وإرجاع المسار والمعلومات"""
    
    # جلب معلومات الفيديو أول
    info_cmd = [
        "yt-dlp",
        "--dump-json",
        "--no-download",
        youtube_url
    ]
    proc = await asyncio.create_subprocess_exec(
        *info_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await proc.communicate()
    
    if proc.returncode != 0:
        raise Exception(f"فشل جلب معلومات الفيديو: {stderr.decode()}")
    
    video_info = json.loads(stdout.decode())
    video_id = video_info.get("id", "unknown")
    
    # تحميل الفيديو بأفضل جودة
    output_path = str(DOWNLOADS_DIR / f"{video_id}.mp4")
    download_cmd = [
        "yt-dlp",
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", output_path,
        "--no-playlist",
        youtube_url
    ]
    
    proc = await asyncio.create_subprocess_exec(
        *download_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    await proc.communicate()
    
    if not os.path.exists(output_path):
        raise Exception("فشل تحميل الفيديو — تأكد من yt-dlp و FFmpeg")
    
    return output_path, {
        "title": video_info.get("title", ""),
        "description": video_info.get("description", ""),
        "duration": video_info.get("duration", 0),
        "tags": video_info.get("tags", []),
        "chapters": video_info.get("chapters", []),
        "transcript": video_info.get("subtitles", {}),
        "id": video_id
    }


def time_to_seconds(t: str) -> float:
    """تحويل HH:MM:SS إلى ثواني"""
    parts = t.strip().split(":")
    parts = [float(p) for p in parts]
    if len(parts) == 3:
        return parts[0]*3600 + parts[1]*60 + parts[2]
    elif len(parts) == 2:
        return parts[0]*60 + parts[1]
    return parts[0]


async def cut_shorts(video_path: str, shorts_plan: list) -> list:
    """قص الشورتات بـ FFmpeg وتحويلها 9:16"""
    results = []
    
    for i, short in enumerate(shorts_plan):
        start = time_to_seconds(short["start"])
        end = time_to_seconds(short["end"])
        duration = end - start
        
        output_path = str(SHORTS_DIR / f"short_{i+1}_{short['title'][:30].replace(' ','_')}.mp4")
        
        # FFmpeg: قص + تحويل 9:16 + تحسين جودة
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-i", video_path,
            "-t", str(duration),
            # تحويل 9:16 مع Crop ذكي للمنتصف
            "-vf", "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "192k",
            # ميتاداتا
            "-metadata", f"title={short['title']}",
            output_path
        ]
        
        proc = await asyncio.create_subprocess_exec(
            *ffmpeg_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()
        
        if proc.returncode != 0:
            print(f"[WARN] فشل قص الشورت {i+1}: {stderr.decode()[-300:]}")
            continue
        
        results.append({
            "path": output_path,
            "title": short["title"],
            "description": short.get("description", ""),
            "hook": short.get("hook", ""),
            "tags": short.get("tags", []),
            "start": short["start"],
            "end": short["end"]
        })
    
    return results


async def cleanup(video_path: str):
    """حذف الملفات المؤقتة"""
    try:
        if os.path.exists(video_path):
            os.remove(video_path)
    except Exception as e:
        print(f"[WARN] فشل تنظيف: {e}")
