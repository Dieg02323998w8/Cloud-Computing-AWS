from __future__ import annotations

from fastapi import Depends, Response

from shared.auth import AuthContext
from shared.deps import get_container
from shared.provider_routes import provider_router

from ..models.schemas import DriverIn, DriverUpdate, VehicleIn, VehicleUpdate
from ..services.fleet import FleetService

router, provider = provider_router("transport", "TRANSPORT")


@router.get("/vehicles")
def vehicles(c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return {"items": FleetService(c).vehicles(ctx)}


@router.post("/vehicles", status_code=201)
def create_vehicle(body: VehicleIn, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return FleetService(c).create_vehicle(ctx, body)


@router.put("/vehicles/{vid}")
def update_vehicle(vid: str, body: VehicleUpdate, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return FleetService(c).update_vehicle(ctx, vid, body)


@router.delete("/vehicles/{vid}", status_code=204)
def delete_vehicle(vid: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    FleetService(c).delete_vehicle(ctx, vid)
    return Response(status_code=204)


@router.get("/drivers")
def drivers(c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return {"items": FleetService(c).drivers(ctx)}


@router.post("/drivers", status_code=201)
def create_driver(body: DriverIn, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return FleetService(c).create_driver(ctx, body)


@router.put("/drivers/{did}")
def update_driver(did: str, body: DriverUpdate, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    return FleetService(c).update_driver(ctx, did, body)


@router.delete("/drivers/{did}", status_code=204)
def delete_driver(did: str, c=Depends(get_container), ctx: AuthContext = Depends(provider)):
    FleetService(c).delete_driver(ctx, did)
    return Response(status_code=204)
