"""Maintenance alerts derived from predictions.

Alerts are split into two kinds:
- FAILURE_RISK: the failure classifier gives WARNING or CRITICAL risk.
- ANOMALY: only the anomaly detector fired. The readings are unusual compared
  with the training data, but the failure probability is lower. This is a
  warning to check sensors or the asset, NOT a confirmed failure.

By default only the latest prediction of each asset is checked, so the list
shows the current alerts. Use `latest_only=false` to search older predictions
too (useful for reviewing alert history).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.explanations import alert_type_for
from app.models import Prediction
from app.schemas import PredictionResponse
from app.serializers import prediction_payload

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=list[PredictionResponse])
def list_alerts(
    limit: int = 50,
    alert_type: str | None = Query(
        default=None,
        description="Optional filter: FAILURE_RISK or ANOMALY",
    ),
    latest_only: bool = Query(
        default=True,
        description="True: only the latest prediction per asset (current alerts). False: all stored predictions.",
    ),
    db: Session = Depends(get_db),
):
    max_items = max(0, min(limit, 2000))
    if max_items == 0:
        return []
    query = select(Prediction)
    if latest_only:
        latest_ids = select(func.max(Prediction.id)).group_by(Prediction.asset_id)
        query = query.where(Prediction.id.in_(latest_ids))
    rows = db.scalars(
        query.order_by(Prediction.predicted_at.desc(), Prediction.id.desc()).limit(2000)
    ).all()

    alerts = []
    wanted = alert_type.upper() if alert_type else None
    for row in rows:
        kind = alert_type_for(
            row.risk_level, bool(row.anomaly_detected), row.failure_probability
        )
        if kind is None:
            continue
        if wanted and kind != wanted:
            continue
        alerts.append(PredictionResponse(**prediction_payload(row)))
        if len(alerts) >= max_items:
            break
    return alerts
