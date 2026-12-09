"""Automated Backup router: Restic AES-256 zero-knowledge configuration bundle."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.routers.buckets import _get_owned_bucket
from app.schemas import ResticBundleResponse
from app.security import get_current_user
from app.services.restic_service import build_restic_bundle

router = APIRouter(prefix="/backup", tags=["backup"])


@router.get("/restic-config/{bucket_name}", response_model=ResticBundleResponse)
async def get_restic_config(
    bucket_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    access_key_id: str = Query(default="SKJ_CLIENT_KEY"),
) -> ResticBundleResponse:
    """Generate Zsh Restic backup/restore commands and systemd units for a bucket."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    return build_restic_bundle(bucket_name=bucket.name, access_key_id=access_key_id)
