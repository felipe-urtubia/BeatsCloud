from django.contrib import admin
from .models import Usuario, Suscripcion, Venta, Genero_Musical, Track, Metodo_Pago
# Register your models here.

from django.contrib.auth.models import User

from .admin_identity import (
    BeatsCloudUserAdmin,
    BeatsCloudUsuarioAdmin,
)

admin.site.unregister(User)
admin.site.register(User, BeatsCloudUserAdmin)
admin.site.register(Usuario, BeatsCloudUsuarioAdmin)
from .admin_catalog import (
    BeatsCloudCatalogAdmin,
    BeatsCloudTrackAdmin,
    BeatsCloudSubscriptionAdmin,
    BeatsCloudCommercialReadOnlyAdmin,
)

admin.site.register(Suscripcion, BeatsCloudSubscriptionAdmin)
admin.site.register(Venta, BeatsCloudCommercialReadOnlyAdmin)
admin.site.register(Genero_Musical, BeatsCloudCatalogAdmin)
admin.site.register(Track, BeatsCloudTrackAdmin)
admin.site.register(Metodo_Pago, BeatsCloudCommercialReadOnlyAdmin)


# Administracion privada de reportes de suscripciones.
from .models import SubscriptionReport
from .admin_subscription_reports import SubscriptionReportAdmin

admin.site.register(
    SubscriptionReport,
    SubscriptionReportAdmin,
)

# Read-only economic obligations and TEST-only refund operations.
from .models import SubscriptionBreachResolution
from .admin_subscription_breach_resolution import SubscriptionBreachResolutionAdmin

admin.site.register(SubscriptionBreachResolution, SubscriptionBreachResolutionAdmin)
