from fastapi import Header, HTTPException, status

from app.core.config import get_settings


def require_api_key(x_pulseai_key: str | None = Header(default=None)) -> None:
    settings = get_settings()
    if x_pulseai_key != settings.pulseai_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-PulseAI-Key header.",
        )
