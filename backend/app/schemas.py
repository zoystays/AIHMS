"""Pydantic schemas for request validation and API responses."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

NonEmptyStr50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
NonEmptyStr80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
NonEmptyStr100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NonEmptyStr120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class PropertyOut(BaseModel):
    """Property header and sidebar metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    city: str
    user_initial: str = "H"

    @field_validator("user_initial", mode="before")
    @classmethod
    def _default_initial(cls, v):
        return v or "H"


class RatePlanOut(BaseModel):
    """Rate plan definition inside a room type."""

    id: str
    label: str
    bold: bool
    base: int


class RoomDayInventoryOut(BaseModel):
    """Availability and occupancy metrics for one room type on one date."""

    date: date
    available_rooms: int
    occupancy_pct: int
    sold_rooms: int = 0
    booking_rooms: int = 0
    booking_count: int = 0
    blocked_rooms: int = 0
    bookings: list[dict[str, Any]] = []


class RoomTypeRatesOut(BaseModel):
    """Room type details, its rate plans, and its daily inventory."""

    id: str
    name: str
    total_rooms: int
    rates: list[RatePlanOut]
    availability: list[RoomDayInventoryOut]


class RatesGridResponse(BaseModel):
    """Complete payload for the Update Rates table."""

    property: PropertyOut
    start_date: date
    days: int
    dates: list[date]
    room_types: list[RoomTypeRatesOut]
    rates: dict[str, int]


class RateUpdateItem(BaseModel):
    """Single cell update submitted by Publish Rates."""

    rate_plan_id: str = Field(..., min_length=1, max_length=50)
    room_type_id: str | None = Field(default=None, max_length=50)
    stay_date: date
    rate: int = Field(..., ge=0, le=10_000_000)


class PublishRatesRequest(BaseModel):
    """Batch rate publish request."""

    property_id: int | None = Field(default=None, ge=1)
    updates: list[RateUpdateItem] = Field(..., min_length=1, max_length=1000)


class PublishRatesResponse(BaseModel):
    """Result returned after persisting published rates."""

    message: str
    updated_count: int
    published_at: datetime
    aiosell_sync: dict | None = None
    php_sync: dict | None = None


class CalendarScopeOut(BaseModel):
    """Available room scope tab for Calendar View."""

    id: str
    label: str


class CalendarDayOut(BaseModel):
    """Single day cell in the 6-week Calendar View grid."""

    date: date
    rate: int
    rooms: int
    occ: int
    tone: Literal["today", "pink", "yellow", "none"]


class CalendarResponse(BaseModel):
    """Complete payload for the Calendar View grid."""

    year: int
    month: int
    scope: str
    today: date
    scopes: list[CalendarScopeOut]
    days: list[CalendarDayOut]


class DateDetailRateOut(BaseModel):
    """Rate row displayed inside the Calendar Date Details popup."""

    room: str
    mealplan: str
    occupancy: str
    rate: int


class DateDetailInventoryOut(BaseModel):
    """Inventory row displayed inside the Calendar Date Details popup."""

    room: str
    inventory: int


class DateDetailsResponse(BaseModel):
    """Date Details modal payload for a selected calendar day."""

    stay_date: date
    dynamic_rates_on: bool
    inventory_reallocation_on: bool
    rates: list[DateDetailRateOut]
    inventory: list[DateDetailInventoryOut]


class RoomInventoryTypeOut(BaseModel):
    """Room type metadata for the Update Rooms grid."""

    id: str
    name: str
    total_rooms: int


class RoomsInventoryResponse(BaseModel):
    """Complete payload for the Update Rooms page."""

    start_date: date
    days: int
    dates: list[date]
    total_rooms: int
    room_types: list[RoomInventoryTypeOut]
    inventory: dict[str, int]
    daily_summary: dict[str, dict[str, int]] = {}


class RoomBlockCreateRequest(BaseModel):
    """Payload to block rooms for a room category and date range."""

    property_id: int | None = Field(default=None, ge=1)
    room_type_id: str = Field(..., min_length=1, max_length=50)
    physical_room_id: int | None = Field(default=None, ge=1)
    quantity: int = Field(..., ge=1, le=500)
    start_date: date
    end_date: date
    reason: str = Field(default="Maintenance", min_length=2, max_length=40)
    notes: str = Field(default="", max_length=255)


class RoomBlockOut(BaseModel):
    """Serialized room block record."""

    id: int
    property_id: int
    room_type_id: str
    room_name: str
    physical_room_id: int | None = None
    room_number: str | None = None
    quantity: int
    start_date: date
    end_date: date
    reason: str
    notes: str
    status: str
    created_by_user_id: int
    created_at: datetime
    released_at: datetime | None = None


class RoomBlockUnblockRequest(BaseModel):
    """Payload to unblock a specific quantity of blocked rooms for a room category and date range."""

    property_id: int | None = Field(default=None, ge=1)
    room_type_id: str = Field(..., min_length=1, max_length=50)
    physical_room_id: int | None = Field(default=None, ge=1)
    quantity: int = Field(..., ge=1, le=500)
    start_date: date
    end_date: date | None = None


class RoomBlockUnblockDateOut(BaseModel):
    """Authoritative per-date inventory summary returned after unblocking."""

    stay_date: date
    total_rooms: int
    sold_rooms: int
    blocked_rooms: int
    available_rooms: int


class RoomBlockUnblockResponse(BaseModel):
    """Response returned after unblocking rooms."""

    message: str
    room_type_id: str
    unblocked_quantity: int
    dates: list[RoomBlockUnblockDateOut]


class RoomInventoryUpdateItem(BaseModel):
    """Single room-date availability update submitted by Update Rooms."""

    room_type_id: str = Field(..., min_length=1, max_length=50)
    stay_date: date
    available_rooms: int = Field(..., ge=0)


class SaveRoomsInventoryRequest(BaseModel):
    """Batch availability update payload."""

    property_id: int | None = Field(default=None, ge=1)
    updates: list[RoomInventoryUpdateItem] = Field(..., min_length=1, max_length=1000)


class SaveRoomsInventoryResponse(BaseModel):
    """Result returned after persisting room availability updates."""

    message: str
    updated_count: int
    updated_at: datetime
    aiosell_sync: dict | None = None
    php_sync: dict | None = None


class BulkRatePlanOptionOut(BaseModel):
    """Rate plan option for Bulk Update Rate mode."""

    id: str
    room_id: str
    label: str
    bold: bool
    base: int


class BulkUpdateOptionsResponse(BaseModel):
    """Room types and rate plans loaded from MySQL for Bulk Update."""

    room_types: list[RoomInventoryTypeOut]
    rate_plans: list[BulkRatePlanOptionOut]
    current_inventory: dict[str, int] = Field(default_factory=dict)
    current_rates: dict[str, int] = Field(default_factory=dict)
    channels: list[str] = Field(default_factory=list)
    aiosell_configured: bool = False
    aiosell_missing_fields: list[str] = Field(default_factory=list)
    current_rate_restrictions: dict[str, dict] = Field(default_factory=dict)
    current_inventory_restrictions: dict[str, dict] = Field(default_factory=dict)


class BulkInventoryItemIn(BaseModel):
    """Single room availability target for Bulk Update Inventory."""

    room_type_id: str = Field(..., min_length=1, max_length=50)
    count: int = Field(..., ge=0)


class BulkInventoryRequest(BaseModel):
    """Bulk inventory update across a date range."""

    from_date: date
    to_date: date
    items: list[BulkInventoryItemIn] = Field(..., min_length=1, max_length=100)


class BulkRateItemIn(BaseModel):
    """Single rate plan target for Bulk Update Rate."""

    rate_plan_id: str = Field(..., min_length=1, max_length=50)
    rate: int = Field(..., ge=0, le=10_000_000)


class BulkRatesRequest(BaseModel):
    """Bulk rate update across a date range and selected weekdays."""

    from_date: date
    to_date: date
    weekdays: list[Literal["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]] = Field(
        ..., min_length=1
    )
    items: list[BulkRateItemIn] = Field(..., min_length=1, max_length=200)


class BulkUpdateResponse(BaseModel):
    """Result returned after a bulk update operation."""

    message: str
    updated_count: int
    updated_at: datetime
    aiosell_sync: dict = Field(default_factory=dict)


class BookingAmountBreakupOut(BaseModel):
    """Financial breakup displayed in Amount Breakup modal and CSV export."""

    amount_before_tax: float
    tax: float
    amount_after_tax: float
    commission: float
    commission_pct: float
    net_before_tax: float
    net_after_tax: float
    tds: float
    tcs: float
    to_be_paid_by_customer: float
    ota_to_pay_hotel: float
    hotel_to_pay_ota: float
    extra_charges: float


class LiveBookingOut(BaseModel):
    """Single reservation record returned for the Live Bookings table and popups."""

    booking_id: str
    channel: str
    business_segment: str
    customer_name: str
    customer_email: str
    customer_phone: str
    payment_mode: str
    payment_status: str = "unpaid"
    state: str
    is_tentative: bool = False
    tentative_expires_at: datetime | None = None
    inventory_deducted: bool = False
    inventory_restored: bool = False
    booked_on: datetime
    last_updated_at: datetime
    checkin_date: date
    checkout_date: date
    room_id: str
    room_name: str
    rate_plan_id: str
    num_room_nights: int
    num_rooms: int
    pax: int
    meal_plan: str
    occupancy_code: str
    total_price: float
    special_requests: str | None = None
    is_eligible_for_no_show: bool
    can_cancel: bool
    amount_breakup: BookingAmountBreakupOut


class LiveBookingsListResponse(BaseModel):
    """Live Bookings query payload."""

    from_date: date
    to_date: date
    filter_by: Literal["booking", "checkin", "noshow", "stay", "checkout"]
    cancelled: bool
    total: int
    bookings: list[LiveBookingOut]


class CreateBookingRequest(BaseModel):
    """Payload to create a reservation from the Create Reservation view."""

    property_id: int | None = Field(default=None, ge=1)
    room_type_id: NonEmptyStr50
    rate_plan_id: NonEmptyStr50
    checkin_date: date
    checkout_date: date
    num_rooms: int = Field(default=1, ge=1, le=50)
    pax: int = Field(default=1, ge=1, le=20)
    num_adults: int | None = Field(default=None, ge=1, le=20)
    num_children: int = Field(default=0, ge=0, le=20)
    booked_by: str | None = Field(default=None, max_length=100)
    channel: str = Field(default="Direct", min_length=1, max_length=60)
    payment_mode: Literal["Postpaid", "Prepaid"] = "Postpaid"
    per_day_rate: float | None = Field(default=None, ge=0)
    total_rate: float | None = Field(default=None, ge=0)
    customer_name: NonEmptyStr120
    customer_email: str = Field(default="", max_length=160)
    customer_phone: str = Field(default="", max_length=40)
    address_line1: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, max_length=80)
    zip_code: str | None = Field(default=None, max_length=20)
    special_requests: str | None = Field(default=None, max_length=1000)
    discount_value: float = Field(default=0, ge=0, le=100)
    partial_payment_amount: float = Field(default=0, ge=0)
    partial_payment_mode: str | None = Field(default=None, max_length=40)
    partial_payment_company: str | None = Field(default=None, max_length=120)
    partial_payment_comments: str | None = Field(default=None, max_length=255)
    expiration_mins: int | None = Field(default=None, ge=1)
    send_payment_link: bool = False
    payment_link_amount: float | None = Field(default=None, ge=0)


class CreateReservationPlanOut(BaseModel):
    """Rate plan pricing option for Create Reservation."""

    rate_plan_id: str
    mealplan: str
    occupancy_code: str
    num_guests: int
    per_day_rate: float
    total_rate: float


class CreateReservationRoomOut(BaseModel):
    """Room type availability and rate plans for Create Reservation."""

    room_id: str
    room_name: str
    max_available_rooms: int
    mealplans: list[str]
    guests_allowed: list[int]
    rateplans: list[CreateReservationPlanOut]


class CreateReservationInfoResponse(BaseModel):
    """Dynamic stay pricing and room availability for Create Reservation."""

    checkin_date: date
    checkout_date: date
    nights: int
    rooms: list[CreateReservationRoomOut]


class HotelSettingsOut(BaseModel):
    """Hotel Details and Bookings settings payload."""

    property_id: int
    name: str
    city: str
    user_initial: str
    address: str
    state: str
    country_code: str
    pin_code: str
    google_map_location: str
    currency: str
    timezone: str
    latitude: str
    longitude: str
    phone: str
    email: str
    website: str
    google_review_link: str
    bank_name: str
    account_name: str
    account_no: str
    ifsc_code: str
    show_ota_breakup: bool
    delink_base_rate: bool
    whatsapp_connected: bool


class HotelDetailsUpdateRequest(BaseModel):
    """Payload to update Hotel Details from Settings -> Hotel."""

    name: NonEmptyStr120
    address: str = Field(default="", max_length=1000)
    city: NonEmptyStr80
    state: str = Field(default="", max_length=80)
    country_code: str = Field(default="IN", max_length=10)
    pin_code: str = Field(default="", max_length=20)
    google_map_location: str = Field(default="", max_length=255)
    currency: str = Field(default="INR", max_length=10)
    timezone: str = Field(default="Asia/Kolkata", max_length=60)
    latitude: str = Field(default="", max_length=40)
    longitude: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=160)
    website: str = Field(default="", max_length=255)
    google_review_link: str = Field(default="", max_length=255)
    bank_name: str = Field(default="", max_length=120)
    account_name: str = Field(default="", max_length=120)
    account_no: str = Field(default="", max_length=60)
    ifsc_code: str = Field(default="", max_length=30)


class BookingsSettingUpdateRequest(BaseModel):
    """Payload to update Show OTA Breakup setting."""

    show_ota_breakup: bool


class RateplanSettingRow(BaseModel):
    """Single row in Settings -> RatePlans table."""

    id: int | None = None
    code: str = ""
    room_id: NonEmptyStr50
    occupancy: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    mealplan_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16)]
    colour_code: str = Field(default="", max_length=40)
    num_meals: int = Field(default=1, ge=0, le=20)
    base_rate: int = Field(..., ge=0, le=10_000_000)
    increment_amt: int = Field(default=0, ge=-1_000_000, le=10_000_000)
    ratio: float = Field(default=1.0, ge=0, le=100)
    is_selected: bool = True


class SaveRateplansRequest(BaseModel):
    """Batch save for Settings -> RatePlans."""

    rateplans: list[RateplanSettingRow] = Field(..., min_length=1, max_length=100)


class RateplanConfigUpdateRequest(BaseModel):
    """Payload to update Delink from Base Rate."""

    delink_base_rate: bool


class SettingsResponse(BaseModel):
    """Complete Settings payload for Hotel, RatePlans, and WhatsApp tabs."""

    hotel: HotelSettingsOut
    rooms: list[RoomInventoryTypeOut]
    rateplans: list[RateplanSettingRow]


class SettingsMessageResponse(BaseModel):
    """Standard settings mutation response."""

    message: str
    hotel: HotelSettingsOut | None = None


class OnboardRatePlanIn(BaseModel):
    """Rate plan selection submitted per room category during onboarding."""

    rate_type_code: NonEmptyStr50
    rate: int = Field(default=0, ge=0, le=10_000_000)
    meal_inclusions: str = Field(default="", max_length=500)


class OnboardRoomIn(BaseModel):
    """Room row submitted inside Onboard New Property."""

    name: NonEmptyStr100
    num_rooms: int = Field(..., ge=1, le=500)
    max_guests: int = Field(..., ge=1, le=10)
    included_adults: int | None = Field(default=None, ge=1, le=10)
    rate_type: str = Field(default="Rooms Only (EP)", max_length=60)
    rate: int = Field(default=0, ge=0, le=10_000_000)
    rate_plans: list[OnboardRatePlanIn] = Field(default_factory=list, max_length=8)
    extra_adult_rate: int = Field(default=0, ge=0, le=10_000_000)
    room_numbers: str = Field(default="", max_length=255)


class OnboardOwnerIn(BaseModel):
    """Hotel Owner account created and linked during property onboarding."""

    full_name: NonEmptyStr120
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=160)]
    phone_number: NonEmptyStr50
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class OnboardPropertyRequest(BaseModel):
    """Complete payload for Settings -> Onboard New Property modal."""

    select_property: str = Field(default="", max_length=160)
    hotel_name: NonEmptyStr120
    country_code: str = Field(default="IN", max_length=10)
    address: str = Field(default="", max_length=1000)
    city: NonEmptyStr80
    state: str = Field(default="", max_length=80)
    currency: str = Field(default="INR", max_length=10)
    timezone: str = Field(default="Asia/Kolkata", max_length=60)
    mobile: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=160)
    pin_code: str = Field(default="", max_length=20)
    website: str = Field(default="", max_length=255)
    google_maps_location: str = Field(default="", max_length=255)
    latitude: str = Field(default="", max_length=40)
    longitude: str = Field(default="", max_length=40)
    google_map_share_link: str = Field(default="", max_length=255)
    google_review_link: str = Field(default="", max_length=255)
    google_pos: str = Field(default="", max_length=100)
    category: NonEmptyStr80
    slug: str = Field(default="", max_length=80)
    rooms: list[OnboardRoomIn] = Field(..., min_length=1, max_length=50)
    owner: OnboardOwnerIn | None = None


class OnboardPropertyResponse(BaseModel):
    """Response returned after onboarding a new property in MySQL."""

    message: str
    property_id: int
    slug: str = ""
    category: str = ""
    onboarding_url: str = ""
    rooms_created: int
    physical_rooms_created: int = 0
    owner_id: int | None = None


class ChangePasswordRequest(BaseModel):
    """Payload to update account password from Navbar -> Change Password."""

    current_password: str = Field(default="", max_length=128)
    new_password: str = Field(..., min_length=4, max_length=128)
    confirm_new_password: str = Field(..., min_length=4, max_length=128)


class UserProfileOut(BaseModel):
    """Navbar user profile info."""

    username: str


class BookingMutationResponse(BaseModel):
    """Response returned after creating, cancelling, or marking a booking no-show."""

    message: str
    booking: LiveBookingOut


class OwnedPropertySummary(BaseModel):
    """Minimal property summary for multi-hotel HOTEL_OWNER accounts."""

    property_id: int
    property_name: str
    city: str = ""
    slug: str = ""
    is_primary: bool = False
    approval_status: Literal["pending", "approved", "rejected"] = "approved"
    is_active: bool = True


class HotelApprovalUpdateRequest(BaseModel):
    """Super Admin independent approval/rejection payload for a property."""

    approval_status: Literal["pending", "approved", "rejected"]


class AuthUserOut(BaseModel):
    subscription: HotelSubscriptionSummary | None = None
    """Authenticated user representation returned to the frontend (never includes password_hash)."""

    id: int
    property_id: int | None = None
    full_name: str
    username: str
    email: str
    phone_number: str
    role: Literal[
        "SUPER_ADMIN",
        "ADMIN",
        "HOTEL_OWNER",
        "HOTEL_ADMIN_USER",
        "HOTEL_USER",
        "super_admin",
        "hotel_admin",
        "hotel_owner",
        "staff",
    ]
    permissions: list[str]
    account_status: Literal["active", "pending", "suspended"]
    must_change_password: bool = False
    needs_property_assignment: bool = False
    owned_properties: list[OwnedPropertySummary] = []
    created_at: datetime


class SetupStatusResponse(BaseModel):
    """Indicates whether initial Super Admin setup is still required."""

    needs_setup: bool


class RegisterRequest(BaseModel):
    """User registration request payload."""

    full_name: NonEmptyStr120
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=160)]
    phone_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=40)]
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Login request accepting email or username plus password."""

    identifier: NonEmptyStr120
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class HotelAccessContextOut(BaseModel):
    """Backend-validated hotel access context for Super Admin Hotel Access Mode."""

    is_super_admin_hotel_mode: bool = True
    property_id: int
    property_name: str
    city: str = ""


class AuthSessionResponse(BaseModel):
    """Authenticated session response carrying user profile & permissions."""

    message: str
    user: AuthUserOut
    hotel_access: HotelAccessContextOut | None = None


class UnifiedLoginResponse(BaseModel):
    """Unified login response carrying backend-identified account type and redirect target."""

    message: str
    account_type: Literal[
        "SUPER_ADMIN",
        "ADMIN",
        "HOTEL_OWNER",
        "HOTEL_ADMIN_USER",
        "HOTEL_USER",
        "super_admin",
        "hotel_owner",
        "hotel_admin",
        "staff",
        "platform_sub_user",
        "hotel_sub_user",
    ]
    redirect_to: str
    user: AuthUserOut | None = None
    hotel_access: HotelAccessContextOut | None = None
    platform_user: dict[str, Any] | None = None
    hotel_staff_user: dict[str, Any] | None = None


class AuthMessageResponse(BaseModel):
    """Generic authentication action message."""

    message: str


class ForgotPasswordRequest(BaseModel):
    """Forgot-password trigger payload."""

    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=160)]


class ResetPasswordRequest(BaseModel):
    """Password reset completion payload."""

    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=16, max_length=256)]
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class AuthChangePasswordRequest(BaseModel):
    """Authenticated user password change payload."""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_new_password: str = Field(..., min_length=8, max_length=128)


class HotelOwnerResetPasswordRequest(BaseModel):
    """Hotel Owner password change payload from the login Reset Password flow."""

    identifier: NonEmptyStr120
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_new_password: str = Field(..., min_length=8, max_length=128)


class AdminCreateUserRequest(BaseModel):
    """Super Admin user creation payload."""

    full_name: NonEmptyStr120
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=160)]
    phone_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=40)]
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal[
        "SUPER_ADMIN",
        "ADMIN",
        "HOTEL_OWNER",
        "HOTEL_ADMIN_USER",
        "HOTEL_USER",
        "super_admin",
        "hotel_admin",
        "hotel_owner",
        "staff",
    ] = "HOTEL_USER"
    property_id: int | None = Field(default=None, ge=1)
    permissions: list[str] | None = None
    account_status: Literal["active", "pending", "suspended"] = "active"


class AdminUpdateUserRequest(BaseModel):
    """Super Admin user approval / role / permissions update payload."""

    role: (
        Literal[
            "SUPER_ADMIN",
            "ADMIN",
            "HOTEL_OWNER",
            "HOTEL_ADMIN_USER",
            "HOTEL_USER",
            "super_admin",
            "hotel_admin",
            "hotel_owner",
            "staff",
        ]
        | None
    ) = None
    property_id: int | None = Field(default=None, ge=1)
    account_status: Literal["active", "pending", "suspended"] | None = None
    permissions: list[str] | None = None


class AdminUsersListResponse(BaseModel):
    """List of system users for Super Admin management."""

    users: list[AuthUserOut]


class RatePublishLogEntryOut(BaseModel):
    """Single published rate entry expanded from MySQL rate_publish_logs."""

    entry_key: str
    log_id: int
    published_at: datetime
    property_name: str
    room_type: str
    rate_plan_code: str
    rate_plan: str
    stay_date: str
    rate: int
    updated_count: int
    status: Literal["Success"]
    details: str


class RatePublishLogsResponse(BaseModel):
    """Paginated rate publish history response."""

    total: int
    page: int
    page_size: int
    total_pages: int
    logs: list[RatePublishLogEntryOut]


class BulkRestrictionsOptionsResponse(BaseModel):
    """Properties, room types, and rate plans for Bulk Update Restrictions."""

    properties: list[PropertyOut]
    room_types: list[RoomInventoryTypeOut]
    rate_plans: list[BulkRatePlanOptionOut]


class BulkRestrictionApplyRequest(BaseModel):
    """Bulk restriction update across date range, weekdays, and rate plans."""

    property_id: int | None = None
    rate_plan_ids: list[NonEmptyStr50] = Field(..., min_length=1, max_length=200)
    from_date: date
    to_date: date
    weekdays: list[Literal["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]] = Field(
        ..., min_length=1
    )
    apply_stop_sell: bool = False
    stop_sell: bool = False
    apply_min_stay: bool = False
    min_stay: int | None = Field(default=None, ge=1, le=365)
    apply_max_stay: bool = False
    max_stay: int | None = Field(default=None, ge=1, le=365)
    apply_cta: bool = False
    closed_to_arrival: bool = False
    apply_ctd: bool = False
    closed_to_departure: bool = False


class DailyRestrictionOut(BaseModel):
    """Saved restriction record for a rate plan and date."""

    rate_plan_id: str
    rate_plan_label: str
    room_name: str
    stay_date: date
    stop_sell: bool
    min_stay: int | None = None
    min_stay_arrival: int | None = None
    max_stay: int | None = None
    max_stay_arrival: int | None = None
    exact_stay_arrival: int | None = None
    min_advance_reservation: int | None = None
    max_advance_reservation: int | None = None
    closed_to_arrival: bool
    closed_to_departure: bool


class DailyRestrictionsListResponse(BaseModel):
    """List of saved restrictions matching the selected filter."""

    restrictions: list[DailyRestrictionOut]


class BulkRestrictionApplyResponse(BaseModel):
    """Result returned after applying bulk restrictions."""

    message: str
    updated_count: int
    dates_count: int
    plans_count: int


class BulkRateRestrictionItemIn(BaseModel):
    """Per-rate-plan restriction row submitted from Bulk Update -> Restrictions (Rates)."""

    rate_plan_id: str = Field(..., min_length=1, max_length=50)
    stop_sell: bool = False
    close_on_arrival: bool = False
    close_on_departure: bool = False
    min_stay: int | None = Field(default=None, ge=1, le=365)
    min_stay_arrival: int | None = Field(default=None, ge=1, le=365)
    max_stay: int | None = Field(default=None, ge=1, le=365)
    max_stay_arrival: int | None = Field(default=None, ge=1, le=365)
    exact_stay_arrival: int | None = Field(default=None, ge=1, le=365)
    min_advance_reservation: int | None = Field(default=None, ge=0, le=730)
    max_advance_reservation: int | None = Field(default=None, ge=0, le=730)


class BulkRateRestrictionsRequest(BaseModel):
    """Bulk Restrictions (Rates) submission payload."""

    from_date: date
    to_date: date
    weekdays: list[Literal["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]] = Field(
        ..., min_length=1
    )
    channels: list[str] = Field(default_factory=list)
    based_on: str | None = None
    enabled_columns: list[str] = Field(default_factory=list)
    items: list[BulkRateRestrictionItemIn] = Field(..., min_length=1, max_length=200)


class BulkInventoryRestrictionItemIn(BaseModel):
    """Per-room-type restriction row submitted from Bulk Update -> Restrictions (Inventory)."""

    room_type_id: str = Field(..., min_length=1, max_length=50)
    stop_sell: bool = False
    close_on_arrival: bool = False
    close_on_departure: bool = False
    min_stay: int | None = Field(default=None, ge=1, le=365)
    max_stay: int | None = Field(default=None, ge=1, le=365)


class BulkInventoryRestrictionsRequest(BaseModel):
    """Bulk Restrictions (Inventory) submission payload."""

    from_date: date
    to_date: date
    weekdays: list[Literal["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]] = Field(
        ..., min_length=1
    )
    channels: list[str] = Field(default_factory=list)
    based_on: str | None = None
    enabled_columns: list[str] = Field(default_factory=list)
    items: list[BulkInventoryRestrictionItemIn] = Field(..., min_length=1, max_length=100)


class BulkRestrictionsSaveResponse(BaseModel):
    """Result returned after saving restrictions in TiDB Cloud and checking Aiosell sync."""

    message: str
    updated_count: int
    dates_count: int
    updated_at: datetime
    aiosell_sync: dict = Field(default_factory=dict)


class InventoryRestrictionOut(BaseModel):
    """Saved room-type inventory restriction record."""

    room_type_id: str
    room_name: str
    physical_room_id: int | None = None
    room_number: str | None = None
    stay_date: date
    stop_sell: bool
    close_on_arrival: bool
    close_on_departure: bool
    min_stay: int | None = None
    max_stay: int | None = None
    updated_at: datetime


class RestrictionLogsResponse(BaseModel):
    """Combined restriction records for Restriction Calendar and Restriction Logs modals."""

    rate_restrictions: list[DailyRestrictionOut]
    inventory_restrictions: list[InventoryRestrictionOut]


class HotelSubscriptionSummary(BaseModel):
    """Subscription status summary returned in auth and Super Admin hotel responses."""

    status: str
    start_date: date | None = None
    expiry_date: date | None = None
    is_active: bool = False
    days_remaining: int = 0


class HotelSubscriptionActivateRequest(BaseModel):
    """Payload to activate or set a hotel subscription."""

    months: int = Field(default=1, ge=1, le=60)
    reason: str = Field(default="", max_length=255)


class HotelSubscriptionExtendRequest(BaseModel):
    """Payload to extend/renew a hotel subscription."""

    months: int = Field(default=1, ge=1, le=60)
    reason: str = Field(default="", max_length=255)


class HotelSubscriptionAuditOut(BaseModel):
    """Audit log entry for hotel subscription changes."""

    id: int
    subscription_id: int
    property_id: int
    action: str
    previous_expiry_date: date | None = None
    new_expiry_date: date | None = None
    previous_status: str | None = None
    new_status: str | None = None
    reason: str | None = None
    changed_by_user_id: int | None = None
    changed_by_identifier: str | None = None
    created_at: datetime
