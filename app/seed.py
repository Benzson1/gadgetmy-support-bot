"""Idempotent seed data: GadgetMY knowledge base, demo orders and the admin user."""
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AdminUser, KBArticle, Order
from app.security import hash_password, mask_email

log = logging.getLogger("gadgetmy")

KB_ARTICLES = [
    {
        "title": "Shipping times and fees",
        "content": (
            "We ship from Kuala Lumpur via J&T Express and Pos Laju. Orders placed before 2pm on working days "
            "are shipped the same day. Delivery takes 1-3 working days to West Malaysia and 3-7 working days "
            "to Sabah, Sarawak and Labuan. Shipping is RM8 to West Malaysia and RM15 to East Malaysia, "
            "free for orders of RM200 and above. We currently ship within Malaysia only."
        ),
        "keywords": "shipping delivery deliver ship courier days long fee cost free sabah sarawak "
                    "penghantaran hantar pos lama kos percuma "
                    "运费 送货 配送 发货 快递 多久 几天",
    },
    {
        "title": "Warranty policy",
        "content": (
            "All gadgets come with a 12-month GadgetMY warranty from the delivery date, covering manufacturing "
            "defects. Accidental damage, water damage and normal wear are not covered. To claim, contact support "
            "with your order number and a photo or video of the problem. Repairs or replacements are free under warranty."
        ),
        "keywords": "warranty guarantee defect broken faulty repair claim "
                    "waranti jaminan rosak baiki tuntutan "
                    "保修 保固 维修 坏了 故障 质保",
    },
    {
        "title": "Returns and refunds",
        "content": (
            "You can return an item within 14 days of delivery if it is unused and in its original sealed packaging. "
            "Opened items can only be returned if they are faulty (see warranty). Start a return by contacting support "
            "with your order number. Refunds go back to the original payment method within 5-7 working days after we "
            "receive and inspect the item. Return shipping is free for faulty items; otherwise the customer pays it."
        ),
        "keywords": "return returns refund money back exchange policy "
                    "pulang pulangkan pemulangan bayaran balik tukar polisi "
                    "退货 退款 换货 退钱 退回 政策",
    },
    {
        "title": "How to check your order status",
        "content": (
            "You can check your order status in this chat: give us your order number (format GMY-12345) and the email "
            "address used for the order. Both must match. You will also receive tracking updates by email once the "
            "order is shipped."
        ),
        "keywords": "order status track tracking where parcel number "
                    "pesanan status jejak mana bungkusan nombor "
                    "订单 状态 查询 物流 包裹 单号 在哪里",
    },
    {
        "title": "Payment methods",
        "content": (
            "We accept FPX online banking, Visa and Mastercard credit/debit cards, Touch 'n Go eWallet, GrabPay and "
            "ShopeePay. Prices are in Malaysian Ringgit (RM). We do not offer cash on delivery."
        ),
        "keywords": "payment pay card credit debit fpx ewallet tng grabpay cod cash "
                    "bayar bayaran kad tunai "
                    "付款 支付 信用卡 电子钱包 货到付款",
    },
    {
        "title": "Cancelling an order",
        "content": (
            "Orders can be cancelled free of charge before they are shipped. Once an order has shipped it cannot be "
            "cancelled, but you can return it under the returns policy. To cancel, contact support with your order number."
        ),
        "keywords": "cancel cancellation cancelled stop order "
                    "batal batalkan pembatalan "
                    "取消 取消订单 撤销",
    },
    {
        "title": "Limited stock and pre-orders",
        "content": (
            "Many of our gadgets are limited-stock drops. Stock shown on the product page is live; the chat assistant "
            "cannot check or reserve stock. Items are not reserved in the cart, only after successful payment. "
            "Pre-order items show the expected shipping date on the product page."
        ),
        "keywords": "stock available availability restock preorder pre-order sold out limited reserve "
                    "stok ada habis tempah "
                    "库存 有货 缺货 补货 预购 预订 限量",
    },
    {
        "title": "Contact and support hours",
        "content": (
            "Our human support team is available Monday to Friday, 9am-6pm Malaysia time (excluding public holidays). "
            "You can ask the chat assistant to hand you over to a human; we reply by email within 1 working day."
        ),
        "keywords": "contact human agent person support hours phone email talk staff "
                    "hubungi manusia ejen sokongan waktu "
                    "联系 人工 客服 真人 工作时间 电话",
    },
    {
        "title": "Damaged or wrong item received",
        "content": (
            "If your parcel arrives damaged or you received the wrong item, contact support within 48 hours of delivery "
            "with your order number and photos of the item and packaging. We will send a replacement or a full refund "
            "at no cost to you."
        ),
        "keywords": "damaged wrong item missing parcel crushed incorrect "
                    "rosak salah barang hilang "
                    "损坏 破损 发错 错误 少件",
    },
    {
        "title": "Changing the delivery address",
        "content": (
            "You can change the delivery address before the order is shipped by contacting support with your order "
            "number. After shipping, the address can no longer be changed."
        ),
        "keywords": "address change delivery wrong address update "
                    "alamat tukar ubah "
                    "地址 修改地址 更改 收货地址",
    },
]

ORDERS = [
    {"order_number": "GMY-10001", "email": "aisyah@example.com", "status": "shipped",
     "items": "1x Nova X2 Wireless Earbuds", "carrier": "J&T Express", "tracking_number": "JT6301234567",
     "eta": "2026-12-03", "shipping_address": "12 Jalan Ampang, 50450 Kuala Lumpur"},
    {"order_number": "GMY-10002", "email": "weiming@example.com", "status": "processing",
     "items": "1x Pulse Smartwatch S3, 1x USB-C Charger 65W", "carrier": "", "tracking_number": "",
     "eta": "2026-12-05", "shipping_address": "8 Lorong Kulit, 10460 George Town, Penang"},
    {"order_number": "GMY-10003", "email": "rajesh@example.com", "status": "delivered",
     "items": "1x Orbit Mini Projector", "carrier": "Pos Laju", "tracking_number": "EP123456789MY",
     "eta": "2026-11-28", "shipping_address": "3 Jalan Tun Razak, 80000 Johor Bahru"},
    {"order_number": "GMY-10004", "email": "bob@example.com", "status": "cancelled",
     "items": "1x Volt Power Bank 20000mAh", "carrier": "", "tracking_number": "",
     "eta": "", "shipping_address": "21 Jalan Gaya, 88000 Kota Kinabalu"},
]


def seed(db: Session, settings: Settings) -> None:
    if db.scalar(select(func.count()).select_from(KBArticle)) == 0:
        db.add_all(KBArticle(**a) for a in KB_ARTICLES)
    if db.scalar(select(func.count()).select_from(Order)) == 0:
        db.add_all(Order(**o) for o in ORDERS)
    if settings.admin_email and settings.admin_password:
        if len(settings.admin_password) < 12:
            log.warning("ADMIN_PASSWORD shorter than 12 characters; admin user not created")
        elif not db.scalar(select(AdminUser).where(AdminUser.email == settings.admin_email)):
            db.add(AdminUser(email=settings.admin_email, password_hash=hash_password(settings.admin_password)))
            log.info("Seeded admin user %s", mask_email(settings.admin_email))
    else:
        log.warning("ADMIN_EMAIL / ADMIN_PASSWORD not set; no admin user seeded")
    db.commit()
