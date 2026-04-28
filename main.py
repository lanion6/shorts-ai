import os
import json
import asyncio
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from video_processor import download_and_cut
from ai_analyzer import analyze_video
from uploader import upload_to_youtube
from pathlib import Path

app = FastAPI(title="ShortsAI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# حالة الجوبات
jobs = {}

class VideoRequest(BaseModel):
    youtube_url: str
    channel_description: Optional[str] = ""
    auto_upload: bool = True
    shorts_count: int = 5

class JobStatus(BaseModel):
    job_id: str
    status: str
    progress: int
    message: str
    shorts: list = []
    errors: list = []


@app.post("/analyze")
async def analyze_endpoint(req: VideoRequest, background_tasks: BackgroundTasks):
    """ابدأ تحليل الفيديو وإنشاء الشورتات"""
    import uuid
    job_id = str(uuid.uuid4())[:8]
    
    jobs[job_id] = {
        "status": "starting",
        "progress": 0,
        "message": "جاري البدء...",
        "shorts": [],
        "errors": []
    }
    
    background_tasks.add_task(process_video_job, job_id, req)
    return {"job_id": job_id, "message": "تم بدء المعالجة"}


@app.get("/status/{job_id}")
async def get_status(job_id: str):
    """اتحقق من حالة الجوب"""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="الجوب مو موجود")
    return jobs[job_id]


@app.get("/health")
async def health():
    return {"status": "ok", "message": "السيرفر يشتغل ✓"}


async def process_video_job(job_id: str, req: VideoRequest):
    """المعالجة الكاملة: تحميل → تحليل → قص → رفع"""
    try:
        # المرحلة 1: تحميل الفيديو
        jobs[job_id].update({
            "status": "downloading",
            "progress": 10,
            "message": "⬇️ جاري تحميل الفيديو..."
        })
        video_path, video_info = await download_and_cut.download_video(req.youtube_url)
        
        # المرحلة 2: تحليل بالـ AI
        jobs[job_id].update({
            "status": "analyzing",
            "progress": 30,
            "message": "🧠 الذكاء الاصطناعي يحلل الفيديو..."
        })
        shorts_plan = await analyze_video(
            video_info=video_info,
            description=req.channel_description,
            count=req.shorts_count
        )
        
        # المرحلة 3: قص الفيديو
        jobs[job_id].update({
            "status": "cutting",
            "progress": 50,
            "message": "✂️ جاري قص الشورتات..."
        })
        cut_shorts = await download_and_cut.cut_shorts(video_path, shorts_plan)
        
        # المرحلة 4: رفع تلقائي
        uploaded = []
        if req.auto_upload:
            total = len(cut_shorts)
            for i, short in enumerate(cut_shorts):
                jobs[job_id].update({
                    "status": "uploading",
                    "progress": 60 + int((i / total) * 35),
                    "message": f"📤 رفع الشورت {i+1}/{total}: {short['title']}"
                })
                result = await upload_to_youtube(short)
                uploaded.append({
                    "title": short["title"],
                    "youtube_url": f"https://youtube.com/shorts/{result['id']}",
                    "thumbnail": result.get("thumbnail", ""),
                    "status": "uploaded"
                })
        
        # اكتمل
        jobs[job_id].update({
            "status": "done",
            "progress": 100,
            "message": f"✅ تم! تم رفع {len(uploaded)} شورت على القناة",
            "shorts": uploaded
        })

        # تنظيف الملفات المؤقتة
        await download_and_cut.cleanup(video_path)

    except Exception as e:
        jobs[job_id].update({
            "status": "error",
            "progress": 0,
            "message": "❌ حدث خطأ",
            "errors": [str(e)]
        })
        print(f"[ERROR] job {job_id}: {e}")
