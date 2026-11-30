from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_migrate
from django.utils import timezone
# Create your models here.

class Usuario(models.Model):
    ARTISTA = 1
    PRODUCTOR = 2
    TIPO_USUARIO_CHOICES = (
    (ARTISTA, 'Artista'),
    (PRODUCTOR, 'Productor'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    descripcion = models.TextField(max_length=500, null=True, blank=True)
    tipo_usu = models.IntegerField(choices=TIPO_USUARIO_CHOICES)
    nombre_artistico = models.CharField(max_length=100, blank=True, default="")
    foto_perfil = models.ImageField(upload_to="media/perfil",null=True, blank=True)
    foto_fondo = models.ImageField(upload_to="media/fondo",null=True,blank=True)
    spotify = models.URLField(null=True, blank=True) 
    youtube = models.URLField(null=True, blank=True) 
    instagram = models.URLField(null=True, blank=True) 
    cuenta_cerrada_en = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
    )
    tracks_gustados = models.ManyToManyField('Track', related_name='usuarios_que_dieron_like')
    carrito1 = models.ManyToManyField('Track', related_name='usuarios_en_carrito')
    sus = models.ManyToManyField('Suscripcion')

    def __str__(self):
        return self.user.username

class Suscripcion(models.Model):
    id_sus = models.AutoField(primary_key=True)
    detalle = models.CharField(max_length=200)
    precio = models.IntegerField()
    user = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    descripcion = models.TextField(max_length=1000, blank=True, default="")
    beneficios = models.JSONField(default=list, blank=True)
    activo = models.BooleanField(default=True)
    duracion_cantidad = models.PositiveSmallIntegerField(default=1)
    duracion_unidad = models.CharField(
        max_length=10,
        choices=[
            ("meses", "Meses"),
            ("anios", "Anios"),
        ],
        default="meses",
    )
    def __str__(self):
        return self.detalle
    



genero_musical = [0, "Pop"],[1, "Rock"],[2, "Hip-hop/rap"], [3,"Electrónica"], [4, "Reggaetón"],[5,"R&B/soul"],[6,"Jazz"],[7,"Metal"]
class Genero_Musical(models.Model):
    POP = 1
    ROCK = 2
    HIPHOP = 3 
    ELECTRONICA =4 
    REGGAETON = 5
    RnB = 6
    JAZZ = 7 
    METAL = 8
    SOUL = 9 
    GENERO_CHOICES = (
    (POP, 'Pop'),
    (ROCK, 'Rock'),
    (HIPHOP, 'Hip-Hop'),
    (ELECTRONICA, 'Electronica'),
    (REGGAETON, 'Reggaeton'),
    (RnB, 'R&B'),
    (JAZZ, 'Jazz'),
    (METAL, 'Metal'),
    (SOUL, 'Soul'),
    )
    id = models.AutoField(primary_key=True)
    descripcion = models.CharField(choices=GENERO_CHOICES, max_length=50)
    
    def __str__(self):
        return self.descripcion
    

class Track(models.Model):
    id_track = models.AutoField(primary_key=True)
    nombre_track = models.CharField(max_length=200)
    precio = models.IntegerField()
    track = models.FileField(upload_to="canciones")
    preview = models.FileField(
        upload_to="previews/",
        null=True,
        blank=True,
    )
    descripcion = models.TextField(max_length=500, null=True, blank=True)
    foto = models.ImageField(upload_to="tracks", null=True, blank=True)
    genero = models.ForeignKey(Genero_Musical, on_delete=models.PROTECT)
    usuario= models.ForeignKey(Usuario, on_delete=models.CASCADE )
    subgenre = models.CharField(max_length=100, blank=True, default="")
    resource_type = models.CharField(max_length=20, default="instrumental")
    bpm = models.PositiveSmallIntegerField(default=140)
    scale_key = models.CharField(max_length=20, default="Am")
    mood = models.CharField(max_length=40, default="Oscuro")
    has_stems = models.BooleanField(default=False)
    has_wav = models.BooleanField(default=True)
    has_midi = models.BooleanField(default=False)
    allow_free_download = models.BooleanField(default=False)
    has_watermark = models.BooleanField(default=True)
    duration = models.PositiveIntegerField(default=30)

    # Conserva el nombre original del archivo subido.
    original_filename = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    # D8: datos de almacenamiento. Los tracks antiguos siguen en almacenamiento local.
    storage_backend = models.CharField(
        max_length=8, choices=(("local", "Local"), ("r2", "R2")), default="local"
    )
    r2_object_key = models.CharField(max_length=255, blank=True, default="")
    # Clave de portada almacenada en Cloudflare R2.
    r2_cover_key = models.CharField(max_length=255, blank=True, default="")
    # ID original del propietario de los objetos privados R2.
    # No es una FK: debe sobrevivir a la eliminacion de la cuenta.
    r2_owner_user_id = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        editable=False,
    )
    r2_stems_key = models.CharField(max_length=255, blank=True, default="")
    media_status = models.CharField(
        max_length=12,
        choices=(("pending", "Pending"), ("processing", "Processing"),
                 ("ready", "Ready"), ("failed", "Failed")),
        default="ready",
    )

    # Retirada logica: conserva compras y archivos.
    is_retired = models.BooleanField(
        default=False,
        db_index=True,
    )

    def __str__(self):
        return self.nombre_track

class Interes(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.CASCADE)
    genero = models.ForeignKey(Genero_Musical, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.usuario.username} - {self.genero}"
    
class Comentario(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.CASCADE)
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name='comentarios')
    contenido = models.TextField()
    fecha_creacion = models.DateTimeField(auto_now_add=True)

class Venta(models.Model):
    id = models.AutoField(primary_key=True)
    detalle = models.CharField(max_length=200)
    fecha = models.DateField()
    precio = models.IntegerField()
    iva = models.IntegerField()
    precio_total = models.IntegerField()
    usuario_id = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    track = models.ForeignKey(Track, on_delete=models.PROTECT)
    
    completada = models.BooleanField(default=False)
    def __str__(self):
        return str(self.id)
    
class Metodo_Pago(models.Model):
    id = models.AutoField(primary_key=True)
    descripcion = models.CharField(max_length=200)
    venta_id = models.ForeignKey(Venta, on_delete=models.CASCADE)

    def __str__(self):
        return str(self.id)
    
class HistorialCompra(models.Model):

    ORIGEN_DESCONOCIDO = "unknown"
    ORIGEN_GRATUITO = "free"
    ORIGEN_WEBPAY = "webpay"

    ORIGEN_CHOICES = [
        (ORIGEN_DESCONOCIDO, "Desconocido"),
        (ORIGEN_GRATUITO, "Gratuito"),
        (ORIGEN_WEBPAY, "Webpay"),
    ]

    origen_adquisicion = models.CharField(
        max_length=16,
        choices=ORIGEN_CHOICES,
        default=ORIGEN_DESCONOCIDO,
        editable=False,
    )

    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    track = models.ForeignKey(Track, on_delete=models.CASCADE)
    fecha_compra = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.usuario.user.username} - {self.track.nombre_track}'

    class Meta:
        verbose_name_plural = 'Historial de compras'

class Carrito(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE)
    track = models.ForeignKey(Track, on_delete=models.CASCADE)
    detalle = models.CharField(max_length=200)
    fecha = models.DateField()  # Utiliza el valor actual por defecto
    precio = models.IntegerField()
    iva = models.IntegerField()
    precio_total = models.IntegerField()

    def __str__(self):
        return f'{self.usuario.user.username} - {self.track.nombre_track}'


class Compra(models.Model):
    id = models.AutoField(primary_key=True)
    fecha = models.DateField()
    precio = models.IntegerField()
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    track = models.ForeignKey(Track, on_delete=models.PROTECT)
    def __str__(self):
        return str(self.id)

class WebpayTransaction(models.Model):
    class PaymentEnvironment(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Desconocido"
        TEST = "TEST", "Integracion"
        LIVE = "LIVE", "Produccion"

    payment_environment = models.CharField(
        max_length=7,
        choices=PaymentEnvironment.choices,
        default=PaymentEnvironment.UNKNOWN,
        editable=False,
    )

    payment_merchant_fingerprint = models.CharField(
        max_length=64,
        blank=True,
        default="",
        editable=False,
    )

    archived_for_review = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    archive_reason = models.CharField(max_length=160, blank=True)
    ESTADO_PENDIENTE = 'PENDING'
    ESTADO_AUTORIZADO = 'AUTHORIZED'
    ESTADO_CANCELADO = 'CANCELLED'

    ESTADO_CHOICES = (
        (ESTADO_PENDIENTE, 'Pendiente'),
        (ESTADO_AUTORIZADO, 'Autorizado'),
        (ESTADO_CANCELADO, 'Cancelado'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    buy_order = models.CharField(max_length=50, unique=True)
    session_id = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    timestamp = models.DateTimeField(auto_now_add=True)

    # Token de conciliacion devuelto por Webpay.
    # Nunca mostrarlo en logs ni respuestas administrativas.
    webpay_token = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    # Pedido original asociado a la transaccion.
    cart_snapshot = models.JSONField(default=list, blank=True)
    suscripcion_snapshot = models.JSONField(default=dict, blank=True)

    suscripcion_duracion_cantidad = models.PositiveSmallIntegerField(
        default=30
    )
    suscripcion_duracion_unidad = models.CharField(
        max_length=10,
        default="dias",
        choices=[
            ("dias", "Dias"),
            ("meses", "Meses"),
            ("anios", "Anios"),
        ],
    )

    # Fecha en que se completo el registro de la compra.
    fulfilled_at = models.DateTimeField(null=True, blank=True)

    # Si esta transacción corresponde a una suscripción, se guarda aquí.
    # Para pagos del carrito queda en NULL.
    suscripcion = models.ForeignKey(
        Suscripcion,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='transacciones_webpay',
    )

    # Solo las transacciones AUTHORIZED se mostrarán como compras de suscripción.
    status = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default=ESTADO_PENDIENTE,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        payment_environment="UNKNOWN",
                        payment_merchant_fingerprint="",
                    )
                    | models.Q(
                        payment_environment__in=["TEST", "LIVE"],
                        payment_merchant_fingerprint__regex=r"^[0-9a-f]{64}$",
                    )
                ),
                name="webpay_valid_payment_origin",
            ),
        ]

    def __str__(self):
        return f"{self.buy_order} - {self.amount} - {self.status}"
    
class Licencia(models.Model):
    """Registro verificable de una compra autorizada."""

    compra = models.OneToOneField(
        HistorialCompra,
        on_delete=models.PROTECT,
        related_name="licencia",
    )

    transaccion = models.ForeignKey(
        WebpayTransaction,
        on_delete=models.PROTECT,
        related_name="licencias",
    )

    buy_order = models.CharField(
        max_length=50,
        db_index=True,
    )

    license_code = models.CharField(
        max_length=40,
        unique=True,
    )

    verification_hash = models.CharField(
        max_length=64,
        unique=True,
        editable=False,
    )

    issued_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    def __str__(self):
        return self.license_code


class HistorialVenta(models.Model):
    comprador = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    track = models.ForeignKey(Track, on_delete=models.CASCADE)
    fecha_venta = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        comprador = self.comprador.username if self.comprador_id else 'Usuario eliminado'
        return f"Venta de '{self.track.nombre_track}' a {comprador}"
from .r2_claim import R2UploadClaim


class AuthAttemptThrottle(models.Model):
    """Contador compartido para intentos de autenticacion."""

    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    reset_at = models.DateTimeField()

    class Meta:
        db_table = "app_auth_attempt_throttle"


class SubscriptionReport(models.Model):
    """Reporte privado de incumplimiento de una suscripcion."""

    class Reason(models.TextChoices):
        MISSING_BENEFITS = (
            "MISSING_BENEFITS",
            "Beneficios no entregados",
        )
        NO_RESPONSE = (
            "NO_RESPONSE",
            "Falta de comunicacion",
        )
        TERMS_NOT_MET = (
            "TERMS_NOT_MET",
            "Incumplimiento de condiciones",
        )
        OTHER = "OTHER", "Otro motivo"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Pendiente"
        IN_REVIEW = "IN_REVIEW", "En revision"
        RESOLVED = "RESOLVED", "Resuelto"
        DISMISSED = "DISMISSED", "Desestimado"

    artist = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="subscription_reports_created",
    )

    producer = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="subscription_reports_received",
    )

    subscription = models.ForeignKey(
        Suscripcion,
        on_delete=models.PROTECT,
        related_name="reports",
    )

    payment = models.ForeignKey(
        WebpayTransaction,
        on_delete=models.PROTECT,
        related_name="subscription_reports",
    )

    reason = models.CharField(
        max_length=30,
        choices=Reason.choices,
    )

    description = models.TextField(
        max_length=2000,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )

    resolution = models.TextField(
        max_length=2000,
        blank=True,
        default="",
    )

    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_subscription_reports",
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Reporte de suscripcion"
        verbose_name_plural = "Reportes de suscripciones"

        ordering = ["-created_at", "-pk"]

        constraints = [
            models.UniqueConstraint(
                fields=["artist", "subscription"],
                condition=models.Q(
                    status__in=["OPEN", "IN_REVIEW"]
                ),
                name="unique_open_subscription_report",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "OPEN",
                        "IN_REVIEW",
                        "RESOLVED",
                        "DISMISSED",
                    ]
                ),
                name="valid_subscription_report_status",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    reason__in=[
                        "MISSING_BENEFITS",
                        "NO_RESPONSE",
                        "TERMS_NOT_MET",
                        "OTHER",
                    ]
                ),
                name="valid_subscription_report_reason",
            ),
            models.CheckConstraint(
                condition=~models.Q(
                    artist=models.F("producer")
                ),
                name="subscription_report_distinct_parties",
            ),
        ]

    def __str__(self):
        return f"Reporte #{self.pk} - {self.status}"



class SubscriptionBreachResolution(models.Model):
    """Resolucion economica de un incumplimiento confirmado."""

    class RefundStatus(models.TextChoices):
        PENDING = "PENDING", "Pendiente"
        PROCESSING = "PROCESSING", "En procesamiento"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Requiere revision"
        CONFIRMED = "CONFIRMED", "Devolucion confirmada"

    class FineStatus(models.TextChoices):
        PENDING = "PENDING", "Pendiente de cobro"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Requiere revision"
        CONFIRMED = "CONFIRMED", "Cobro confirmado"

    report = models.OneToOneField(
        SubscriptionReport,
        on_delete=models.PROTECT,
        related_name="breach_resolution",
    )

    payment = models.OneToOneField(
        WebpayTransaction,
        on_delete=models.PROTECT,
        related_name="breach_resolution",
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="approved_breach_resolutions",
    )

    policy_reference = models.CharField(
        max_length=160,
    )

    fine_amount_clp = models.PositiveBigIntegerField()

    refund_amount_clp = models.PositiveBigIntegerField()

    fine_status = models.CharField(
        max_length=20,
        choices=FineStatus.choices,
        default=FineStatus.PENDING,
        db_index=True,
    )

    refund_status = models.CharField(
        max_length=20,
        choices=RefundStatus.choices,
        default=RefundStatus.PENDING,
        db_index=True,
    )

    fine_reference = models.CharField(
        max_length=160,
        blank=True,
        default="",
    )

    refund_reference = models.CharField(
        max_length=160,
        blank=True,
        default="",
    )

    fine_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    refund_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Resolucion economica de suscripcion"
        verbose_name_plural = "Resoluciones economicas de suscripciones"

        ordering = ["-created_at", "-pk"]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(fine_amount_clp__gt=0),
                name="breach_positive_fine",
            ),
            models.CheckConstraint(
                condition=models.Q(refund_amount_clp__gt=0),
                name="breach_positive_refund",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    fine_status__in=[
                        "PENDING",
                        "REVIEW_REQUIRED",
                        "CONFIRMED",
                    ]
                ),
                name="breach_valid_fine_status",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    refund_status__in=[
                        "PENDING",
                        "PROCESSING",
                        "REVIEW_REQUIRED",
                        "CONFIRMED",
                    ]
                ),
                name="breach_valid_refund_status",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(
                            fine_status="CONFIRMED",
                            fine_confirmed_at__isnull=False,
                        )
                        & ~models.Q(fine_reference="")
                    )
                    | (
                        ~models.Q(fine_status="CONFIRMED")
                        & models.Q(fine_confirmed_at__isnull=True)
                    )
                ),
                name="breach_fine_confirmation",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(
                            refund_status="CONFIRMED",
                            refund_confirmed_at__isnull=False,
                        )
                        & ~models.Q(refund_reference="")
                    )
                    | (
                        ~models.Q(refund_status="CONFIRMED")
                        & models.Q(refund_confirmed_at__isnull=True)
                    )
                ),
                name="breach_refund_confirmation",
            ),
        ]

    def clean(self):
        super().clean()

        from django.core.exceptions import ValidationError

        errors = {}

        if not self.policy_reference.strip():
            errors["policy_reference"] = (
                "Debe identificarse la politica aplicable."
            )

        if self.report_id and self.payment_id:
            report = self.report
            payment = self.payment

            if report.payment_id != payment.pk:
                errors["payment"] = (
                    "El pago no corresponde al reporte."
                )

            elif (
                payment.user_id != report.artist.user_id
                or payment.suscripcion_id != report.subscription_id
                or payment.suscripcion.user_id != report.producer_id
            ):
                errors["payment"] = (
                    "Las partes del contrato no coinciden."
                )

            if report.status != SubscriptionReport.Status.RESOLVED:
                errors["report"] = (
                    "El reporte debe estar resuelto."
                )

            if (
                payment.status
                != WebpayTransaction.ESTADO_AUTORIZADO
                or not payment.fulfilled_at
                or payment.archived_for_review
                or not payment.suscripcion_id
            ):
                errors["payment"] = (
                    "El pago no cumple las condiciones requeridas."
                )

            if self.refund_amount_clp != payment.amount:
                errors["refund_amount_clp"] = (
                    "La devolucion debe coincidir con el pago original."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Resolucion economica #{self.pk}"


class SubscriptionReportDefense(models.Model):
    """Descargo privado e inmutable mediante la API del productor."""

    report = models.OneToOneField(
        SubscriptionReport, on_delete=models.PROTECT, related_name="defense"
    )
    description = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(description=""),
                name="subscription_defense_not_empty",
            ),
        ]

    def __str__(self):
        return f"Descargo del reporte #{self.report_id}"


class SubscriptionBreachDecision(models.Model):
    """Confirmacion administrativa explicita, sin efectos economicos."""

    report = models.OneToOneField(
        SubscriptionReport, on_delete=models.PROTECT,
        related_name="breach_decision",
    )
    decided_by = models.ForeignKey(
        User, on_delete=models.PROTECT,
        related_name="subscription_breach_decisions",
    )
    defense_review_note = models.CharField(max_length=2000)
    defense_present = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(defense_review_note=""),
                name="breach_decision_review_note_required",
            ),
        ]

    def __str__(self):
        return f"Incumplimiento confirmado: reporte #{self.report_id}"


class SubscriptionPenaltyPolicyVersion(models.Model):
    """Global immutable contractual version, registered on first acceptance."""

    version = models.CharField(max_length=80, primary_key=True)
    digest = models.CharField(max_length=64)
    policy_text = models.TextField(max_length=10000)
    fine_amount_clp = models.PositiveBigIntegerField()


class SubscriptionPenaltyPolicyAcceptance(models.Model):
    """Aceptacion expresa de una politica comercial por un productor."""

    producer = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name="penalty_policy_acceptances",
    )
    version = models.CharField(max_length=80)
    digest = models.CharField(max_length=64)
    policy_text = models.TextField(max_length=10000)
    fine_amount_clp = models.PositiveBigIntegerField()
    accepted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["producer", "version"], name="unique_producer_penalty_version"),
            models.CheckConstraint(condition=models.Q(fine_amount_clp__gt=0), name="penalty_policy_positive_fine"),
            models.CheckConstraint(condition=~models.Q(version="") & ~models.Q(digest="") & ~models.Q(policy_text=""), name="penalty_policy_required_terms"),
        ]

    def __str__(self):
        return f"Aceptacion {self.version} - productor #{self.producer_id}"

class SubscriptionFinePayment(models.Model):
    """Independent provider attempt for an existing contractual penalty."""

    class Status(models.TextChoices):
        STARTING = "STARTING", "Inicio reservado"
        PENDING = "PENDING", "Pendiente de pago"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Requiere revision"
        AUTHORIZED = "AUTHORIZED", "Autorizado"
        CANCELLED = "CANCELLED", "Cancelado"

    resolution = models.ForeignKey(
        SubscriptionBreachResolution, on_delete=models.PROTECT,
        related_name="fine_payments",
    )
    payer = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="subscription_fine_payments",
    )
    amount_clp = models.PositiveBigIntegerField(editable=False)
    payment_environment = models.CharField(
        max_length=7, choices=[("TEST", "Integracion"), ("LIVE", "Produccion")],
        editable=False,
    )
    payment_merchant_fingerprint = models.CharField(max_length=64, editable=False)
    buy_order = models.CharField(max_length=26, unique=True, editable=False)
    session_id = models.CharField(max_length=32, unique=True, editable=False)
    webpay_token = models.CharField(
        max_length=255, unique=True, null=True, blank=True, editable=False,
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.STARTING,
        db_index=True, editable=False,
    )
    provider_authorization_code = models.CharField(
        max_length=64, blank=True, default="", editable=False,
    )
    authorized_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["resolution"],
                condition=~models.Q(status="CANCELLED"),
                name="fine_one_non_cancelled_attempt",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_clp__gte=1, amount_clp__lte=99999999),
                name="fine_payment_valid_amount",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    payment_environment__in=["TEST", "LIVE"],
                    payment_merchant_fingerprint__regex=r"^[0-9a-f]{64}$",
                ),
                name="fine_payment_valid_origin",
            ),
            models.CheckConstraint(
                condition=(~models.Q(buy_order="") & ~models.Q(session_id="")),
                name="fine_payment_required_identity",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=[
                    "STARTING", "PENDING", "REVIEW_REQUIRED", "AUTHORIZED", "CANCELLED",
                ]),
                name="fine_payment_valid_status",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="STARTING", webpay_token__isnull=True)
                    | models.Q(status="REVIEW_REQUIRED", webpay_token__isnull=True)
                    | (models.Q(status__in=["PENDING", "REVIEW_REQUIRED", "AUTHORIZED", "CANCELLED"],
                                webpay_token__isnull=False) & ~models.Q(webpay_token=""))
                ),
                name="fine_payment_token_state",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(status="AUTHORIZED", authorized_at__isnull=False)
                     & ~models.Q(provider_authorization_code=""))
                    | (~models.Q(status="AUTHORIZED") & models.Q(
                        authorized_at__isnull=True, provider_authorization_code=""))
                ),
                name="fine_payment_confirmation_evidence",
            ),
        ]

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        if not self.resolution_id:
            return
        resolution = self.resolution
        original = resolution.payment
        errors = {}
        if self.payer_id != resolution.report.producer.user_id:
            errors["payer"] = "El pagador debe ser el productor del reporte."
        if self.amount_clp != resolution.fine_amount_clp:
            errors["amount_clp"] = "El importe debe coincidir con la resolucion."
        if (self.payment_environment != original.payment_environment
                or self.payment_merchant_fingerprint != original.payment_merchant_fingerprint):
            errors["payment_environment"] = "El origen debe coincidir con el pago original."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Pago de penalizacion #{self.pk}"
