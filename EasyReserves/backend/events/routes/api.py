from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response

from shared.auth import AuthContext
from shared.deps import get_container, require

from ..models.schemas import EventIn, EventUpdate, LinkIn, PromoIn
from ..services.attendees import AttendeeService
from ..services.events import EventService
from ..services.providers import ProviderService

router = APIRouter(prefix="/events")
organizer = require("COMPANY_OWNER", "COMPANY_ADMIN", company_type="EVENTS")


# ---- catalogo publico -----------------------------------------------------------
@router.get("")
def catalog(q: str = "", category: str = "", city: str = "", min_price: str | None = None,
            max_price: str | None = None, order: str = Query("date", pattern="^(date|price|popularity)$"),
            c=Depends(get_container)):
    items = EventService(c).search(q=q, category=category, city=city, min_price=min_price,
                                   max_price=max_price, order=order)
    return {"items": items, "count": len(items)}


# ---- rutas estaticas ANTES de /{event_id} -------------------------------------------
@router.get("/mine")
def mine(c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return {"items": EventService(c).mine(ctx)}


@router.get("/dashboard")
def dashboard(c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return EventService(c).dashboard(ctx)


@router.get("/export")
def export(c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return Response(EventService(c).export_csv(ctx).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="eventos.csv"'})


@router.get("/providers")
def providers(type: str, event_id: str | None = None, c=Depends(get_container),
              ctx: AuthContext = Depends(organizer)):
    return {"items": ProviderService(c).search(ctx, type, event_id)}


@router.get("/links")
def links(c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return {"items": ProviderService(c).sent_links(ctx)}


@router.post("", status_code=201)
def create(body: EventIn, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return EventService(c).create(ctx, body)


@router.get("/{event_id}")
def detail(event_id: str, c=Depends(get_container)):
    return EventService(c).detail(event_id)


@router.put("/{event_id}")
def update(event_id: str, body: EventUpdate, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return EventService(c).update(ctx, event_id, body)


@router.post("/{event_id}/unpublish")
def unpublish(event_id: str, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return EventService(c).unpublish(ctx, event_id)


# ---- codigos promocionales ---------------------------------------------------------------
@router.post("/{event_id}/promo-codes", status_code=201)
def add_promo(event_id: str, body: PromoIn, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return EventService(c).add_promo(ctx, event_id, body)


@router.get("/{event_id}/promo-codes")
def list_promos(event_id: str, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return {"items": EventService(c).list_promos(ctx, event_id)}


@router.delete("/{event_id}/promo-codes", status_code=204)
def delete_promo(event_id: str, code: str = Query(min_length=1), c=Depends(get_container),
                 ctx: AuthContext = Depends(organizer)):
    EventService(c).delete_promo(ctx, event_id, code)
    return Response(status_code=204)


# ---- reservas, asistencia y lista de espera -----------------------------------------------------
@router.get("/{event_id}/bookings")
def bookings(event_id: str, q: str = "", status: str = "", c=Depends(get_container),
             ctx: AuthContext = Depends(organizer)):
    return AttendeeService(c).bookings(ctx, event_id, q, status)


@router.post("/{event_id}/bookings/{booking_id}/attendance")
def attendance(event_id: str, booking_id: str, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return AttendeeService(c).mark_attendance(ctx, event_id, booking_id)


@router.get("/{event_id}/waitlist")
def waitlist(event_id: str, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return {"items": AttendeeService(c).waitlist(ctx, event_id)}


@router.post("/{event_id}/links", status_code=201)
def request_link(event_id: str, body: LinkIn, c=Depends(get_container), ctx: AuthContext = Depends(organizer)):
    return ProviderService(c).request_link(ctx, event_id, body.provider_id)
