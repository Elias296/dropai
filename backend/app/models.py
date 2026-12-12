"""Database tables.

Every table that can hold test data has ``is_simulated``. Simulated rows are
only counted in metrics while simulation mode is on, and they are always
shown with a SIM badge in the dashboard.
"""
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def JSONField(default_factory=dict) -> Any:  # noqa: N802 - reads like a type
    return Field(default_factory=default_factory, sa_column=Column(JSON))


def TextField(default: str = "") -> Any:  # noqa: N802
    return Field(default=default, sa_column=Column(Text))


class AppSetting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: dict = JSONField()
    updated_at: datetime = Field(default_factory=utcnow)


class Secret(SQLModel, table=True):
    name: str = Field(primary_key=True)
    encrypted_value: str
    updated_at: datetime = Field(default_factory=utcnow)
    last_test_ok: Optional[bool] = None
    last_test_message: str = ""
    last_test_at: Optional[datetime] = None


class Product(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    keyword: str = ""
    category: str = ""
    description: str = TextField()
    source: str = "manual"  # manual | cj | aliexpress | ebay | simulation | csv
    source_id: str = ""
    source_url: str = ""
    image_url: str = ""
    images: list = JSONField(list)
    purchase_price: Optional[float] = None  # in EUR (converted)
    purchase_currency: str = "EUR"
    purchase_price_original: Optional[float] = None
    shipping_cost: Optional[float] = None  # EUR to the main market
    shipping_days_min: Optional[int] = None
    shipping_days_max: Optional[int] = None
    market_price: Optional[float] = None  # observed market price (e.g. eBay median), EUR
    market_price_source: str = ""
    target_price: Optional[float] = None  # our planned gross sale price, EUR
    sample_tested: bool = False  # user confirmed a physical sample
    supplier_rating: Optional[float] = None  # 0-5 if a platform provides one
    signals: dict = JSONField()  # raw measured signals with source + timestamp
    score: Optional[float] = None
    score_coverage: Optional[float] = None
    score_breakdown: list = JSONField(list)
    score_summary: str = TextField()
    compliance: dict = JSONField()
    status: str = "candidate"  # candidate | approved | listed | rejected | blocked
    notes: str = TextField()
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Supplier(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    platform: str = "manual"  # cj | aliexpress | manual | simulation
    country: str = ""
    rating: Optional[float] = None
    contact: str = ""
    notes: str = TextField()
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class SupplierOffer(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    supplier_id: Optional[int] = Field(default=None, foreign_key="supplier.id")
    platform: str = "manual"
    external_id: str = ""  # e.g. CJ pid
    variant_id: str = ""  # e.g. CJ vid
    title: str = ""
    price: Optional[float] = None  # EUR
    price_original: Optional[float] = None
    currency: str = "EUR"
    shipping_cost: Optional[float] = None
    shipping_method: str = ""
    shipping_days_min: Optional[int] = None
    shipping_days_max: Optional[int] = None
    ship_from: str = ""
    stock: Optional[int] = None
    url: str = ""
    active: bool = False  # the offer currently used for fulfilment
    last_checked: Optional[datetime] = None
    is_simulated: bool = False


class PriceHistory(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    offer_id: int = Field(foreign_key="supplieroffer.id", index=True)
    price: Optional[float] = None
    shipping_cost: Optional[float] = None
    stock: Optional[int] = None
    checked_at: datetime = Field(default_factory=utcnow)
    is_simulated: bool = False


class Trend(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    keyword: str = Field(index=True)
    geo: str = ""
    source: str = "google_trends_rss"
    traffic: str = ""  # as reported, e.g. "1000+"
    commerce_relevant: bool = False
    url: str = ""
    news: list = JSONField(list)
    fetched_at: datetime = Field(default_factory=utcnow)


class Store(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    slug: str = Field(index=True, unique=True)
    platform: str = "own"  # own | shopify | woocommerce
    niche: str = ""
    language: str = "de"
    currency: str = "EUR"
    brand: dict = JSONField()  # name, tagline, palette, logo_svg, font
    pages: dict = JSONField()  # home, about, seo, categories
    faq: list = JSONField(list)
    legal: dict = JSONField()  # impressum, privacy, terms, withdrawal, shipping (DRAFTS)
    legal_reviewed: bool = False
    legal_reviewed_at: Optional[datetime] = None
    published: bool = False
    generated_by: str = ""  # llm provider or "template"
    is_simulated: bool = False  # created by the demo; removed with the test data
    created_at: datetime = Field(default_factory=utcnow)


class StoreProduct(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    product_id: int = Field(foreign_key="product.id")
    slug: str
    title: str
    description: str = TextField()
    bullets: list = JSONField(list)
    price: float = 0.0  # gross sale price
    category: str = ""
    seo_title: str = ""
    seo_description: str = ""
    images: list = JSONField(list)
    published: bool = True
    external_id: str = ""  # Shopify / WooCommerce id after sync
    generated_by: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Customer(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    name: str = ""
    country: str = ""
    language: str = ""
    marketing_consent: bool = False
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class Order(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    number: str = Field(index=True, unique=True)
    store_id: Optional[int] = Field(default=None, foreign_key="store.id")
    customer_id: Optional[int] = Field(default=None, foreign_key="customer.id")
    channel: str = "own"  # own | shopify | woocommerce | manual
    external_id: str = ""
    status: str = "new"  # new | forwarded | shipped | delivered | cancelled | refunded | returned
    payment_status: str = "pending"  # pending | paid | refunded | partially_refunded | simulated
    payment_provider: str = ""
    payment_ref: str = ""
    currency: str = "EUR"
    country: str = "DE"
    subtotal: float = 0.0  # gross item total
    shipping_charged: float = 0.0
    total: float = 0.0  # gross paid by customer
    vat_rate: float = 0.0
    payment_fee: float = 0.0
    platform_fee: float = 0.0
    supplier_cost: float = 0.0
    supplier_shipping_cost: float = 0.0
    refunded_amount: float = 0.0
    shipping_address: dict = JSONField()
    supplier_order_id: str = ""
    tracking_number: str = ""
    carrier: str = ""
    tracking_status: str = ""
    tracking_info: dict = JSONField()
    delivery_days_min: Optional[int] = None
    delivery_days_max: Optional[int] = None
    confirmation_sent: bool = False
    utm: dict = JSONField()
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    forwarded_at: Optional[datetime] = None
    shipped_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None


class OrderItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id", index=True)
    product_id: Optional[int] = Field(default=None, foreign_key="product.id")
    store_product_id: Optional[int] = Field(default=None, foreign_key="storeproduct.id")
    title: str
    quantity: int = 1
    unit_price: float = 0.0  # gross
    unit_cost: float = 0.0  # supplier price EUR
    variant_id: str = ""


class ReturnRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id", index=True)
    reason: str = TextField()
    status: str = "requested"  # requested | approved | received | refunded | rejected
    refund_amount: float = 0.0
    return_shipping_cost: float = 0.0
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class Ticket(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    customer_email: str = ""
    customer_name: str = ""
    order_number: str = ""
    subject: str = ""
    message: str = TextField()
    channel: str = "email"  # email | contact_form | manual
    language: str = ""
    intent: str = ""
    sentiment: str = ""
    status: str = "open"  # open | draft_ready | awaiting_approval | answered | escalated | closed
    draft_reply: str = TextField()
    facts_used: dict = JSONField()
    escalation_reason: str = ""
    thread: list = JSONField(list)
    generated_by: str = ""
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class ContentPost(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: Optional[int] = Field(default=None, foreign_key="product.id")
    store_id: Optional[int] = Field(default=None, foreign_key="store.id")
    campaign: str = ""
    platform: str  # tiktok | instagram_reels | youtube_shorts | pinterest | facebook
    kind: str = "video"  # video | image | pin | post
    variant: str = "A"
    angle: str = ""  # hook strategy, e.g. problem-solution
    hook: str = ""
    script: list = JSONField(list)  # scenes
    caption: str = TextField()
    hashtags: list = JSONField(list)
    hashtag_sources: dict = JSONField()
    compliance: dict = JSONField()
    media_path: str = ""
    media_kind: str = ""
    scheduled_for: Optional[datetime] = None
    status: str = "draft"  # draft | awaiting_approval | published | exported | failed
    external_id: str = ""
    utm_content: str = ""
    metrics: dict = JSONField()  # entered manually or pulled via API
    metrics_source: str = ""
    generated_by: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    published_at: Optional[datetime] = None


class Expense(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    date: datetime = Field(default_factory=utcnow)
    category: str = "other"  # ads | hosting | ai | tools | samples | fees | tax | other
    amount: float = 0.0  # EUR
    description: str = ""
    product_id: Optional[int] = Field(default=None, foreign_key="product.id")
    is_simulated: bool = False


class Action(SQLModel, table=True):
    """Every outward side effect passes through this queue (approval gate)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    type: str = Field(index=True)
    title: str
    description: str = TextField()
    payload: dict = JSONField()
    risk: str = "medium"  # low | medium | high
    status: str = "pending"  # pending | approved | rejected | executed | failed | blocked
    requested_by: str = "user"
    decided_by: str = ""
    simulated: bool = False
    result: dict = JSONField()
    created_at: datetime = Field(default_factory=utcnow)
    decided_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None


class AgentRun(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    agent: str = Field(index=True)
    task: str
    trigger: str = "manual"  # manual | schedule | manager
    status: str = "running"  # running | success | error | blocked
    params: dict = JSONField()
    output: dict = JSONField()
    summary: str = TextField()
    log: list = JSONField(list)
    llm_used: str = ""
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None


class Notification(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    level: str = "info"  # info | warning | critical
    title: str
    message: str = TextField()
    link: str = ""
    source: str = ""
    read: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class Issue(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str  # e.g. order_not_forwarded, tracking_missing, low_margin, stock_low
    severity: str = "warning"
    entity_type: str = ""
    entity_id: Optional[int] = None
    title: str
    description: str = TextField()
    suggestion: str = TextField()
    status: str = "open"  # open | resolved | ignored
    created_at: datetime = Field(default_factory=utcnow)


class Automation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    name: str
    description: str = ""
    agent: str
    task: str
    params: dict = JSONField()
    interval_minutes: int = 360
    enabled: bool = False
    last_run_at: Optional[datetime] = None
    last_status: str = ""


class VisitEvent(SQLModel, table=True):
    """Cookieless, aggregate storefront analytics. No IP, no identifiers."""

    id: Optional[int] = Field(default=None, primary_key=True)
    store_id: int = Field(foreign_key="store.id", index=True)
    event: str = "pageview"  # pageview | add_to_cart | checkout_start | purchase
    path: str = ""
    entry: bool = False  # first page of a visit (external or no referrer)
    utm_source: str = ""
    utm_medium: str = ""
    utm_campaign: str = ""
    utm_content: str = ""
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Review(SQLModel, table=True):
    """Only real customers with a delivered order can leave a review."""

    id: Optional[int] = Field(default=None, primary_key=True)
    store_product_id: int = Field(foreign_key="storeproduct.id", index=True)
    order_id: int = Field(foreign_key="order.id")
    rating: int
    text: str = TextField()
    author: str = ""
    approved: bool = False  # moderation only for spam/insults, not for rating
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utcnow)
