from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routers import app as app_router
from api.routers import auth, billing, resumes
from hunt.config import get_settings
from hunt.db import Base, SessionLocal, engine
from hunt.seed import seed


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db)
        db.commit()
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(title="Hunt", lifespan=lifespan)
api = app
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.public_web_url, "http://localhost:3000"],
    allow_origin_regex=r"^chrome-extension://[a-z0-9]+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api.include_router(auth.router, prefix="/api")
api.include_router(billing.router, prefix="/api")
api.include_router(resumes.router, prefix="/api")
api.include_router(app_router.router, prefix="/api")


@api.get("/api/health")
def health():
    s = get_settings()
    return {
        "ok": True,
        "service": "hunt",
        "env": s.app_env,
        "backends": {
            "supabase_db": "supabase.co" in s.database_url,
            "supabase_storage": s.supabase_enabled,
            "openai": bool(s.openai_api_key),
            "razorpay": bool(s.razorpay_key_id and s.razorpay_key_secret),
            "resend": bool(s.resend_api_key),
            "google_oauth": bool(s.google_client_id),
            "search": bool(s.bing_search_key or (s.google_cse_id and s.google_cse_key)),
        },
    }
