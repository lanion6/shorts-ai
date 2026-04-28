import os
import json
import asyncio
from pathlib import Path
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# الصلاحيات المطلوبة لرفع فيديوات
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]
TOKEN_FILE = "youtube_token.json"
CREDENTIALS_FILE = "client_secrets.json"


def get_youtube_service():
    """إنشاء اتصال بـ YouTube API مع OAuth2"""
    creds = None
    
    # تحقق إذا عندنا توكن محفوظ
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    
    # إذا ما عندنا توكن أو انتهت صلاحيته
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(
                    "ما لقيت ملف client_secrets.json!\n"
                    "اتبع خطوات الإعداد في README.md للحصول عليه من Google Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            # سيفتح المتصفح للتفويض
            creds = flow.run_local_server(port=8080)
        
        # حفظ التوكن للمرة الجاية
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    
    return build("youtube", "v3", credentials=creds)


async def upload_to_youtube(short: dict) -> dict:
    """رفع شورت على يوتيوب"""
    
    def _upload():
        service = get_youtube_service()
        
        # بناء الوصف مع الهوك والتاقات
        full_description = (
            f"{short.get('hook', '')}\n\n"
            f"{short.get('description', '')}\n\n"
            f"{' '.join(short.get('tags', []))}\n\n"
            f"#Shorts #شورتس"
        )
        
        # إعدادات الفيديو
        video_metadata = {
            "snippet": {
                "title": short["title"][:100],  # يوتيوب max 100 حرف
                "description": full_description[:5000],
                "tags": [t.lstrip("#") for t in short.get("tags", [])] + ["Shorts"],
                "categoryId": "22",  # People & Blogs (غيّره حسب نوع المحتوى)
                "defaultLanguage": "ar",
            },
            "status": {
                "privacyStatus": "public",  # public / private / unlisted
                "selfDeclaredMadeForKids": False,
                "madeForKids": False,
            }
        }
        
        # رفع الملف
        media = MediaFileUpload(
            short["path"],
            mimetype="video/mp4",
            resumable=True,
            chunksize=1024*1024*5  # 5MB chunks
        )
        
        request = service.videos().insert(
            part="snippet,status",
            body=video_metadata,
            media_body=media
        )
        
        # رفع تدريجي مع متابعة
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"  رفع: {int(status.progress() * 100)}%")
        
        print(f"✅ تم رفع: {short['title']} → https://youtube.com/shorts/{response['id']}")
        return response
    
    # تشغيل في thread منفصل لعدم تجميد الـ async loop
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, _upload)
    return result


async def get_channel_info() -> dict:
    """جلب معلومات القناة المتصلة"""
    def _get():
        service = get_youtube_service()
        response = service.channels().list(part="snippet,statistics", mine=True).execute()
        if response.get("items"):
            ch = response["items"][0]
            return {
                "name": ch["snippet"]["title"],
                "subscribers": ch["statistics"].get("subscriberCount", "?"),
                "videos": ch["statistics"].get("videoCount", "?"),
                "thumbnail": ch["snippet"]["thumbnails"]["default"]["url"]
            }
        return {}
    
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _get)
