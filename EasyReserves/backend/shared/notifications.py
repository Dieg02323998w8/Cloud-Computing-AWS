"""Notificaciones SNS: un topic, atributo recipient_id y filtro por suscripcion."""
from __future__ import annotations

import json
import re

from .money import fmt_cop_like

ADMIN_RECIPIENT = "ADMIN"
PLAN_LABEL = {"INDIVIDUAL": "Individual", "PAREJA": "Pareja", "FAMILIAR": "Familiar", "ESCOLAR": "Escolar"}


def when(iso: str) -> str:
    m = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})", iso or "")
    return f"{m.group(1)} {m.group(2)} UTC" if m else str(iso)


def _subject(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[:99]


class NotificationService:
    def __init__(self, container):
        self.c = container

    @property
    def topic(self) -> str:
        return self.c.setting("SNS_TOPIC_ARN")

    def publish(self, recipient_id: str, subject: str, body: str, kind: str) -> bool:
        """Mejor esfuerzo: si SNS falla despues de confirmar la operacion, no se revierte."""
        if not recipient_id:
            return False
        try:
            self.c.client("sns").publish(
                TopicArn=self.topic, Subject=_subject(subject), Message=body,
                MessageAttributes={"recipient_id": {"DataType": "String", "StringValue": recipient_id},
                                   "event_kind": {"DataType": "String", "StringValue": kind}})
            return True
        except Exception:
            self.c.metrics.count("NotificationFailures")
            return False

    # ---- reservas ----------------------------------------------------------
    def booking_confirmed(self, booking: dict, event: dict, customer: dict | None, remaining: int | None = None):
        total = fmt_cop_like(booking["total"], booking["currency"])
        plan = PLAN_LABEL.get(booking["kind"], booking["kind"])
        base = (f"Actividad: {event['title']}\nFecha: {when(event['date'])}\n"
                f"Personas: {booking['quantity']} (plan {plan})\nTotal: {total}\n"
                f"Confirmacion: {booking['ticket_code']}")
        sent = [self.publish(booking["customer_id"], f"Reserva confirmada - {event['title']}",
                             "Estimado cliente, su reserva fue confirmada.\n" + base, "BOOKING_CONFIRMED")]
        extra = f"\nCliente: {(customer or {}).get('name', '')}\nCupos restantes: {remaining if remaining is not None else '-'}"
        sent.append(self.publish(booking["company_id"], f"Nueva reserva - {event['title']}",
                                 "Se registro una nueva reserva.\n" + base + extra, "BOOKING_CONFIRMED"))
        sent.append(self.publish(ADMIN_RECIPIENT, f"Reserva confirmada - {event['title']}",
                                 "Copia para administracion de plataforma.\n" + base + extra, "BOOKING_CONFIRMED"))
        return all(sent)

    def booking_waitlisted(self, booking: dict, event: dict, position: int):
        body = f"Actividad: {event['title']}\nFecha: {when(event['date'])}\nPosicion en la cola: {position}"
        self.publish(booking["customer_id"], f"Lista de espera - {event['title']}",
                     "Quedo en lista de espera.\n" + body, "BOOKING_WAITLIST")
        self.publish(booking["company_id"], f"Lista de espera - {event['title']}",
                     "Un cliente entro a la lista de espera.\n" + body, "BOOKING_WAITLIST")

    def booking_promoted(self, booking: dict, event: dict):
        body = (f"Actividad: {event['title']}\nFecha: {when(event['date'])}\n"
                f"Personas: {booking['quantity']}\nConfirmacion: {booking['ticket_code']}")
        self.publish(booking["customer_id"], f"Reserva confirmada desde lista de espera - {event['title']}",
                     "Se liberaron cupos y su reserva fue confirmada.\n" + body, "BOOKING_PROMOTED")
        self.publish(booking["company_id"], f"Reserva promovida - {event['title']}",
                     "Una reserva paso de la lista de espera a confirmada.\n" + body, "BOOKING_PROMOTED")

    def booking_cancelled(self, booking: dict, event: dict):
        body = (f"Actividad: {event['title']}\nFecha: {when(event['date'])}\n"
                f"Cantidad liberada: {booking['quantity']}\nConfirmacion: {booking['ticket_code']}")
        self.publish(booking["customer_id"], f"Reserva cancelada - {event['title']}",
                     "Su reserva fue cancelada.\n" + body, "BOOKING_CANCELLED")
        self.publish(booking["company_id"], f"Reserva cancelada - {event['title']}",
                     "Se cancelo una reserva y se registro el reverso contable.\n" + body, "BOOKING_CANCELLED")

    # ---- vinculaciones y servicios ----------------------------------------
    def link_requested(self, link: dict, event: dict, organizer_name: str, place: str):
        self.publish(link["provider_company_id"], f"Solicitud de vinculacion - {event['title']}",
                     f"Evento: {event['title']}\nEmpresa organizadora: {organizer_name}\nCiudad y zona: {place}",
                     "LINK_REQUESTED")

    def link_decided(self, link: dict, event: dict, provider_name: str):
        verb = "aceptada" if link["status"] == "ACCEPTED" else "rechazada"
        self.publish(link["requester_company_id"], f"Vinculacion {verb} - {event['title']}",
                     f"Proveedor: {provider_name}\nDecision: {link['status']}", "LINK_DECIDED")

    def service_request_received(self, req: dict, event: dict, customer_name: str):
        detail = (f"Vehiculos: {req['units']}" if req["kind"] == "TRANSPORT" else
                  f"Noches: {req.get('nights', 1)}, unidades: {req['units']}")
        self.publish(req["provider_company_id"], f"Nueva solicitud de servicio - {event['title']}",
                     f"Evento: {event['title']}\nCliente: {customer_name}\n{detail}\nFecha: {when(event['date'])}",
                     "SERVICE_REQUESTED")

    def service_decided(self, req: dict, event: dict, provider_name: str):
        verb = "aceptado" if req["status"] == "ACCEPTED" else "rechazado"
        self.publish(req["customer_id"], f"Servicio {verb} - {event['title']}",
                     f"Proveedor: {provider_name}\nServicio: {req['kind']}\nDecision: {req['status']}",
                     "SERVICE_DECIDED")


class SubscriptionService:
    def __init__(self, container):
        self.c = container

    @property
    def topic(self) -> str:
        return self.c.setting("SNS_TOPIC_ARN")

    def subscribe(self, email: str, recipient_id: str) -> str:
        resp = self.c.client("sns").subscribe(
            TopicArn=self.topic, Protocol="email", Endpoint=email, ReturnSubscriptionArn=True,
            Attributes={"FilterPolicy": json.dumps({"recipient_id": [recipient_id]})})
        return resp["SubscriptionArn"]

    def _find(self, email: str, recipient_id: str | None = None) -> list[dict]:
        sns = self.c.client("sns")
        found = []
        for page in sns.get_paginator("list_subscriptions_by_topic").paginate(TopicArn=self.topic):
            for sub in page["Subscriptions"]:
                if sub["Endpoint"].lower() != email.lower():
                    continue
                if recipient_id and sub["SubscriptionArn"].startswith("arn:"):
                    attrs = sns.get_subscription_attributes(SubscriptionArn=sub["SubscriptionArn"])["Attributes"]
                    policy = json.loads(attrs.get("FilterPolicy", "{}") or "{}")
                    if policy.get("recipient_id") != [recipient_id]:
                        continue
                found.append(sub)
        return found

    def unsubscribe(self, email: str, recipient_id: str) -> int:
        count = 0
        for sub in self._find(email, recipient_id):
            if sub["SubscriptionArn"].startswith("arn:"):
                self.c.client("sns").unsubscribe(SubscriptionArn=sub["SubscriptionArn"])
                count += 1
        return count

    def change_email(self, old: str | None, new: str, recipient_id: str) -> str:
        if old and old.lower() != new.lower():
            self.unsubscribe(old, recipient_id)
        return self.subscribe(new, recipient_id)

    def status(self, email: str, recipient_id: str) -> dict:
        subs = self._find(email, recipient_id)
        confirmed = any(s["SubscriptionArn"].startswith("arn:") and s["SubscriptionArn"] != "PendingConfirmation"
                        for s in subs)
        pending = any(s["SubscriptionArn"] == "PendingConfirmation" for s in subs)
        return {"email": email, "subscribed": bool(subs), "confirmed": confirmed,
                "pending_confirmation": pending and not confirmed}

    def resubscribe(self, email: str, recipient_id: str) -> str:
        return self.subscribe(email, recipient_id)
