import os
import json
import httpx
from typing import Optional

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")


async def analyze_video(video_info: dict, description: str = "", count: int = 5) -> list:
    """Claude يحلل الفيديو ويختار أفضل اللحظات للشورتات"""
    
    duration = video_info.get("duration", 0)
    hours = int(duration // 3600)
    mins = int((duration % 3600) // 60)
    secs = int(duration % 60)
    duration_str = f"{hours:02d}:{mins:02d}:{secs:02d}"
    
    # بناء الكونتكست للـ AI
    chapters_text = ""
    if video_info.get("chapters"):
        chapters_text = "\nالفصول:\n" + "\n".join([
            f"- {c.get('title','')} [{seconds_to_time(c.get('start_time',0))} → {seconds_to_time(c.get('end_time',0))}]"
            for c in video_info["chapters"]
        ])
    
    prompt = f"""أنت خبير في تحليل محتوى يوتيوب وإنشاء شورتات فيرالية ناجحة.

معلومات الفيديو:
- العنوان: {video_info.get('title', 'غير متوفر')}
- المدة الكاملة: {duration_str}
- الوصف: {video_info.get('description', '')[:800]}
{chapters_text}
- معلومات إضافية من المستخدم: {description}

مهمتك: اختر {count} لحظات من الفيديو تصلح كشورتات فيرالية.

قواعد مهمة:
1. كل شورت بين 30-60 ثانية (مثالي 45 ثانية)
2. لا تتداخل الأوقات
3. اختر لحظات: مثيرة، مضحكة، معلومة قيّمة، عاطفية، أو مفاجئة
4. الهوك يجب يجذب الانتباه في أول 3 ثوان
5. الأوقات يجب تكون ضمن مدة الفيديو ({duration_str})

أجب بـ JSON فقط (بدون أي نص خارجه):
{{
  "shorts": [
    {{
      "num": 1,
      "title": "عنوان قصير جذاب للشورت",
      "start": "HH:MM:SS",
      "end": "HH:MM:SS",
      "hook": "أول جملة تقولها في الشورت لتجذب المشاهد فوراً",
      "description": "وصف للشورت يظهر أسفل الفيديو (150 حرف)",
      "tags": ["#تاق1", "#تاق2", "#تاق3", "#Shorts"],
      "viralScore": 8.5,
      "reason": "لماذا هذه اللحظة ستكون فيرال"
    }}
  ]
}}"""

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 2000,
                "messages": [{"role": "user", "content": prompt}]
            }
        )
        
        if response.status_code != 200:
            raise Exception(f"خطأ في Claude API: {response.text}")
        
        data = response.json()
        text = "".join(b.get("text", "") for b in data["content"])
        
        # تنظيف الرد
        text = text.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        text = text.strip().rstrip("```")
        
        parsed = json.loads(text)
        return parsed.get("shorts", [])


def seconds_to_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"
