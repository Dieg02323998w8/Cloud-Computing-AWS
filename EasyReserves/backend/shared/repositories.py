"""Una subclase de DynamoRepository por tabla, con las consultas por indice que usan los servicios."""
from __future__ import annotations

from .repository import DynamoRepository


class UsersRepository(DynamoRepository):
    def by_email(self, email: str) -> dict | None:
        items = self.query((email or "").strip().lower(), index="email-index", limit=1)
        return items[0] if items else None

    def admins_of(self, company_id: str) -> list[dict]:
        return [u for u in self.query(company_id, index="company-index") if u.get("role") == "COMPANY_ADMIN"]

    def providers(self, company_type: str, city_zone: str) -> list[dict]:
        return self.query(company_type, index="type-location-index", range_cond=("eq", city_zone))

    def directory(self, limit: int = 500) -> list[dict]:
        return self.scan(limit=limit, filter_expr="#r IN (:c, :o)", names={"#r": "role"},
                         values={":c": "CLIENT", ":o": "COMPANY_OWNER"})


class EventsRepository(DynamoRepository):
    def upcoming(self, from_iso: str, status: str = "PUBLISHED") -> list[dict]:
        return self.query(status, index="status-date-index", range_cond=("gte", from_iso))

    def by_category(self, category: str, from_iso: str) -> list[dict]:
        return self.query(category, index="category-date-index", range_cond=("gte", from_iso))

    def by_company(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="company-date-index", forward=False)


class BookingsRepository(DynamoRepository):
    def by_event(self, event_id: str) -> list[dict]:
        return self.query(event_id, index="event-index")

    def by_customer(self, customer_id: str) -> list[dict]:
        return self.query(customer_id, index="customer-index", forward=False)

    def by_company(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="company-index", forward=False)

    def by_ticket(self, ticket_code: str) -> dict | None:
        items = self.query(ticket_code, index="ticket-index", limit=1)
        return items[0] if items else None


class LinksRepository(DynamoRepository):
    def by_requester(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="requester-index", forward=False)

    def by_provider(self, company_id: str, status: str | None = None) -> list[dict]:
        rng = ("eq", status) if status else None
        return self.query(company_id, index="provider-index", range_cond=rng)


class ServiceRequestsRepository(DynamoRepository):
    def by_customer(self, customer_id: str) -> list[dict]:
        return self.query(customer_id, index="customer-index", forward=False)

    def by_provider(self, company_id: str, status: str | None = None) -> list[dict]:
        rng = ("eq", status) if status else None
        return self.query(company_id, index="provider-index", range_cond=rng)

    def by_booking(self, booking_id: str) -> list[dict]:
        return self.query(booking_id, index="booking-index")


class AccommodationsRepository(DynamoRepository):
    def by_company(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="company-index")

    def published_in(self, city_zone: str) -> list[dict]:
        return self.query(city_zone, index="location-index", range_cond=("eq", "PUBLISHED"))


class VehiclesRepository(DynamoRepository):
    def by_company(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="company-index")


class DriversRepository(DynamoRepository):
    def by_company(self, company_id: str) -> list[dict]:
        return self.query(company_id, index="company-index")


class PromoCodesRepository(DynamoRepository):
    def by_event(self, event_id: str) -> list[dict]:
        return self.query(event_id)


class ReviewsRepository(DynamoRepository):
    def for_target(self, target_id: str) -> list[dict]:
        return self.query(target_id)

    def by_author(self, customer_id: str) -> list[dict]:
        return self.query(customer_id, index="author-index")


class FollowsRepository(DynamoRepository):
    def following(self, follower_id: str) -> list[dict]:
        return self.query(follower_id)

    def followers(self, followed_id: str) -> list[dict]:
        return self.query(followed_id, index="followed-index")


class FavoritesRepository(DynamoRepository):
    def for_user(self, user_id: str) -> list[dict]:
        return self.query(user_id)


REPO_CLASSES = {
    "users": UsersRepository, "events": EventsRepository, "bookings": BookingsRepository,
    "links": LinksRepository, "service_requests": ServiceRequestsRepository,
    "accommodations": AccommodationsRepository, "vehicles": VehiclesRepository, "drivers": DriversRepository,
    "promo_codes": PromoCodesRepository, "reviews": ReviewsRepository, "follows": FollowsRepository,
    "favorites": FavoritesRepository,
}
