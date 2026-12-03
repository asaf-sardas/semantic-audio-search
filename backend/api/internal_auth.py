import os
import secrets

from fastapi import Header, HTTPException, status


def require_internal_api_key(x_internal_api_key: str | None = Header(default=None)) -> None:
    """Allow only internal services (the workers) that send the shared INTERNAL_API_KEY."""
    expected = os.getenv("INTERNAL_API_KEY")
    if not expected or not x_internal_api_key or not secrets.compare_digest(x_internal_api_key, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid internal API key")
