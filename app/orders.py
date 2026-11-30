"""Order status lookup exposed to the bot as a tool.

An order is returned only when BOTH the order number and the email match.
A wrong email and an unknown order give the same answer, so the tool can't be
used to discover which order numbers exist.
"""
import logging
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Order
from app.security import mask_email

log = logging.getLogger("gadgetmy")

ORDER_RE = re.compile(r"^GMY-\d{5}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")

# Only these fields ever leave the order system (no address / phone).
PUBLIC_FIELDS = ("order_number", "status", "items", "carrier", "tracking_number", "eta")


def normalize(order_number: str, email: str) -> tuple[str, str]:
    return (order_number or "").strip().upper(), (email or "").strip().lower()


def lookup_order(db: Session, order_number: str, email: str) -> dict:
    order_number, email = normalize(order_number, email)
    if not ORDER_RE.match(order_number) or len(email) > 254 or not EMAIL_RE.match(email):
        return {"found": False, "reason": "invalid_input",
                "message": "Need an order number like GMY-12345 and the email used for the order."}
    order = db.scalar(
        select(Order).where(Order.order_number == order_number, func.lower(Order.email) == email)
    )
    log.info("order lookup order=%s email=%s found=%s", order_number, mask_email(email), order is not None)
    if order is None:
        return {"found": False, "reason": "no_match",
                "message": "No order matches that order number and email."}
    return {"found": True, **{f: getattr(order, f) for f in PUBLIC_FIELDS}}
