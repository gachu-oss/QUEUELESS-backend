from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.organisation_access import require_organisation_admin
from app.db.session import get_db
from app.models.organisation import Organisation
from app.schemas.analytics import OrganisationAnalytics
from app.services import analytics_service

router = APIRouter(prefix="/api/organisations/{organisation_id}/analytics", tags=["analytics"])


@router.get("", response_model=OrganisationAnalytics)
def organisation_analytics(
    organisation: Organisation = Depends(require_organisation_admin),
    db: Session = Depends(get_db),
):
    """Today's ticket counts by status and the average wait. **Admins of this organisation only.**"""
    return analytics_service.organisation_analytics(db, organisation)
