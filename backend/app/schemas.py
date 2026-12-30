import re
from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.accounts import normalize_phone
from app.models import UserRole
from app.shops import make_slug


def blank_to_none(value: object) -> object:
    return (value.strip() or None) if isinstance(value, str) else value


def validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (KeyError, ValueError, OSError) as exc:
        raise ValueError("fuso horário inválido; use, por exemplo, America/Fortaleza") from exc
    return value


def collapse_spaces(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


Email = Annotated[str, Field(max_length=320, pattern=r"^[^@\s<>\"]+@[^@\s<>\"]+\.[^@\s<>\"]+$")]
OptionalEmail = Annotated[Email | None, BeforeValidator(blank_to_none)]


def validate_phone(value: str) -> str:
    phone = normalize_phone(value)
    if not re.fullmatch(r"[1-9][1-9](9\d{8}|[2-5]\d{7})", phone):
        raise ValueError("informe o telefone com DDD, por exemplo (85) 99999-0000")
    return phone


def validate_username(value: str) -> str:
    username = value.lower()
    if not re.fullmatch(r"[a-z][a-z0-9._-]{2,29}", username):
        raise ValueError(
            "o nome de usuário deve ter de 3 a 30 caracteres, começar com letra e não ter espaços nem acentos"
        )
    return username


Phone = Annotated[str, Field(max_length=30), AfterValidator(validate_phone)]
OptionalPhone = Annotated[Phone | None, BeforeValidator(blank_to_none)]
RequiredPhone = Annotated[Phone, BeforeValidator(blank_to_none)]
OptionalUsername = Annotated[Annotated[str, AfterValidator(validate_username)] | None, BeforeValidator(blank_to_none)]
NULLABLE_PATCH_FIELDS = {
    "username",
    "email",
    "phone",
    "description",
    "custom_open_time",
    "custom_close_time",
    "label",
    "current_password",
    "lunch_start",
    "lunch_end", "reminder_message", "cancellation_message",
    "barber_email",
    "due_on",
    "monthly_price_cents",
}


class PatchModel(BaseModel):
    """Em PATCH, omitir um campo o preserva; null só vale para os campos opcionais."""

    @model_validator(mode="after")
    def reject_nulls(self) -> "PatchModel":
        for name in self.model_fields_set - NULLABLE_PATCH_FIELDS:
            if getattr(self, name) is None:
                raise ValueError(f"o campo {name} não pode ser vazio")
        return self


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: RequiredPhone
    username: OptionalUsername = None
    email: OptionalEmail = None
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str | None
    phone: str | None
    username: str | None = None
    role: UserRole
    is_active: bool
    avatar_id: UUID | None = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class PasswordChangeRequired(BaseModel):
    """A senha provisória confere, mas a sessão só abre depois de criar a definitiva."""

    password_change_token: str


class UpdateProfileRequest(PatchModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    username: OptionalUsername = None
    email: OptionalEmail = None
    phone: OptionalPhone = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    current_password: str | None = Field(default=None, min_length=1, max_length=128)


class PasswordResetRequest(BaseModel):
    email: Annotated[Email, BeforeValidator(blank_to_none)]


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20)
    password: str = Field(min_length=8, max_length=128)


class HealthResponse(BaseModel):
    status: str
    environment: str
    database: str = "not_checked"


class ServiceBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price_cents: int = Field(ge=0)
    duration_minutes: int = Field(gt=0, le=1440)


class ServiceCreate(ServiceBase):
    pass


class ServiceUpdate(PatchModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price_cents: int | None = Field(default=None, ge=0)
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)
    is_active: bool | None = None


class ServiceResponse(ServiceBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    timezone: str
    capacity: int
    booking_window_days: int
    min_cancellation_notice_minutes: int
    no_show_grace_minutes: int
    slot_granularity_minutes: int
    lunch_start: time | None
    lunch_end: time | None
    reminder_message: str | None
    cancellation_message: str | None
    updated_at: datetime


class PhotoResponse(BaseModel):
    avatar_id: UUID | None


class ShopResponse(BaseModel):
    slug: str
    name: str
    suspended: bool = False
    avatar_id: UUID | None = None
    password_reset_by_email: bool = False


# Texto em branco volta ao padrão.
MessageText = Annotated[str | None, BeforeValidator(lambda value: value.strip() or None if isinstance(value, str) else value)]


class SettingsUpdate(PatchModel):
    name: Annotated[str | None, BeforeValidator(collapse_spaces)] = Field(default=None, min_length=2, max_length=160)
    timezone: Annotated[str, AfterValidator(validate_timezone)] | None = Field(default=None, max_length=64)
    capacity: int | None = Field(default=None, ge=1, le=100)
    booking_window_days: int | None = Field(default=None, ge=0, le=30)
    min_cancellation_notice_minutes: int | None = Field(default=None, ge=0, le=10080)
    no_show_grace_minutes: int | None = Field(default=None, ge=0, le=1440)
    slot_granularity_minutes: int | None = Field(default=None, ge=5, le=60)
    lunch_start: time | None = None
    lunch_end: time | None = None
    reminder_message: MessageText = Field(default=None, max_length=600)
    cancellation_message: MessageText = Field(default=None, max_length=600)


class BusinessHoursItem(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_interval(self) -> "BusinessHoursItem":
        if self.start_time >= self.end_time:
            raise ValueError("o horário inicial deve ser anterior ao final")
        return self


class BusinessHoursResponse(BusinessHoursItem):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


MAX_SPECIAL_PERIOD_DAYS = 90


class SpecialDateBase(BaseModel):
    date: date
    is_closed: bool = False
    custom_open_time: time | None = None
    custom_close_time: time | None = None
    label: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validate_schedule(self) -> "SpecialDateBase":
        if self.is_closed and (self.custom_open_time or self.custom_close_time):
            raise ValueError("data fechada não pode ter horário customizado")
        if not self.is_closed and ((self.custom_open_time is None) != (self.custom_close_time is None)):
            raise ValueError("informe abertura e fechamento customizados")
        if self.custom_open_time and self.custom_close_time and self.custom_open_time >= self.custom_close_time:
            raise ValueError("o horário inicial deve ser anterior ao final")
        return self


class SpecialDateCreate(SpecialDateBase):
    pass


class SpecialPeriodCreate(SpecialDateBase):
    """Mesma exceção em dias seguidos, de `date` até `end_date`, contando os dois."""

    end_date: date

    @model_validator(mode="after")
    def validate_period(self) -> "SpecialPeriodCreate":
        days = (self.end_date - self.date).days + 1
        if days < 1:
            raise ValueError("a data final deve ser igual ou posterior à inicial")
        if days > MAX_SPECIAL_PERIOD_DAYS:
            raise ValueError(f"o período pode ter no máximo {MAX_SPECIAL_PERIOD_DAYS} dias")
        return self


class SpecialDateUpdate(PatchModel):
    is_closed: bool | None = None
    custom_open_time: time | None = None
    custom_close_time: time | None = None
    label: str | None = Field(default=None, max_length=160)


class SpecialDateResponse(SpecialDateBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class BlockedSlotBase(BaseModel):
    date: date
    start_time: time
    end_time: time
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_interval(self) -> "BlockedSlotBase":
        if self.start_time >= self.end_time:
            raise ValueError("o horário inicial deve ser anterior ao final")
        return self


class BlockedSlotCreate(BlockedSlotBase):
    pass


class BlockedSlotResponse(BlockedSlotBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_by: UUID


class PartialSlotResponse(BaseModel):
    """Horário livre no começo, mas sem tempo para todos os serviços escolhidos."""

    start_time: time
    available_minutes: int


class AvailabilityResponse(BaseModel):
    date: date
    duration_minutes: int
    slots: list[time]
    occupied_slots: list[time] = Field(default_factory=list)
    partial_slots: list[PartialSlotResponse] = Field(default_factory=list)


class BookingRulesResponse(BaseModel):
    """Regras que o cliente precisa conhecer para montar a tela de agendamento."""

    today: date
    booking_window_days: int
    min_cancellation_notice_minutes: int


class AppointmentCreate(BaseModel):
    date: date
    start_time: time
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    notes: str | None = Field(default=None, max_length=2000)


class AppointmentUpdate(BaseModel):
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    notes: str | None = Field(default=None, max_length=2000)


class AdminAppointmentCreate(AppointmentCreate):
    customer_id: UUID
    replace_appointment_ids: list[UUID] = Field(default_factory=list)
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)


class AdminAppointmentReorder(BaseModel):
    date: date
    appointment_ids: list[UUID] = Field(min_length=2)

    @model_validator(mode="after")
    def require_unique_ids(self) -> "AdminAppointmentReorder":
        if len(self.appointment_ids) != len(set(self.appointment_ids)):
            raise ValueError("a lista de agendamentos não pode conter duplicados")
        return self


class AdminAppointmentUpdate(BaseModel):
    customer_id: UUID | None = None
    date: date
    start_time: time
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)
    notes: str | None = Field(default=None, max_length=2000)


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID
    date: date
    start_time: time
    end_time: time
    status: str
    total_price_cents: int
    total_duration_minutes: int
    notes: str | None
    service_ids: list[UUID] = Field(default_factory=list)


class AdminAppointmentResponse(AppointmentResponse):
    customer_name: str
    customer_phone: str | None = None
    customer_avatar_id: UUID | None = None
    customer_completed_count: int = 0
    service_names: list[str]
    possible_no_show: bool = False


class CustomerSummaryResponse(BaseModel):
    customer_id: UUID
    customer_name: str
    customer_phone: str | None
    customer_avatar_id: UUID | None
    customer_completed_count: int


class PopularServiceResponse(BaseModel):
    name: str
    bookings: int
    revenue_cents: int


class DailyBookingsResponse(BaseModel):
    date: date
    bookings: int
    completed: int
    revenue_cents: int
    received_cents: int


class AdminDashboardResponse(BaseModel):
    total_appointments: int
    confirmed_appointments: int
    completed_appointments: int
    cancelled_appointments: int
    total_revenue_cents: int
    received_cents: int
    customers: int
    no_show_appointments: int
    popular_services: list[PopularServiceResponse]
    daily_bookings: list[DailyBookingsResponse]


class CancelAppointmentRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class CustomerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: RequiredPhone
    username: OptionalUsername = None
    email: OptionalEmail = None


class TemporaryPasswordResponse(BaseModel):
    """A senha aparece só nesta resposta: o banco guarda apenas o hash."""

    temporary_password: str
    expires_at: datetime


class CustomerCreatedResponse(TemporaryPasswordResponse):
    customer: UserResponse


class WhatsappChoice(BaseModel):
    phone: str = Field(min_length=1, max_length=30)
    without_ninth: bool


class CustomerUpdate(PatchModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    username: OptionalUsername = None
    email: OptionalEmail = None
    phone: OptionalPhone = None
    is_active: bool | None = None


class OwnerLoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class OwnerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    email: str


class OwnerAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    owner: OwnerResponse


def validate_slug(value: str) -> str:
    slug = value.lower()
    if make_slug(slug) != slug:
        raise ValueError("o link deve ter de 3 a 60 letras sem acento, números ou hífens, e não pode ser uma palavra reservada")
    return slug


ShopName = Annotated[str, BeforeValidator(collapse_spaces), Field(min_length=2, max_length=160)]
PersonName = Annotated[str, BeforeValidator(collapse_spaces), Field(min_length=2, max_length=120)]
OptionalSlug = Annotated[Annotated[str, AfterValidator(validate_slug)] | None, BeforeValidator(blank_to_none)]
MonthlyPrice = Annotated[int, Field(ge=0, le=100_000_00)]


class ShopAccountCreate(BaseModel):
    name: ShopName
    slug: OptionalSlug = None
    barber_name: PersonName
    barber_phone: RequiredPhone
    barber_email: OptionalEmail = None
    monthly_price_cents: MonthlyPrice | None = None
    due_on: date | None = None


class ShopAccountUpdate(PatchModel):
    """O link não muda depois de criado: os clientes já o receberam."""

    name: ShopName | None = None
    barber_name: PersonName | None = None
    barber_phone: OptionalPhone = None
    barber_email: OptionalEmail = None
    on_trial: bool | None = None
    monthly_price_cents: MonthlyPrice | None = None
    due_on: date | None = None


class ShopBarberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    phone: str | None
    email: str | None


class ShopAccountResponse(BaseModel):
    id: UUID
    slug: str
    name: str
    status: Literal["TRIAL", "ACTIVE", "SUSPENDED"]
    on_trial: bool
    due_on: date | None
    monthly_price_cents: int | None
    created_at: datetime
    barber: ShopBarberResponse | None
    bookings_this_month: int
    avatar_id: UUID | None


class ShopAccountCreatedResponse(BaseModel):
    shop: ShopAccountResponse
    temporary_password: str
    expires_at: datetime
