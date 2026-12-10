from pydantic_settings import BaseSettings
import os

class Settings(BaseSettings):
    # Supabase (PostgreSQL Schema v3.0)
    SUPABASE_URL: str = "https://wvzulyxzuntjnzdykstt.supabase.co"
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_PUBLISHABLE_KEY: str = "sb_publishable_s5EKZcMXdOb6LBSF-I758A_-cS8v1Zm"

    # Microsoft Outlook 365 & Strato Email Integration
    OUTLOOK_ICS_URL: str = ""
    USE_OUTLOOK_CALENDAR: bool = False       # Meetings use Google Calendar; set True to also read Outlook ICS busy time
    IMAP_HOST: str = "imap.strato.de"
    IMAP_PORT: int = 993
    IMAP_USER: str = "info@car-agents.de"
    
    IMAP_PASSWORD: str = ""
    SMTP_HOST: str = "smtp.strato.de"
    SMTP_PORT: int = 465
    SMTP_USER: str = "info@car-agents.de"
    SMTP_PASSWORD: str = ""
    EMAIL_AUTO_REPLY: bool = False           # Phase 1: False = Draft-only (owner approves); True = auto-send Q1 to leads

    # Anthropic Claude & Groq LLMs
    ANTHROPIC_API_KEY: str = ""
    GROQ_API_KEY: str = ""

    # Meta WhatsApp Cloud API (Phase 2)
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_BUSINESS_ACCOUNT_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""            # Meta App Secret -> verifies X-Hub-Signature-256
    WHATSAPP_OWNER_PHONES: str = ""          # Comma-separated founder numbers (all get owner commands)
    WHATSAPP_DRY_RUN: bool = False           # True = never call Meta/Twilio, log/collect outbound messages
    WHATSAPP_API_VERSION: str = "v21.0"
    BRIEFING_WHATSAPP_RECIPIENT: str = ""

    # Twilio WhatsApp Sandbox / API
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_FROM: str = ""
    TWILIO_CONTENT_ENABLED: bool = False     # Set True after upgrading off Twilio Trial to enable Content API buttons
    BRIEFING_EMAIL_RECIPIENT: str = "info@car-agents.de"

    # Local AI Services
    WHISPER_MODEL_SIZE: str = "base"
    WHISPER_PRELOAD_ON_STARTUP: bool = True
    WHISPER_MAX_DURATION_SEC: int = 90
    WHISPER_MAX_BYTES: int = 5_242_880  # 5 MB

    # Frontend URL (used for OAuth redirects)
    FRONTEND_URL: str = "https://car-agents-omega.vercel.app"

    # Google OAuth2 (Drive + Calendar)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "https://car-agents-backend.onrender.com/api/v1/auth/google/callback"
    GOOGLE_AUTH_URI: str = "https://accounts.google.com/o/oauth2/auth"
    GOOGLE_TOKEN_URI: str = "https://oauth2.googleapis.com/token"
    GOOGLE_SCOPES: str = (
        "openid email profile "
        "https://www.googleapis.com/auth/drive.file "
        "https://www.googleapis.com/auth/calendar"
    )

    class Config:
        env_file = [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        ]
        extra = "ignore"


settings = Settings()
