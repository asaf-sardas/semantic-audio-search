from fastapi import APIRouter
from fastapi.params import Depends
from sqlalchemy.orm import Session


from database import get_db
from api.internal_auth import require_internal_api_key
from schemas.content_schema import ContentCreate, ContentRead, ContentStatusRead, ContentStatusUpdate, ContentPreviewResponse
from services.content_service.content_service import get_content_by_id, process_content, preview_content, update_content_status

router = APIRouter(prefix="/api/v1/content", tags=["Content"])

@router.get("/{id}/status", response_model=ContentStatusRead)
def get_status(id: str, db: Session = Depends(get_db)):
    content = get_content_by_id(db, id)
    return content

@router.patch(
    "/{id}/status",
    response_model=ContentStatusRead,
    dependencies=[Depends(require_internal_api_key)],
    include_in_schema=False,
)
def update_status(id: str, payload: ContentStatusUpdate, db: Session = Depends(get_db)):
    """Internal: called by the workers to report processing progress."""
    return update_content_status(db, id, payload.status)

@router.get("/{id}", response_model=ContentRead)
def get_content(id: str, db: Session = Depends(get_db)):
    content = get_content_by_id(db, id)
    return content

@router.post("/preview", response_model=ContentPreviewResponse)
def preview(payload: ContentCreate):
    result = preview_content(payload)
    return result

@router.post("/process", response_model=ContentRead)
def process(payload: ContentCreate, db: Session = Depends(get_db)):
    result = process_content(db, payload)
    return result