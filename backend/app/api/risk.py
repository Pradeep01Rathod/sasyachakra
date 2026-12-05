from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.risk_engine import assess_fields_risk

router = APIRouter(prefix="/risk", tags=["Operational Deadline Risk"])


@router.get("/fields")
def get_field_risks(db: Session = Depends(get_db)):
    return assess_fields_risk(db)
