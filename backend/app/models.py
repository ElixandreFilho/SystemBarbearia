import enum
import uuid
from datetime import date as Date, datetime, time as Time

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, Integer, LargeBinary, String, Text, UniqueConstraint, false, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, validates


class Base(DeclarativeBase):
    pass


class Shop(Base):
    __tablename__ = "shops"
    __table_args__ = (UniqueConstraint("slug", name="shops_slug_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Endereço da barbearia: meusistema.com/<slug>. O nome exibido fica em BarbershopSettings.
    slug: Mapped[str] = mapped_column(String(60))
    on_trial: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Em teste, o último dia do teste; depois, o próximo vencimento. Só avisa: suspender é sempre manual.
    due_on: Mapped[Date | None] = mapped_column()
    monthly_price_cents: Mapped[int | None] = mapped_column(Integer)
    # Preenchido, ninguém da barbearia entra nem agenda; os dados continuam guardados.
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Foto ou logomarca atual, em "avatars".
    avatar_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("avatars.id", name="shops_avatar_id_fkey", ondelete="SET NULL", use_alter=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Owner(Base):
    """Dono do sistema. Fica fora de "users": não pertence a barbearia nenhuma nem entra em nenhuma."""

    __tablename__ = "owners"
    __table_args__ = (UniqueConstraint("email", name="owners_email_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(255))
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OwnerSession(Base):
    __tablename__ = "owner_sessions"
    __table_args__ = (UniqueConstraint("token_hash", name="owner_sessions_token_hash_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("owners.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShopMixin:
    """Tabela com dados de uma barbearia. O filtro e o preenchimento automáticos ficam em app/shops.py."""

    shop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shops.id"))


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    CUSTOMER = "CUSTOMER"


class User(ShopMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="ck_users_contact"),
        # A mesma pessoa pode ter conta em mais de uma barbearia.
        UniqueConstraint("shop_id", "email", name="users_shop_email_key"),
        UniqueConstraint("shop_id", "phone", name="users_shop_phone_key"),
        UniqueConstraint("shop_id", "username", name="users_shop_username_key"),
        UniqueConstraint("id", "shop_id", name="users_id_shop_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    phone: Mapped[str | None] = mapped_column(String(30), index=True)
    # A conta do WhatsApp ainda está registrada sem o nono dígito.
    whatsapp_without_ninth: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Opcional, em minúsculas; serve para entrar no lugar do telefone ou do e-mail.
    username: Mapped[str | None] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(255))
    # Preenchido enquanto a senha for provisória: ela só permite criar a senha definitiva.
    temporary_password_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), default=UserRole.CUSTOMER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Foto atual em "avatars"; vazio quando a pessoa não colocou foto.
    avatar_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(back_populates="user")

    @validates("phone")
    def forget_whatsapp_choice(self, _: str, phone: str | None) -> str | None:
        """A escolha vale para o número antigo, não para o novo."""
        if phone != self.phone:
            self.whatsapp_without_ninth = False
        return phone


class Avatar(Base):
    """Foto de pessoa ou de barbearia, em tabela própria para não ser lida a cada consulta."""

    __tablename__ = "avatars"
    __table_args__ = (UniqueConstraint("user_id", name="avatars_user_id_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Vazio na foto de uma barbearia, que é apontada por "shops".
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="refresh_tokens_token_hash_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("refresh_tokens.id"))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="refresh_tokens", foreign_keys=[user_id])


class Service(ShopMixin, Base):
    __tablename__ = "services"
    __table_args__ = (Index("ix_services_shop_id", "shop_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    price_cents: Mapped[int] = mapped_column(Integer)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BarbershopSettings(ShopMixin, Base):
    __tablename__ = "barbershop_settings"
    __table_args__ = (
        CheckConstraint(
            "(lunch_start IS NULL AND lunch_end IS NULL)"
            " OR (lunch_start IS NOT NULL AND lunch_end IS NOT NULL AND lunch_start < lunch_end)",
            name="ck_barbershop_settings_lunch",
        ),
    )

    shop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shops.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), default="Barbearia")
    timezone: Mapped[str] = mapped_column(String(64), default="America/Fortaleza")
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    booking_window_days: Mapped[int] = mapped_column(Integer, default=6)
    min_cancellation_notice_minutes: Mapped[int] = mapped_column(Integer, default=60)
    no_show_grace_minutes: Mapped[int] = mapped_column(Integer, default=30)
    slot_granularity_minutes: Mapped[int] = mapped_column(Integer, default=30)
    # Ambos vazios: sem pausa para o almoço.
    lunch_start: Mapped[Time | None] = mapped_column(default=Time(12, 0), server_default="12:00")
    lunch_end: Mapped[Time | None] = mapped_column(default=Time(14, 0), server_default="14:00")
    # Textos do WhatsApp escritos pelo barbeiro. Vazios: vale o texto padrão da tela.
    reminder_message: Mapped[str | None] = mapped_column(Text)
    cancellation_message: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BusinessHours(ShopMixin, Base):
    __tablename__ = "business_hours"
    __table_args__ = (Index("ix_business_hours_shop_id", "shop_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    weekday: Mapped[int] = mapped_column(Integer, index=True)
    start_time: Mapped[Time] = mapped_column()
    end_time: Mapped[Time] = mapped_column()


class SpecialDate(ShopMixin, Base):
    __tablename__ = "special_dates"
    __table_args__ = (UniqueConstraint("shop_id", "date", name="special_dates_shop_date_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date: Mapped[Date] = mapped_column(index=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    custom_open_time: Mapped[Time | None] = mapped_column()
    custom_close_time: Mapped[Time | None] = mapped_column()
    label: Mapped[str | None] = mapped_column(String(160))


class BlockedSlot(ShopMixin, Base):
    __tablename__ = "blocked_slots"
    __table_args__ = (Index("ix_blocked_slots_shop_id", "shop_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date: Mapped[Date] = mapped_column(index=True)
    start_time: Mapped[Time] = mapped_column()
    end_time: Mapped[Time] = mapped_column()
    reason: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))


class AppointmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"


class Appointment(ShopMixin, Base):
    __tablename__ = "appointments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["customer_id", "shop_id"], ["users.id", "users.shop_id"], name="appointments_customer_shop_fkey"
        ),
        Index("ix_appointments_shop_date", "shop_id", "date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(index=True)
    date: Mapped[Date] = mapped_column()
    start_time: Mapped[Time] = mapped_column()
    end_time: Mapped[Time] = mapped_column()
    status: Mapped[AppointmentStatus] = mapped_column(Enum(AppointmentStatus, name="appointment_status"), default=AppointmentStatus.CONFIRMED)
    total_price_cents: Mapped[int] = mapped_column(Integer)
    total_duration_minutes: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancellation_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AppointmentService(Base):
    __tablename__ = "appointment_services"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appointment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("appointments.id", ondelete="CASCADE"), index=True)
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"))
    price_cents_snapshot: Mapped[int] = mapped_column(Integer)
    duration_minutes_snapshot: Mapped[int] = mapped_column(Integer)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(100))
    appointment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("appointments.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="password_reset_tokens_token_hash_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[str | None] = mapped_column(String(100))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationStatus(str, enum.Enum):
    SKIPPED = "SKIPPED"
    SENT = "SENT"
    FAILED = "FAILED"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_event", "event"),
        Index("ix_notifications_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipient: Mapped[str] = mapped_column(String(320))
    event: Mapped[str] = mapped_column(String(100))
    channel: Mapped[str] = mapped_column(String(50), default="email")
    status: Mapped[NotificationStatus] = mapped_column(Enum(NotificationStatus, name="notification_status"))
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    error_message: Mapped[str | None] = mapped_column(Text)
    payload_json: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
