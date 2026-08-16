from __future__ import annotations

import httpx

from hunt.config import get_settings


def save_resume_bytes(user_id: str, filename: str, data: bytes) -> str:
    settings = get_settings()
    safe = filename.replace("/", "_").replace("..", "_")
    if settings.supabase_enabled:
        return _supabase_upload(user_id, safe, data)
    dest_dir = settings.resume_dir / user_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / safe
    path.write_bytes(data)
    return str(path)


def _supabase_upload(user_id: str, filename: str, data: bytes) -> str:
    settings = get_settings()
    bucket = settings.supabase_resumes_bucket
    object_path = f"{user_id}/{filename}"
    url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_path}"
    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
        "x-upsert": "true",
    }
    with httpx.Client(timeout=60) as client:
        r = client.post(url, headers=headers, content=data)
        if r.status_code >= 400:
            raise RuntimeError(f"Supabase Storage upload failed: {r.status_code} {r.text[:300]}")
    return f"supabase://{bucket}/{object_path}"
