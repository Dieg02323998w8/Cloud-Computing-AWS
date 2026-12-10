from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Response

from shared.auth import CLIENT, AuthContext
from shared.deps import get_container, require
from shared.errors import NotFoundError
from fastapi.responses import JSONResponse

from ..models.schemas import BookingIn, FavoriteIn, IntegralIn, PromoValidateIn, QuoteIn
from ..services.bookings import BookingService
from ..services.discovery import DiscoveryService, FavoritesService
from ..services.packages import PackageService

router = APIRouter(prefix="/client")
client = require(CLIENT)


@router.get("/home")
def home(c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return DiscoveryService(c).home(ctx)


@router.get("/popular-places")
def popular(c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return {"items": DiscoveryService(c).popular_places()}


@router.get("/recommendations")
def recommendations(category: str = "", c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return {"items": DiscoveryService(c).recommendations(ctx, category)}


@router.get("/favorites")
def favorites(c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return {"items": FavoritesService(c).list(ctx)}


@router.put("/favorites")
def add_favorite(body: FavoriteIn, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return FavoritesService(c).add(ctx, body.event_id)


@router.delete("/favorites", status_code=204)
def remove_favorite(event_id: str = Query(min_length=1), c=Depends(get_container), ctx: AuthContext = Depends(client)):
    FavoritesService(c).remove(ctx, event_id)
    return Response(status_code=204)


@router.post("/promo/validate")
def validate_promo(body: PromoValidateIn, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return BookingService(c).validate_promo(ctx, body.event_id, body.code, body.quantity, body.kind)


@router.post("/bookings/quote")
def quote(body: QuoteIn, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return BookingService(c).quote(ctx, body)


@router.post("/bookings")
def create_booking(body: BookingIn, c=Depends(get_container), ctx: AuthContext = Depends(client),
                   idempotency_key: str | None = Header(default=None)):
    result, status = BookingService(c).create(ctx, body, idempotency_key)
    return JSONResponse(result, status_code=status)


@router.post("/bookings/integral")
def create_integral(body: IntegralIn, c=Depends(get_container), ctx: AuthContext = Depends(client),
                    idempotency_key: str | None = Header(default=None)):
    result, status = BookingService(c).create(ctx, body, idempotency_key, integral=True)
    return JSONResponse(result, status_code=status)


@router.get("/events/{event_id}/package-options")
def package_options(event_id: str, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    event = c.repo("events").get(event_id)
    if not event or event["status"] != "PUBLISHED":
        raise NotFoundError("Evento no disponible")
    return PackageService(c).options(event)


@router.get("/bookings")
def history(status: str = "", q: str = "", c=Depends(get_container), ctx: AuthContext = Depends(client)):
    items = BookingService(c).history(ctx, status, q)
    return {"items": items, "count": len(items)}


@router.get("/bookings/{booking_id}")
def booking_detail(booking_id: str, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return BookingService(c).get(ctx, booking_id)


@router.get("/bookings/{booking_id}/ticket")
def ticket(booking_id: str, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return BookingService(c).ticket(ctx, booking_id)


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: str, c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return BookingService(c).cancel(ctx, booking_id)


@router.get("/service-requests")
def service_requests(c=Depends(get_container), ctx: AuthContext = Depends(client)):
    return {"items": BookingService(c).service_requests(ctx)}
