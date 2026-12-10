from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from shared.auth import AuthContext
from shared.deps import get_container
from shared.provider_routes import provider_router

from ..models.schemas import AccommodationIn, AccommodationUpdate
from ..services.accommodations import AccommodationService

router, provider = provider_router("lodging", "LODGING")


@router.get("/accommodations")
def list_acc(c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return {"items": AccommodationService(c).list(ctx)}


@router.post("/accommodations", status_code=201)
def create_acc(body: AccommodationIn, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return AccommodationService(c).create(ctx, body)


@router.put("/accommodations/{acc_id}")
def update_acc(acc_id: str, body: AccommodationUpdate, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return AccommodationService(c).update(ctx, acc_id, body)


@router.delete("/accommodations/{acc_id}", status_code=204)
def delete_acc(acc_id: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    AccommodationService(c).delete(ctx, acc_id)
    return Response(status_code=204)
