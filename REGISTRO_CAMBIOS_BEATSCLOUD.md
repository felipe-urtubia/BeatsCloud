# REGISTRO DE CAMBIOS — BEATSCLOUD

**Proyecto:** BeatsCloud
**Periodo cubierto:** 28-08-2026 al 27-11-2026
**Última actualización:** 27-11-2026

> Este documento consolida los cambios funcionales, visuales, de seguridad, configuración, documentación y pruebas realizados durante la etapa final de mejora del proyecto BeatsCloud.
> Se conserva el historial anterior y se incorporan los cambios, pruebas y despliegues documentados hasta la validación funcional de D7 / DDPB-67 del 27-11-2026, conservando los cierres anteriores y la limpieza de datos.

---

# 28-08-2026

## Cuentas, correo y configuración

| Cambio | Descripción | Estado |
|---|---|---|
| Inicio de revisión general | Se revisó la estructura del proyecto Django, registro, perfiles, correo, pagos y configuración. | Completado |
| Confirmación de cuenta por correo | Los usuarios nuevos quedan inactivos hasta confirmar la cuenta mediante enlace seguro con `uidb64` y token de Django. | Implementado |
| Validación de correo duplicado | Se evita registrar dos cuentas con el mismo correo electrónico. | Implementado |
| Configuración mediante `.env` | Se implementó lectura de variables sensibles desde `.env`. | Implementado |
| Gmail SMTP | Se configuró y probó el envío de correo desde Django mediante Gmail SMTP. | Probado |
| Correos HTML | Se crearon plantillas para confirmación de cuenta y recuperación de contraseña. | Implementado |
| Recuperación de contraseña | Se implementó el flujo seguro oficial de Django para restablecer contraseña mediante correo. | Implementado |
| Redes sociales sin URL | Se evitó generar rutas terminadas en `/None` cuando Instagram, YouTube o Spotify no tienen enlace configurado. | Implementado |
| Perfiles públicos y privados | Se corrigió el comportamiento de enlaces sociales y visualización de perfiles. | Implementado |

---

# 29-08-2026

## Seguridad, carrito, compras y tracks

| Cambio | Descripción | Estado |
|---|---|---|
| Webpay Plus TEST | Se configuró el flujo de pago con Transbank Webpay en ambiente TEST. | Implementado |
| Validación del monto | El monto enviado a Webpay se normaliza correctamente para CLP. | Implementado |
| Validación del retorno Webpay | Se comprueba autorización, orden, sesión y monto antes de registrar una compra. | Implementado |
| Registro posterior al pago | El historial de compras y ventas se genera solo después de una respuesta válida y autorizada. | Implementado |
| Prevención de compras duplicadas | Se evita comprar nuevamente un track ya adquirido. | Implementado |
| Carrito sin duplicados | Un track pendiente no vuelve a agregarse como venta duplicada. | Implementado |
| Eliminación segura del carrito | Eliminación mediante `POST`, CSRF, validación de propietario y estado pendiente. | Implementado |
| Descarga protegida | Los compradores descargan tracks mediante `FileResponse`. | Implementado |
| Subida de tracks | Solo los productores pueden subir tracks. | Implementado |
| Validación real de audio | Se usa `mutagen` para validar que el archivo sea realmente de audio. | Implementado |
| Validación de extensiones | Se controlan formatos permitidos de audio e imagen. | Implementado |
| Edición de tracks | Se valida propiedad del track y se permite modificar metadata. | Implementado |
| Protección de audio vendido | No se permite reemplazar el archivo de audio si el track ya tiene compras. | Implementado |
| Eliminación de tracks | Eliminación segura mediante `POST`, CSRF y validación de propietario. | Implementado |
| Reproducción controlada | El audio público se entrega mediante una ruta Django controlada. | Implementado |

> La reproducción controlada evita exponer directamente la ruta física del archivo, pero no constituye DRM.

---

# 30-08-2026

## Interfaz y experiencia de usuario

Se modernizaron las principales páginas del sistema manteniendo la identidad visual de BeatsCloud.

### Páginas modernizadas

- Inicio.
- Catálogo de usuarios.
- Catálogo de tracks.
- Detalle de track.
- Perfil público de artista.
- Perfil público de productor.
- Perfil privado de artista.
- Perfil privado de productor.
- Edición de perfil.
- Subida de track.
- Edición de track.
- Carrito.
- Pago.
- Pago exitoso.
- Pago cancelado.
- Login.
- Registro.
- Activación de cuenta.
- Recuperación de contraseña.
- Creación de suscripción.
- Confirmación y pago de suscripciones.
- Página “Sobre nosotros”.

### Catálogo de tracks

Se agregaron:

- búsqueda;
- filtros;
- rango de precio;
- filtros por género;
- ordenamiento;
- paginación;
- indicador de track comprado.

### Interacción

- Sistema de Me gusta.
- Comentarios.
- Eliminación segura de comentarios.
- Mensajes globales mediante Bootstrap.

---

# 31-08-2026

## WebpayTransaction y estados de pago

Se amplió el modelo de transacciones para trabajar con tres estados:

```text
PENDING
AUTHORIZED
CANCELLED
```

Se creó y aplicó la migración correspondiente.

### Cancelación segura antes de Webpay

Se implementó una vista autenticada que:

- recibe la transacción por ID;
- valida que pertenezca al usuario;
- solo modifica transacciones `PENDING`;
- actualiza el estado a `CANCELLED`;
- diferencia entre carrito y suscripción;
- utiliza formulario `POST` con CSRF.

### Cancelación dentro de Webpay

También se corrigió el caso donde el usuario entra a Webpay y cancela allí.

Cuando Transbank retorna sin `token_ws`, BeatsCloud utiliza los datos `TBK_*` disponibles para localizar de forma segura la transacción correspondiente y marcarla:

```text
PENDING -> CANCELLED
```

Se probó correctamente tanto para:

- carrito;
- suscripciones.

### Pago autorizado del carrito

Se corrigió el flujo de éxito para que la transacción local quede explícitamente:

```text
AUTHORIZED
```

después de que Transbank confirma correctamente el pago.

Se comprobó que después del pago:

- `WebpayTransaction` queda `AUTHORIZED`;
- no quedan ventas pendientes correspondientes en el carrito;
- no se duplica el historial de compras.

---

# Seguridad de credenciales Transbank

## Credenciales fuera del código

Las credenciales de Transbank fueron retiradas de `app/views.py`.

Ahora se utilizan variables de entorno:

```env
TRANSBANK_COMMERCE_CODE=
TRANSBANK_API_KEY=
TRANSBANK_INTEGRATION_TYPE=TEST
```

Y las vistas acceden a:

```python
settings.TRANSBANK_COMMERCE_CODE
settings.TRANSBANK_API_KEY
settings.TRANSBANK_INTEGRATION_TYPE
```

Se comprobaron los cuatro puntos principales del flujo Webpay:

- creación de pago del carrito;
- confirmación de pago del carrito;
- creación de pago de suscripción;
- confirmación de pago de suscripción.

Todos continuaron funcionando después de mover la configuración a `.env`.

---

# Limpieza del historial de Git

Se detectó que credenciales de Transbank habían aparecido en commits históricos.

Se realizó una limpieza mediante:

```text
git-filter-repo
```

Antes de reescribir el historial:

- se creó un bundle local de respaldo;
- se verificó el bundle;
- se preparó un reemplazo temporal de secretos.

Después:

- se reescribió el historial;
- se verificó que los valores sensibles ya no aparecieran;
- se restauró el remoto;
- se realizó un `force-with-lease`;
- se eliminó el archivo temporal utilizado para el reemplazo.

### Importante

El bundle de respaldo del historial antiguo puede contener referencias a secretos anteriores y debe mantenerse privado o eliminarse cuando ya no sea necesario.

Si un compañero tiene un clon anterior a la reescritura del historial, se recomienda volver a clonar el repositorio para evitar reintroducir commits antiguos.

---

# Configuración segura de Django por entorno

Se reemplazó la configuración fija de:

```python
DEBUG = True
ALLOWED_HOSTS = []
```

por configuración basada en variables de entorno:

```env
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DJANGO_CSRF_TRUSTED_ORIGINS=
```

`settings.py` construye por entorno:

- `DEBUG`;
- `ALLOWED_HOSTS`;
- `CSRF_TRUSTED_ORIGINS`.

Se mantiene:

```python
SESSION_COOKIE_SECURE = not DEBUG
```

para permitir HTTP local durante desarrollo y usar cookies seguras cuando `DEBUG=False`.

### Verificación realizada

Se comprobó desde Django que:

- `DEBUG=True` en el entorno local;
- `ALLOWED_HOSTS` carga localhost, 127.0.0.1 y el dominio configurado;
- `CSRF_TRUSTED_ORIGINS` carga correctamente el origen HTTPS;
- `SESSION_COOKIE_SECURE=False` en desarrollo.

`python manage.py check` continuó mostrando:

```text
System check identified no issues (0 silenced).
```

---

# VS Code Dev Tunnels

Se configuró correctamente el proyecto para compartirlo temporalmente mediante el puerto 8000.

Configuración utilizada:

- Django ejecutado en `0.0.0.0:8000`;
- puerto reenviado desde VS Code;
- visibilidad pública cuando se necesita compartir;
- protocolo interno HTTP;
- URL pública HTTPS generada por VS Code.

Se resolvió un error `404` del túnel eliminando y recreando el puerto reenviado.

Cada integrante debe utilizar su propio dominio de Dev Tunnel en su `.env`:

```env
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,SU-DOMINIO.brs.devtunnels.ms
DJANGO_CSRF_TRUSTED_ORIGINS=https://SU-DOMINIO.brs.devtunnels.ms
```

El dominio personal del túnel no debe quedar escrito en `.env.example`.

---

# Documentación para el equipo

Se actualizó `README.md` con una guía completa para levantar BeatsCloud desde cero.

Incluye:

- clonado del repositorio;
- creación y activación de `.venv`;
- uso de `python -m pip`;
- instalación de `requirements.txt`;
- creación de `.env`;
- variables Django;
- PostgreSQL;
- Gmail SMTP;
- migraciones;
- administrador;
- ejecución local;
- Dev Tunnels;
- configuración Transbank;
- explicación de estados `PENDING`, `AUTHORIZED` y `CANCELLED`;
- seguridad de secretos;
- limpieza de historial Git;
- trabajo colaborativo;
- solución de errores frecuentes;
- pasos para compañeros con clones anteriores a la reescritura del historial.

También se actualizó `.env.example` con:

```env
DJANGO_SECRET_KEY=
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DJANGO_CSRF_TRUSTED_ORIGINS=

TRANSBANK_COMMERCE_CODE=
TRANSBANK_API_KEY=
TRANSBANK_INTEGRATION_TYPE=TEST
```

además de las variables de PostgreSQL, Gmail y Stripe.

### Commits de documentación registrados

```text
1a3e302 Actualiza configuracion y documentacion del proyecto
7283e34 Actualiza registro de cambios de BeatsCloud
```

---

# 04-09-2026

## Revisión adicional de seguridad de Django

Se realizó una revisión de configuración orientada a separar correctamente desarrollo local y producción.

### `DJANGO_SECRET_KEY`

Se verificó que el entorno local está cargando una clave desde `.env` y no el valor fallback de desarrollo:

```text
USA_FALLBACK_DEV_SECRET_KEY: False
```

### `check --deploy`

Se ejecutó:

```powershell
python manage.py check --deploy
```

La revisión detectó recomendaciones de producción relacionadas con:

- HSTS;
- redirección obligatoria a HTTPS;
- `SESSION_COOKIE_SECURE`;
- `CSRF_COOKIE_SECURE`;
- `DEBUG=True`.

En el entorno local estas recomendaciones no se habilitaron de forma indiscriminada, porque el servidor de desarrollo utiliza HTTP.

### `CSRF_COOKIE_SECURE`

Se agregó:

```python
CSRF_COOKIE_SECURE = not DEBUG
```

Comportamiento esperado:

- desarrollo con `DEBUG=True`: `False`;
- producción con `DEBUG=False`: `True`.

Este cambio fue probado sin romper la ejecución local.

### Configuraciones no forzadas en desarrollo

No se considera completada todavía la activación permanente de:

```text
SECURE_SSL_REDIRECT
SECURE_HSTS_SECONDS
```

Estas opciones deben habilitarse solamente cuando exista un despliegue HTTPS real y permanente.

---

# 04-09-2026 — Eliminación segura de cuentas

Se implementó un flujo completo para que artistas y productores puedan eliminar su cuenta de BeatsCloud sin comprometer compras históricas ni dejar datos personales visibles.

## Acceso desde el perfil

Se agregó la opción:

```text
Eliminar mi cuenta
```

en la edición de perfil de:

- artistas;
- productores.

La eliminación no se ejecuta con un solo clic.

---

## Primera verificación: contraseña actual

El usuario debe ingresar su contraseña actual.

Si la contraseña es incorrecta:

- la cuenta no se elimina;
- no se envía código;
- el usuario permanece autenticado;
- se muestra un mensaje de error.

---

## Segunda verificación: correo electrónico

Después de validar correctamente la contraseña:

1. se genera un código aleatorio de 6 dígitos;
2. el código se envía al correo registrado;
3. la cuenta permanece activa mientras no se confirme el código;
4. el código se guarda hasheado en la sesión, no en texto plano;
5. la sesión vincula la solicitud con el ID del usuario;
6. se registra la hora de creación del código;
7. se controla el número de intentos.

### Seguridad del código

El código:

- vence después de 15 minutos;
- tiene un máximo de 5 intentos;
- se compara mediante `check_password`;
- se invalida cuando la verificación termina o supera los límites.

Si la cuenta no tiene un correo registrado, la eliminación no continúa.

---

## Correo HTML para confirmar la eliminación

El correo que contiene el código se modernizó para utilizar diseño HTML coherente con los correos de activación y recuperación de contraseña.

Incluye:

- encabezado visual de BeatCloud;
- nombre del usuario;
- explicación de la solicitud;
- código de 6 dígitos destacado;
- aviso de expiración de 15 minutos;
- advertencia de no compartir el código;
- indicación de ignorar el mensaje si el usuario no inició la solicitud;
- versión de texto como alternativa de compatibilidad.

El envío real mediante Gmail SMTP fue probado manualmente.

---

## Confirmación definitiva

La cuenta solamente se elimina cuando:

```text
contraseña correcta
        +
código de correo válido
```

El flujo definitivo es:

```text
Eliminar mi cuenta
        ↓
Contraseña actual
        ↓
Código de 6 dígitos al correo
        ↓
Validación del código
        ↓
Eliminación definitiva
```

---

## Eliminación transaccional de datos

La operación de base de datos se ejecuta dentro de:

```python
transaction.atomic()
```

Durante el proceso se eliminan o limpian, según corresponda:

- cuenta `User` de Django;
- perfil `Usuario`;
- información personal del perfil;
- descripción personal;
- redes sociales;
- foto de perfil;
- foto de fondo;
- Me gusta;
- carrito;
- compras e historiales propios que corresponden al usuario eliminado;
- suscripciones sin referencias históricas;
- transacciones personales eliminables mediante las relaciones configuradas;
- comentarios e intereses vinculados a la cuenta mediante las relaciones de Django.

Los archivos personales programados para borrado se eliminan después de confirmar la transacción de base de datos.

---

# Eliminación de cuenta de productor

La eliminación de un productor necesitó un tratamiento especial porque otros usuarios pueden haber comprado sus tracks.

## Tracks nunca comprados

Los tracks del productor que no poseen compras:

- se eliminan de la base de datos;
- dejan de estar disponibles;
- sus archivos de audio e imagen se programan para eliminación.

## Tracks ya comprados

Los tracks que poseen compras anteriores no se eliminan.

Se transfieren a un perfil técnico:

```text
UsuarioAnonimo
```

Este perfil:

- no representa al productor original;
- está inactivo;
- no tiene contraseña utilizable;
- no conserva correo del productor;
- no conserva redes sociales del productor;
- no conserva datos personales del productor;
- se reutiliza para contenido histórico anonimizado.

El track conservado reemplaza su descripción por un texto genérico que indica que el creador original eliminó su cuenta.

### Protección comercial

Un track transferido a `UsuarioAnonimo`:

- se conserva para quienes ya lo compraron;
- no puede agregarse nuevamente al carrito;
- no puede venderse a usuarios nuevos;
- no aparece como un productor normal.

### Catálogos

El perfil técnico `UsuarioAnonimo` fue excluido del:

- catálogo de usuarios;
- conteo de artistas/productores.

Los tracks históricos asociados al usuario técnico fueron retirados del catálogo general de nuevas compras.

---

# Suscripciones de un productor eliminado

También se revisaron las suscripciones creadas por productores.

Si una suscripción nunca tuvo transacciones:

- puede eliminarse.

Si una suscripción tiene transacciones históricas asociadas:

- se conserva;
- se reasigna a `UsuarioAnonimo`;
- su detalle se anonimiza.

Esto evita romper registros históricos pertenecientes a otros usuarios.

---

# Eliminación de cuenta de artista/comprador

Se detectó que originalmente:

```python
HistorialVenta.comprador
```

utilizaba eliminación en cascada.

Eso provocaba que, al borrar al artista comprador, también desapareciera la venta del historial del productor.

## Corrección del modelo

Se cambió la relación del comprador para utilizar:

```python
on_delete=models.SET_NULL
null=True
blank=True
```

De esta forma:

- el artista real desaparece;
- su nombre y correo dejan de existir;
- el perfil del artista deja de existir;
- la venta permanece como registro histórico;
- el productor mantiene la información de que existió una venta.

Se creó y aplicó la migración:

```text
app.0014_alter_historialventa_comprador
```

Resultado de la migración:

```text
Applying app.0014_alter_historialventa_comprador... OK
```

---

## Historial del productor: “Usuario eliminado”

Cuando el comprador ya eliminó su cuenta, el productor no ve un usuario inexistente ni un enlace roto.

El historial muestra:

```text
Usuario eliminado
```

Este texto:

- no corresponde a una cuenta real;
- no permite abrir un perfil;
- no conserva username;
- no conserva correo;
- permite mantener únicamente el registro histórico de la venta.

Se diferencia deliberadamente de:

```text
UsuarioAnonimo
```

que es el perfil técnico utilizado exclusivamente para conservar contenido adquirido de productores eliminados.

---

# Correo posterior a la eliminación

Después de completar correctamente la eliminación de la cuenta, BeatsCloud envía un segundo correo al correo que pertenecía al usuario antes del borrado.

Asunto:

```text
Tu cuenta fue eliminada | BeatCloud
```

El correo:

- confirma que la eliminación terminó;
- utiliza diseño HTML coherente con los demás correos de seguridad;
- informa que el perfil y acceso ya no están activos;
- explica que ciertos registros históricos pueden mantenerse de forma anonimizada;
- incluye versión texto para compatibilidad.

El envío se programa después de confirmar la operación de eliminación, evitando enviar una confirmación si la transacción de borrado no terminó correctamente.

La prueba manual confirmó la recepción de:

1. correo de código de verificación;
2. correo final de cuenta eliminada.

---

# Interfaz de eliminación

Se agregaron nuevas pantallas para el proceso:

```text
app/templates/app/eliminar_cuenta.html
app/templates/app/cuenta_eliminada.html
```

La pantalla de eliminación informa claramente:

- que la acción es permanente;
- que primero se requiere contraseña;
- que después se requiere verificación por correo;
- qué ocurre con los datos personales;
- qué ocurre con tracks de productores;
- qué ocurre con registros históricos.

---

# Rutas del flujo de eliminación

Se incorporaron rutas para:

```text
/cuenta/eliminar/
/cuenta/eliminar/confirmar/
```

La confirmación definitiva utiliza `POST` y CSRF.

---

# Pruebas automatizadas de eliminación de cuenta

`app/tests.py` se amplió para cubrir el nuevo flujo.

Las pruebas incluyen, entre otros casos:

- usuario no autenticado no puede acceder directamente;
- usuario autenticado puede ver la pantalla;
- contraseña incorrecta no elimina;
- contraseña correcta envía correo y no elimina inmediatamente;
- código incorrecto no elimina;
- código correcto elimina;
- productor conserva track comprado bajo `UsuarioAnonimo`;
- track no comprado se elimina;
- historial de venta permanece cuando el artista comprador se elimina;
- comprador del historial queda en `NULL`;
- el productor visualiza `Usuario eliminado`;
- `UsuarioAnonimo` no aparece en el catálogo de usuarios.

### Resultado final

Se ejecutó:

```powershell
python manage.py test app
```

Resultado:

```text
Found 9 test(s).
.........
Ran 9 tests

OK
```

---

# Verificaciones técnicas finales del 04-09-2026

## Compilación de la vista

Se ejecutó:

```powershell
python -m py_compile app\views.py
```

Resultado:

```text
Sin errores de sintaxis.
```

## Migración

Se ejecutó:

```powershell
python manage.py migrate
```

## Seguimiento de cambios recientes

- Se documentaron también la corrección del borrado de usuarios desde Django
  Admin, los mensajes en español y el rechazo de reutilizar la contraseña
  actual al restablecerla, y los controles para mostrar u ocultar ambas claves.
- Se registró el rediseño visual de los botones “Acceder” y “Registrarse” en
  las barras de navegación de React.
- Verificación final del backend: `python manage.py test app` ejecutó 48
  pruebas correctamente.

## Acceso visible a registro en navegación móvil

- Se agregó una acción “Registrarse” explícita y destacada en el panel lateral
  cuando no hay una sesión activa, junto a “Acceder”.
- El botón abre el modo registro y cierra el menú móvil; conserva contraste,
  icono y estados visibles de interacción.
- Verificación: `npm run lint` y `npm run build` finalizaron correctamente.

## Ajustes recientes de administración, recuperación y acceso

- Se corrigió la representación de `HistorialCompra` para que la pantalla de
  confirmación al borrar usuarios en Django Admin pueda mostrar perfiles y
  tracks relacionados sin acceder a atributos inexistentes. Se agregó una
  prueba de regresión para ese caso.
- En la recuperación de contraseña, se tradujo al español el mensaje de
  similitud de contraseña de Django y se agregó la validación para impedir que
  la contraseña nueva sea igual a la actual.
- En la pantalla React para restablecer contraseña se añadieron controles
  accesibles para mostrar u ocultar la contraseña nueva y su confirmación.
- Se hicieron más visibles las acciones “Acceder” y “Registrarse” en las barras
  de navegación de React, con estilos destacados, iconos y estados de foco.
- Se verificaron los correos HTML de confirmación y recuperación para conservar
  el diseño BeatsCloud y los enlaces correctos.

Verificaciones realizadas:

```powershell
python manage.py test app
python manage.py check
cd frontend\client
npm run lint
npm test
npm run build
```

Resultado relevante:

```text
Applying app.0014_alter_historialventa_comprador... OK
```

## Tests

Se ejecutó:

```powershell
python manage.py test app
```

Resultado:

```text
9 tests
OK
```

## Django system check

Se ejecutó:

```powershell
python manage.py check
```

Resultado:

```text
System check identified no issues (0 silenced).
```

## Prueba manual completa

Se comprobó manualmente:

- acceso a “Eliminar mi cuenta”;
- validación de contraseña;
- recepción del correo HTML con código;
- ingreso del código;
- eliminación real de la cuenta;
- recepción del correo final de eliminación;
- funcionamiento general del flujo.

Estado:

```text
PROBADO MANUALMENTE
```

---

# Archivos relacionados con la funcionalidad de eliminación

Durante esta etapa se modificaron o agregaron principalmente:

```text
app/models.py
app/views.py
app/urls.py
app/tests.py
app/templates/app/editar_perfil.html
app/templates/app/editar_perfil_p.html
app/templates/app/eliminar_cuenta.html
app/templates/app/cuenta_eliminada.html
app/templates/registration/perfil_productor.html
app/migrations/0014_alter_historialventa_comprador.py
```

También se utilizaron scripts temporales de apoyo durante las pruebas y aplicación de cambios.

> Los scripts temporales de instalación, reparación o prueba no forman parte de la funcionalidad final y no deberían subirse al repositorio salvo que el equipo decida conservarlos expresamente.

---

# Estado actual de BeatsCloud al 04-09-2026

## Cuentas

- Registro funcional.
- Activación por correo.
- Validación de correo duplicado.
- Recuperación segura de contraseña.
- Eliminación de cuenta para artista y productor.
- Confirmación por contraseña.
- Confirmación adicional por correo.
- Código con vencimiento e intentos limitados.
- Correo de confirmación de eliminación.
- Eliminación de datos personales.

## Perfiles

- Artistas y productores.
- Perfiles públicos y privados.
- Redes sociales seguras.
- Edición de perfiles.
- Eliminación desde edición de perfil.
- Perfiles eliminados dejan de estar disponibles.
- `UsuarioAnonimo` oculto de los catálogos normales.

## Tracks

- Subida solo para productores.
- Validación real de audio.
- Edición y eliminación seguras.
- Reproducción controlada.
- Descarga protegida.
- Prevención de reemplazo de audio vendido.
- Tracks no comprados se eliminan con el productor.
- Tracks ya comprados se conservan anonimizados.
- Tracks anonimizados no se vuelven a vender.

## Comunidad

- Me gusta.
- Comentarios.
- Eliminación segura de comentarios.
- Datos vinculados a usuarios eliminados se limpian de acuerdo con las relaciones configuradas.

## Catálogo

- Búsqueda.
- Filtros.
- Paginación.
- Ordenamiento.
- Indicador de compra previa.
- Exclusión del perfil técnico `UsuarioAnonimo`.

## Carrito

- Ventas pendientes.
- Prevención de duplicados.
- Eliminación segura.
- Pago mediante Webpay TEST.

## Webpay

- Carrito probado.
- Suscripciones probadas.
- Transacciones autorizadas correctamente.
- Cancelaciones registradas.
- Credenciales leídas desde `.env`.
- Estados `PENDING`, `AUTHORIZED`, `CANCELLED`.

## Historiales

- Historial de compra.
- Historial de venta.
- Ventas de compradores eliminados se conservan.
- Comprador eliminado aparece como `Usuario eliminado`.
- No se conserva vínculo a la cuenta eliminada.

## Seguridad

- `.env` ignorado.
- Secrets fuera del código.
- Historial Git limpiado.
- POST + CSRF en acciones sensibles.
- Validación de propietario.
- Retorno Webpay validado.
- Descargas protegidas.
- `ALLOWED_HOSTS` configurable.
- `CSRF_TRUSTED_ORIGINS` configurable.
- `SESSION_COOKIE_SECURE` depende de `DEBUG`.
- `CSRF_COOKIE_SECURE` depende de `DEBUG`.
- `DJANGO_SECRET_KEY` real comprobada en `.env`.
- Eliminación de cuenta con doble verificación.
- Códigos de eliminación almacenados hasheados en sesión.
- Expiración e intentos limitados para código de eliminación.

## Correos

- Activación de cuenta en HTML.
- Recuperación de contraseña en HTML.
- Código de eliminación en HTML.
- Confirmación final de eliminación en HTML.
- Gmail SMTP probado.

## Configuración y equipo

- README actualizado.
- `.env.example` actualizado.
- Dev Tunnels documentado.
- Instrucciones para nuevos integrantes.
- Repositorio preparado para configuración local por integrante.

---

# Puntos que siguen pendientes o deben decidirse al desplegar

Los siguientes puntos no deben marcarse como implementados todavía:

- definir `DEBUG=False` en el entorno real de producción;
- activar `SECURE_SSL_REDIRECT=True` solamente cuando el despliegue HTTPS sea permanente;
- configurar HSTS únicamente cuando el dominio funcione completamente bajo HTTPS;
- volver a ejecutar `python manage.py check --deploy` en el servidor real;
- decidir la política de limpieza automática para transacciones `PENDING` antiguas;
- eliminar imports duplicados o código de baja prioridad en `views.py`;
- eliminar el bundle privado del historial Git antiguo cuando ya no sea necesario;
- documentar en README el nuevo flujo de eliminación de cuenta si el equipo desea incluirlo en las instrucciones generales;
- revisar y eliminar scripts temporales locales antes del próximo commit.

---

# Verificaciones recomendadas antes de cada push

```powershell
python -m py_compile app\views.py
python manage.py test app
python manage.py check
git status --short
git diff --stat
```

Si se modifica `requirements.txt`:

```powershell
python -m pip check
```

Si se modifican modelos:

```powershell
python manage.py makemigrations
python manage.py migrate
```

Antes de subir:

```powershell
git diff
```

para comprobar que no se incluyan:

- credenciales;
- `.env`;
- archivos temporales;
- scripts de reparación que no deban quedar en el repositorio;
- datos de prueba.

---

# Nota final para el equipo

Todos pueden trabajar con el mismo código de GitHub, pero cada integrante debe mantener:

- su propio `.env`;
- su propia `.venv`;
- su configuración local de PostgreSQL;
- su propio dominio Dev Tunnel;
- sus propias credenciales autorizadas.

Los datos locales y los secretos no se sincronizan mediante Git.

**Nunca se deben subir credenciales reales a GitHub.**

---

# Resumen de la revisión del registro

El registro anterior llegaba hasta el 31-08-2026. En esta actualización se incorporaron los cambios posteriores verificados durante la continuación del proyecto, principalmente:

1. revisión adicional de seguridad de Django;
2. `CSRF_COOKIE_SECURE` por entorno;
3. comprobación de `DJANGO_SECRET_KEY`;
4. auditoría con `check --deploy`;
5. eliminación segura de cuentas de artistas y productores;
6. doble verificación por contraseña y correo;
7. código de 6 dígitos con expiración e intentos limitados;
8. correos HTML de eliminación;
9. anonimización de tracks comprados;
10. perfil técnico `UsuarioAnonimo`;
11. conservación de ventas con comprador eliminado;
12. etiqueta `Usuario eliminado` en historial del productor;
13. migración `0014_alter_historialventa_comprador`;
14. pruebas automatizadas ampliadas a 9;
15. pruebas de compilación, migración y `manage.py check`;
16. prueba manual completa del flujo de eliminación.

Con esto el documento queda actualizado al estado probado del proyecto al **04-09-2026**.


---

# Actualización 08-09-2026 — previews de audio de 30 segundos

Se implementó un sistema de vista previa de audio para evitar que usuarios sin compra reciban el archivo completo del track durante la reproducción pública.

Cambios realizados:

1. se agregó el campo `preview` al modelo `Track`;
2. se creó la migración `0015_track_preview`;
3. se agregó `FFMPEG_PATH` a la configuración, utilizando `.env` para la ruta local y `FFMPEG_PATH=ffmpeg` en `.env.example`;
4. se creó `app/audio_utils.py` para generar automáticamente un MP3 de hasta 30 segundos mediante FFmpeg;
5. los tracks nuevos generan su preview automáticamente al ser subidos;
6. se agregó el comando `python manage.py generar_previews` para crear previews faltantes de tracks existentes;
7. se creó una ruta pública separada para reproducir únicamente el archivo preview;
8. la ruta de audio completo quedó restringida a:
   - productor dueño del track;
   - usuario que ya compró el track;
9. usuarios no autenticados y artistas sin compra reciben únicamente el preview;
10. `detalle_track.html` selecciona automáticamente entre preview y audio completo;
11. `catalogo.html` aplica la misma regla de reproducción;
12. el reproductor permite pausar, repetir, adelantar y retroceder dentro del archivo disponible, pero el preview físico no contiene más de los primeros 30 segundos;
13. se generaron previews para los tracks existentes;
14. se reinició la numeración de tracks de prueba después de limpiar tracks antiguos asociados al usuario técnico eliminado;
15. se verificó manualmente el comportamiento del preview tanto en detalle como en catálogo.

Reglas finales de reproducción:

- visitante sin sesión: preview de hasta 30 segundos;
- artista sin compra: preview de hasta 30 segundos;
- comprador: audio completo;
- productor dueño: audio completo.

La protección implementada corresponde a control de acceso y separación física entre el preview y el archivo original; no se considera DRM.

Verificaciones realizadas:

```powershell
python manage.py test app
python manage.py check
python manage.py makemigrations --check
git diff --check
```

Resultados verificados:

- 22 pruebas automatizadas: `OK`;
- `manage.py check`: sin problemas;
- `makemigrations --check`: `No changes detected`;
- `git diff --check`: sin errores de espacios o formato, solo advertencias normales de conversión LF/CRLF en Windows;
- prueba manual del preview de 30 segundos: correcta.

Con esta actualización, BeatsCloud dispone de previews públicos separados del audio original y mantiene el acceso completo únicamente para compradores y propietarios del track.

---

# 05-11-2026 — Sincronización de registros Django con React

Se amplió la lectura de datos de Django en el frontend React para que la interfaz
en modo `hybrid` refleje los registros persistidos, sin sustituir la base de
datos ni exponer información privada de otros usuarios.

## API Django

1. Se agregó `GET /api/usuarios/` para mostrar el directorio de usuarios con
   perfil, excluyendo la cuenta técnica `UsuarioAnonimo` y sin exponer correos
   ni relaciones privadas.
2. La sesión privada ahora incluye los IDs de los tracks que le gustan al
   usuario y sus suscripciones activas, incluidas las autorizadas mediante
   Webpay.
3. La respuesta de suscripciones ahora incluye los datos públicos del
   productor asociado.
4. Se amplió el endpoint de comentarios para permitir eliminar un comentario
   mediante `DELETE`, únicamente por su autor autenticado.

## Frontend React

1. La sincronización inicial carga todas las páginas del catálogo, el directorio
   público, planes de suscripción y, para el usuario autenticado, carrito,
   historiales de compras y ventas.
2. Los perfiles React reflejan los usuarios, tracks, compras, ventas, likes y
   suscripciones existentes de Django.
3. Los comentarios persistidos se cargan al abrir el detalle del track; las
   altas y eliminaciones se guardan en Django y se vuelven a cargar desde el
   servidor.
4. Al cerrar sesión se limpian del estado React los historiales y datos
   privados del usuario anterior.
5. Se deshabilitó la contratación de suscripciones desde React en modo
   `hybrid`, porque todavía no existe un flujo React que cree esa relación de
   manera persistente. Los planes y membresías existentes sí se muestran.
6. Se actualizó la documentación del README sobre lo sincronizado y las
   integraciones aún pendientes.

## Configuración y verificaciones

- Se añadieron `http://localhost:3000` y `http://127.0.0.1:3000` a
  `DJANGO_CSRF_TRUSTED_ORIGINS` en el `.env` local, conservando el origen del
  Dev Tunnel. El `.env` es configuración personal y no debe subirse a Git.
- Se corrigió en el README el comando de clonación para utilizar la rama
  `main`, donde se encuentra integrado React.
- Se añadieron pruebas para el directorio público, likes/suscripciones de la
  sesión y eliminación autorizada de comentarios.

Verificaciones realizadas:

```powershell
python manage.py test app
python manage.py check
python manage.py makemigrations --check --dry-run
cd frontend\client
npm run lint
npm test
npm run build
npm audit
```

Resultados verificados: 33 pruebas Django y 4 pruebas frontend correctas,
compilación TypeScript y build de React correctos, configuración y migraciones
sin problemas, y `npm audit` sin vulnerabilidades reportadas.

## Limitaciones pendientes

- React todavía no persiste la edición de perfiles ni la subida de tracks.
- La contratación de suscripciones debe realizarse desde Django; React solo
  refleja los planes y membresías existentes.
- La activación de cuentas y la confirmación final de Webpay siguen ocurriendo
  en las vistas HTML de Django.
- La sincronización de lectura desde la API no reemplaza la página Django ni
  significa que todas las acciones disponibles allí estén implementadas en
  React.

## Corrección de inicio de sesión React con error 403

- Se verificó el handshake CSRF del endpoint de login con `Origin:
  http://localhost:3000` mediante una prueba Django con comprobación CSRF
  habilitada.
- El cliente React ahora renueva el token y reintenta una sola vez cuando
  Django responde con su página HTML de rechazo CSRF; no reintenta los errores
  JSON de credenciales o de cuenta inactiva.
- El cliente distingue el 403 HTML de CSRF y muestra un mensaje indicando que
  se debe reiniciar Django y autorizar el origen de React.
- En README se agregó la indicación para autorizar el origen HTTPS exacto del
  túnel de React si se usa uno en el puerto `3000`. El dominio del túnel de
  Django en el puerto `8000` no lo reemplaza.

Verificación realizada:

```powershell
python manage.py test app.test_api_shim.ApiShimSecurityTests.test_login_api_accepts_local_react_origin_with_csrf
cd frontend\client
npm run lint
npm run build
```

La prueba CSRF, el chequeo TypeScript y la compilación de React finalizaron
correctamente.

## Activación de cuentas en React

- Los enlaces de activación enviados por el registro de React ahora apuntan a
  `/activar/<uid>/<token>/` en el frontend. La URL base se configura con
  `FRONTEND_URL` en el `.env` raíz (por defecto `http://localhost:3000`).
- Se agregó una pantalla React para mostrar el estado de validación y volver al
  inicio de sesión.
- Se agregó `POST /api/auth/activar/`, que verifica el token y activa la cuenta
  sin iniciar sesión; los tokens inválidos, expirados o de usuarios
  inexistentes se rechazan. Repetir una activación válida es seguro.
- El formulario de registro HTML de Django conserva su enlace y flujo actuales.

Verificaciones realizadas:

```powershell
python manage.py test app.test_api_shim
python manage.py check
cd frontend\client
npm run lint
npm test
npm run build
```

## Recuperación de contraseña en React

- Se agregó el acceso “¿Olvidaste tu contraseña?” al inicio de sesión React y
  un formulario para solicitar el enlace por correo.
- Se informa cuando el correo no está asociado a una cuenta activa, y se
  muestra la confirmación de envío cuando sí corresponde enviar el enlace.
- Los enlaces de restablecimiento del flujo React usan `FRONTEND_URL` y abren
  `/restablecer/<uid>/<token>/`. React permite ingresar y confirmar la nueva
  contraseña; Django verifica el token de un solo uso, su vencimiento y los
  validadores configurados antes de guardarla.
- El flujo HTML de recuperación de Django permanece disponible. Ambos flujos
  comparten los validadores y el generador de tokens de Django.

Verificaciones realizadas:

```powershell
python manage.py test app.test_api_shim
python manage.py check
cd frontend\client
npm run lint
npm test
npm run build
```

### Mensaje para correo no asociado

- En la solicitud React, Django comprueba si el correo corresponde a una
  cuenta activa con contraseña utilizable. Si no encuentra una, responde con
  un mensaje explícito para que la persona pueda corregirlo.
- Si la encuentra, envía el enlace React y confirma que debe revisar su correo.
- Esta respuesta diferencia correos existentes de no existentes, lo que
  permite inferir si una dirección está registrada.

## Registro: nombre artístico separado del usuario de acceso

- Se agregó `Usuario.nombre_artistico` (máximo 100 caracteres) y la migración
  `0016_usuario_nombre_artistico`; las cuentas existentes conservan un valor
  vacío en la base y muestran como alternativa su nombre anterior o usuario.
- Los formularios de React y Django ahora piden nombre, apellido, nombre
  artístico y un usuario de acceso independiente.
- El API guarda el nombre artístico con el perfil, lo devuelve en las
  respuestas públicas y de sesión, y React lo usa para mostrar perfiles y
  productores de tracks.
- Se añadió prueba de registro con un nombre artístico con espacios, envío de
  correo y rechazo cuando falta el nombre artístico.

## Diseño de correos de registro y recuperación

- Se actualizaron los correos HTML de confirmación de cuenta y recuperación
  para reflejar la interfaz React de BeatsCloud: fondo oscuro, tarjetas
  grafito, bordes azul grisáceo y botones/acento ámbar.
- El estilo se aplica tanto a la recuperación desde React como al flujo HTML
  existente de Django; se conservaron sus enlaces, textos alternativos y
  avisos de seguridad.
- Se agregaron comprobaciones de las plantillas HTML en pruebas de envío.

La migración debe aplicarse en cada base local antes de utilizar la nueva
columna:

```powershell
python manage.py migrate
```

## Resumen final de cambios recientes

- Se documentaron la corrección del borrado de usuarios desde Django Admin,
  los mensajes de validación de contraseña en español, el rechazo a reutilizar
  la contraseña actual y los controles para mostrar u ocultar las contraseñas.
- Se registró el rediseño visual de los botones “Acceder” y “Registrarse” en
  la navegación de React.
- Verificación final del backend: `python manage.py test app` ejecutó 48
  pruebas correctamente.
- En el panel lateral móvil se agregó “Registrarse” como botón visible junto
  a “Acceder”, y al seleccionarlo se abre el formulario de registro y se cierra
  el menú.
- Se corrigió el estilo del botón “Registrarse” que se veía negro en la
  navegación: se reemplazó el fondo degradado por un fondo naranja sólido y
  estados hover/foco visibles en TopBar, Navbar y panel lateral. Lint y build
  de React finalizaron correctamente.
- En el formulario de acceso se agregó un control para mostrar u ocultar la
  contraseña antes de iniciar sesión, conservando el comportamiento de envío.
- Se conectó la subida de pistas de productores en modo `hybrid` con la API de
  Django: el formulario envía el audio y los datos persistidos, y solo muestra
  la pista como publicada cuando el backend confirma el guardado.
- Se agregó una prueba de regresión que confirma que una pista subida queda
  guardada y aparece en el catálogo y en el perfil público del productor.

# 05-11-2026

## Integración de funciones Django pendientes en React

- Se conectó la edición del perfil propio a Django para guardar biografía,
  enlaces sociales y archivos de avatar/banner. Se corrigió el parseo de
  formularios `multipart/form-data` enviados mediante `PATCH`, tanto para
  perfiles como para editar la portada de una pista.
- La carga y edición de pistas en modo `hybrid` ahora persisten los metadatos
  disponibles en el modelo Django: tipo de recurso, BPM, tonalidad, mood,
  duración, opciones de archivos, género y portada subida. Las cargas antiguas
  que omiten estos nuevos campos conservan valores predeterminados.
- Se conectaron la creación y contratación de planes de suscripción con las API
  y el flujo de Webpay existente. Los retornos de pago hacia React muestran el
  resultado procesado por Django; no se efectuó una transacción real en este
  cambio.
- Se conectó el reclamo de pistas gratuitas, la descarga protegida del archivo
  disponible, la descarga de la maqueta de preview y la consulta de datos de
  compra con huella HMAC. Se eliminaron descargas `.txt` que simulaban archivos
  de audio o términos legales. El comprobante informa que no es un contrato ni
  establece por sí solo condiciones de licencia.
- Se conectó la eliminación de cuenta desde React mediante verificación de
  contraseña y código enviado por correo, reutilizando la rutina Django para
  anonimizar o retirar datos de manera segura.
- La biblioteca de compras y membresías del perfil de artista solo muestra los
  datos privados de la sesión propia.
- Se agregaron pruebas de API para creación de planes, carga y edición de
  metadatos, edición de perfil, reclamo gratuito/licencia y eliminación de
  cuenta con código. Se actualizó la prueba de métodos HTTP de suscripciones.
- El README describe las funciones conectadas y los límites reales del modelo:
  una pista almacena un archivo de audio (no WAV más stems), los planes no
  persisten beneficios/periodo y el comprobante HMAC no equivale a una licencia
  legal.

Verificaciones ejecutadas:

```powershell
python manage.py test
python manage.py makemigrations --check --dry-run
python manage.py check
cd frontend\client
npm run lint
npm test
npm run build
```

Resultado: 54 pruebas Django aprobadas; 4 pruebas frontend aprobadas; lint,
build, comprobación de migraciones y `manage.py check` finalizados correctamente.

## Aclaración de comprobantes y descargas

- Se reemplazó el verificador local simulado por un aviso que explica que
  Django no ofrece una consulta pública de códigos. Los comprobantes se
  consultan desde la biblioteca de compras de la cuenta autenticada.
- Se retiraron de la interfaz afirmaciones de derechos, reparto de regalías,
  archivos WAV/stems, condiciones de uso gratuito y protección ante reclamos
  que no están respaldadas por los datos del sistema.
- El perfil de productor conserva el historial de ventas, sin ofrecer un
  certificado legal generado localmente.

## Persistencia del subgénero

- Se agregó el campo opcional `Track.subgenre` y la migración `0018_track_subgenre`.
- El formulario de pista, la API Django y los DTO/mapeadores React ahora guardan
  y recuperan el subgénero en modo `hybrid`.

## Validación de portadas al editar pistas

- La API valida las imágenes de portada de las solicitudes `PATCH` con el
  mismo `ImageField` de Django antes de persistirlas.
- La prueba de edición multipart usa una imagen válida y confirma que se guarda.

---

## Cierre de Webpay TEST - 5 y 6 de noviembre de 2026

### Compras y membresias

- Se verifico el checkout de canciones desde React y Django.
- Se completo una compra de prueba por $11.900 CLP,
  con autorizacion de Transbank, entrega y descarga.
- Se habilito la contratacion VIP desde el perfil del productor.
- Se probo el plan VIP de $1.000 CLP de felia7x.
- Se identifico un problema causado por una sesion de navegador
  diferente durante el retorno de Webpay.
- Se corrigio el retorno para validar la orden y su token,
  sin depender del usuario autenticado en el navegador.
- Se incorporo activacion de membresias dentro de una
  transaccion atomica de PostgreSQL.
- Se recupero la orden VIP 49 consultando el estado AUTHORIZED
  directamente a Transbank TEST, sin iniciar otro cobro.
- Se confirmo la membresia activa en PostgreSQL y React.

### Conciliacion y archivo de ordenes antiguas

- Se auditaron las ordenes 19745345 y 31674163.
- Ambas carecian de token guardado, detalle de productos
  y evidencia suficiente para una conciliacion automatica.
- Se creo un respaldo privado fuera del repositorio.
- Se incorporaron archived_for_review, archived_at y
  archive_reason al modelo WebpayTransaction.
- Se creo y aplico la migracion 0022_archivo_legacy_webpay.
- Las dos ordenes se archivaron conservando sus estados
  AUTHORIZED y PENDING, respectivamente.
- Se modifico el control de inicio para excluir exclusivamente
  las ordenes archivadas, sin desproteger las demas.
- Se verifico el desbloqueo de felipeurtubia y felia7x.
- Las ordenes temporales de comprobacion se revirtieron.
- Se agregaron barreras para impedir entregas locales
  desde retornos de ordenes archivadas.
- Las dos ordenes siguen pendientes de conciliacion financiera;
  el archivo no implica cancelacion en Transbank.

### Pruebas y seguridad

- Se incorporaron pruebas de retorno con sesion diferente,
  activacion de membresias, archivo y bloqueo de entregas.
- La suite Django finalizo con 87 pruebas aprobadas.
- python manage.py check no reporto errores.
- No quedaron migraciones pendientes.
- Se verificaron las cuatro ordenes existentes y la membresia VIP.
- Se auditaron archivos preparados para Git, incluyendo tokens,
  credenciales y archivos privados.
- Se sustituyeron ejemplos de credenciales del README por
  marcadores explicitos.
- La auditoria automatica no sustituye la revision manual.

### Control de versiones

- Se prepararon 67 archivos de Django, React, pruebas y documentacion.
- Se creo el commit local 3ffa625:
  feat: integrar mejoras de BeatCloud y pagos Webpay.
- Se comprobo la rama main y la existencia de origin/main.
- La publicacion mediante git push quedo pendiente.

### Mejoras pendientes

- Evaluar evitar llamadas commit a Transbank cuando una orden
  ya esta archivada, siempre que pueda identificarse con seguridad.
- Resolver manualmente la conciliacion financiera de las dos
  ordenes antiguas si se obtiene evidencia suficiente.
- No considerar probados los cobros recurrentes ni los pagos
  de produccion: las verificaciones fueron en ambiente TEST.

---

## Mejoras del carrito y reproductor - 05-11-2026

### Carrito de compras

- Se elimino el mensaje sobre la validacion de Django.
- Se conservo la validacion real de Webpay.
- Se comprobo visualmente el carrito.

### Reproductor de audio

- Se agrego un boton X para cerrar el reproductor.
- Al cerrar, el audio se detiene y se limpia el estado.
- Se incorporaron controles de reproducir y pausar.
- Se agregaron botones para retroceder y avanzar 5 segundos.
- Se mejoro el control de progreso y duracion.
- Se corrigio la sincronizacion del estado de reproduccion.
- Se conserva la limitacion del archivo de vista previa.

### Validaciones

- Compilacion React/Vite aprobada.
- Cuatro pruebas automatizadas frontend aprobadas.
- Funcionamiento visual confirmado en navegador.
- No se modificaron Django, PostgreSQL ni los pagos.
- Cambios preparados para un nuevo commit.

---

## Confirmacion previa de compra - 06-11-2026

### Mejoras implementadas

- Se incorporo una ventana de confirmacion antes de Webpay.
- El carrito incluye el boton Revisar compra.
- La ventana muestra canciones, subtotal, IVA y total estimado.
- Se agrego la opcion Volver al carrito.
- Se permite cerrar la confirmacion con Escape.
- El usuario conserva sus productos al regresar al carrito.
- Solo el boton de confirmacion inicia el checkout existente.
- La validacion definitiva del pago permanece en Django.

### Verificaciones

- Compilacion React/Vite aprobada.
- Cuatro pruebas automatizadas frontend aprobadas.
- Apertura de la ventana confirmada en navegador.
- Cierre mediante boton y tecla Escape confirmado.
- No se inicio un nuevo pago durante las pruebas visuales.
- No se modificaron Django, PostgreSQL ni Webpay.
- La confirmacion final contra Webpay queda pendiente de prueba.

---

## Mejoras del catalogo React - 06-11-2026

### Filtros de precios

- Se incorporaron cuatro rangos de precios en pesos chilenos.
- Se conservaron los filtros Todos, De pago y Gratis.
- Se actualizaron las opciones de restablecimiento.

### Ordenamiento

- Se agrego el ordenamiento por antiguedad.
- Se agrego el ordenamiento por precio mayor.
- Se agrego el ordenamiento alfabetico A-Z y Z-A.
- Se conservaron las opciones anteriores.

### Paginacion

- Se agrego paginacion de 6, 12 y 24 canciones.
- Se incorporaron botones Primera, Anterior, Siguiente y Ultima.
- Se actualizaron las vistas de tabla y cuadricula.
- Los cambios de filtros reinician la navegacion de paginas.
- La paginacion se realiza en React, sobre las pistas cargadas.

### Validaciones

- Compilacion React/Vite aprobada.
- Cuatro pruebas automatizadas existentes de Webpay aprobadas.
- Filtros y ordenamiento verificados visualmente.
- Paginacion verificada visualmente.
- No se modificaron Django, PostgreSQL ni los pagos.

---

## Generos dinamicos Django y React - 06-11-2026

### Catalogo

- Se reemplazo el selector fijo de generos por opciones dinamicas.
- Se reutilizan los generos recibidos desde la API de Django.
- Se conserva el genero original de cada cancion.
- Se eliminaron las conversiones Jazz a Boom-Bap y Metal a Drill.
- Se mantienen los filtros, ordenamiento y paginacion.

### Publicacion y edicion

- El formulario React utiliza los generos registrados en Django.
- Se conservan los identificadores reales de cada genero.
- La publicacion envia el ID del genero seleccionado.
- La edicion envia el ID correspondiente cuando cambia el genero.
- Se conserva el modo de demostracion.
- Se valida la seleccion del genero antes de guardar.

### Validaciones

- Compilacion React/Vite aprobada.
- Cuatro pruebas automatizadas existentes de Webpay aprobadas.
- Catalogo y selector de generos verificados visualmente.
- Selector de publicacion verificado visualmente.
- Formulario de edicion y genero original verificados visualmente.
- No se realizaron publicaciones ni ediciones reales en la prueba.
- Persistencia real de generos pendiente de prueba controlada.
- Django y PostgreSQL no fueron modificados.

---

## Pruebas automatizadas de generos - 06-11-2026

### Pruebas incorporadas

- Se agrego app/test_generos_api.py con cuatro pruebas Django.
- Se verifico la publicacion con el ID real del genero Jazz.
- Se verifico la edicion de una cancion de Jazz a Metal.
- Se verifico el rechazo de un ID inexistente al editar.
- Se verifico el rechazo de un ID inexistente al publicar.

### Resultados

- Cuatro pruebas ejecutadas: 4 aprobadas y 0 fallidas.
- Django System Check: sin problemas.
- Las pruebas utilizaron una base PostgreSQL temporal.
- La base temporal fue eliminada al finalizar.
- No se realizaron modificaciones a la base beatsbd.
- No se modificaron canciones ni pagos existentes.
- No se cambio la logica de produccion de Django.
- El archivo de pruebas queda disponible para futuras regresiones.

### Estado

- Persistencia de generos verificada mediante pruebas aisladas.
- Publicacion y edicion visual verificadas previamente.
- No se ejecuto en este paso la suite completa de Django.

---

## Enlaces directos a canciones React - 06-11-2026

### Navegacion

- Se incorporaron enlaces directos utilizando el parametro track.
- La URL se actualiza cuando se abre el detalle de una cancion.
- El detalle puede abrirse directamente desde una URL compartida.
- Se sincronizo la navegacion con los botones Atras y Adelante.
- Se actualizo el cierre del detalle para mantener la URL coherente.
- Se conservaron los parametros existentes de la direccion.
- Se mantuvo el sistema de navegacion actual de React.

### Verificaciones

- Compilacion React/Vite aprobada.
- Cuatro pruebas automatizadas existentes de Webpay aprobadas.
- Apertura desde el catalogo verificada visualmente.
- Apertura del enlace en otra pestana verificada.
- Recarga conservando la cancion verificada.
- Navegacion Atras y Adelante verificada.
- Cierre del detalle mediante X verificado.
- Cierre despues de recargar verificado.

### Alcance

- Cambio realizado exclusivamente en App.tsx.
- No se modificaron rutas existentes de Django.
- No se modificaron canciones, usuarios ni pagos.
- No se realizaron cambios en PostgreSQL.
- Enlaces a perfiles publicos pendientes de desarrollo.
- Compartir enlaces fuera del entorno local requiere despliegue.

---

## Enlaces directos a perfiles publicos React - 06-11-2026

### Funcionalidades incorporadas

- Se incorporaron enlaces directos a perfiles mediante el parametro profile.
- Las direcciones utilizan el nombre de usuario publico.
- React resuelve el identificador interno y el rol del usuario.
- Se habilitaron enlaces compartibles para artistas y productores.
- Los perfiles pueden abrirse en nuevas pestanas y recargarse.
- Se sincronizo la navegacion con los botones Atras y Adelante.
- Se mantuvo el acceso a productores desde el detalle de canciones.
- Los perfiles no encontrados muestran Perfil no disponible.
- Se evito mostrar otra cuenta como alternativa ante perfiles inexistentes.

### Verificaciones realizadas

- Compilacion React y TypeScript aprobada.
- Cuatro pruebas automatizadas existentes de Webpay aprobadas.
- Prueba visual de enlace a productor aprobada.
- Prueba visual de enlace a artista aprobada.
- Prueba visual de perfil inexistente aprobada.
- Prueba visual de Atras y Adelante aprobada.
- Prueba visual de navegacion desde cancion a productor aprobada.
- Se comprobaron visualmente los controles privados de perfiles ajenos.

### Alcance y pendientes

- Archivos React modificados: App.tsx y TrackDetailModal.tsx.
- No se modifico Django ni PostgreSQL.
- No se alteraron canciones, cuentas, compras ni pagos.
- La validacion visual no sustituye una auditoria completa de seguridad.
- Pendiente publicar el commit en GitHub.

---

## Pruebas automatizadas de navegacion - 06-11-2026

### Implementacion

- Se creo frontend/client/src/navigation/urlState.ts.
- Se incorporaron funciones reutilizables para leer y construir URLs.
- Se centralizo la resolucion de perfiles publicos por username.
- Se incorporo la validacion de usuarios por ID y rol.
- App.tsx utiliza las funciones del modulo de navegacion.
- Se creo frontend/client/src/navigation/urlState.test.mjs.
- Se actualizo npm test para ejecutar ambas suites.
- No se instalaron dependencias nuevas.

### Pruebas automatizadas

- Once pruebas nuevas de navegacion.
- Cuatro pruebas existentes de Webpay.
- Total ejecutado: 15 pruebas.
- Pruebas aprobadas: 15.
- Pruebas fallidas: 0.
- Compilacion TypeScript y Vite aprobada.

### Verificaciones visuales

- Apertura de enlaces a canciones aprobada.
- Apertura de perfiles publicos aprobada.
- Navegacion combinada aprobada.
- Validacion de perfil inexistente aprobada.
- Navegacion habitual y reproductor aprobados.
- Total: cinco comprobaciones visuales aprobadas.

### Alcance

- No se modifico el backend Django.
- No se realizaron operaciones en PostgreSQL.
- No se alteraron canciones, usuarios, compras ni pagos.
- Las pruebas automatizadas cubren funciones de navegacion.
- Las comprobaciones visuales complementan las pruebas unitarias.
- No se incorporaron pruebas automatizadas de navegador completo.

---

## Totales oficiales del carrito - 06-11-2026

### Correccion implementada

- CartPage.tsx consulta los totales mediante DjangoApi.carrito().
- Django mantiene la responsabilidad del subtotal, IVA y total.
- React valida la coincidencia entre los productos locales y los del servidor.
- Los totales se verifican antes de permitir continuar hacia el pago.
- Si falla la consulta, se informa al usuario y se ofrece reintentar.
- El modo de demostracion conserva su calculo local.

### Verificaciones realizadas

- Compilacion TypeScript y Vite aprobada.
- Quince pruebas automatizadas existentes aprobadas.
- Verificacion visual del carrito con productos existentes aprobada.
- Subtotal, IVA y total coinciden con la respuesta de Django.
- No se realizaron pagos durante la comprobacion.

### Alcance

- Modificacion limitada a CartPage.tsx.
- No se modificaron Django ni las tablas de PostgreSQL.
- No se altero el procedimiento de confirmacion de Webpay.
- Las pruebas automatizadas existentes no cubren directamente
  la nueva integracion de totales del carrito.

---

## Enlaces individuales y menu principal - 06-11-2026

### Mejoras implementadas

- Se incorporaron enlaces directos a las secciones principales.
- El catalogo conserva enlaces a sus categorias de audio.
- Se actualizaron los manejadores del historial del navegador.
- Los enlaces soportan recarga, Atras y Adelante.
- Se conservaron los enlaces de canciones y perfiles publicos.
- Se mantuvieron las restricciones de las vistas privadas.
- Se retiro el buscador de la barra superior.
- La busqueda de canciones permanece disponible en el catalogo.
- Se corrigieron dos manejadores de clic en DiscoverPage.tsx.

### Verificacion tecnica

- Compilacion TypeScript y Vite aprobada.
- Pruebas automatizadas: 23 aprobadas, 0 fallidas.
- Ocho pruebas nuevas sobre enlaces y navegacion.

### Verificaciones visuales

- Enlaces de secciones principales aprobados.
- Enlaces de categorias de audio aprobados.
- Apartados de usuario comprobados.
- Buscador del catalogo comprobado.
- Historial Atras y Adelante comprobado.
- Enlaces a canciones y perfiles comprobados.
- Total: 6 verificaciones visuales aprobadas.

### Alcance y seguridad

- Sin cambios en Django ni PostgreSQL.
- Sin modificar canciones, compras ni pagos.
- Sin dependencias nuevas para las pruebas.
- No se realizaron operaciones en Webpay.

---

## Correccion de acentos del buscador - 06-11-2026

- Se corrigieron los textos accesibles y visibles del buscador del catalogo.
- Se restauraron correctamente los acentos de catalogo, cancion y genero.
- Se verifico visualmente que el buscador funciona correctamente.
- Compilacion aprobada y 23 pruebas automatizadas aprobadas.
- Sin cambios en Django, PostgreSQL, canciones o pagos.

---

## Acceso a biblioteca tras Webpay - 06-11-2026

### Mejora implementada

- Se incorpora un boton para acceder a compras y descargas
  desde el aviso de retorno exitoso de Webpay.
- El acceso se muestra a cuentas de artista tras intentar
  sincronizar sus datos con Django.
- La navegacion abre Mi perfil, donde se encuentra la
  biblioteca y las descargas.
- No se ofrece el boton en retornos fallidos o en revision.
- Django conserva el control de autorizacion de descargas.

### Comprobaciones

- Compilacion React y TypeScript aprobada.
- 23 pruebas automatizadas existentes aprobadas.
- Biblioteca de artista abierta correctamente.
- Compras existentes visibles sin realizar pagos.

### Limitaciones pendientes

- No se ha realizado una prueba integral del retorno real
  de Webpay y posterior descarga.
- La sincronizacion de datos no demuestra por si sola
  la aprobacion de una transaccion concreta.
- Las pruebas existentes no cubren directamente el nuevo
  comportamiento del aviso de retorno.

### Seguridad

- Sin modificaciones en Django ni PostgreSQL.
- Sin compras ni operaciones Webpay durante las pruebas.
- Cambios de interfaz limitados a App.tsx y AppContext.tsx.

---

## Implementacion D3 - Sesiones Django - 06-11-2026

### Implementacion
- Autenticacion mediante sesiones Django y proteccion CSRF.
- Django conserva la autoridad sobre identidad y permisos.
- React controla logout, expiracion y rutas privadas.
- Se incorpora recuperacion mediante nuevo inicio de sesion.
- Documentacion en docs/INTEGRACION_BACKEND.md.

### Validacion
- Compilacion TypeScript y React aprobada.
- 23 pruebas automatizadas React aprobadas.
- 5 pruebas Django aprobadas con base temporal.
- Login y logout comprobados.
- Rutas privadas comprobadas.
- Expiracion simulada y recuperacion comprobadas.

### Pendientes
- Verificar caducidad real por tiempo.
- Registrar el cierre formal de D3 en DDPB-66.

### Seguridad
- Sin cambios en datos reales de PostgreSQL.
- Sin pagos ni modificaciones a canciones o compras.

---

## Integracion SPA con API real y respaldo mock - 06-11-2026

- API real (`hybrid`) y modo `mock` seleccionables con `VITE_API_MODE`.
- Corregido tipo `DPagoInit` para coincidir con la respuesta Django.
- Actualizado comentario de configuracion antiguo en `app/api_shim.py`.
- Agregadas 7 pruebas de integracion aislada en `app/test_integration_real.py`.
- Pruebas: React 23/23, autenticacion Django 5/5, integracion Django 7/7.
- Validacion visual con API real y respaldo mock aprobadas (pasos 199 y 200).
- Documentacion ampliada en `docs/INTEGRACION_BACKEND.md`.
- Pagos Webpay reales y registro en base principal no ejecutados.
- Pendiente: validacion integral del pago en ambiente de integracion.
- Sin cambios en canciones, compras ni datos reales de PostgreSQL.

<!-- BEATCLOUD_CONSOLIDADO_2026_11_06_PASOS_196_210 -->

## 2026-11-06 - Consolidado de trabajo: API real/mock y unificacion de repositorios (pasos 196-210)

**Alcance:** avances realizados y resultados comunicados en esta conversacion hasta el intento de publicacion del paso 210. Esta seccion complementa el historial anterior sin sustituirlo. Las verificaciones descritas se basan en las salidas de PowerShell y en las comprobaciones visuales confirmadas; no debe confundirse una prueba simulada con un cobro real.

### Antecedentes utilizados

- Se partio de un BeatCloud con Django/PostgreSQL y SPA React/TypeScript/Vite; ya se habian integrado sesiones Django, proteccion CSRF, navegacion, carrito e inicio del flujo Webpay. La rama `main` del repositorio de origen estaba en `01e2bd1` antes de la etapa API real/mock.
- Se mantuvieron como antecedentes de desarrollo los commits `8d7f7f1` (totales/IVA del carrito desde Django), `daa41c6` (navegacion y busqueda), `fcb4c32` (ajuste visual), `e1ad46f` (retorno Webpay y acceso a compras/descargas) y `01e2bd1` (autenticacion Django/CSRF). Estas referencias no reemplazan sus registros historicos previos.

### Integracion de la SPA con Django real y modo mock (196-202)

- **196 - Diagnostico de conectividad:** el primer sondeo HTTP devolvio 0 porque los servidores no estaban iniciados. Se levantaron Django en `127.0.0.1:8000` y Vite en `localhost:3000` y se repitieron consultas de solo lectura. Se comprobaron `/api/catalogo/` (4 canciones en esa ejecucion), `/api/session/`, `/api/csrf/`, respuestas 401/405 de rutas protegidas y proxy de `/api/` por Vite. Se confirmo `VITE_API_MODE=hybrid` como modo normal y `mock` como respaldo; no era correcto usar `rest` como indicaba un comentario antiguo.
- **197 - Ajuste de contrato y documentacion:** `frontend/client/src/api/types.ts` dejo de exigir `session_id` en `DPagoInit`, porque la respuesta de inicio de pago Django no lo proporciona; `DWebpayTransaction` mantuvo su identificador interno. Se corrigio un comentario de `app/api_shim.py` y se amplio `docs/INTEGRACION_BACKEND.md`. Compilacion `tsc -b && vite build` aprobada; **23/23 pruebas React** y **5/5 pruebas de autenticacion Django** aprobadas. Sin commit en este paso.
- **198 - Integracion aislada de Django:** se creo `app/test_integration_real.py` con **7/7 pruebas aprobadas**: registro/activacion/login, catalogo y filtros, carrito/totales/eliminacion, rechazo de pago con carrito vacio, inicio de pago con Webpay simulado, descarga protegida y compra ficticia, y track gratuito con descarga. Se empleo una base de datos temporal de pruebas y respuestas simuladas de Webpay; no hubo cobros ni cambios en datos reales.
- **199 - QA visual API real:** se confirmaron desde la SPA el catalogo real, login, carrito existente sin modificaciones, biblioteca y descarga ya autorizada, logout y bloqueo de rutas privadas. No se realizaron compras ni registros reales durante esta verificacion visual.
- **200 - QA de modo mock:** el frontend se ejecuto en el puerto `3001` con `VITE_API_MODE=mock` y siguio funcionando con Django detenido. Se verificaron catalogo de demostracion, navegacion y ausencia de pagos reales.
- **201 - Documentacion y commit de origen:** se actualizaron `docs/INTEGRACION_BACKEND.md` y `REGISTRO_CAMBIOS_BEATSCLOUD.md`, y se guardaron los ajustes de codigo y el nuevo test. Commit local **`d8b4376`**, `test: validar API real y conservar modo mock en BeatCloud` (5 archivos). El primer intento fallo por ejecutarse desde `frontend/client/`; se corrigio ejecutandolo desde la raiz del proyecto.
- **202 - Publicacion del origen:** el commit **`d8b4376`** se publico y verifico en `felipe-urtubia/BeatsCloud`, rama `main`, avanzando desde `01e2bd1`. El recorrido completo de aprobacion y retorno real de Transbank quedo pendiente de validacion en ambiente de integracion.

### Unificacion para repositorio de entrega (203-210)

- **Objetivo:** cumplir la accion 5 de la Retrospectiva del Sprint 1 y unificar el codigo actual en `Fase 2/Evidencias Proyecto/Evidencias de sistema/client/` y `server/` de `yaeaelo/2026_2_MA_CAPSTONE_005D_GRUPO_4`, conservando los repositorios de origen como historial.
- **203 - Prevuelo:** se verifico como unica fuente actualizada `felipe-urtubia/BeatsCloud` en `d8b4376` y se clono por separado el repositorio del profesor, cuyo commit base era **`f96708d`**. El inventario inicial identifico `client/` antiguo (42 archivos), `server/` antiguo (101), `alpha/` duplicado (90), un `.env` versionado en el `client/` antiguo, y documentos en `Evidencias de documentacion`. No se modifico ningun remoto.
- **204 - Auditoria de duplicados y documentos:** `alpha/` contenia **90 archivos, ninguno exclusivo respecto de `server/`**; 15 archivos comunes diferian. Se identificaron **5 documentos de gestion** (acta de Sprint 1, indicadores de calidad, planilla de defectos, pruebas backend y respuesta API de tracks). Se constato que el `.env` antiguo estuvo en un commit, sin detectar variables con nombres sensibles y valores no vacios en esa revision limitada; esto **no demuestra** que el historial este libre de secretos.
- **205 - Migracion local:** en el clon de entrega se sustituyeron las versiones antiguas con **52 archivos del frontend** y **127 archivos del backend**, tomados del commit `d8b4376`; se retiro `alpha/` del arbol activo y el `.env` antiguo; se preservaron `.env.example` de ambos servicios. Se quito una contrasena fija de PostgreSQL de la copia de entrega, se actualizo el README y se conservaron los 5 documentos de gestion sin alterar. Ni el origen ni el remoto del profesor fueron modificados.
- **206/206B/206C - Auditoria y QA:** hubo dos falsos bloqueos iniciales del verificador por comparacion de finales de linea y por la ruta Unicode `documentacion`. Corregidos, se comprobaron los **179 archivos** contra los blobs Git, los **5 documentos** intactos, `npm ci`, compilacion TypeScript/Vite y **23/23 pruebas React**. `python manage.py check` no informo problemas. La primera ejecucion completa de Django registro **101/103 pruebas aprobadas y 2 fallas CSRF HTTP 403**, no un fallo general de login.
- **206D - Diagnostico CSRF:** el proyecto de origen tenia un `.env` local y 3 origenes de confianza, incluidos `http://localhost:3000` y `http://127.0.0.1:3000`; la copia limpia de `server/` no tenia `.env` y mostraba 0 origenes. Ambas pruebas fallidas enviaban `Origin: http://localhost:3000` con token CSRF. No se desactivo el middleware ni se copiaron secretos.
- **206E - Revalidacion Django:** se establecieron temporalmente los dos origenes locales mediante `DJANGO_CSRF_TRUSTED_ORIGINS` en la ejecucion de prueba, manteniendo token y cookie CSRF. Se aprobaron las **2/2 pruebas afectadas** y la suite completa **103/103 pruebas** (`python manage.py test app`, desde `server/`). La base `test_beatsbd` se creo y destruyo en las pruebas; no se modifico la base principal ni se invoco un pago real. **Fecha del QA: 2026-11-06**.
- **207 - Evidencia y documentacion:** se actualizo el README de entrega y se crearon `QA_UNIFICACION_2026-11-06.md` y `REGISTRO_EVIDENCIA.md` en `Fase 2/Evidencias Proyecto/Evidencias de documentacion/`; los cinco archivos originales de gestion se conservaron intactos. Se registro explicitamente la condicion de orígenes CSRF para las pruebas.
- **208/208A/208B/208C - Commit de unificacion:** el primer intento de staging detecto 54 archivos `client/` en vez de 52. Se confirmo que los dos adicionales eran `tsconfig.app.tsbuildinfo` y `tsconfig.node.tsbuildinfo`, caches generadas por TypeScript. Otro intento reconocio un `.gitignore` nuevo creado en la migracion. Tras corregir reglas `*.tsbuildinfo` y exclusion de `.env`, el commit local de unificacion quedo en **`064e3f7`** (`chore: unificar BeatCloud en client y server para entrega`). Incluye la retirada de **90 archivos de `alpha/`** del arbol activo, sin borrar su historial Git.
- **209 - Evidencia enlazada:** `REGISTRO_EVIDENCIA.md` recibio el enlace al primer commit de unificacion: `https://github.com/yaeaelo/2026_2_MA_CAPSTONE_005D_GRUPO_4/commit/064e3f7c6388e1a4a0c50a62432c268b12144804`. Se creo un segundo commit local **`8b77074`**, solo de registro de evidencia. El enlace requiere publicar los commits para que sea accesible en GitHub.
- **210 - Intento de publicacion:** se verificaron la rama `main`, ambos commits locales y que el remoto del profesor seguia en `f96708d`. `git push` fue rechazado con **HTTP 403**: `Permission to yaeaelo/2026_2_MA_CAPSTONE_005D_GRUPO_4.git denied to felipe-urtubia`. **Los commits `064e3f7` y `8b77074` NO quedaron publicados en el repositorio del profesor**. No se utilizo `force push` y el trabajo quedo disponible localmente en `BeatCloud_Entrega_Grupo4`.

### Resultados consolidados y asuntos pendientes

- **Origen actualizado:** `https://github.com/felipe-urtubia/BeatsCloud`, commit **`d8b4376` publicado** y verificado.
- **Destino de entrega:** `https://github.com/yaeaelo/2026_2_MA_CAPSTONE_005D_GRUPO_4`, base remota observada **`f96708d`**, unificacion **`064e3f7` local** y evidencia **`8b77074` local**. No confundir commits locales con publicados.
- **Pruebas finales verificadas (2026-11-06):** Django **103/103**, React **23/23**, `tsc -b && vite build` exitosa, `python manage.py check` sin incidencias. La suite Django solo aprobo por completo con los origenes CSRF locales declarados explicitamente durante las pruebas.
- **Seguridad:** `.env` eliminado del arbol activo de entrega y `.env.example` disponible en `client/` y `server/`; no se publico una contrasena fija en la copia nueva. El `.env` antiguo permanece en historial Git previo. La revision de secretos fue limitada; si existieron credenciales reales expuestas, deben rotarse, y eliminar el archivo actual no sanea el historial.
- **Pendientes:** obtener acceso de escritura al repositorio de `yaeaelo` (invitacion a `felipe-urtubia` o autenticacion autorizada de una cuenta con permiso), verificar nuevamente el remoto antes de publicar sin `force push`, comprobar en GitHub la presencia de `client/`, `server/` y documentos, mantener documentada la configuracion CSRF para pruebas locales, y realizar en otro momento la validacion real del retorno Webpay/Transbank en entorno de integracion.
- **Esta anotacion historica:** se incorpora al registro sin crear automaticamente commits ni publicar los cambios. Cualquier actualizacion adicional de este registro debe incorporarse deliberadamente a los repositorios correspondientes.

<!-- BEATCLOUD_D9_VALIDACIONES_CERRADAS -->
## D9 - Metadatos musicales: validaciones de subida y edicion (2026-11-08)

- **Estado tecnico:** implementado y probado en el repositorio principal. Publicacion GitHub pendiente de este commit.
- **Migraciones:** 0016_usuario_nombre_artistico, 0017_track_metadata y 0018_track_subgenre existentes y aplicadas. D9 utiliza 0017 para los metadatos; no se crea otra 0016.
- **Modelo y API:** Track incluye bpm, mood, resource_type y has_stems. GET /api/catalogo/ devolvio los cuatro campos para un catalogo local de 4 canciones.
- **Validaciones:** se agrego app/metadata_validation.py y se reforzaron TrackForm (app/forms.py) y track_update_api (app/api_shim.py). BPM entre 1 y 300; resource_type en instrumental/acapella/loop/drumkit; mood en los seis estados definidos por React; has_stems acepta solo valores booleanos reconocidos.
- **Compatibilidad:** upload_api y las vistas Django tradicionales ya usan TrackForm; la edicion PATCH/PUT ahora tambien valida metadatos antes de guardar. No se cambiaron valores existentes de PostgreSQL.
- **Pruebas nuevas:** app/test_d9_metadata.py, 8 de 8 aprobadas, incluida la verificacion de rechazos sin persistir valores invalidos.
- **Regresion:** python manage.py check sin problemas; python manage.py makemigrations --check --dry-run: No changes detected; python manage.py test app -v 1: 111 pruebas, resultado OK, 70.230 segundos, en base temporal de pruebas.
- **Alcance de esta entrega:** codigo y documentacion de validacion D9. No incluye filtros reales del lado del servidor ni despliegue externo, que son trabajo separado.

## Paso D8 — Cierre técnico de integración Cloudflare R2 (11-11-2026)

### Objetivo
Registrar los avances de la implementación del almacenamiento privado de archivos de audio mediante Cloudflare R2 en BeatCloud.

### Implementación backend
- Se incorporó la estructura backend para gestionar el almacenamiento privado de archivos en Cloudflare R2.
- Se desarrollaron las operaciones de presign, confirmación y finalización de cargas.
- Se incorporó el mecanismo de claims para controlar las operaciones de carga.
- Se agregaron validaciones de metadatos y del proceso de recepción de archivos.
- Se incorporó el proceso de promoción de archivos, preparación de staging y generación de previews.
- Se contempló la entrega privada de archivos de audio, incluyendo soporte para solicitudes HTTP Range.
- Se incorporó el control de visibilidad de tracks según su estado de disponibilidad.
- Se mantuvo la compatibilidad con el mecanismo anterior de cargas locales.

### Configuración y protección
- El bucket configurado es `beatcloud-media`, de carácter privado.
- La URL pública de desarrollo permanece deshabilitada.
- `R2_UPLOADS_ENABLED` permanece en `false`; no se habilitó la recepción de nuevas cargas mediante R2.
- Las migraciones `0023_track_r2_fields.py` y `0024_r2uploadclaim.py` están preparadas, pero no se han aplicado a la base de datos PostgreSQL principal.
- No se realizaron cambios de esquema en la base de datos principal durante este cierre.

### Validaciones registradas
- `python manage.py check`: ejecución correcta.
- Pruebas específicas de integración R2: 31 de 31 aprobadas.
- Suite de pruebas de la aplicación: 299 de 299 aprobadas.

### Pendientes para completar la integración
- Integrar el flujo de carga directa R2 en el frontend React: presign, PUT, confirmación y finalización.
- Mantener la transferencia de metadatos y portadas durante el registro de tracks.
- Revisar y validar la configuración CORS del bucket.
- Ejecutar una prueba integral de carga, reproducción y descarga privada.
- Comprobar la compatibilidad del flujo anterior de cargas locales.
- Preparar un procedimiento de respaldo y autorización antes de aplicar las migraciones a PostgreSQL.
- Mantener deshabilitada la activación de nuevas cargas R2 hasta completar las pruebas integrales.

### Versionamiento
- Se publicó el commit `97bd7ec` en la rama `main`.
- Descripción del commit: `feat(r2): integra almacenamiento privado de audio en Cloudflare R2`.
- Este registro documenta los avances backend y deja constancia de que la integración frontend y las pruebas de extremo a extremo siguen pendientes.

<!-- AMPLIACION_BEATSCLOUD_2026_11_12_15 -->

---

# Ampliación del registro — 12 al 15 de noviembre de 2026

> Esta sección se agrega al final del registro existente. No reemplaza ni modifica las anotaciones anteriores. Se documentan los cambios y verificaciones que quedaron respaldados en las conversaciones y salidas de comandos revisadas.

## 12-11-2026 — R2: conservación del nombre original del audio

- Se reforzó la validación de `original_filename` en `app/r2_presign.py`, rechazando caracteres de control y nombres no válidos.
- Se incorporó el uso del nombre original validado en `app/r2_private_delivery.py` para la reproducción y descarga de archivos almacenados en R2.
- La respuesta de entrega utiliza `Content-Disposition` seguro mediante `content_disposition_header`.
- Para tracks antiguos que no tienen `original_filename` válido, se conserva la compatibilidad utilizando el nombre derivado de la clave del objeto R2.
- Se ampliaron las pruebas de `app/test_r2_private_delivery.py` para comprobar el nombre original tanto en reproducción (`inline`) como en descarga (`attachment`), además de la compatibilidad con registros anteriores.
- Se incorporó el campo `Track.original_filename` mediante la migración `0025_track_original_filename`.

### Verificaciones registradas

```powershell
python manage.py test app.test_r2_private_delivery
python manage.py test app.test_r2_presign app.test_r2_registration_guard app.test_r2_registration_prepare app.test_r2_track_registration
python manage.py check
```

Resultados:
- `app.test_r2_private_delivery`: 13/13 pruebas aprobadas.
- Pruebas de presign, guard, preparación y registro R2: 44/44 aprobadas.
- `python manage.py check`: sin problemas.

## 12-11-2026 — R2: validación del flujo de carga y limpieza de rutas

- Se continuó la validación del flujo backend de R2, incluyendo recepción por bloques, comprobación del tamaño, validación real del audio mediante Mutagen y limpieza de archivos temporales.
- En el frontend, `UploadTrackModal.tsx` delega el proceso de publicación en la función `uploadTrack` de `AppContext.tsx`.
- En esta etapa, `has_stems` seguía funcionando como indicador de metadatos; todavía no existía un selector ni una carga independiente de archivos stems.
- Se creó un respaldo externo de los archivos de configuración y rutas antes de aplicar los ajustes:
  `BeatCloud_backup_20261112_194830`.

### Corrección de rutas Django y cierre de sesión

- Se consolidó el registro de las rutas R2: `r2_presign_upload`, `r2_confirm_upload` y `r2_finalize_upload`.
- Se retiraron las rutas R2 duplicadas de `app/urls.py`, manteniendo allí la ruta de finalización; las rutas de presign y confirmación quedan centralizadas en `api_shim`.
- Se estandarizaron los nombres de las rutas de presign y confirmación en `app/api_shim.py`.
- Se eliminó la ruta antigua `/logout/` y una ruta duplicada de cierre de sesión que apuntaba a `app_logout`.
- En `app/templates/base.html`, el cierre de sesión pasó de un enlace GET a un formulario POST con token CSRF.
- Se verificaron las rutas de logout de Django y React, las tres rutas R2, la ausencia de rutas duplicadas y la eliminación de `/logout/`.

### Verificaciones registradas

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 1
cd frontend\client
npm run test
npm run build
```

Resultados:
- Django: 299/299 pruebas aprobadas.
- Frontend: 23/23 pruebas aprobadas.
- `makemigrations --check --dry-run`: `No changes detected`.
- `python manage.py check`: sin problemas.
- Compilación TypeScript y build Vite: correctos; 1926 módulos transformados.

## 13-11-2026 — Conciliación segura de órdenes Webpay

- Se incorporó `app/webpay_reconciliation.py` para consultar el estado de órdenes pendientes mediante el servicio de estado de Transbank.
- El servicio de conciliación identifica la orden y contrasta la respuesta del proveedor con los datos locales antes de actualizar el estado financiero.
- La conciliación no entrega canciones ni activa membresías por sí misma. Una autorización que no tenga entrega confirmada debe permanecer pendiente de revisión, sin generar una segunda entrega.
- Se integró la conciliación de órdenes pendientes antiguas con las protecciones de inicio de pago de `app/webpay_checkout_guard.py`.
- Se reforzaron los controles del retorno Webpay en Django para comprobar la orden, el estado de autorización, el monto y el `session_id`.
- El procesamiento del carrito utiliza el pedido original guardado en `cart_snapshot`, no el contenido que el usuario tenga actualmente en el carrito.
- Se utilizaron bloqueos transaccionales (`transaction.atomic()` y `select_for_update()`) para evitar entregas concurrentes o duplicadas.
- Las órdenes archivadas para revisión manual permanecen fuera del flujo automático de entrega.

### Estado de las órdenes revisadas

- Orden local ID `54`: estado `PENDING`, con token Webpay, sin entrega registrada y sin archivo de revisión. Quedó pendiente de consulta/conciliación con Transbank; no se debe asumir que está cancelada ni entregada.
- Orden local ID `46`: estado `PENDING`, sin token guardado y archivada para revisión. Se conserva archivada y no debe procesarse automáticamente.
- La inspección de estas órdenes no constituye un cobro nuevo ni una confirmación de entrega.

> No se registra aquí un resultado de suite completa para esta modificación porque la salida revisada no aporta un conteo final verificable de pruebas.

## 14-11-2026 — Backend R2: almacenamiento de portadas

- Se agregó el campo `Track.r2_cover_key` para asociar una portada privada almacenada en Cloudflare R2.
- Se creó la migración `0026_track_r2_cover_key`, dependiente de `0025_track_original_filename`.
- Se desarrollaron las validaciones del token firmado de carga de portada, la preparación/promoción del objeto desde la ruta pendiente hacia la clave privada y los controles de propiedad de la clave.
- Se incorporó la entrega de portadas privadas mediante Django, sin exponer al frontend la clave interna ni la URL del bucket.
- Se preparó el flujo de actualización de portada para validar el token, promover la nueva portada y limpiar la anterior después de guardar correctamente el cambio.
- Se agregaron pruebas específicas para la validación del token, preparación, entrega y actualización de portadas R2.
- En el PASO 46 se verificó la compilación y se aprobaron 41/41 pruebas, incluyendo promoción y validación de portadas.
- El PASO 47 integró el flujo backend en cuatro archivos y obtuvo 56/56 pruebas aprobadas.
- El PASO 47.1 generó `PASO47_R2_WORKFLOW_SOURCE.txt` como extracción de fuentes de solo lectura; ese paso no modificó archivos.
- Al cierre de esta etapa, la integración del flujo de portadas en el frontend React todavía estaba pendiente.

## 15-11-2026 — Integración de portadas R2 en React

### Publicación de tracks

- Se conectó el flujo de portada opcional de `UploadTrackModal.tsx` con la API R2 de Django.
- El frontend solicita una URL firmada para `kind: 'cover'`, sube el archivo directamente a Cloudflare R2 y luego confirma la recepción mediante Django.
- Se validan las extensiones JPG, JPEG, PNG y WEBP, la correspondencia entre extensión y MIME, y un tamaño máximo de 10 MB.
- La publicación solo continúa si Django confirma que el objeto recibido corresponde al tipo, tamaño y MIME esperados.
- El token de carga de portada (`cover_upload_token`) se entrega al proceso de finalización del track junto con los metadatos.
- Se mantuvo el flujo de carga de audio separado del de portada: ambos utilizan presign, transferencia directa a R2 y confirmación en Django.

### Edición de tracks

- Se integró en `AppContext.tsx` la carga directa de una nueva portada R2 durante la edición de un track.
- La edición solicita presign, sube el archivo directamente a R2, confirma la carga y envía `cover_upload_token` a `DjangoApi.updateTrack`.
- En `app/api_shim.py` se incorporó la entrega de la portada mediante `GET /api/track/<track_id>/cover/`.
- El serializador `ser_track()` devuelve esa ruta en el campo `foto` cuando el track tiene `r2_cover_key`; no expone la clave privada de R2.
- La actualización valida el token y la propiedad de la clave. La portada anterior se limpia después de guardar la nueva; si falla el guardado, se intenta limpiar el objeto nuevo para evitar dejarlo abandonado.
- Se incorporaron los módulos `app/r2_cover_delivery.py` y `app/r2_cover_bridge.py`, además de pruebas para entrega, guard, preparación y actualización de portadas.
- El parche PASO 59.10 modificó `app/api_shim.py` y `frontend/client/src/context/AppContext.tsx`, y creó los módulos y pruebas nuevos correspondientes.
- La aplicación del parche no ejecutó migraciones ni modificó canciones u objetos R2 existentes.

### Vista previa de portada en el formulario

- Se agregó la vista previa de la imagen seleccionada en el formulario de publicación.
- Se corrigió la disposición del texto/etiqueta y la vista previa mediante el ajuste PASO 59.37, para que ambos elementos no se superpongan ni queden asociados visualmente de forma incorrecta.
- La selección de portada, la vista previa, el flujo de carga R2, la respuesta de Django y la visualización en el catálogo React se comprobaron manualmente en el navegador.
- Se verificó que el catálogo respondiera HTTP 200 con 10 resultados y que el campo `foto` apuntara al endpoint Django de portada R2.

### Ajuste visual del detalle de track y texto de compra

- En `frontend/client/src/components/TrackDetailModal.tsx` se eliminó únicamente la frase:
  `Django confirmará el pago antes de registrar la compra.`
- La modificación fue exclusivamente de texto visible. No se alteró la lógica de carrito, checkout, Webpay, confirmación ni registro de pagos.
- Antes del cambio se creó el respaldo:
  `TrackDetailModal.tsx.bak_remove_django_payment_20261115_195405`.
- Se utilizó el script temporal `PASO_ELIMINAR_TEXTO_DJANGO.py` para realizar una sustitución única y comprobar que la frase ya no apareciera. El script se eliminó después de ejecutarse.
- Se comprobó que el respaldo del componente permaneciera disponible y que la lógica de pagos no fuera modificada por este ajuste.

### Verificación de compilación

```powershell
cd frontend\client
npm run build
```

Resultado:
- `tsc -b` finalizó correctamente.
- Vite 6.4.5 transformó 1926 módulos.
- Build de producción completado correctamente en 2.68 segundos.
- No se documenta en este paso una ejecución adicional de la suite completa de pruebas frontend o backend.

## 15-11-2026 — Inventario de archivos temporales y respaldos

- Se realizó una inspección de solo lectura de los archivos locales candidatos a limpieza, distinguiendo respaldos, scripts/informes PASO y archivos temporales.
- Se consultó `git status --short --untracked-files=all` para identificar archivos modificados y no rastreados.
- El inventario detectó múltiples respaldos `.bak`, carpetas `backups`, archivos de diagnóstico y fuentes `PASO34` a `PASO59`, además de archivos de contexto R2 y `r2-cors.json`.
- Entre los archivos identificados se encuentran respaldos de `app/api_shim.py`, `app/models.py`, módulos R2, pruebas R2, `UploadTrackModal.tsx`, `TrackDetailModal.tsx` y `AppContext.tsx`.
- También se identificaron archivos de pruebas que forman parte de la cobertura automatizada y que no deben confundirse con scripts temporales.
- Durante la ejecución del bloque de inspección apareció un error de sintaxis al ejecutar un `else` separado del bloque PowerShell correspondiente. El error no ejecutó operaciones de borrado.
- Resultado explícito de la inspección: **no se eliminó ningún archivo**.

### Pendiente de limpieza

- Clasificar los respaldos y scripts PASO uno por uno antes de decidir su eliminación.
- Mantener los archivos de pruebas automatizadas (`test_*.py`) y los módulos fuente que forman parte de la implementación.
- No eliminar respaldos de archivos modificados hasta comprobar que el código actual está validado y que existe otro respaldo recuperable cuando corresponda.
- Revisar los archivos no rastreados y el estado de Git antes de preparar el siguiente commit.
- La limpieza del inventario queda pendiente; esta anotación no autoriza ni registra la eliminación de archivos.

---

**Fin de la ampliación del registro al 15-11-2026.**

<!-- AMPLIACION_COMPLEMENTARIA_R2_PASOS_2026_11_15 -->

---

# Ampliación complementaria — hitos R2 de los chats anteriores y anteanterior

> Esta ampliación complementa la sección anterior. Se incorpora al final del mismo registro y conserva íntegro todo el contenido previo. Los resultados de pruebas se anotan como ejecuciones separadas cuando corresponden a comandos o conjuntos distintos. Los datos reconstruidos desde mensajes de conversación se identifican como tales cuando no se conservó el log completo.

## 11–12-11-2026 — Primera integración de carga directa a Cloudflare R2

- Se aplicó la integración inicial mediante el script `BeatCloud_R2_Integracion_Desde_Descargas.ps1`.
- Se creó el respaldo previo:
  `backups/r2_integracion_20261112_010123`.
- Los archivos que quedaron registrados como modificados en esta primera integración fueron:
  - `app/models.py`
  - `app/metadata_validation.py`
  - `app/r2_upload_http.py`
  - `app/r2_upload_workflow.py`
  - `app/r2_track_registration.py`
  - `app/urls.py`
  - `frontend/client/src/context/AppContext.tsx`
  - `frontend/client/src/api/django.service.ts`
- La integración conectó la preparación de la carga, la emisión de URL firmada, la transferencia directa a R2, la confirmación del objeto y la finalización/registro del track.
- Se incorporaron validaciones de metadatos, autorización del productor, reserva de la carga y preparación del audio antes de su publicación.
- Se mantuvo la separación entre el objeto temporal pendiente y el objeto privado definitivo.
- En esta etapa se reportaron 26/26 pruebas R2 aprobadas y compilación del frontend correcta.
- Los puntos que seguían pendientes al terminar esa primera etapa eran la revisión de CORS y la prueba real de extremo a extremo. Esos puntos se verificaron posteriormente y se documentan más abajo.

## 12–13-11-2026 — Resultados intermedios de pruebas R2

Los siguientes resultados corresponden a ejecuciones independientes y no deben sumarse como si fueran una única suite:

| Fecha / etapa | Resultado | Alcance documentado |
|---|---:|---|
| Integración inicial | 26/26 | Pruebas R2 reportadas tras aplicar el primer script de integración |
| Regresión R2 posterior | 39/39 | Resultado comunicado durante la conversación; el comando completo no quedó disponible en los archivos recuperados |
| Entrega privada y nombre original | 13/13 | `app.test_r2_private_delivery` |
| Presign, guard, preparación y registro | 44/44 | `app.test_r2_presign`, `app.test_r2_registration_guard`, `app.test_r2_registration_prepare` y `app.test_r2_track_registration` |
| Verificación agrupada | 57/57 | 13/13 más 44/44, registrados como dos grupos de pruebas |
| Regresión de claims y rutas | 58/58 | Ejecución registrada en `Texto pegado(20261113-213241).txt` |
| Regresión R2 ampliada | 74/74 | Ejecución registrada en `Texto pegado(20261113-233736).txt` |

### Detalle de la regresión 58/58

- La salida conservada confirma que se ejecutaron pruebas de ciclo de vida y servicio de claims, además de las pruebas de rutas R2.
- Se verificaron, entre otros aspectos, que una reserva no se procese dos veces, que no se reinicie un procesamiento ya iniciado, que una clave de otro productor no pueda reutilizarse y que las rutas mantengan la protección CSRF.
- Resultado de la ejecución: `Ran 58 tests ... OK`.

### Detalle de la regresión 74/74

El comando conservado fue:

```powershell
python manage.py test `
    app.test_r2_presign `
    app.test_r2_upload_http `
    app.test_r2_upload_workflow `
    app.test_r2_track_registration `
    app.test_r2_registration_guard `
    app.test_r2_registration_prepare `
    app.test_r2_registration_cleanup `
    app.test_r2_route_wiring `
    --verbosity 2
```

- Resultado: 74 pruebas ejecutadas y aprobadas.
- La salida confirmó que se aplicaron las migraciones en la base de datos temporal de pruebas, incluyendo `0023_track_r2_fields`, `0024_r2uploadclaim`, `0025_track_original_filename` y `0026_track_r2_cover_key`.
- El sistema de comprobación de Django no identificó problemas.
- Esta ejecución de 74/74 es distinta del resultado 72/72 comunicado posteriormente en otra conversación; ambos se conservan como resultados independientes y no se sustituyen entre sí.

## 13-11-2026 — Prueba real de transferencia directa a R2

- Se verificó la configuración CORS del bucket para el origen de desarrollo `http://localhost:3000`.
- La configuración comprobada permitía el método `PUT`, el encabezado `Content-Type`, exponía `ETag` y tenía `MaxAgeSeconds` de 3600.
- Se ejecutó una prueba real de carga del archivo:
  `Mi_Nuevo_Beat_Rock_2026.wav`.
- Tamaño del archivo: 23.040.044 bytes.
- La transferencia directa desde el navegador a Cloudflare R2 respondió HTTP 200.
- R2 devolvió un `ETag`.
- Posteriormente, la confirmación enviada a Django respondió HTTP 200 con:
  - `verified: true`
  - `kind: track`
  - `content_type: audio/wav`
- Esta prueba confirmó que la transferencia directa y la verificación del objeto pendiente funcionaban desde el origen de desarrollo.
- La prueba automatizada del endpoint de finalización también contiene el caso `test_solicitud_valida_regresa_201`, que comprueba la respuesta HTTP 201 al registrar una solicitud válida. Este 201 corresponde a la prueba automatizada del endpoint; no se debe confundir con los HTTP 200 de la transferencia y confirmación reales.

### Prueba aislada posterior de preparación

- Se preparó una comprobación aislada para validar autorización, propietario, nombre original, tamaño, MIME, existencia del objeto pendiente, preparación de copia privada y generación de preview.
- El archivo de prueba fue `_prueba_aislada_r2.py`, eliminado al terminar el intento.
- La ejecución recuperada no terminó correctamente: el token leído desde el portapapeles llegó contaminado con texto adicional y Django lanzó `BadSignature`.
- Por tanto, esa ejecución no debe registrarse como una prueba aislada aprobada ni como una publicación completada.
- La prueba real anterior de PUT y confirmación sí quedó confirmada por separado.

## 13–14-11-2026 — Regresión y ampliación del pipeline de portadas

### PASO 46 y PASO 47

- El PASO 46 verificó la compilación y aprobó 41/41 pruebas relacionadas con promoción y validación de portadas.
- El PASO 47 aplicó cambios en:
  - `app/r2_upload_workflow.py`
  - `app/r2_upload_http.py`
  - `app/test_r2_upload_workflow.py`
  - `app/test_r2_upload_http.py`
- Se generaron respaldos `.paso47.bak` de esos cuatro archivos.
- Se ejecutó `py_compile` sobre los cuatro módulos y la compilación Python fue correcta.
- La batería seleccionada para el PASO 47 ejecutó 56/56 pruebas aprobadas. Incluyó registro de tracks, flujo de subida, endpoint HTTP, preparación/validación de portadas y promoción.
- En esa etapa se dejó constancia de que no se modificaron modelos, migraciones, URLs ni el flujo de audio.
- El archivo `PASO47_R2_WORKFLOW_SOURCE.txt` se generó posteriormente como extracción de fuentes para inspección; no fue un parche de código.

### PASO 49 — Extracción de fuentes de rutas y portadas

- Se generó el archivo `PASO49_R2_ROUTE_COVER_SOURCE.txt`.
- El archivo contiene una extracción de lectura de:
  - `frontend/client/src/api/mappers.ts`
  - `frontend/client/src/api/types.ts`
  - `app/urls.py`
  - `beatcloud/urls.py`
  - respaldos de rutas anteriores a la limpieza y de la primera integración R2
  - referencias al campo y flujo backend de portadas R2
- La extracción permitió comparar el mapeo de datos React, las rutas Django actuales, las rutas respaldadas y el cableado de portadas.
- El PASO 49 fue una inspección/documentación de fuentes, no una modificación funcional del proyecto. No se registra como cambio de código ni como migración.

### PASO 53 y PASO 54 — Diagnóstico de brechas y fuentes

- Se generaron `PASO53_R2_COVER_PIPELINE_GAPS.txt` y `PASO54_R2_COVER_MISSING_SOURCE.txt` como archivos de inspección de brechas y extracción de fuentes.
- Los documentos reunieron referencias a la entrega privada de audio, las rutas protegidas, el guard de autorización, el pipeline de preparación y las pruebas de portadas.
- Estos archivos son artefactos de diagnóstico; no se deben contabilizar como módulos funcionales añadidos al proyecto.

## 14-11-2026 — Integración frontend inicial de portadas R2 (PASO 55)

- Se modificaron dos archivos:
  - `frontend/client/src/api/django.service.ts`
  - `frontend/client/src/context/AppContext.tsx`
- Se creó el respaldo:
  `backups/PASO55_R2_COVER_20261114_211501`.
- Se incorporó el tipo `cover` al flujo de presign y confirmación.
- El frontend solicita una URL firmada para la portada, realiza el `PUT` directamente a R2 y confirma el objeto con Django.
- La confirmación verifica que el objeto sea de tipo `cover`, que el tamaño coincida y que el MIME sea el esperado.
- El token de portada se incorpora al registro mediante `cover_upload_token`.
- El PASO 55 no modificó el backend ni ejecutó migraciones.

## 14–15-11-2026 — PASO 59: diagnóstico y verificación del flujo de portadas

### PASO 59 — Diagnóstico de portadas R2

- Se generó `PASO59_DIAGNOSTICO_PORTADAS_R2.txt` como extracción de contexto y fuentes del backend y frontend.
- El diagnóstico incluyó, entre otros, los módulos de entrega privada de audio, endpoints de reproducción/descarga, serialización, contexto React y formulario de publicación.
- La generación del diagnóstico fue de solo lectura: no modificó código, migraciones, pruebas ni objetos de Cloudflare R2.
- Se generó también `PASO59_1_CONTEXTO_COMPLETO_R2.txt` como recopilación de contexto para continuar el trabajo. Ese paso tampoco modificó el proyecto ni ejecutó migraciones o pruebas.

### PASO 59.10 — Conexión de actualización de portadas

- Se aplicó el parche `PASO59_10_APLICAR_PATCH_PORTADAS.py`.
- Se modificaron `app/api_shim.py` y `frontend/client/src/context/AppContext.tsx`.
- Se incorporaron `app/r2_cover_delivery.py` y `app/r2_cover_bridge.py`, junto con sus pruebas correspondientes.
- La actualización valida el token firmado, el tipo de archivo, el tamaño, el MIME y la propiedad de la clave R2.
- La portada nueva se guarda antes de limpiar la anterior; si falla el guardado, se intenta limpiar el objeto nuevo para no dejar una carga huérfana.
- El parche no ejecutó migraciones ni modificó canciones u objetos R2 existentes.

### PASO 59.35 — Comprobación de vista previa

- Se creó y ejecutó el script temporal `PASO59_35_PATCH_PREVIEW_PORTADA.py`.
- El script detectó que `coverPreviewUrl` ya existía y terminó indicando: `La vista previa ya existe. No se realizaron cambios.`
- Por ello, el PASO 59.35 no debe anotarse como una modificación efectiva de `UploadTrackModal.tsx`.
- A continuación se ejecutó `npm run build`, que finalizó correctamente: TypeScript y Vite completaron la compilación de producción.

### PASO 59.37 — Corrección de la estructura del selector de portada

- Se corrigió el cierre y la separación del `label` del selector de archivo respecto del bloque de vista previa en `frontend/client/src/components/UploadTrackModal.tsx`.
- Se creó un respaldo con sufijo `.bak_paso59_37_20261115_194245`.
- Se mantuvo intacta la lógica de carga R2 y publicación.
- Se volvió a ejecutar `npm run build`; TypeScript y Vite finalizaron correctamente y se transformaron 1926 módulos.

## 15-11-2026 — Resultados adicionales de pruebas y verificación manual de portadas

### Resultados comunicados en la conversación

- Se reportó una regresión R2 de 72/72 pruebas aprobadas, junto con una comprobación seleccionada de 3/3.
- El comando completo y el listado de casos de esa ejecución no quedaron preservados en el log recuperado; por ello se registra como resultado comunicado en conversación.
- En otra ejecución se reportaron 218/218 pruebas de la batería R2 aprobadas en 42,637 segundos.
- También se reportó la suite completa de Django con 350/350 pruebas aprobadas en 97,769 segundos.
- `python manage.py makemigrations --check --dry-run` devolvió `No changes detected`.
- Estos resultados son ejecuciones distintas de las regresiones 58/58 y 74/74 documentadas anteriormente.

### Publicación y comprobación de portadas reales

- Se utilizó el productor temporal `r2_test_productor` para validar la publicación de tracks con almacenamiento R2.
- El productor tenía `user_id=25`, perfil de productor con ID 20 y cuenta activa.
- Se publicaron y verificaron dos tracks de prueba:
  - Track ID 12: `PRUEBA PORTADA R2`.
  - Track ID 13: `campo`.
- Ambos tracks quedaron con `media_status=ready`, audio en R2 y clave de portada privada asociada al propietario.
- Se comprobó que los objetos de portada existían en el bucket privado `beatcloud-media` y que sus metadatos indicaban `image/jpeg`.
- Se verificó el endpoint `GET /api/track/12/cover/`:
  - HTTP 200.
  - `Content-Type: image/jpeg`.
  - `Cache-Control: private, no-store`.
  - `Content-Disposition: inline`.
  - `X-Content-Type-Options: nosniff`.
  - 8.571 bytes recibidos y firma JPEG válida.
- La misma ruta fue probada a través del proxy Vite:
  `http://127.0.0.1:3000/api/track/12/cover/`.
  Respondió HTTP 200, `image/jpeg`, 8.571 bytes.
- Se verificó que `GET /api/catalogo/` incluyera el track 12 y devolviera `foto: /api/track/12/cover/`.
- Para el track 13, el endpoint de portada respondió HTTP 200, `image/jpeg` y 53.545 bytes.
- La portada del track 13 se abrió directamente en el navegador y se visualizó correctamente.
- Esta verificación confirmó la cadena de entrega: objeto privado en R2, endpoint Django, proxy de Vite, serializador del catálogo y visualización en navegador.

## Aclaraciones para mantener la trazabilidad de las pruebas

- Los resultados 26/26, 39/39, 57/57, 58/58, 72/72, 74/74, 218/218 y 350/350 corresponden a ejecuciones o grupos de pruebas diferentes; no se suman entre sí.
- El resultado 57/57 corresponde a los grupos 13/13 y 44/44 documentados en el apartado de entrega privada y validación de registro.
- El resultado 74/74 cuenta con un comando y una salida completos conservados.
- El resultado 72/72 se conserva como dato comunicado en conversación porque no se recuperó su log íntegro; no reemplaza el resultado 74/74.
- La prueba real de PUT y confirmación R2 respondió HTTP 200. El HTTP 201 mencionado en el test automatizado corresponde a la respuesta esperada del endpoint de finalización, no a la transferencia PUT.
- Los diagnósticos y extracciones de fuentes PASO 47.1, PASO 49, PASO 53, PASO 54, PASO 59 y PASO 59.1 son documentación/inspección; no deben contabilizarse como cambios funcionales por sí solos.

---

**Fin de la ampliación complementaria de hitos R2 al 15-11-2026.**

------------------------------------------------------------------------

# 15-11-2026 --- Decisión y procedimiento de limpieza de archivos auxiliares

## Objetivo

Se decidió mantener `REGISTRO_CAMBIOS_BEATSCLOUD.md` como el registro
histórico único de los cambios de BeatsCloud. Los pasos ya ejecutados
deben permanecer documentados en este archivo, pero no es necesario
conservar indefinidamente todos los scripts, diagnósticos, extracciones
de fuentes y archivos temporales que se utilizaron para aplicarlos o
verificarlos.

La limpieza física de esos auxiliares se realizará después de
identificar cada archivo y comprobar que no forma parte de la
aplicación, de las pruebas automatizadas ni de una configuración
necesaria.

## Criterios para clasificar los archivos

### Candidatos a eliminación, previa comprobación

-   Scripts puntuales `PASO*.py` que ya se ejecutaron y cuya función
    quedó completada.
-   Scripts PowerShell `PASO*.ps1` de aplicación única, siempre que no
    sean herramientas reutilizables del proyecto.
-   Extracciones de fuentes y diagnósticos `PASO*.txt` que solo
    sirvieron para inspección y cuyo contenido relevante ya quedó
    documentado.
-   Archivos temporales de prueba y salidas intermedias que no sean
    entradas de otras pruebas o procesos.
-   Copias de trabajo duplicadas que puedan recuperarse desde Git o
    desde un respaldo verificado.

### Archivos que deben conservarse

-   Código funcional de Django y React, incluidos los módulos
    `app/r2_*.py` que participan en la integración R2.
-   Pruebas automatizadas, incluidos `app/test_*.py` y los módulos de
    pruebas R2.
-   Migraciones de Django.
-   Configuración y dependencias necesarias para ejecutar el proyecto.
-   `README.md`, `.env.example` y este registro histórico.
-   Configuraciones de R2, como `r2-cors.json`, hasta comprobar que su
    contenido está aplicado, respaldado o ya no es necesario.
-   Archivos que estén siendo utilizados por otros scripts, pruebas o
    procesos del proyecto.

### Respaldos `.bak` y carpetas `backups`

No se eliminarán de forma masiva. Cada respaldo se revisará junto con el
archivo actual y el estado de Git. Se conservará al menos una vía de
recuperación verificable para los cambios recientes hasta confirmar que
el código está estable y respaldado.

## Procedimiento acordado

1.  Obtener un inventario actualizado con rutas completas y estado de
    Git (`git status --short --untracked-files=all`).
2.  Clasificar los archivos como código funcional, pruebas, migraciones,
    configuración, respaldo o auxiliar temporal.
3.  Comprobar si cada candidato está rastreado por Git, si contiene
    cambios únicos y si otro archivo depende de él.
4.  Preparar una lista explícita de archivos que pueden eliminarse; no
    utilizar patrones generales de borrado sobre todos los archivos
    `PASO*` o `.bak`.
5.  Eliminar únicamente los auxiliares aprobados y ya documentados.
6.  Ejecutar las verificaciones correspondientes: pruebas Django,
    `python manage.py check`, comprobación de migraciones y compilación
    del frontend.
7.  Revisar nuevamente `git status` y `git diff` para confirmar que no
    se hayan eliminado código, pruebas, migraciones ni configuraciones
    necesarias.

## Estado de la limpieza al 15-11-2026

-   La decisión de consolidar la documentación en un solo registro quedó
    establecida.
-   La inspección previa identificó scripts PASO, diagnósticos,
    respaldos y archivos temporales como candidatos para revisión.
-   No se ha realizado una eliminación general de esos archivos.
-   El script `PASO_ELIMINAR_TEXTO_DJANGO.py` sí fue eliminado
    expresamente después de ejecutarse.
-   `PASO59_35_PATCH_PREVIEW_PORTADA.py` se ejecutó, detectó que la
    vista previa ya existía y no modificó el componente. Su eliminación
    física no quedó confirmada en la salida conservada.
-   `PASO59_37_CORREGIR_LABEL_PORTADA.py` se ejecutó y corrigió la
    estructura del selector. Su eliminación física tampoco quedó
    confirmada en la salida conservada.
-   La existencia actual de esos dos scripts y la de los demás
    auxiliares deberá comprobarse mediante un inventario nuevo antes de
    preparar el comando de limpieza.
-   No se registra en esta etapa la eliminación de módulos funcionales,
    pruebas automatizadas, migraciones, canciones de prueba, registros
    de PostgreSQL ni objetos de Cloudflare R2.

**Regla de trazabilidad:** los pasos completados se conservan en este
registro como historial; borrar un script auxiliar no significa borrar
su documentación ni revertir el cambio funcional que aplicó.

## 15-11-2026 — Limpieza de archivos auxiliares PASO

- Se realizó una simulación previa con PowerShell mediante -WhatIf.
- Se identificaron 33 archivos auxiliares correspondientes a extracciones de código, diagnósticos y scripts de aplicación puntual.
- Se registra su eliminación porque los avances funcionales y las verificaciones correspondientes están documentados en este registro.
- No se eliminaron módulos fuente, migraciones, pruebas automatizadas ni configuraciones funcionales.

### Archivos retirados

- `PASO34_R2_CONTEXT.txt`
- `PASO35_R2_MISSING.txt`
- `PASO36_R2_PIPELINE.txt`
- `PASO37_R2_COVER_CONTEXT.txt`
- `PASO38_R2_COVER_IMPLEMENTATION_CONTEXT.txt`
- `PASO39_R2_COVER_NEXT.txt`
- `PASO40_R2_COVER_ROUTES_CLAIMS.txt`
- `PASO41_R2_COVER_FLOW_SOURCE.txt`
- `PASO42_R2_COVER_MODEL_CONFIG.txt`
- `PASO47_R2_WORKFLOW_SOURCE.txt`
- `PASO48_FRONTEND_SOURCE.txt`
- `PASO49_R2_ROUTE_COVER_SOURCE.txt`
- `PASO50_R2_COVER_FLOW_SOURCE.txt`
- `PASO51_R2_COVER_DELIVERY_SOURCE.txt`
- `PASO52_R2_COVER_FULL_SOURCE.txt`
- `PASO53_R2_COVER_PIPELINE_GAPS.txt`
- `PASO54_R2_COVER_MISSING_SOURCE.txt`
- `PASO55_COVER_CURRENT_SOURCE.txt`
- `PASO56_COVER_DELIVERY_AUDIT.txt`
- `PASO57_CODIGO_PORTADAS_R2.txt`
- `PASO58_PORTADAS_COMPLETO.txt`
- `PASO59_1_CONTEXTO_COMPLETO_R2.txt`
- `PASO59_2_ARCHIVOS_R2.txt`
- `PASO59_3_BACKEND_PORTADAS.txt`
- `PASO59_4_FRONTEND_COMPLETO.txt`
- `PASO59_6_FUENTES_PORTADAS.txt`
- `PASO59_7_FUENTES_COMPLEMENTARIAS.txt`
- `PASO59_8_DEPENDENCIAS_PORTADAS.txt`
- `PASO59_9_ULTIMAS_FUENTES_PORTADAS.txt`
- `PASO59_DIAGNOSTICO_PORTADAS_R2.txt`
- `PASO59_10_APLICAR_PATCH_PORTADAS.py`
- `PASO59_35_PATCH_PREVIEW_PORTADA.py`
- `PASO59_37_CORREGIR_LABEL_PORTADA.py`

- Resultado de limpieza: eliminacion efectiva de los 33 archivos confirmada.
- Verificacion posterior: ninguno de los archivos de esta lista permanece en la raiz del proyecto.
- Los cambios funcionales permanecen en sus archivos fuente.
- No se modificaron objetos de Cloudflare R2 ni registros de canciones.

## 16-11-2026 — AUDITORIA DE LIMPIEZA PASO 47 Y PASO 59.10.1

- PASO 47: integracion de portadas R2 en workflow, endpoint HTTP y pruebas.
- Se incorporo preparacion y registro de portada, validacion y limpieza compensatoria ante fallos.
- Se mantuvo compatibilidad con el campo tradicional foto.
- PASO 59.10.1: correccion del boundary multipart en app/test_r2_cover_update.py.
- Ambos scripts cumplieron su funcion y ya no son necesarios para ejecutar la aplicacion.
- Se conservaron los respaldos originales generados por ambos procedimientos.
- No se modificaron modelos, migraciones, pagos, canciones ni objetos de R2 durante esta limpieza.
- Se mantienen pendientes de revision los respaldos historicos y r2_integracion_contexto.txt.

## 16-11-2026 — ARCHIVO HISTORICO DE CONTEXTO R2

- Se verifico que r2_integracion_contexto.txt no estaba rastreado por Git.
- Se traslado el archivo a backups/historico_contexto.
- Se verifico la integridad de la copia mediante SHA256.
- El archivo se conserva como referencia historica, fuera de la raiz.
- REGISTRO_CAMBIOS_BEATSCLOUD.md permanece como registro de hitos y modificaciones.
- No se modificaron modulos funcionales, pruebas, migraciones ni objetos R2.


## 16-11-2026 — Retiro de 12 respaldos duplicados de Git HEAD

- Se verifico individualmente cada respaldo contra su archivo original rastreado en Git.
- Los 12 respaldos coinciden byte por byte con la version HEAD.
- Se autoriza retirar las copias fisicas redundantes.
- Los archivos fuente y pruebas actuales permanecen intactos.
- Las versiones anteriores siguen siendo recuperables mediante Git.
- No se modificaron migraciones, modelos, compras, ventas ni objetos R2.

### Archivos retirados
- `app/models.py.bak_original_filename_20261112_214307`
- `app/r2_private_delivery.py.bak_original_filename_delivery_20261112_225419`
- `app/r2_promotion.py.paso43.bak`
- `app/r2_registration_guard.py.bak_original_filename_20261112_221507`
- `app/r2_registration_prepare.py.bak_original_filename_20261112_221507`
- `app/test_r2_private_delivery.py.bak_original_filename_delivery_20261112_225419`
- `app/test_r2_promotion.py.paso43.bak`
- `app/test_r2_registration_guard.py.bak_original_filename_20261112_221507`
- `app/test_r2_registration_prepare.py.bak_original_filename_20261112_221507`
- `app/test_r2_upload_http.py.paso47.bak`
- `app/test_webpay_regresion.py.bak_20261112_192728`
- `app/views.py.bak_20261112_192728`


- Resultado: eliminacion efectiva de los 12 respaldos confirmada.
- Verificacion posterior: ninguno permanece en su ubicacion original.
- Los 12 archivos fuente y sus versiones actuales permanecen intactos.

## 16-11-2026 — Archivo historico de 23 respaldos

- Se trasladaron 23 respaldos historicos de pruebas.
- Se conservaron las rutas relativas originales.
- Se verifico SHA-256 antes y despues del traslado.
- Se genero manifest_sha256.csv.
- No se modificaron archivos funcionales.
- No se eliminaron pruebas actuales.
- Los respaldos permanecen disponibles para recuperacion.

Ubicacion: backups\historico_pruebas\20261116
Manifiesto: backups\historico_pruebas\20261116\manifest_sha256.csv

## 16-11-2026 - Eliminacion de respaldos y temporales

- Se verificaron los 23 respaldos mediante SHA256.
- Se elimino el archivo historico y su manifiesto.
- Se eliminaron los temporales identificados.
- Se conservaron las pruebas activas y los archivos funcionales.
- No se modificaron modelos, migraciones ni registros comerciales.


---

# 16-11-2026 — Protección financiera, propiedad de R2 e integración de STEMS

## Protección del historial financiero durante la eliminación de cuentas

Se aplicó el parche `beatcloud_parche_cierre_webpay.py` para reforzar el
proceso de eliminación de cuentas y evitar que la eliminación de un usuario
comprometa operaciones financieras que deben permanecer como respaldo
histórico.

### Cambios incorporados

- Se reforzó la conservación de registros y transacciones financieras ya
  finalizadas.
- Se agregaron controles para impedir que la eliminación continúe cuando
  existan operaciones pendientes o pagos que todavía no hayan completado su
  entrega o cierre seguro.
- Se reforzó la validación tanto en las vistas como en la capa API para evitar
  que se pueda omitir la protección utilizando una ruta alternativa.
- Se añadieron pruebas específicas para la protección de los datos
  financieros durante la eliminación de cuentas.

### Archivos relacionados

```text
beatcloud_parche_cierre_webpay.py
app/views.py
app/api_shim.py
app/models.py
app/test_account_deletion_financial.py
```

El parche indicó expresamente que no modificaba la base de datos, las
migraciones ni la integración R2.

### Verificaciones realizadas

```powershell
python manage.py check
python manage.py test app.test_account_deletion_financial app.tests.EliminarCuentaTests
python manage.py test app
```

Resultados registrados:

```text
System check identified no issues (0 silenced).
15 tests: OK
355 tests: OK
```

### Observaciones de formato pendientes en esa revisión

Se ejecutó `git diff --check`. La comprobación detectó tres detalles de
formato que quedaron pendientes de corrección:

- Línea en blanco adicional al final de `app/test_r2_presign.py`.
- Línea en blanco adicional al final de `app/test_r2_track_registration.py`.
- Espacio en blanco al final de una línea de
  `frontend/client/src/components/TrackDetailModal.tsx`.

También aparecieron advertencias de conversión de finales de línea LF/CRLF
en varios archivos de trabajo. Estos avisos no impidieron las pruebas, pero
la revisión de formato no quedó completamente limpia.

---

## Migración de propiedad de archivos privados R2

Se incorporó el campo `r2_owner_user_id` al modelo `Track` para conservar la
identidad del usuario propietario de los objetos privados almacenados en
Cloudflare R2.

La migración aplicada fue:

```text
app/migrations/0027_track_r2_owner_user_id.py
```

La migración incluye la incorporación del campo y el proceso de backfill de
propietarios a partir de las claves R2 existentes, según la estructura de
almacenamiento.

### Aplicación y verificación

Se ejecutó:

```powershell
python manage.py migrate
python manage.py showmigrations app
```

Resultado:

```text
Applying app.0027_track_r2_owner_user_id... OK
```

Las migraciones de `app`, desde `0001_initial` hasta
`0027_track_r2_owner_user_id`, quedaron marcadas como aplicadas `[X]`.

---

## Integración de archivos STEMS con almacenamiento privado R2

Se completó la integración para asociar archivos STEMS a los tracks y
almacenarlos de forma privada en Cloudflare R2.

### Funcionalidad incorporada

- Se agregó el campo `r2_stems_key` al modelo `Track` para asociar el archivo
  STEMS almacenado en R2.
- Se incorporó el flujo de subida mediante URLs prefirmadas, confirmación y
  finalización del registro.
- Se admiten archivos ZIP, WAV y FLAC, con un límite configurado de hasta
  2 GB.
- Se validan la propiedad del track, el token de subida, el tipo MIME y el
  tamaño del archivo antes de aceptar el registro.
- Los STEMS se entregan mediante una ruta autenticada y protegida de Django,
  sin exponer directamente la ubicación privada del objeto R2.
- La interfaz permite incorporar STEMS durante la subida del track y
  consultar/descargar el archivo desde el detalle del track cuando el usuario
  tiene autorización.

### Ruta de descarga

```text
GET /api/track/<id>/stems/
```

### Archivos backend relacionados

```text
app/r2_stems.py
app/r2_registration_guard.py
app/r2_track_registration.py
app/r2_upload_http.py
app/r2_upload_workflow.py
app/test_r2_stems.py
app/urls.py
app/models.py
app/migrations/0027_track_r2_owner_user_id.py
```

### Archivos frontend relacionados

```text
frontend/client/src/api/django.service.ts
frontend/client/src/components/TrackDetailModal.tsx
frontend/client/src/components/UploadTrackModal.tsx
frontend/client/src/context/AppContext.tsx
```

---

## Pruebas de permisos y descarga de STEMS

Se verificaron los permisos desde distintos estados de sesión y acceso:

| Escenario | Respuesta | Resultado |
|---|---:|---|
| Propietario del track | HTTP 200 | Acceso permitido |
| Usuario sin sesión | HTTP 401 | Acceso rechazado |
| Usuario autenticado sin derecho de acceso | HTTP 403 | Acceso rechazado |
| Usuario que reclamó correctamente el track gratuito | HTTP 200 | Acceso permitido |

Los códigos HTTP 401 y 403 correspondieron a los controles de autorización
esperados; no representaron una falla del almacenamiento R2.

### Prueba real de subida y publicación

Se ejecutaron las solicitudes de subida para audio y STEMS:

```text
POST /api/r2/presign/   -> HTTP 200
POST /api/r2/confirm/   -> HTTP 200
POST /api/r2/finalize/  -> HTTP 201
```

La pista quedó publicada y asociada a sus recursos privados.

### Prueba de descarga de la pista ID 14

Se utilizó la acción de reclamación gratuita:

```text
POST /api/track/14/claim-free/ -> HTTP 200
```

Después de la reclamación se comprobaron las descargas:

```text
GET /api/track/14/descargar/ -> HTTP 200
GET /api/track/14/stems/     -> HTTP 200
```

El registro del servidor indicó:

```text
Descarga de audio: 2.116.844 bytes
Descarga de STEMS:   100.365 bytes
```

Se descargó el ZIP de STEMS y se verificó que contenía los archivos:

```text
Kick.wav
Bass.wav
Synth.wav
Percussion.wav
```

La prueba confirmó que el propietario puede subir y descargar los STEMS y
que un usuario con derecho de compra o reclamación gratuita puede acceder a
ellos. Los usuarios anónimos y las cuentas autenticadas sin autorización
siguen bloqueados por el backend.

### Comprobación de sesión y catálogo durante la prueba manual

En los registros del servidor del 16-11-2026 se observaron también las
siguientes respuestas:

```text
POST /api/track/14/claim-free/ -> HTTP 200
GET /api/session/              -> HTTP 200
GET /api/catalogo/?page=1      -> HTTP 200
```

Estas respuestas confirmaron que, después de la reclamación gratuita, la
sesión y la carga de la primera página del catálogo respondieron correctamente.

---

## Verificación general del proyecto al cierre de las pruebas STEMS

Se registraron las siguientes comprobaciones:

- `python manage.py check`: sin problemas del sistema Django.
- `python manage.py test app`: 360 pruebas ejecutadas, todas aprobadas.
- `npm run build`: compilación del frontend React/Vite completada
  correctamente.
- `python manage.py migrate`: migración `0027` aplicada correctamente.
- `python manage.py showmigrations app`: migraciones `0001` a `0027`
  aplicadas.
- Servidor Django iniciado con Django 6.0.6 sin errores de comprobación.
- Endpoints de sesión, catálogo, usuarios y suscripciones respondieron
  correctamente durante la prueba manual.

**Estado al 16-11-2026:** la integración de STEMS con R2, la descarga
protegida y la validación de permisos quedaron implementadas y probadas.
Las tareas de limpieza de auxiliares y respaldos se documentan en las
entradas anteriores de este registro. Durante las pruebas descritas en esta
sección no se eliminaron cuentas, canciones de prueba ni objetos de R2.

---

**Fin de la actualización del 16-11-2026: protección financiera, propiedad
de archivos R2 e integración y pruebas de STEMS.**


---

## Cierre de estabilización R2 y Webpay - 17-11-2026

### 1. Validación de portadas R2

Se ejecutaron las pruebas específicas de almacenamiento y entrega de portadas:

- 117 pruebas ejecutadas.
- 117 pruebas aprobadas.
- Sin errores.
- Migraciones verificadas sin cambios pendientes.

### 2. Validación funcional manual

Se comprobó el funcionamiento desde el servidor local:

- Acceso correcto al servidor Django.
- Visualización correcta de la portada de una canción.
- Persistencia de la imagen después de recargar la página.
- Actualización correcta de la portada al reemplazarla.

### 3. Validación integral del proyecto

Se ejecutó:

`python manage.py test`

Resultado:
- 360 pruebas ejecutadas.
- 360 pruebas aprobadas.
- Sin errores.
- Tiempo aproximado: 206 segundos.

También se verificó:

- `python manage.py check`: correcto.
- `makemigrations --check --dry-run`: sin cambios.
- Migraciones 0001 a 0027 aplicadas.
- `migrate --plan`: sin operaciones pendientes.
- `git diff --check`: correcto.

### 4. Estabilización y control de versiones

Se creó el siguiente commit:

`ea111ab`

Mensaje:

`feat: finalize R2 storage and Webpay reconciliation`

Rama:

`feature/d8-r2-direct-upload`

Resumen:
- 48 archivos modificados o incorporados.
- 5.341 inserciones.
- 397 eliminaciones.

El respaldo histórico de pruebas R2 se mantuvo fuera del control de versiones mediante `.git/info/exclude`, sin eliminar los archivos locales.

### 5. Estado de cierre

- Integración R2: implementada y probada.
- Portadas R2: funcionamiento manual comprobado.
- STEMS: integración y permisos comprobados.
- Webpay: integración y pruebas de conciliación incorporadas.
- Suite completa: 360/360 pruebas aprobadas.
- Migraciones: actualizadas hasta 0027.
- Commit de estabilización: creado.

**Pendiente de esta etapa:** integración del commit en main, publicación en el repositorio remoto y eliminación segura de la rama de trabajo anterior.

---


---

## Cierre D9 - Metadatos musicales - 17-11-2026

### Implementacion

Se verifico la integracion de los metadatos musicales:

- BPM (`bpm`).
- Estado de animo (`mood`).
- Tipo de recurso (`resource_type`).
- Indicador de STEMS (`has_stems`).

Los campos estan incorporados al modelo Track, cuentan con
validaciones y se integran con el flujo de subida directa a Cloudflare R2.

### Migraciones

- 0016_usuario_nombre_artistico: aplicada.
- 0017_track_metadata: aplicada.
- Migraciones 0001 a 0027: aplicadas.
- makemigrations --check --dry-run: sin cambios pendientes.
- migrate --plan: sin operaciones pendientes.

Nota: la migracion de metadatos musicales es 0017,
ya que 0016 estaba ocupada por nombre artistico.

### API y funcionamiento

Se verifico manualmente:

- Subida correcta de canciones.
- Persistencia de los metadatos musicales.
- Exposicion de BPM, mood, tipo y STEMS en el catalogo.
- Visualizacion correcta de los valores asociados a cada cancion.

### Pruebas

Se ejecutaron 38 pruebas automatizadas correspondientes a:

- test_d9_metadata.
- test_r2_track_registration.
- test_r2_upload_workflow.
- test_r2_stems.

Resultado: 38/38 pruebas aprobadas.
Tiempo: 2.193 segundos.

### Estado final

D9: IMPLEMENTADO, INTEGRADO Y VERIFICADO.

No se requirieron modificaciones adicionales al codigo,
nuevas migraciones ni cambios en la infraestructura R2.

---

---

## Cierre D8 - Subida directa a Cloudflare R2 - 17-11-2026

### 1. Objetivo

Implementar y verificar la subida directa de archivos musicales desde
la SPA hacia Cloudflare R2 mediante URLs presignadas PUT, evitando
transferir los archivos pesados a través del servidor Django.

### 2. Configuración del almacenamiento

Se verificó mediante Django:

- Subidas R2 habilitadas.
- Configuración disponible.
- Bucket configurado correctamente.

La prueba de conectividad directa con R2 también fue satisfactoria:

- Generación de URL presignada.
- PUT HTTP 200.
- Verificación del objeto mediante HEAD.
- Eliminación del objeto temporal de diagnóstico.

### 3. Prueba real desde la aplicación

Se realizaron dos subidas desde la interfaz de BeatCloud:

**Archivo de audio WAV**

- Solicitud de URL presignada: HTTP 200.
- Preflight CORS OPTIONS: HTTP 204.
- Subida directa PUT a Cloudflare R2: HTTP 200.
- Confirmación al backend: HTTP 200.

**Archivo ZIP de STEMS**

- Solicitud de URL presignada: HTTP 200.
- Preflight CORS OPTIONS: HTTP 204.
- Subida directa PUT a Cloudflare R2: HTTP 200.
- Confirmación al backend: HTTP 200.

### 4. Finalización y publicación

Se verificó la finalización del registro:

- POST /api/r2/finalize/: HTTP 201.
- Canción incorporada al catálogo.
- Preview generado automáticamente y visible.
- STEMS asociados correctamente a la canción.
- Reproducción de la canción comprobada desde la aplicación.

Las solicitudes PUT se realizaron directamente contra el almacenamiento
Cloudflare R2, no mediante una transferencia del archivo al servidor Django.

### 5. Evidencia de funcionamiento

Se revisó la pestaña Network de Chrome DevTools.

Se identificaron:

- Solicitudes presignadas.
- Preflight CORS satisfactorio.
- PUT de audio con respuesta 200.
- PUT de STEMS con respuesta 200.
- Confirmaciones del backend.
- Finalización con respuesta 201.

También se verificaron los registros de ejecución de Django.

### 6. Estado de aceptación

- URL presignada PUT: VERIFICADA.
- Validación de archivos: IMPLEMENTADA.
- Subida directa desde SPA: VERIFICADA.
- Confirmación al backend: VERIFICADA.
- Preview automático: VERIFICADO.
- Archivos WAV: VERIFICADOS.
- STEMS: VERIFICADOS.
- Publicación en catálogo: VERIFICADA.

**D8: IMPLEMENTADO Y FUNCIONALMENTE VERIFICADO.**

### 7. Validación automatizada y cierre técnico

**Pruebas específicas R2:**
- 61 pruebas ejecutadas.
- 61 pruebas aprobadas.
- Sin errores.

**Suite completa Django:**
- 360 pruebas ejecutadas.
- 360 pruebas aprobadas.
- Resultado: OK.
- Tiempo: 110.732 segundos.

**Frontend:**
- npm run build: correcto.
- TypeScript: compilación correcta.
- Vite: 1.926 módulos transformados.
- Tiempo: 2.94 segundos.

**Resultado:** pruebas automatizadas y compilación aprobadas.

### 8. Estado de publicación

- Implementación D8: verificada.
- Pruebas automatizadas: aprobadas.
- Compilación frontend: aprobada.
- Commit documental: pendiente.
- Publicación en main: pendiente.

---
## 22-11-2026 - Persistencia y recuperación de previews en producción

**Estado:** IMPLEMENTADO Y FUNCIONALMENTE VERIFICADO.

### 1. Diagnóstico

- Los audios originales estaban almacenados en Cloudflare R2.
- Las previews se almacenaban localmente en Render.
- El almacenamiento efímero no garantizaba su persistencia.
- Las solicitudes de reproducción presentaban errores HTTP 404 y 500.

### 2. Solución implementada

- Generación de previews MP3 mediante FFmpeg.
- Almacenamiento persistente de previews en Cloudflare R2.
- Registro de las referencias en PostgreSQL.
- Entrega mediante URLs GET firmadas con vigencia de 600 segundos.
- Conservación del acceso privado a los audios originales.
- Compatibilidad con el almacenamiento local.
- Validación de existencia y tamaño de los objetos R2.

### 3. Nuevos módulos

- app/r2_preview_storage.py
- app/r2_preview_delivery.py
- app/r2_preview_recovery.py
- app/management/commands/recuperar_previews_r2.py

### 4. Recuperación de previews existentes

Se estableció una conexión TLS con PostgreSQL de Render.

Se auditaron las canciones existentes:

- ID 1: Mi Nuevo Beat Rock 2026.
- ID 2: preview prueba.
- ID 3: BeatCloud D8 prueba WAV 24bit 48kHz 45s.

Los tres originales fueron verificados y sus previews recuperadas.

La recuperación no modificó los audios originales.

### 5. Validación automatizada

- Pruebas Django ejecutadas: 405.
- Pruebas aprobadas: 405.
- Errores: 0.
- Django system check: correcto.
- Migraciones pendientes de generación: ninguna.
- Compilación TypeScript y Vite: correcta.

### 6. Publicación y despliegue

- Rama: main.
- Commit: 7cec7e1.
- Archivos modificados y agregados: 21.
- Inserciones: 1775.
- Eliminaciones: 28.
- Publicación GitHub: correcta.
- Despliegue automático Render: correcto.
- Duración del despliegue: 57,5 segundos.
- Estado del servicio: Live.

### 7. Pruebas HTTP en producción

| Track | Render | Vercel | Tamaño MP3 |
|---|---|---|---|
| 1 | HTTP 200 | HTTP 200 | 235557 bytes |
| 2 | HTTP 200 | HTTP 200 | 3063 bytes |
| 3 | HTTP 200 | HTTP 200 | 322101 bytes |

Todas las respuestas entregaron contenido audio/mpeg.

### 8. Validación funcional en navegador

- Reproducción sin iniciar sesión: VERIFICADA.
- Reproducción con sesión iniciada: VERIFICADA.
- Subida de una nueva canción: VERIFICADA.
- Confirmación de publicación por Django: VERIFICADA.
- Reproducción de la nueva canción: VERIFICADA.

### 9. Auditoría final de producción

- Canciones R2 disponibles: 4.
- Previews correctas: 4.
- Previews pendientes: 0.
- Previews con problemas: 0.

**Resultado: corrección de persistencia y reproducción R2 completada.**

### 10. Documentación actualizada

- README.md.
- Modelo de datos y almacenamiento.
- Despliegue y configuración.
- Registro de validación QA.
- Registro histórico de cambios BeatsCloud.

### 11. Tareas pendientes

- [x] Modificar la posición de la notificación de subida exitosa.
  - Mensaje: Subida completada y confirmada por Django.
  - Ubicación actual: parte superior de la pantalla.
  - Ubicación requerida: parte inferior de la pantalla.
  - Tipo: mejora visual del frontend.
  - Prioridad: baja.
  - No modificar el flujo funcional de subida.

- [x] Validar el flujo completo de compra y descarga mediante Webpay TEST.

---


## 22-11-2026 - Mejora visual de notificación de subida

**Estado:** IMPLEMENTADO Y VERIFICADO EN PRODUCCIÓN.

- Componente: UploadTrackModal.tsx.
- Notificación trasladada al final del formulario.
- Mensaje y nombre del archivo conservados.
- Lógica de subida a Django y R2 sin modificaciones.
- Pruebas frontend: 26/26 aprobadas.
- TypeScript: correcto.
- Build Vite: correcto (2,99 segundos).
- Commit: cef7140.
- Publicación en GitHub y validación en Vercel: correctas.

---

## 22-11-2026 - Validación integral de Webpay y seguridad de audio

**Estado:** IMPLEMENTADO Y VERIFICADO EN AMBIENTE TEST.

### 1. Profesionalización de mensajes

- Eliminación de referencias técnicas a Django en los mensajes visibles revisados.
- Actualización de textos de pagos, descargas, conexión y subida.
- 15 archivos actualizados.
- 36 textos reemplazados.
- 26 pruebas frontend aprobadas.
- TypeScript y compilación Vite correctos.
- Commit: `4d97b99`.

### 2. Sincronización de reproductores

- Corrección de la duración mostrada en el detalle de las canciones.
- Selección coherente entre preview y audio original.
- Sincronización del contador y la barra de progreso.
- Control de saltos de reproducción.
- Incorporación de siete pruebas automatizadas.
- Total de pruebas frontend: 33 aprobadas.
- Validación funcional en navegador: correcta.
- Commit: `c029e0d`.

### 3. Integración Webpay TEST

- Configuración del ambiente de integración de Transbank.
- Compra aprobada mediante tarjeta de prueba.
- Retorno correcto a BeatsCloud.
- Registro de compra en PostgreSQL.
- Descarga y reproducción del audio original desde R2.
- Simulación de un pago rechazado.
- Mensaje de rechazo mostrado correctamente.
- Conservación de las compras anteriores.

### 4. Auditoría de PostgreSQL

| Transacción | Pista | Monto CLP | Estado | Compra registrada |
|---|---|---|---|---|
| 1 | 5 | 21420 | AUTHORIZED | Sí |
| 2 | 4 | 21420 | CANCELLED | No |

- Historial de compras: 1 registro.
- Historial de ventas: 1 registro.
- Precio base: 18000 CLP.
- IVA: 3420 CLP.
- Total autorizado: 21420 CLP.
- Transacciones archivadas para revisión: 0 de las dos auditadas.
- Auditoría ejecutada en modo de solo lectura.

### 5. Validación de permisos HTTP

| Acceso | Reproducción original | Descarga original |
|---|---|---|
| Visitante anónimo | HTTP 403 | HTTP 403 |
| Artista sin compra | HTTP 403 | HTTP 403 |
| Artista comprador | HTTP 200 | HTTP 200 |

### 6. Resultado

- Protección del audio original verificada.
- Compra y descarga E2E en Webpay TEST verificadas.
- Pago rechazado sin entrega de producto verificado.
- Reproducción de previews verificada.
- Sincronización de reproductores verificada.

**Nota:** Las operaciones corresponden al ambiente de integración de Transbank. No se realizaron cobros reales ni una certificación comercial de Webpay para producción.

---

## Validación de suscripciones personalizadas - 23-11-2026

**Commit implementado:** `5cb3ad9`

### Funcionalidades implementadas

- Creación de planes por productores.
- Configuración de precios, descripciones y beneficios.
- Contratos de 1 a 12 meses o de 1 a 5 años.
- Edición, desactivación y reactivación de planes.
- Contratación mediante Webpay Plus en entorno TEST.
- Activación de membresías después de confirmar el pago.
- Cálculo del vencimiento según la duración contratada.
- Conservación de las condiciones originales del contrato.
- Renovación manual, sin cobros automáticos.
- Visualización de membresías vigentes y vencidas.

### Validación técnica

- 428 pruebas Django aprobadas.
- 33 pruebas frontend aprobadas.
- Despliegue de Django en Render: exitoso.
- Despliegue de React en Vercel: exitoso.
- Migraciones 0029, 0030 y 0031 aplicadas correctamente.

### Prueba funcional con Webpay TEST

- Productor: felipes.
- Artista: feli-urtubia.
- Plan: Plan de prueba BeatsCloud.
- Monto: $1.000 CLP.
- Duración contratada: 1 mes.
- Inicio: 23-11-2026.
- Vencimiento calculado: 23-12-2026.
- Resultado: operación exitosa y membresía vigente.
- Persistencia después de recargar: comprobada.
- Desactivación del plan duplicado: comprobada.
- Membresía conservada después de desactivar el plan: comprobada.

### Prueba automatizada de renovación

**Commit de validación:** `93757f8`.

Fecha: 23-11-2026.

- Inicio de membresía: 23-11-2026.
- Vencimiento calculado: 23-12-2026.
- Membresía activa antes del vencimiento.
- Membresía inactiva al alcanzar el vencimiento.
- Sin renovaciones ni cobros automáticos.
- Nueva contratación manual permitida tras vencer.
- Una orden pendiente no reactiva la membresía.
- Segundo pago simulado como autorizado.
- Reactivación correcta hasta el 23-01-2027.
- Desactivar el plan no cancela la renovación vigente.
- Suite Django: 429 pruebas aprobadas.
- Suite frontend: 33 pruebas aprobadas.
- TypeScript y compilación Vite: correctos.

La prueba de renovación utiliza autorizaciones simuladas
en una base de datos temporal. No representa una segunda
operación real en Webpay TEST.

### Pendiente de validación funcional

- Renovación de una membresía después de su vencimiento real.
- Verificación del cambio automático a estado vencido cuando llegue la fecha.

---

## 23-11-2026 - Distintos medios de pago para artistas

**Historia de usuario:** Como artista, quiero tener distintos medios de pago.

**Estado:** IMPLEMENTADO Y VALIDADO TECNICAMENTE EN LOCAL. VERIFICACION MANUAL Y PUBLICACION PENDIENTES.

### Objetivo

Informar al artista sobre los medios de pago disponibles
al comprar pistas musicales o contratar servicios de productores.

### Medios de pago

- Tarjetas de crédito.
- Tarjetas de débito.
- Tarjetas de prepago compatibles.
- Procesamiento mediante Webpay Plus de Transbank.
- Operaciones en pesos chilenos (CLP).

La modalidad de tarjeta se selecciona en Webpay Plus.
No se implementan procesadores independientes por tipo de tarjeta.

### Archivos modificados

1. frontend/client/src/components/PaymentMethodsNotice.tsx
   - Nuevo componente reutilizable.
   - Muestra crédito, débito y prepago.
   - Informa sobre el procesamiento seguro mediante Transbank.

2. frontend/client/src/components/CartPage.tsx
   - Muestra los medios aceptados en la confirmación de compra.

3. frontend/client/src/components/ProducerProfilePage.tsx
   - Muestra los medios aceptados antes de contratar una membresía.

### Alcance de la implementación

- Se conserva la integración Webpay existente.
- No se modificaron los endpoints del backend.
- No se modificó la base de datos.
- No se agregaron migraciones.
- No se incorporó Stripe.
- No se implementaron pagos en dólares.
- Otros proveedores chilenos quedan para una segunda etapa.

### Validaciones locales realizadas

Fecha: 23-11-2026.

- 37 de 37 pruebas frontend aprobadas.
- Cuatro pruebas nuevas de PaymentMethodsNotice.
- Renderizado de crédito, débito y prepago verificado.
- Información de Webpay Plus, Transbank y CLP verificada.
- Modos visuales normal y compacto comprobados.
- Presencia del componente en carrito y suscripciones comprobada.
- TypeScript sin errores.
- Compilación Vite exitosa.
- git diff --check sin errores.

### Correcciones durante la implementación

- Se corrigieron dos importaciones faltantes del componente.
- Se corrigieron caracteres acentuados en los medios de pago.
- Se ajustaron las pruebas para utilizar escapes Unicode.
- Se mantuvo el flujo existente de Webpay sin cambios de backend.

### Validaciones pendientes

- Verificar las interfaces visualmente en el navegador.
- Comprobar las modalidades de tarjeta en Webpay TEST.
- Publicar en GitHub y verificar el despliegue.

### Estado de publicación

Cambios locales sin commit ni push al momento de este registro.

---

## 23-11-2026 - Correccion de PostgreSQL local y API de suscripciones

**Estado:** CORREGIDO Y VERIFICADO EN ENTORNO LOCAL.

### Problema detectado

- Error HTTP 500 al consultar /api/suscripciones/.
- PostgreSQL informaba que no existia app_suscripcion.descripcion.
- El codigo Django estaba actualizado.
- La base de datos local tenia tres migraciones pendientes.

### Diagnostico

- PostgreSQL local en puerto 5432.
- Conexion por loopback IPv6 (::1/128).
- Proceso PostgreSQL identificado en Windows.
- No se modifico la base de datos de Render.

### Respaldo realizado

- Respaldo completo de PostgreSQL local con pg_dump 18.3.
- Archivo: beatscloud-local-20261123-155831-922348.backup.
- Tamano: 99359 bytes.
- Verificacion de estructura mediante pg_restore --list.
- Historial django_migrations incluido.
- No se ejecuto una restauracion de prueba.

### Migraciones aplicadas correctamente

- 0029_subscription_plan_details.
- 0030_subscription_contract_duration.
- 0031_subscription_contract_snapshot.

### Comprobaciones posteriores

- Las tres migraciones aparecen aplicadas en Django.
- Todas las columnas requeridas existen en PostgreSQL local.
- python manage.py check no presenta problemas.
- El usuario confirmo que desaparecio el error en el navegador.

### Resultado

El esquema de PostgreSQL local quedo actualizado
para las suscripciones personalizadas.

No se modificaron las transacciones Webpay
ni la base de datos de produccion.

### Seguimiento pendiente

- Continuar la verificacion visual de medios de pago.
- Investigar separadamente el HTTP 409 de /api/pago/
  observado anteriormente en produccion, si persiste.
- Publicar los cambios frontend una vez completada su validacion.

---

## 23-11-2026 - Validacion visual DDPB-53

**Historia:** Como artista quiero tener distintos medios de pago.

**Estado:** INTERFAZ VALIDADA EN LOCAL. PUBLICACION PENDIENTE.

### Carrito de compras

- Ventana de confirmacion verificada visualmente.
- Se muestran Credito, Debito y Prepago.
- Se informa el uso de Webpay Plus y pesos chilenos.
- Compra de prueba mostrada por $21.420 CLP.
- Redireccion al entorno de integracion de Transbank confirmada.
- Transbank presenta los tres tipos de tarjeta.
- Formulario de ingreso de tarjeta visible.

### Suscripciones

- Componente verificado en Membresias VIP.
- Plan VIP BeatCloud - Prueba visible.
- Precio mostrado: $1.000 CLP.
- Duracion mostrada: 1 mes.
- Se muestran Credito, Debito y Prepago.
- Boton Contratar servicio visible.

### Alcance confirmado

- Los tres tipos de tarjeta se procesan mediante Webpay Plus.
- No se implementaron pasarelas de pago adicionales.
- No se incorporaron Stripe ni pagos en dolares.
- No se ingreso ninguna tarjeta durante esta validacion.
- No se confirmo un pago exitoso en esta prueba.

### Pendientes

- Validar una transaccion completa cuando corresponda.
- Investigar el HTTP 409 de /api/pago/ en produccion
  si vuelve a presentarse.
- Ejecutar verificaciones finales y publicar los cambios.


---

## PENDIENTE - Cambio rapido entre cuentas

**Fecha:** 23-11-2026
**Estado:** PENDIENTE DE DESARROLLO.
**Tipo:** Mejora futura de experiencia de usuario.

### Historia de usuario

Como usuario de BeatsCloud, quiero poder agregar y
alternar entre distintas cuentas sin cerrar sesion
manualmente, para utilizar facilmente mis perfiles.

### Requisitos pendientes

- Permitir agregar varias cuentas.
- Incorporar un selector de cuentas en el menu del perfil.
- Cambiar entre cuentas de artista y productor.
- Identificar visualmente la cuenta activa.
- Mantener aislados los datos y permisos de cada cuenta.
- Gestionar las sesiones de forma segura.
- Solicitar autenticacion cuando corresponda.
- No almacenar contrasenas de las cuentas.

### Alcance

- Funcionalidad aun no implementada.
- No forma parte de DDPB-53.
- Pendiente de priorizacion y desarrollo.


---

## 23-11-2026 - Validacion en produccion DDPB-53

**Historia:** Como artista quiero tener distintos medios de pago.
**Estado:** DESPLEGADO Y VALIDADO VISUALMENTE EN PRODUCCION.

### Publicacion

- Repositorio: felipe-urtubia/BeatsCloud.
- Rama: main.
- Commit publicado: d1eb6b6.
- Vercel: despliegue Ready en Production.

### Carrito en produccion

- Componente de medios de pago visible.
- Credito, Debito y Prepago informados correctamente.
- Moneda CLP verificada.
- Redireccion a Webpay TEST confirmada.
- Monto de prueba mostrado: $21.420 CLP.

### Suscripciones VIP en produccion

- Se verificaron visualmente dos planes de productor.
- Ambos muestran un precio de $1.000 CLP.
- Ambos muestran Credito, Debito y Prepago.
- El componente aparece antes del boton Contratar servicio.

### Alcance y pendientes

- Los tipos de tarjeta utilizan Webpay Plus.
- No se implementaron otras pasarelas.
- No se confirmo un pago aprobado en esta validacion.
- Pendiente: verificar una transaccion completa.
- Pendiente: investigar HTTP 409 anterior si persiste.
- Pendiente independiente: cambio rapido entre cuentas.

### Resultado

Interfaz de medios de pago validada en carrito
y suscripciones dentro de la aplicacion publicada.

---

## 23-11-2026 - Diagnostico HTTP 409 Webpay Plus

**Estado:** REVISION ESTATICA COMPLETADA.
**Modificaciones de codigo:** Ninguna.

### Backend

- Se revisaron api_shim.py y webpay_checkout_guard.py.
- HTTP 409 protege contra operaciones de pago conflictivas.
- Se bloquean pagos pendientes sin resolver.
- Se impiden membresias activas duplicadas.
- Se protegen compras autorizadas sin entregar.
- Se evita volver a comprar canciones adquiridas.
- Las protecciones existentes deben conservarse.

### Frontend

- Django devuelve errores mediante el campo detail.
- django.service.ts interpreta los mensajes HTTP.
- webpayCheckout.mjs propaga errores de inicio.
- CartPage.tsx muestra errores con role=alert.
- ProducerProfilePage.tsx muestra errores con role=alert.

### Conclusion

La revision del codigo no identifico un defecto
evidente en la propagacion de errores HTTP 409.

No fue necesario modificar el backend ni el frontend.

### Pendientes

- Identificar el mensaje exacto del HTTP 409 anterior
  mediante Network > Response si vuelve a ocurrir.
- Verificar una transaccion completa para DDPB-53.
- Implementar el cambio rapido entre cuentas.

---

## 23-11-2026 - Inicio de desarrollo de cambio rapido entre cuentas

**Estado:** DESARROLLO INICIADO. FUNCIONALIDAD NO IMPLEMENTADA.

### Analisis realizado

- Django utiliza autenticacion por sesiones.
- La sesion activa corresponde a un usuario.
- El selector de cuentas existente funciona en modo mock.
- El modo hybrid no permite cambiar identidades desde React.

### Pruebas iniciales

- Se agrego app/test_account_switch_baseline.py.
- Se comprobo el login de una segunda cuenta sin logout manual.
- Se comprobo que una clave incorrecta conserva la identidad activa.
- Las pruebas se ejecutaron sobre la base temporal de Django.

### Requisitos de seguridad para la implementacion

- Autorizar cada cuenta adicional con sus credenciales.
- No almacenar contrasenas ni tokens de sesion en localStorage.
- Verificar la autorizacion de cambios de identidad en Django.
- Mantener aislados carrito, compras y datos privados.
- Invalidar cuentas autorizadas al finalizar la sesion.
- Conservar la proteccion CSRF.
- Probar expiracion de sesion y cambios de contrasena.

### Pendiente

- Implementar autorizacion temporal de cuentas adicionales.
- Implementar cambio seguro de identidad en Django.
- Conectar el selector de cuentas de TopBar.
- Agregar pruebas de aislamiento entre cuentas.
- Validar visualmente y publicar.

### Paso 438 - Pruebas de aceptacion del cambio de cuentas

**Estado:** ETAPA RED / DESARROLLO GUIADO POR PRUEBAS.

Se agrego `app/test_account_switch.py` con siete pruebas
para definir el comportamiento esperado del selector real.

Cobertura prevista:

- Acceso autenticado a la lista de cuentas.
- Autorizacion de otra cuenta mediante credenciales.
- Cambio bidireccional sin repetir contrasenas.
- Rechazo de credenciales incorrectas.
- Prohibicion de cambiar a cuentas no autorizadas.
- Revocacion de autorizaciones al cerrar sesion.
- Proteccion CSRF.
- Invalidacion tras cambios de contrasena.

Los endpoints aun deben implementarse en Django.
Estas pruebas no representan una funcionalidad terminada.

### Paso 439 - Endpoints iniciales de cambio de cuentas

**Estado:** BACKEND INICIAL IMPLEMENTADO; PENDIENTE DE VALIDACION COMPLETA.

- Se agrego app/account_switch_api.py.
- Se registraron tres endpoints en app/api_shim.py:
  - GET /api/auth/accounts/
  - POST /api/auth/accounts/add/
  - POST /api/auth/accounts/switch/
- La segunda cuenta requiere autenticacion con Django.
- Las autorizaciones se almacenan en la sesion del servidor.
- No se almacenan contrasenas en el navegador.
- Se comprueba que las cuentas sigan activas.
- Se comprueba el hash de autenticacion ante cambios de clave.
- Se conservan las autorizaciones validadas al cambiar de usuario.
- El logout normal de Django elimina las autorizaciones de la sesion.
- Se mantiene el control CSRF de Django.

### Pendiente antes de publicar

- Ampliar pruebas de aislamiento y seguridad.
- Revisar limitacion de intentos de autenticacion.
- Integrar el selector de cuentas en React.
- Renovar el token CSRF del cliente tras cambiar de identidad.
- Limpiar y recargar todos los datos privados.
- Validar funcionamiento local y visualmente en produccion.

### Paso 440 - Pruebas adicionales de seguridad

**Estado:** PRUEBAS DEL BACKEND.

Se agrego `app/test_account_switch_security.py`.

Se comprueban:
- Separacion de autorizaciones entre navegadores.
- Proteccion CSRF del cambio de cuentas.
- Rechazo de cuentas desactivadas.
- Revocacion ante cambios de contrasena.
- Revocacion tras un nuevo login normal.
- Validacion de identificadores.
- Ausencia de credenciales en la lista publica.
- Renovacion del token CSRF al cambiar de cuenta.

**Pendiente:**
- Proteccion frente a intentos repetidos de login.
- Pruebas de aislamiento real de compras y carritos.
- Integracion completa con React.
- Validacion local antes de publicar.

### Paso 441 - Cliente React para cambio de cuentas

**Estado:** INTEGRACION API FRONTEND INICIADA.

Se modifico `frontend/client/src/api/django.service.ts`.

Se agregaron:
- Tipos DAuthorizedAccount y DAuthorizedAccountsResponse.
- getAuthorizedAccounts para consultar cuentas autorizadas.
- addAuthorizedAccount para agregar otra cuenta autenticada.
- switchAuthorizedAccount para cambiar de identidad.
- Invalidacion del token CSRF del cliente tras un cambio exitoso.

Las contrasenas se envian solamente a Django para autenticacion.
No se guardan contrasenas ni tokens de sesion en localStorage.

### Pendiente

- Implementar el estado de cuentas en AppContext.
- Limpiar y recargar datos privados al cambiar de cuenta.
- Incorporar selector y formulario en TopBar.
- Agregar pruebas de aislamiento de datos.
- Incorporar proteccion frente a intentos repetidos de login.
- Completar validacion local antes de publicar.

### Paso 443 - Integracion de cuentas en AppContext

**Estado:** INTEGRACION DE ESTADO IMPLEMENTADA.
**Publicacion:** PENDIENTE.

Se modifico `frontend/client/src/context/AppContext.tsx`.

Cambios realizados:

- Estado de cuentas autorizadas procedente de Django.
- Consulta de cuentas al confirmar la identidad activa.
- Funcion para agregar cuentas mediante autenticacion.
- Funcion para seleccionar una cuenta autorizada.
- Verificacion del usuario activo en la respuesta del backend.
- Prevencion de solicitudes simultaneas de cambio de cuenta.
- Recarga completa tras un cambio autorizado por Django.
- Limpieza de cuentas visibles en login y logout.

La recarga completa evita reutilizar estados privados,
carritos, compras, ventas y recursos de audio de otra cuenta.

No se almacenan contrasenas ni cookies en localStorage.

### Pendiente

- Incorporar la interfaz de cuentas en TopBar.
- Agregar pruebas frontend especificas.
- Probar separacion real de compras y carrito.
- Incorporar limitacion de intentos de autenticacion.
- Realizar validacion integral antes de publicar.

### Paso 444 - Selector visual de cuentas en TopBar

**Estado:** INTERFAZ INICIAL IMPLEMENTADA.
**Publicacion:** PENDIENTE.

Se modifico `frontend/client/src/components/TopBar.tsx`.

Cambios:

- Se agrego una seccion Cambiar de cuenta en modo hybrid.
- Se muestran las cuentas autorizadas por Django.
- Se identifica visualmente la cuenta activa.
- Se permite agregar otra cuenta mediante usuario y contrasena.
- Se permite seleccionar una cuenta previamente autorizada.
- Se muestran errores de autenticacion y cambio de cuenta.
- Se bloquean acciones simultaneas de cambio y cierre de sesion.
- Se limpia la contrasena del formulario al terminar el intento.
- El selector de cuentas demo permanece disponible en modo mock.

El cambio efectivo de identidad requiere confirmacion de Django.
AppContext realiza una recarga completa tras el cambio exitoso.

### Pendiente antes de publicar

- Pruebas frontend especificas del selector.
- Pruebas de aislamiento de compras, ventas y carritos.
- Proteccion contra intentos repetidos de autenticacion.
- Revision integral del backend y las sesiones.
- Validacion manual local y publicacion controlada.

### Paso 446 - Correcciones de seguridad de sesiones

**Estado:** CORRECCIONES IMPLEMENTADAS Y PRUEBAS EJECUTADAS.
**Publicacion:** PENDIENTE.

Archivos modificados:
- app/api_shim.py
- app/account_switch_api.py
- app/test_account_switch_security.py

Cambios:
- Un inicio de sesion normal elimina las cuentas adicionales
  autorizadas previamente, incluso con el mismo usuario.
- La respuesta del cambio de cuenta identifica correctamente
  la nueva identidad autenticada.
- Se agregaron pruebas para ambos comportamientos.
- Se mantiene la autenticacion mediante Django y CSRF.

Pendiente:
- Comprobar aislamiento de compras, carritos y ventas.
- Implementar proteccion contra intentos repetidos.
- Agregar pruebas especificas del frontend.
- Completar validaciones antes de publicar.

### Paso 447 - Aislamiento de datos entre cuentas

**Estado:** PRUEBAS DE AISLAMIENTO COMPLETADAS.
**Publicacion:** PENDIENTE.

Se agrego `app/test_account_switch_isolation.py`.

Se verifica mediante la base temporal de Django:

- El carrito del artista no aparece en la cuenta del productor.
- Las compras del artista no aparecen en la cuenta del productor.
- Las ventas del productor no aparecen en la cuenta del artista.
- Cambiar de cuenta no elimina los datos originales.
- Una cuenta no puede eliminar el carrito de otra.
- El logout bloquea los endpoints privados.

Pendiente antes de publicar:
- Proteccion contra intentos repetidos de autenticacion.
- Pruebas frontend especificas del selector.
- Validacion local completa y revision de seguridad.

### Paso 448 - Pruebas RED de limitacion de autenticacion

**Estado:** PRUEBAS CREADAS; IMPLEMENTACION PENDIENTE.
**Publicacion:** NO AUTORIZADA AUN.

Se agrego `app/test_account_switch_throttle.py`.

Se definieron pruebas para:
- Bloquear intentos reiterados contra login normal.
- Bloquear intentos reiterados al agregar otra cuenta.
- Responder con HTTP 429 y Retry-After.
- Preservar la identidad actual ante errores.
- Evitar que el limite de una IP afecte a otra IP.

Objetivo inicial:
- Cinco intentos fallidos por combinacion IP y usuario.
- Ventana de quince minutos.
- Almacenamiento compartido entre procesos de produccion.

Pendiente:
- Seleccionar almacenamiento compatible con Render.
- Implementar limitacion y verificar las pruebas.
- Agregar pruebas frontend del selector.
- Validar la funcionalidad antes de publicar.

### Paso 449 - Limitacion de intentos con PostgreSQL

**Estado:** IMPLEMENTACION INICIAL Y PRUEBAS APROBADAS.
**Publicacion:** PENDIENTE.

- Se incorporo AuthAttemptThrottle.
- Se genero una migracion para su nueva tabla.
- Se agrego app/auth_throttle.py.
- Los intentos se controlan atomicamente en PostgreSQL.
- Se permiten cinco intentos por ventana de quince minutos.
- A partir del sexto intento se responde HTTP 429 y Retry-After.
- Un inicio de sesion exitoso elimina el contador.
- La proteccion cubre login normal y agregar otra cuenta.
- Las claves almacenadas son HMAC de IP y nombre de usuario.
- No se confia directamente en X-Forwarded-For.

Pendiente:
- Verificar la IP real recibida detras del proxy de Render.
- Agregar pruebas de concurrencia y expiracion temporal.
- Definir limpieza periodica de registros antiguos.
- Agregar pruebas frontend especificas del selector.
- Revisar el despliegue de la migracion antes de publicar.

### Paso 453 - Revision de seguridad previa a publicacion

**Estado:** VALIDACION EN PROGRESO.
**Publicacion:** PENDIENTE.

- 34 pruebas de autenticacion aprobadas.
- 3 pruebas de limpieza aprobadas por separado.
- 37 pruebas del frontend aprobadas.
- TypeScript y Vite validados.
- Persistencia de localStorage revisada en modo hybrid.
- Comando cleanup_auth_throttle implementado con dry-run.
- Recarga de React ante cambio de identidad detectado.
- Limpieza de cuentas autorizadas al invalidar la sesion.

Pendiente:
- Ejecutar pruebas del backend en conjunto.
- Validar dos pesta?as manualmente.
- Revisar cookies HTTPS y proxy de Render.
- Programar la limpieza periodica.
- Auditar cambios finales antes del commit.

## PASO 453.9.20 - Selector de cuentas y seguridad

- Selector de cuentas autenticadas y sincronizacion de sesiones.
- Aislamiento de informacion privada entre cuentas.
- Limitacion de intentos de autenticacion en PostgreSQL.
- Separacion de limites por IP y cuenta autenticada.
- Preparacion de identificacion de IP tras proxy de Render.
- Integracion de Cloudflare Turnstile en React y Django.
- Validacion de tokens en el servidor.
- Registro de cuentas inactivas hasta confirmar el correo.
- Migracion 0032_auth_throttle.
- Regresion final: 75 pruebas Django y 37 pruebas React aprobadas.
- Turnstile de produccion preparado en Render y Vercel.
- AUTH_TRUST_RENDER_CF_IP permanece desactivado hasta validar el proxy.
- Despliegue de produccion pendiente de validacion.

## Cierre de implementación y validación en producción - 24-11-2026 (PASO 453.9.20)

### 1. Resumen general

Se completó la implementación, integración, publicación y validación en producción del selector de cuentas y las mejoras de seguridad de autenticación de BeatCloud.

Tecnologías utilizadas:
- Backend: Django y PostgreSQL.
- Frontend: React, TypeScript y Vite.
- Hosting backend: Render.
- Hosting frontend: Vercel.
- Control de versiones: GitHub.
- Protección del registro: Cloudflare Turnstile.

Repositorio: felipe-urtubia/BeatsCloud.
Commit de implementación: 933a835.
Rama publicada: main.

### 2. Selector de cuentas

Se implementaron y verificaron:
- Incorporación de cuentas adicionales a una sesión.
- Cambio entre cuentas autenticadas sin volver a ingresar la contraseña.
- Identificación de la cuenta activa.
- Conservación de las cuentas agregadas durante los cambios.
- Actualización del perfil y de la interfaz al cambiar de cuenta.
- Sincronización de la cuenta activa entre pestañas del navegador.
- Cierre de sesión y persistencia del estado desconectado.

Se realizaron pruebas con dos cuentas existentes en producción.

Resultado: funcionamiento confirmado mediante pruebas manuales.

### 3. Aislamiento de información privada

Se implementaron controles para separar la información privada según la cuenta autenticada.

Se verificó manualmente:
- Cambio del contenido de Favoritos Guardados según la cuenta.
- Cambio del contenido de Archivos Comprados según la cuenta.
- Actualización de los datos visibles del perfil.
- Conservación de las sesiones durante el cambio de cuenta.

Resultado: separación de datos comprobada visualmente.

Esta comprobación no sustituye una auditoría de seguridad independiente.

### 4. Seguridad de autenticación

Se incorporó un limitador de intentos basado en PostgreSQL.

Características:
- Máximo de cinco intentos de autenticación por ventana de 15 minutos.
- Respuesta HTTP 429 al superar el límite.
- Uso de Retry-After.
- Reserva atómica de intentos en la base de datos.
- Reinicio del contador después de una autenticación exitosa.
- Identificación mediante HMAC.
- Límites asociados a la cuenta autenticada cuando corresponde.
- Comando de limpieza de registros de limitación antiguos.

Se incorporó el archivo app/auth_throttle.py y el comando cleanup_auth_throttle.

### 5. Revisión de IP y proxies de Render

Se revisó la identificación de visitantes detrás de los proxies de Render.

Se incorporó una opción para utilizar CF-Connecting-IP bajo configuración explícita:
- Variable: AUTH_TRUST_RENDER_CF_IP.
- Requisito adicional: RENDER_SERVICE_ID.
- Validación del formato de la dirección IP.
- Rechazo de direcciones no públicas para este uso.
- Alternativa predeterminada: REMOTE_ADDR.
- No se utiliza X-Forwarded-For directamente para construir la identidad del limitador.

Se agregaron nueve pruebas de seguridad del proxy y todas fueron aprobadas.

Decisión final:
AUTH_TRUST_RENDER_CF_IP permanece desactivada.

Motivo:
No se confirmó suficientemente que el servicio pueda confiar en CF-Connecting-IP frente a posibles cabeceras falsificadas.

Se decidió conservar el comportamiento actual y no realizar nuevas modificaciones.

Limitación conocida:
El uso de REMOTE_ADDR detrás de un proxy puede agrupar a diferentes visitantes bajo una misma dirección IP y afectar la precisión de los límites.

Esta revisión queda registrada como mejora de seguridad pendiente, no como una protección completamente resuelta.

### 6. Integración de Cloudflare Turnstile

Se implementó Turnstile en el registro de usuarios.

Frontend:
- Componente TurnstileWidget.tsx.
- Integración con AuthModal.tsx.
- Inclusión del token cf-turnstile-response.
- Manejo de expiración y reinicio del widget.
- Configuración de la clave pública mediante VITE_TURNSTILE_SITE_KEY.

Backend:
- Módulo app/turnstile_verification.py.
- Validación del token con Cloudflare Siteverify.
- Integración en los endpoints de registro.
- Rechazo de registros sin verificación válida.
- Comprobación de nombres de host permitidos cuando están configurados.
- Protección previa a la creación de cuentas.

Variables de producción:
- TURNSTILE_REGISTRATION_ENABLED=1
- TURNSTILE_SITE_KEY
- TURNSTILE_SECRET_KEY
- TURNSTILE_ALLOWED_HOSTNAMES

Hosts configurados:
- beats-cloud.vercel.app
- beatscloud.onrender.com

Las claves reales se mantienen en los servicios de configuración y no se incluyen en este registro ni en Git.

### 7. Base de datos y migraciones

Se incorporó la migración:

app/migrations/0032_auth_throttle.py

La migración fue aplicada correctamente en el entorno local.

El archivo build.sh de Render incluye:
- Instalación de dependencias.
- Recolección de archivos estáticos.
- Ejecución de python manage.py migrate --noinput.

El despliegue de Render finalizó correctamente.

No se inspeccionó por separado una línea de log que confirmara individualmente la migración 0032 en producción.

### 8. Pruebas automatizadas

Regresión final aprobada:

Backend Django:
- 75 pruebas ejecutadas.
- 75 pruebas aprobadas.
- Sin errores.

Frontend React:
- 37 pruebas ejecutadas.
- 37 pruebas aprobadas.
- Sin errores.

Total:
112 pruebas automatizadas aprobadas.

Verificaciones adicionales:
- python manage.py check: correcto.
- python manage.py makemigrations --check --dry-run: sin cambios pendientes.
- TypeScript mediante npm run lint: correcto.
- Vite mediante npm run build: compilación exitosa.
- git diff --check: correcto.
- git diff --cached --check: correcto.

Advertencias no bloqueantes:
- Directorio local staticfiles inexistente durante algunas pruebas.
- Aviso de tamaño del paquete JavaScript de Vite.
- Advertencias de conversión de saltos de línea LF/CRLF en Git.

### 9. Auditoría y preparación del commit

Se prepararon 27 archivos modificados o nuevos.

Resumen del commit:
- 3.581 líneas agregadas.
- 5 líneas eliminadas.
- Commit: 933a835.
- Mensaje: feat: selector de cuentas y seguridad de autenticacion

Se ejecutó una comprobación automática de posibles secretos en los archivos preparados.

Resultado:
- No se detectaron coincidencias con las reglas utilizadas.
- La comprobación no constituye una garantía absoluta de ausencia de secretos.

El commit se creó localmente y fue enviado correctamente a GitHub.
La rama local main quedó sincronizada con origin/main.

### 10. Publicación controlada en Render y Vercel

Se configuró un procedimiento de despliegue controlado.

Render:
- Auto-Deploy configurado temporalmente en Off.
- Variables de Turnstile guardadas.
- Despliegue manual del commit 933a835.
- Estado final: Deploy succeeded / Live.

Vercel:
- Desactivación de Auto-assign Custom Production Domains.
- Nueva compilación del commit 933a835 en estado Ready.
- Promoción manual de la compilación a Production.
- Dominio de producción: beats-cloud.vercel.app.

Orden utilizado:
1. Configuración de las variables de producción.
2. Preparación y publicación del commit en GitHub.
3. Despliegue del backend con Turnstile temporalmente no obligatorio.
4. Promoción del nuevo frontend.
5. Verificación de la presencia del widget.
6. Activación obligatoria de Turnstile en Render.
7. Despliegue de actualización de entorno.
8. Validaciones funcionales en producción.

Este orden permitió evitar que el backend exigiera Turnstile mientras los visitantes todavía utilizaban el formulario antiguo.

### 11. Validaciones reales en producción

Se comprobaron las siguientes operaciones:

Registro de usuarios:
- El widget de Turnstile apareció correctamente.
- El widget completó la verificación visual.
- El registro sin token fue rechazado por Django con HTTP 403.
- El registro válido fue realizado correctamente.

Confirmación de correo:
- Se recibió el correo de activación.
- La cuenta fue activada correctamente.

Inicio de sesión:
- La cuenta activada pudo iniciar sesión.

Selector de cuentas:
- Se agregó una segunda cuenta.
- Ambas cuentas aparecieron disponibles.
- Se cambió entre ellas correctamente.
- La interfaz reflejó la cuenta activa.

Aislamiento:
- Favoritos y archivos comprados cambiaron según la cuenta.

Cierre de sesión:
- La aplicación volvió a mostrar Acceder y Registrarse.
- La sesión no reapareció después de actualizar la página.

Sincronización:
- El cambio de cuenta realizado en una pestaña se reflejó en otra pestaña del mismo navegador.

Resultado:
Las funcionalidades principales de autenticación y selector de cuentas quedaron validadas mediante pruebas manuales en producción.

### 12. Configuración final y decisiones

Configuración mantenida:
- TURNSTILE_REGISTRATION_ENABLED=1.
- AUTH_TRUST_RENDER_CF_IP desactivada.
- Auto-Deploy de Render en Off.
- Promoción manual de versiones de Vercel.

No se realizaron nuevas modificaciones al limitador después de decidir conservar desactivada la confianza en la IP del proxy.

Las futuras publicaciones deberán tener en cuenta que la automatización de despliegues quedó desactivada o limitada.

### 13. Cierre de la etapa

Estado:
Implementación publicada y validada.

Último commit de implementación:
933a835

Validaciones:
- 112 pruebas automatizadas aprobadas.
- Registro y activación por correo comprobados.
- Turnstile comprobado en frontend y backend.
- Inicio de sesión comprobado.
- Selector y cambio de cuentas comprobados.
- Aislamiento de datos comprobado visualmente.
- Cierre de sesión y sincronización entre pestañas comprobados.

Pendiente no bloqueante:
Revisar en el futuro el origen confiable de la IP real del visitante detrás de Render.

Se da por finalizada esta etapa de desarrollo y validación de BeatCloud.

---

# 24–26-11-2026 — Retirada segura, estabilización del frontend y cierre D10

<!-- BEATSCLOUD_CIERRE_2026_11_26_D10 -->

**Estado:** implementación integrada en main y desplegada; comprobante gratuito validado en producción.
**Alcance:** continuación del cierre PASO 453.9.20 del 24-11-2026, trabajo del chat «Continuar proyecto BeatsCloud» y cierre D10 del chat actual.
**Repositorio:** [felipe-urtubia/BeatsCloud](https://github.com/felipe-urtubia/BeatsCloud).
**Versión funcional desplegada al cierre:** b110e00 (PR #12).

Este complemento conserva el historial anterior. Los estados de retirada, cuentas y licencias descritos aquí reemplazan los comportamientos históricos de borrado físico y emisión de documentos cuando existe una contradicción. Se distingue entre pruebas automatizadas, verificaciones manuales y limitaciones; no se incluyen credenciales ni datos de clientes.

## 1. Continuidad de la etapa anterior: retirada segura de tracks (24–25-11-2026)

Se trabajó en la rama `feat/retirada-segura-tracks` para retirar contenido del catálogo sin privar a compradores anteriores de sus adquisiciones ni destruir registros comerciales.

### Cambios de backend y frontend

- Se incorporó el estado de retirada lógica y la migración `0033_track_retirement.py`.
- Se revisaron las rutas de catálogo, detalle, carrito, acceso a audio y descarga para diferenciar disponibilidad comercial de permisos históricos.
- Se protegieron las compras previas y los archivos necesarios para ejercer los derechos adquiridos.
- Se reforzó la validación de inicio de Webpay y de disponibilidad de tracks mediante `app/webpay_checkout_guard.py`, sin dar por aprobada una compra solo por iniciar el pago.
- Se centralizaron comprobaciones de acceso mediante `app/track_retirement_access.py` y manejo de rangos de audio en `app/track_audio_range.py`.
- Se ajustaron los flujos React relacionados con retirada y contenido adquirido.
- Se agregaron pruebas de retirada, concurrencia, rangos de audio, guardas de inicio de Webpay y regresión. Entre los archivos: `app/test_track_retirement.py`, `app/test_track_retirement_race.py`, `app/test_track_audio_range.py`, `app/test_webpay_inicio_guard.py` y `app/test_webpay_regresion.py`.

### Evidencia de validación y publicación

| Etapa | Resultado |
|---|---|
| Validación previa a commit | 35/35 Django y 40/40 React (75 pruebas) |
| Validación de integración con los cambios de main | 43/43 Django y 44/44 React (87 pruebas); Django 21,209 s; Vite 2,72 s |
| Consistencia de modelos | No changes detected |
| Respaldo remoto previo | 101.082 bytes; comprobación de archivo y tablas relevantes; sin modificar datos |
| Migración de producción 0033 | Aplicación OK observada en Render |
| Backend Render | Commit c3bd5a7, Live |

Los conteos corresponden a ejecuciones sucesivas, no a pruebas únicas acumulables. Algunas respuestas Webpay AUTHORIZED observadas en suites eran simulaciones destinadas a verificar condiciones de rechazo y revisión; no constituyen evidencia de cobros efectivos.

- [18ec93d — implementación de retirada segura](https://github.com/felipe-urtubia/BeatsCloud/commit/18ec93d).
- [40f37c3 — integración de cambios de origin/main en la rama de trabajo](https://github.com/felipe-urtubia/BeatsCloud/commit/40f37c3).
- [PR #8 — retirada segura de tracks](https://github.com/felipe-urtubia/BeatsCloud/pull/8), merge c3bd5a7.

Se conservaron los commits de otros integrantes. No se atribuyen al trabajo propio modificaciones documentales realizadas por terceros. La evidencia recuperada confirma el despliegue del backend y el estado final de main; no se recuperó un log completo de cada comprobación manual intermedia.

## 2. Estabilización de compilación y navegación (25-11-2026)

| Cambio | Commit / PR | Resultado |
|---|---|---|
| Autorizar script de instalación de esbuild en npm | 4bb3bf2 / [PR #9](https://github.com/felipe-urtubia/BeatsCloud/pull/9), merge 0d7705a | Ajuste incorporado a main |
| Carga de vistas React bajo demanda | c35b45d | División de vistas para reducir carga inicial |
| Ajuste de compilación Vercel sin cache-dir inválido | 9c948fe / [PR #10](https://github.com/felipe-urtubia/BeatsCloud/pull/10), merge 8f2af95 | Integrado |
| Corrección de mensajes de acceso al carrito y acentos | cbd5fe4 | Integrado |
| Diferenciar ausencia de sesión y permisos de rol | 90d7076 | Integrado |
| Pruebas de vistas privadas y mensajes de acceso | 84ad70b | Integrado |
| Incorporación de regresión de acceso a npm test | 195d618 / [PR #11](https://github.com/felipe-urtubia/BeatsCloud/pull/11), merge 13729a6 | Integrado |

Se ajustaron `frontend/client/src/App.tsx`, `src/navigation/authGuard.ts`, `src/navigation/authGuard.test.mjs`, `frontend/client/package.json` y `frontend/client/vercel.json`.

El catálogo público no exige sesión. Las vistas privadas solicitan autenticación cuando no existe sesión; se distingue esa condición de la falta de permisos por rol. El carrito y el perfil admiten ambos roles; ventas requiere productor y favoritos requiere artista. Las pruebas de navegación y mensajes quedaron incluidas en la regresión final D10.

La etapa terminó con main y producción reportados en 13729a6 y la rama temporal eliminada según la confirmación del usuario. Se mantuvieron los cambios de los compañeros.

## 3. Antecedente DDPB-55 y Webpay TEST

DDPB-55: «Como artista quiero que, al pagar, pueda descargar el track».

El registro del 23-11-2026 ya documenta una prueba de integración de Webpay de 21.420 CLP (18.000 + 3.420 de IVA), transacción AUTHORIZED con compra y venta registradas, y una transacción CANCELLED por el mismo monto sin compra registrada. También consta la revisión de acceso y descarga de archivos originales mediante R2 y los controles de usuarios sin compra.

Debe distinguirse de la verificación del despliegue DDPB-53 (d1eb6b6), donde se visualizó el monto y la redirección a Webpay TEST, sin confirmación de pago aprobado en esa sesión de producción. La prueba autorizada anterior no demuestra una licencia D10 emitida después del nuevo despliegue. No hubo evidencia de cobro real en esta etapa.

## 4. D10 — Licencias comerciales verificables (25–26-11-2026)

Rama: `feat/d10-licencias-verificables`.

### Modelo y migraciones

| Migración | Propósito |
|---|---|
| 0034_licencia | Crear registro persistente de licencia asociado a compra y transacción |
| 0035_historialcompra_origen_adquisicion | Distinguir origen desconocido, gratuito o Webpay |
| 0036_usuario_cuenta_cerrada_en | Registrar cierre definitivo de cuenta |

- Modelo `Licencia`: relación única con HistorialCompra, referencia protegida a WebpayTransaction, orden de compra, código único, huella de verificación y fecha de emisión.
- Se implementó `app/license_service.py` con firma HMAC-SHA256, payload canónico versionado D10-v2, verificación mediante comparación segura y gestión de clave activa y claves anteriores cuando corresponda.
- La clave `LICENSE_SIGNING_KEY` se mantiene separada de Django SECRET_KEY. No se debe introducir su valor en Git.
- La emisión exige una compra de origen Webpay, transacción autorizada y cumplida, comprador y orden coherentes, snapshot válido y monto consistente; se protege contra emisión duplicada y concurrencia.
- La emisión forma parte de la transacción de cumplimiento de compra. Si falla la firma o una condición de integridad, no se debe presentar la entrega como completada; la operación puede requerir conciliación.
- El endpoint de licencia consulta registros existentes y valida autorización y titularidad. Una consulta GET no genera licencias comerciales nuevas.
- La huella HMAC permite validación por el servidor que posee la clave; no es una firma digital pública ni un contrato legal certificado.

### Tratamiento del historial

La auditoría local previa identificó 10 historiales de compra, 4 de venta, 0 registros del modelo Compra y 0 licencias; se revisaron 14 órdenes Webpay (5 autorizadas, 8 canceladas, 1 pendiente). Se identificaron tres candidatos históricos que requerían revisión manual; no existía evidencia relacional suficiente para atribuir automáticamente todas las compras a una transacción.

Decisión: no emitir licencias retrospectivas por inferencia. La migración conserva las relaciones y asigna origen desconocido cuando no hay acreditación. Los documentos gratuitos reconocidos no se presentan como licencias comerciales.

## 5. Protección de cuentas, permisos y almacenamiento

### Cierre seguro definitivo

- Se integró el flujo de cierre con preservación de compras, ventas, transacciones, licencias y referencias necesarias.
- Cuando existen registros protegidos, seudonimización de identidad, desactivación del acceso, contraseña inutilizable, limpieza de datos de perfil y relaciones personales, y marca de cierre definitivo.
- Se mantienen identificadores técnicos cuando son necesarios para proteger relaciones históricas. La eliminación física queda restringida a casos sin referencias que requieran conservación; no se confunde seudonimización con anonimización irreversible.
- El cierre de productor retira sus tracks del catálogo y desactiva sus planes sin borrar archivos ni perjudicar adquisiciones previas.
- Se preservan órdenes y registros de terceros; operaciones en curso que requieren reconciliación pueden impedir temporalmente el cierre.
- Se utilizaron bloqueos transaccionales de PostgreSQL para coordinar cierre, compra gratuita, inicio de checkout y operaciones R2. Se corrigió un conflicto de bloqueos concurrentes observado en pruebas mediante select_for_update(no_key=True) en puntos de coordinación. No se afirma que esto elimine toda condición de carrera posible.

### Autenticación y administración

- `app/account_activation.py`, `app/account_auth_urls.py`, `app/account_password_reset.py` y `app/auth_backends.py`: controles de cuenta cerrada en activación, login, restablecimiento de clave y permisos.
- `app/account_switch_api.py`: refuerzo de las comprobaciones de cuenta habilitada.
- `app/admin_identity.py` y `app/admin_catalog.py`: restricciones administrativas contra reactivación, modificación o borrado indebido de identidades y registros comerciales protegidos.
- Se mantuvo el control de acceso por propietario y rol. Los perfiles cerrados y contenido retirado se excluyen de las vistas públicas correspondientes.

### R2 y archivos

- `app/r2_account_guard.py`: guardas de propietario activo y coordinación con reclamos de subida en procesamiento.
- Refuerzo de presign, registro, confirmación, finalización y recuperación de cargas mediante `r2_presign.py`, `r2_claim_service.py`, `r2_claim_lifecycle.py`, `r2_claim_finalize.py`, `r2_track_registration.py` y `r2_upload_workflow.py`.
- Protección de archivos de audio existentes y validación de permisos para editar/retirar tracks, incluyendo rutas tradicionales y API.
- Limpieza conservadora de objetos privados: no borrar si existen referencias o no se puede verificar el estado de base de datos. Algunos fallos requieren revisión manual.
- Se conserva el acceso histórico autorizado; no se afirma que una URL prefirmada ya emitida pueda revocarse individualmente antes de su expiración.

## 6. D10 — frontend React

Se actualizaron los tipos, mapeadores y documentos de licencia en:

- `frontend/client/src/api/types.ts`
- `frontend/client/src/types.ts`
- `frontend/client/src/api/mappers.ts`
- `frontend/client/src/api/licenseRecord.ts`
- `frontend/client/src/components/LicenseCertificateModal.tsx`
- `frontend/client/src/components/AccountDeletionModal.tsx`
- `frontend/client/src/api/licenseRecord.test.mjs`
- `frontend/client/package.json`

| Tipo de documento | Presentación | Verificación comercial |
|---|---|---|
| paid_license + verified=true | Licencia comercial verificada | Huella visible |
| legacy_free_receipt + verified=false | Comprobante de adquisición gratuita | No |
| Documento mock/demo | Documento de demostración | Sin validez comercial |

Se rechazan respuestas inconsistentes del servidor, se evita inferir el tipo de licencia exclusivamente por precio y se restringe la copia de la huella a licencias confirmadas. El cierre de cuenta informa el carácter permanente y la posible conservación de registros seudonimizados.

## 7. Evidencia de pruebas automatizadas y resolución de errores

El trabajo se reorganizó en cinco bloques para evitar repetir validaciones parciales:

| Bloque | Resultado |
|---|---|
| 1. Protección final de cuentas y archivos | 71 pruebas focalizadas aprobadas |
| 2. Integración de cierre y retirada | Corrección de fixtures, expectativas y bloqueo concurrente; 30 pruebas focalizadas aprobadas al cierre |
| 3. Regresión completa Django/PostgreSQL | 699/699 aprobadas, sin errores finales |
| 4. Frontend React | 51 pruebas existentes + 7 nuevas de licencias = 58/58; compilación exitosa |
| 5. Entrega | Respaldo, migraciones locales, commit, push, merge y despliegue controlado |

En las ejecuciones intermedias se detectaron errores de fixtures, mocks de archivos R2, lectura/cierre de respuestas y expectativas anteriores de borrado. Se corrigieron antes de aprobar la regresión final. Se conservan las pruebas de integridad criptográfica, autorización, aislamiento, concurrencia, migraciones históricas, cierre, R2, administración y Webpay.

### Resultados definitivos — 26-11-2026

| Comprobación | Resultado |
|---|---|
| Django | 699 tests; OK; ejecución final registrada en 1.024,561 s |
| React / Node test | 58 tests; 58 pass; 0 fail; 0 skipped |
| Total final | **757/757 pruebas automatizadas aprobadas** |
| npm run build | TypeScript y Vite OK; 1.934 módulos; 2,91 s |
| Django system check | 0 problemas |
| makemigrations --check --dry-run | No changes detected |
| git diff --check / git diff --cached --check | Sin errores; avisos LF/CRLF no bloqueantes |

Las pruebas focalizadas y las ejecuciones anteriores no se suman al total de 757. El conjunto automatizado utiliza entornos de prueba y simulaciones de servicios externos cuando corresponde; no sustituye una auditoría independiente ni una prueba comercial posterior al despliegue.

### Archivos de evidencia de consola (conversación)

- `Texto pegado(20261126-015050).txt`: bloque 1; 71 pruebas y comprobaciones.
- `Texto pegado(20261126-023605).txt`: regresión final de 699 pruebas y validación de modelos.
- `Texto pegado(20261126-030124).txt`: 51 pruebas frontend de base.
- `Texto pegado(20261126-031230).txt`: 58 pruebas, compilación y cierre del bloque 4.
- `Texto pegado(20261126-032036).txt`: respaldo local, migraciones, commit y push.
- Evidencia anterior recuperada: `Texto pegado(20261125-075839).txt` (43 Django, 44 React, compilación).

Estos nombres identifican los logs compartidos en las conversaciones, no archivos añadidos a Git. No se publican las salidas crudas que puedan contener datos sensibles.

## 8. Respaldos, migraciones y seguridad de configuración

### PostgreSQL local

Base: beatsbd. Antes de actualizar se verificó que el host fuera local y que el plan solo incluyera 0035 y 0036.

- Respaldo: `beatscloud-d10-20261126-001949.dump`, 108.208 bytes, en el directorio privado Backups fuera del repositorio.
- `pg_dump --format=custom` y comprobación de legibilidad con `pg_restore --list`.
- Migraciones 0035 y 0036: OK.
- showmigrations app: 36/36 aplicadas, incluida 0034.
- Django check sin problemas y sin cambios pendientes de modelos.

### PostgreSQL remoto (Render)

- Respaldo previo a integración D10: `beatscloud-render-d10-20261126-010118.dump`, 102.966 bytes.
- Conexión externa mediante TLS requerido, credenciales introducidas mediante entrada oculta.
- Comprobación de archivo legible; base remota no modificada por el respaldo.
- Los respaldos no se subieron al repositorio. La lectura del índice del dump no equivale a una restauración de prueba.

### Secretos

Se verificó que .env estuviera ignorado y no estuviera registrado en Git. Se realizó búsqueda de coincidencias con los valores locales de LICENSE_SIGNING_KEY, Django SECRET_KEY y contraseña de base de datos bajo las reglas de la revisión; no se detectaron coincidencias. Esto no es una auditoría exhaustiva.

Se agregó LICENSE_SIGNING_KEY al entorno de Render mediante Save only. Durante la conversación se compartió accidentalmente una clave generada; se recomendó reemplazarla antes de emitir licencias en producción. El usuario decidió continuar. **La rotación no está acreditada y permanece como acción de seguridad pendiente.** No se reproduce la clave en este registro. Si ya existen licencias emitidas, la rotación requiere una estrategia segura de verificación histórica.

## 9. GitHub e integración controlada

- Commit de D10: [15841a9](https://github.com/felipe-urtubia/BeatsCloud/commit/15841a9), «Completar D10: licencias verificables y cierre seguro de cuentas».
- 57 archivos; 13.292 inserciones y 769 eliminaciones.
- Push a `origin/feat/d10-licencias-verificables`: correcto.
- [Pull Request #12](https://github.com/felipe-urtubia/BeatsCloud/pull/12): título, descripción, validaciones, migraciones y pendientes de producción documentados.
- Se comparó main con la rama D10: main había avanzado dos commits y no había archivos modificados por ambas ramas desde el ancestro común. Se conservaron ambos cambios.
- Los commits [6ff6f55](https://github.com/felipe-urtubia/BeatsCloud/commit/6ff6f55) y [3ca1408](https://github.com/felipe-urtubia/BeatsCloud/commit/3ca1408) corresponden a limpieza de prototipo, normalización de autores, README y documentación QA antigua; no forman parte de la implementación D10.
- Con autorización explícita del usuario, se integró el PR #12 mediante merge de GitHub, verificando el SHA esperado de la rama.
- Commit resultante: [b110e00](https://github.com/felipe-urtubia/BeatsCloud/commit/b110e00f43c2b9e69ca05aae6a2537863e87c457).

### Sincronización local al cierre

```powershell
git switch main
git pull --ff-only origin main
git log -1 --oneline
git status -sb
```

Resultado: fast-forward de 13729a6 a b110e00, 78 archivos afectados incluyendo los cambios independientes de main. Git informó que no podía eliminar el directorio img; se respondió n y la actualización terminó correctamente. No se eliminó manualmente la carpeta.

```text
b110e00 (HEAD -> main, origin/main, origin/HEAD) Merge pull request #12
## main...origin/main
```

Estado limpio y sincronizado antes de esta actualización exclusivamente documental.

## 10. Despliegue final — 26-11-2026

### Render

- Servicio web vinculado a main; Auto-Deploy en Off.
- Build Command: bash build.sh; arranque mediante Gunicorn.
- build.sh comprobado: pip install -r requirements.txt; collectstatic --noinput; migrate --noinput, con set -o errexit.
- La configuración de Pre-Deploy Command no se utilizó.
- Despliegue manual del commit b110e00 después de respaldar la base remota y configurar la clave.
- Captura final: Deploy succeeded / Live, 54,5 segundos; Gunicorn iniciado.
- El script incluye migraciones y el despliegue terminó bien. No se inspeccionaron individualmente todas las líneas de migración 0034–0036 en los logs remotos.

### Vercel

- Proyecto beats-cloud, entorno Production, seguimiento de main.
- Auto-assign Custom Production Domains: Disabled.
- Compilación de b110e00 en Ready (16 segundos).
- Se promovió el frontend a Production después de tener Render Live.
- Captura final: Production / Current.
- URL pública: https://beats-cloud.vercel.app/

### Prueba funcional D10 en producción

El usuario confirmó que una adquisición gratuita generó su comprobante en BeatsCloud. Esta comprobación permite acreditar el flujo gratuito en el entorno publicado; no acredita por sí sola la persistencia tras recargar, una compra comercial Webpay posterior a D10 o una licencia HMAC emitida en el entorno desplegado. No se realizó un cobro real ni una eliminación de cuenta existente para la prueba final.

Evidencias visuales compartidas: capturas de Environment/Settings Render, respaldo remoto, Production Settings Vercel, despliegue Live de Render (image(20261126-042503).png), build Ready de Vercel (image(20261126-042844).png) y Production Current (image(20261126-044630).png). No se añaden capturas con información sensible al repositorio.

## 11. Cierre y limitaciones conocidas

| Área | Estado |
|---|---|
| Retirada segura y protección de adquisiciones | Implementada e integrada |
| Correcciones esbuild, carga bajo demanda, acceso y navegación | Integradas |
| Licencias D10 y comprobantes | Implementados |
| Cierre seguro y permisos | Implementados |
| Pruebas automatizadas | 757/757 aprobadas |
| Migraciones locales | 36/36 aplicadas |
| Respaldos local y remoto | Generados y legibles |
| GitHub, Render y Vercel | Integrados y desplegados en b110e00 |
| Comprobante gratuito en producción | Confirmado por el usuario |
| Licencia comercial D10 con Webpay externo después de despliegue | No acreditada; Webpay TEST anterior sí comprobado |
| Rotación de clave de licencias expuesta | Pendiente de seguridad |

Otras limitaciones: no se ejecutó restauración de respaldo; no se emitieron licencias históricas de manera automática; las URLs R2 previamente emitidas pueden continuar válidas hasta expirar; las pruebas no certifican ausencia total de vulnerabilidades; la revisión de IP confiable de Render de la etapa anterior permanece como mejora pendiente.

**Resultado final:** se cierra la implementación y el despliegue de D10 para el proyecto Capstone. No se requiere repetir las 757 pruebas sin cambios de código. La validación comercial posterior a D10 y la rotación de la clave deben distinguirse de la implementación ya finalizada.

## 12. Referencias de trazabilidad

- [Versión de retirada segura — PR #8](https://github.com/felipe-urtubia/BeatsCloud/pull/8)
- [Corrección esbuild — PR #9](https://github.com/felipe-urtubia/BeatsCloud/pull/9)
- [Optimización React y Vercel — PR #10](https://github.com/felipe-urtubia/BeatsCloud/pull/10)
- [Corrección navegación — PR #11](https://github.com/felipe-urtubia/BeatsCloud/pull/11)
- [Licencias y cierre de cuentas — PR #12](https://github.com/felipe-urtubia/BeatsCloud/pull/12)
- [Versión funcional desplegada b110e00](https://github.com/felipe-urtubia/BeatsCloud/tree/b110e00)
- Evidencias de consola, confirmaciones del usuario y capturas de los chats del 24–26 de noviembre de 2026. Se conservaron únicamente resultados respaldados por los registros accesibles; no se reconstruyeron pasos manuales sin evidencia suficiente.



---

# 26-11-2026 — D9 / DDPB-70: filtros server-side del catálogo

## 1. Alcance y criterios de aceptación

Historia: como artista, encontrar instrumentales rápidamente mediante filtros reales por BPM, género, tipo y mood. Los metadatos se apoyan en la migración existente 0017 (dependiente de 0016); no se requieren migraciones nuevas.

| Criterio | Implementación | Estado |
|---|---|---|
| Endpoint con filtros y orden | Django, `app/catalog_filters.py` y `catalogo_api` | Aprobado |
| SPA consulta parámetros al backend | `catalogQuery.ts`, servicio Django y CatalogPage; filtrado local reservado al modo demo | Aprobado |
| Resultados paginados | Paginación del servidor, 6/12/24 por página, totales y orden estable | Aprobado |

Se incorporaron búsqueda, tonalidad, rango BPM, stems, precio, ordenamientos y validación de parámetros; se mantuvieron las restricciones de visibilidad de pistas. La interfaz incorpora controles BPM, reinicio de página al cambiar filtros, cancelación de solicitudes obsoletas y estados de carga/error. Se conservó la carga global de pistas para otras secciones.

## 2. Respaldo visual de portadas

En el entorno local, las pistas 12, 13 y 15 tenían referencias R2 válidas y estado ready, pero head_object devolvió 404 en el bucket configurado. Se añadió un SVG local y el componente reutilizable TrackCover en siete vistas (catálogo, inicio, detalle, reproductor, carrito y perfiles de artista y productor); se eliminó la dependencia de imágenes aleatorias externas en el mapeador de pistas reales. No se modificaron objetos R2, referencias PostgreSQL ni permisos. La consulta de producción devolvió 404 sin distinguir si falló el detalle o la portada; no acredita ausencia de esos objetos en producción.

## 3. Pruebas y validaciones

| Comprobación | Resultado |
|---|---|
| Django focalizado | 53/53 aprobadas; incluye 14 nuevas pruebas de catálogo |
| Django regresión completa | 713/713 aprobadas, 332,567 s |
| React / Node | 64/64 aprobadas tras respaldo de portadas, incluye seis nuevas pruebas de parámetros |
| Total de pruebas automatizadas | **777/777 aprobadas**, sin duplicar ejecuciones |
| Compilación final | TypeScript y Vite OK; 1.937 módulos, 2,43 s |
| Django check y diff check | Sin errores; avisos LF/CRLF no bloqueantes |
| Migraciones | Sin cambios de modelos detectados |
| Validación local de catálogo | Ocho comprobaciones confirmadas por el usuario |
| Validación funcional en producción | Confirmada por el usuario: catálogo, filtros, ordenamiento, paginación, respaldo visual si corresponde, previews y acceso al carrito |

Las pruebas existentes no incluyen una prueba automatizada específica del evento de error de TrackCover. La confirmación funcional de producción no identifica casos concretos de portadas ausentes ni acredita una transacción comercial nueva.

## 4. Integración y despliegue

- Rama: `feat/ddpb-70-filtros-server-side`.
- Commit de implementación: [5ac4f4d](https://github.com/felipe-urtubia/BeatsCloud/commit/5ac4f4d), 19 archivos, 953 inserciones y 82 eliminaciones.
- [PR #13](https://github.com/felipe-urtubia/BeatsCloud/pull/13), integrado con autorización del usuario mediante merge y comprobación de SHA esperado.
- Commit desplegado: [0879ec2](https://github.com/felipe-urtubia/BeatsCloud/commit/0879ec2f309cf8da7e57d45928dc2242527e635f).
- Repositorio local sincronizado con main mediante fast-forward, estado limpio.
- Render: despliegue manual, Deploy succeeded / Live, 59,5 s, 26-11-2026 12:16:25 GMT-3.
- Vercel: build Ready en 17 s; promoción manual posterior al backend; Production / Current, dominio https://beats-cloud.vercel.app/.
- Evidencias: consola de regresión, logs de frontend y push, capturas Render y Vercel y confirmación del usuario del smoke test. No se publican logs crudos ni secretos.

## 5. Cierre y pendientes

D9 / DDPB-70 implementada, integrada, desplegada y validada funcionalmente según confirmación del usuario. El cierre administrativo en Jira y la eliminación de la rama se realizan por separado.

- Optimización futura: eliminar la hidratación global de páginas de catálogo sin afectar perfiles, favoritos, carrito y otras vistas.
- Recuperar las portadas originales ausentes en R2 cuando sea posible; el respaldo visual no recupera objetos ni impide necesariamente el primer 404 de red.
- Se conservan los pendientes de seguridad y validación comercial documentados en D10; esta entrega no los da por resueltos.

---

# 26-11-2026 — Limpieza de datos locales y de producción

## 1. Alcance autorizado

El usuario solicitó eliminar todas las cuentas (incluidos administradores), datos asociados y archivos de prueba de ambos entornos, sin crear respaldos nuevos. Confirmó que todas las transacciones Webpay correspondían a pruebas, que el bucket R2 era exclusivo de BeatsCloud y que local y Render utilizaban la misma cuenta y bucket. Se excluyeron Windows, archivos personales ajenos al proyecto, código fuente, pruebas automatizadas, migraciones, configuración e infraestructura.

## 2. Inventario y verificación posterior

| Elemento | Local antes | Render antes | Local después | Render después |
|---|---:|---:|---:|---:|
| Usuarios | 7 | 5 | 0 | 0 |
| Superusuarios | 1 | 0 | 0 | 0 |
| Perfiles | 6 | 5 | 0 | 0 |
| Tracks | 15 | 5 | 0 | 0 |
| Historial de compras | 10 | 3 | 0 | 0 |
| Historial de ventas | 4 | 1 | 0 | 0 |
| Transacciones Webpay | 14 | 11 | 0 | 0 |
| Suscripciones | 1 | 2 | 0 | 0 |
| Sesiones | 19 | 11 | 0 | 0 |
| Reclamos de subida R2 | 11 | 6 | 0 | 0 |
| Licencias | 0 | 0 | 0 | 0 |

- PostgreSQL: bases `beatsbd` y `beatscloud_demo`. Se vaciaron 23 tablas de datos por base, mediante lista explícita de tablas, TRUNCATE RESTRICT y CONTINUE IDENTITY. No se eliminaron bases ni se reiniciaron secuencias.
- Multimedia local: 1.132 archivos (457.034.756 bytes) eliminados. Windows devolvió WinError 5 al intentar quitar un directorio vacío; la verificación posterior confirmó 0 archivos y 18 carpetas conservadas. No se modificaron permisos del sistema ni se intentó forzar la eliminación de carpetas.
- Cloudflare R2: 33 objetos (166.376.131 bytes) eliminados; prefijos inventariados pending (16), previews (5) y private (12). Verificación posterior: 0 objetos; bucket conservado.
- Por base se conservaron 88 permisos, 22 tipos de contenido y 54 registros de migración; géneros musicales: 10 local y 9 Render. No se modificó el código fuente.
- Django System Check: sin errores (0 silenced). No se ejecutó nuevamente la regresión automatizada completa durante la limpieza.

## 3. Validación y cierre

Render permaneció activo durante el procedimiento, según indicó el usuario. Las verificaciones posteriores de ambas bases de datos y R2 resultaron correctas. El usuario confirmó que el sitio público https://beats-cloud.vercel.app/ funciona y el catálogo está vacío. La comprobación local corresponde a inventario posterior y Django System Check, no a un nuevo smoke test de navegador local.

Repositorio sincronizado mediante fast-forward a `56891ff` (tres documentos QA incorporados, árbol limpio antes de este registro). DDPB-70 fue cerrada en Jira según confirmación del usuario.

No se creó respaldo nuevo por solicitud expresa. La limpieza se considera verificada para los datos inventariados; no se comprobó de forma independiente el almacenamiento efímero o un eventual disco persistente de Render, ni la caducidad de todas las URLs de subida previamente emitidas. La recuperación de portadas de los tracks eliminados no procede dentro de este reinicio autorizado. Se mantienen los pendientes técnicos y de seguridad que no dependen de los datos eliminados.


---

# 27-11-2026 — D7 / DDPB-67: Flujo post-pago Webpay en la SPA

## 1. Alcance e implementación

- Se conserva la conciliación existente de Webpay y la entrega transaccional e idempotente del snapshot original del carrito. Los retornos conciliados distinguen aprobación, rechazo, cancelación, abandono y revisión; los estados inciertos no se presentan como definitivos.
- Django redirige a React con el resultado; en aprobación incorpora la referencia buy_order. El endpoint GET /api/webpay/receipt/ exige autenticación, titularidad, autorización y entrega registrada, y excluye órdenes archivadas para revisión y suscripciones. No entrega tokens de Webpay ni identificadores de sesión.
- React sincroniza la cuenta y consulta el comprobante privado antes de mostrar la aprobación, valida owner_id y buy_order, elimina los parámetros transitorios mediante history.replaceState y permite navegar a compras y descargas sin recarga adicional. Se descarta el comprobante al cambiar de identidad o cerrar la sesión.
- El carrito conserva los elementos no pagados. Las operaciones no aprobadas no generan compras nuevas. Los retornos antiguos de suscripciones mantienen un aviso neutral; no se les atribuye un comprobante de carrito.
- No se incorporaron migraciones ni dependencias permanentes nuevas.

## 2. Pruebas automatizadas

| Comprobación | Resultado |
|---|---|
| Django, regresión completa | 722/722, 453,455 s; nueve pruebas nuevas D7 |
| React / Node | 78/78; catorce pruebas nuevas D7 |
| Playwright / Microsoft Edge | 8/8 escenarios con API simulada y red externa bloqueada |
| Total sin duplicar ejecuciones | **808/808 comprobaciones aprobadas** |
| TypeScript y Vite | Compilación correcta, 1.939 módulos; compilación normal restaurada antes del commit |
| Django check, migraciones y git diff check | Sin errores ni cambios de modelos |

Los escenarios de navegador comprueban aprobación con carrito vacío, aprobación con vaciado selectivo, rechazo, cancelación, abandono, revisión, URL manipulada y comprobante de otra cuenta. Incluyen navegación SPA y descarga binaria simulada; no sustituyen la validación del proveedor. Playwright se instaló temporalmente fuera del proyecto.

## 3. Integración y despliegue

- Rama: `feat/d7-retorno-webpay-spa`.
- Commit de implementación: [9492c95](https://github.com/felipe-urtubia/BeatsCloud/commit/9492c958b7c41ed91bf11a0293534065ddbc2fbd); 14 archivos, 1.515 inserciones y 59 eliminaciones.
- [PR #14](https://github.com/felipe-urtubia/BeatsCloud/pull/14) integrado por merge autorizado, con comprobación del SHA esperado.
- Commit desplegado: [0a1c5c2](https://github.com/felipe-urtubia/BeatsCloud/commit/0a1c5c20c9f5b8bd2b151ac71de203b931aa16af). Repositorio local sincronizado por fast-forward y árbol limpio antes de este registro.
- Render: despliegue manual, Live, 1 min 19 s, 27-11-2026 18:33:25 GMT-3 (hora indicada en panel).
- Vercel: Ready, 13 s, promovido a Production / Current; https://beats-cloud.vercel.app/.
- Smoke test HTTP aprobado dos veces: frontend 200, catálogo conectado a Django (una pista en ese momento), endpoint de comprobante rechaza consulta anónima con 401.

## 4. Validación funcional del entorno desplegado con Webpay TEST

El usuario confirmó TRANSBANK_INTEGRATION_TYPE=TEST. Las capturas y confirmaciones del 27-11-2026 acreditan los siguientes resultados:

| Escenario | Evidencia y resultado |
|---|---|
| Cancelado | Aviso específico; una pista de $18.000 permanece en el carrito |
| Rechazado | Aviso específico; carrito y contador de compras sin cambios respecto a captura anterior |
| Abandonado | Aviso de plazo expirado; carrito y contador de compras conservados |
| Aprobado | Comprobante con buy_order, estado Autorizado, total $21.420 CLP (precio $18.000 más IVA $3.420), fecha 27-11-2026 19:14; carrito vacío y contador de compras de 1 a 2 |
| Descarga y navegación | Usuario confirma descarga y reproducción local del archivo comprado y acceso a compras sin recargar manualmente |

Las pruebas se efectuaron con Webpay en integración, no con dinero real. La navegación externa hacia y desde Webpay es inherente al proveedor; la SPA no requiere una recarga adicional al presentar el resultado. La ausencia de recarga documental durante la navegación interna también se verifica en Playwright. El escenario de revisión y el vaciado selectivo se acreditan mediante pruebas automatizadas, no mediante una nueva transacción manual de esos tipos. No se publican claves, tokens ni la referencia concreta de la compra de prueba.

## 5. Cierre

D7 / DDPB-67 implementada, integrada, desplegada y validada funcionalmente con Webpay TEST. Pendientes administrativos: sincronizar este registro localmente, eliminar la rama integrada y cerrar la historia en Jira. No se ha realizado una transacción LIVE ni se han eliminado los registros generados por las pruebas de integración. Los pendientes previos no relacionados con D7 permanecen vigentes.


---

# 27-11-2026 - Reportes de incumplimiento de suscripciones

## 1. Historia de usuario

Como artista, necesito un apartado para reportar a un productor
cuando no cumple con los beneficios o servicios de una suscripcion
contratada, con el objetivo de solicitar una revision administrativa
y conocer la resolucion del caso.

## 2. Alcance funcional

- Apartado privado de reportes dentro de Membresias VIP.
- Formulario asociado a una contratacion registrada y autorizada.
- Cuatro motivos de incumplimiento.
- Descripcion obligatoria de 20 a 2000 caracteres.
- Confirmacion de envio y numero de reporte.
- Historial privado, contadores y filtros por estado.
- Visualizacion de la resolucion administrativa.
- Posibilidad de reportar contrataciones vencidas que cumplan
  las condiciones de elegibilidad del servidor.
- Conservacion del historial comercial y de los reportes.

## 3. Modelo de datos

Se incorpora el modelo SubscriptionReport, asociado al artista,
productor, suscripcion y transaccion Webpay correspondiente.

Incluye motivo, descripcion, estado, resolucion, administrador
responsable y fechas de creacion, actualizacion y revision.

Migraciones:

- 0037_subscription_report.py
- 0038_protect_subscription_reports.py

Se protegen las referencias comerciales mediante PROTECT.
Se incorpora una restriccion de unicidad condicional para evitar
reportes abiertos duplicados por artista y suscripcion.

## 4. API y seguridad

Endpoint: /api/subscription-reports/

- GET: consulta exclusivamente los reportes del artista autenticado.
- POST: crea un reporte asociado a una contratacion elegible.
- Autenticacion mediante la sesion Django.
- Proteccion CSRF.
- Validacion de rol, titularidad y estado del pago.
- Identidad del productor determinada por el servidor.
- Validacion estricta de los campos recibidos.
- Seleccion de la ultima contratacion elegible de la suscripcion.
- Exclusiones para pagos pendientes, cancelados, archivados o
  sin entrega registrada.
- Bloqueos transaccionales PostgreSQL y control de concurrencia.
- Respuestas privadas sin tokens ni identificadores sensibles.
- Comprobacion de identidad esperada mediante X-Report-Owner.
- Sin cancelaciones, devoluciones ni cambios comerciales automaticos.
- Conservacion de reportes tras el cierre de cuentas comerciales.

## 5. Panel administrativo

Administracion exclusiva para superusuarios activos y autorizados,
sin permitir la gestion de reportes en los que sean parte involucrada.

Flujo permitido:

- OPEN: Pendiente.
- IN_REVIEW: En revision.
- RESOLVED: Resuelto.
- DISMISSED: Desestimado.

Transiciones:

OPEN -> IN_REVIEW -> RESOLVED o DISMISSED.

La resolucion es obligatoria para los estados finales.
Los reportes finalizados quedan en modo de solo lectura.
No se permite la creacion ni eliminacion directa desde Django Admin.

Se presentan el contrato original, pago asociado, datos del caso,
administrador responsable y fechas de revision.

## 6. Frontend React

- Componente SubscriptionReports.tsx.
- Integracion en ArtistProfilePage.tsx.
- Tipos TypeScript y metodos privados en DjangoApi.
- Formulario con validaciones y bloqueo de envios simultaneos.
- Historial con filtros, contadores y orden cronologico.
- Actualizacion manual de los estados.
- Confirmacion basada en la respuesta del servidor.
- Cancelacion de solicitudes al desmontar el componente.
- Descarte de datos y borradores al comenzar un cambio de cuenta.
- Sin almacenamiento local de los reportes.
- Correccion de textos y selectores Unicode.

## 7. Pruebas automatizadas

| Comprobacion | Resultado |
|---|---|
| Backend Django completo | 775/775 |
| Pruebas especificas nuevas de reportes | 53/53, incluidas en las 775 |
| Frontend Node.js | 78/78 |
| Playwright Webpay D7 | 8/8 |
| Playwright reportes | 8/8 |
| Total sin duplicar ejecuciones | 869/869 |
| Django System Check | Sin errores |
| TypeScript | Sin errores |
| Vite | Compilacion correcta, 1940 modulos |
| Migraciones | Sin cambios pendientes de generar |
| Git diff check | Correcto |

Regresion completa Django: 439,218 segundos.

Las pruebas Playwright utilizaron Microsoft Edge, respuestas HTTP
simuladas y bloqueo de conexiones externas.

Se comprobaron concurrencia, CSRF, titularidad, duplicados,
moderacion, cierre de cuentas, errores de comunicacion,
respuestas de otra identidad y solicitudes pendientes.

Playwright fue instalado fuera de las dependencias permanentes
del proyecto.

## 8. Validacion manual integrada local

Fecha: 27-11-2026, hora local de Chile.

Entorno: React, Django 6.0.6 y PostgreSQL local beatsbd.
Navegador: Microsoft Edge.

Se aplicaron correctamente las migraciones 0037 y 0038.
Se crearon exclusivamente en local un administrador, dos artistas,
un productor, una suscripcion de 15000 CLP y dos contrataciones
simuladas. No se realizaron pagos reales.

| Escenario | Resultado |
|---|---|
| Inicio de sesion y acceso a Membresias VIP | Aprobado |
| Creacion de reporte desde React | Aprobado |
| Persistencia en PostgreSQL | Aprobado |
| Visualizacion desde Django Admin | Aprobado |
| Consulta del contrato original | Aprobado |
| Cambio a En revision | Aprobado |
| Actualizacion del estado en React | Aprobado |
| Resolucion administrativa | Aprobado |
| Visualizacion de la resolucion por el artista | Aprobado |
| Bloqueo de edicion posterior | Aprobado |
| Privacidad entre ambos artistas | Aprobado |
| Conservacion de pagos y membresias | Aprobado |

El reporte local numero 1 fue resuelto correctamente.
Los dos pagos simulados permanecen autorizados, con su entrega
registrada y sus membresias vigentes.

La comprobacion final directa de PostgreSQL confirmo que el
segundo artista no posee reportes y que se conserva la
informacion comercial verificada.

La validacion integrada manual sustituye la prueba E2E
automatizada propuesta, que no fue ejecutada.

## 9. Archivos principales

- app/models.py
- app/admin.py
- app/urls.py
- app/subscription_reports_api.py
- app/admin_subscription_reports.py
- app/migrations/0037_subscription_report.py
- app/migrations/0038_protect_subscription_reports.py
- app/test_subscription_reports.py
- app/test_subscription_reports_admin.py
- app/test_subscription_reports_concurrency.py
- app/test_subscription_reports_account_closure.py
- frontend/client/src/api/types.ts
- frontend/client/src/api/django.service.ts
- frontend/client/src/components/ArtistProfilePage.tsx
- frontend/client/src/components/SubscriptionReports.tsx
- frontend/client/tests/subscriptionReports.browser.mjs

## 10. Limitaciones y pendientes

- Sin devoluciones ni cancelaciones automaticas.
- Sin notificaciones automaticas de cambios de estado.
- Sin paginacion del historial de reportes.
- Sin carga de evidencias adjuntas.
- Sin plazo automatico de resolucion.
- Sin limite adicional de frecuencia de reportes tras su cierre.
- Pendiente uniformar la presentacion de fechas UTC y hora chilena.
- Pendiente definir politicas operativas de retencion y moderacion.

Los datos ficticios de validacion permanecen exclusivamente
en PostgreSQL local. No se incorporan credenciales ni registros
de prueba al repositorio.

## 11. Estado de integracion

Rama: feat/reportes-incumplimiento-suscripciones.

Implementacion y validacion local completadas.

Pendientes:

- Identificador de historia en Jira por confirmar.
- Commit y push.
- Pull Request y revision.
- Integracion en main.
- Despliegue Render y Vercel.
- Aplicacion de migraciones en produccion.
- Validacion posterior al despliegue.
- Cierre de historia en Jira.

Los pendientes anteriores de BeatsCloud no relacionados con esta
historia permanecen vigentes.


---

# 28-11-2026 - Cierre tecnico y despliegue de reportes de suscripciones

## 1. Objetivo

Consolidar la implementacion, integracion, despliegue y
validacion funcional del sistema privado de reportes de
incumplimiento de suscripciones de BeatsCloud.

Historia de usuario:

Como artista, necesito reportar a un productor cuando
no cumple con los beneficios o servicios contratados
en una suscripcion.

## 2. Integracion en GitHub

| Pull Request | Implementacion | Merge |
|---|---|---|
| #15 - Sistema de reportes | 56ee3ef | 11facf8 |
| #16 - Correccion Unicode | 6f729b9 | 0423503 |
| #17 - Correcciones Unicode finales | f774a65 | 4988fb7 |

Referencias:

- https://github.com/felipe-urtubia/BeatsCloud/pull/15
- https://github.com/felipe-urtubia/BeatsCloud/pull/16
- https://github.com/felipe-urtubia/BeatsCloud/pull/17

Los tres Pull Requests fueron integrados en main.
El repositorio local fue sincronizado mediante fast-forward.

## 3. Despliegue backend

Plataforma: Render.

URL: https://beatscloud.onrender.com

Commit desplegado:

11facf86534c99d280b4e7fb1edbdc3e91b64652

Fecha de despliegue: 27-11-2026.
Hora de inicio registrada: 21:47:06 GMT-3.
Duracion: 1 minuto y 9 segundos.

Resultado: Deploy succeeded / Live.

## 4. Migraciones PostgreSQL

Migraciones aplicadas correctamente en produccion:

- 0037_subscription_report
- 0038_protect_subscription_reports

Fecha: 27-11-2026.
Hora: 21:47:29 GMT-3.

Ambas migraciones finalizaron con resultado OK.

No se requirieron migraciones manuales adicionales.
Se conservaron las referencias comerciales mediante PROTECT.

## 5. Despliegue frontend

Plataforma: Vercel.

URL: https://beats-cloud.vercel.app

| Version | Commit | Compilacion |
|---|---|---|
| Implementacion original | 11facf8 | 17 segundos |
| Primera correccion Unicode | 0423503 | 15 segundos |
| Correccion definitiva | 4988fb7 | 14 segundos |

Commit final publicado:

4988fb77dd24cf5ee0570e12bbdc74f540b1d1a0

Estado confirmado: Ready / Production / Current.

Publicacion definitiva verificada el 28-11-2026.

La diferencia entre los commits desplegados en Render
y Vercel es intencional. Los PR #16 y #17 modificaron
exclusivamente textos del frontend.

## 6. Regresion automatizada original

| Categoria | Resultado |
|---|---|
| Django | 775/775 |
| Node.js | 78/78 |
| Playwright Webpay D7 | 8/8 |
| Playwright reportes | 8/8 |
| Total | 869/869 |

Las 53 pruebas nuevas del backend estan incluidas
dentro de las 775 pruebas Django.

Las correcciones Unicode posteriores fueron verificadas
mediante inspeccion del diff, validaciones de texto,
TypeScript y compilaciones Vite locales y remotas.

No se repitio la regresion integral de 869 pruebas
despues de las modificaciones exclusivamente textuales.

## 7. Validacion funcional en produccion

Se contrato una membresia de demostracion denominada
produccion vip, por 20000 CLP y duracion de un mes.

La membresia fue visualizada correctamente con sus
beneficios, precio y fechas de contratacion.

Se creo el reporte QA numero 1, expresamente identificado
como una prueba controlada y no como un incumplimiento real.

| Evento | Fecha y hora local de Chile |
|---|---|
| Inicio de contratacion | 27-11-2026 22:12 |
| Creacion del reporte QA | 27-11-2026 23:24 |
| Cambio a En revision | 27-11-2026 23:44 |
| Desestimacion | 27-11-2026 23:56 |

Resultados:

- Formulario disponible para una contratacion elegible.
- Creacion del reporte y actualizacion del historial.
- Cambio administrativo a En revision.
- Bloqueo visual de nuevos reportes mientras existe uno abierto.
- Desestimacion administrativa.
- Resolucion visible desde la cuenta del artista.
- Conservacion del historial original.
- Membresia vigente despues de la desestimacion.
- Precio, beneficios y fechas conservados en la interfaz.
- Boton de reporte nuevamente disponible tras el cierre.

El reporte QA se conserva como evidencia de validacion,
en estado DISMISSED y sin atribuir un incumplimiento real.

La conservacion de la membresia fue comprobada mediante
la interfaz de produccion. No se realizo una auditoria
directa final de todos los registros comerciales de
PostgreSQL de produccion.

## 8. Administracion de produccion

Se creo una cuenta administrativa independiente de
las cuentas comerciales, debido a la ausencia de
superusuarios en la base de produccion.

El primer intento fue interrumpido por el cierre de
la conexion PostgreSQL antes de crear la cuenta.

El segundo intento fue exitoso mediante una nueva
conexion SSL antes de iniciar la transaccion.

Se verificaron los permisos de superusuario, staff
y cuenta activa.

No se incorporaron credenciales, contrasenas ni
cadenas de conexion a la documentacion o al repositorio.

## 9. Correcciones Unicode

Durante la validacion se detectaron tres errores
de representacion de caracteres:

- Aviso de devolucion automatica.
- Mensaje de confirmacion de envio.
- Separador entre identificador y estado del reporte.

Las tres correcciones quedaron integradas en main.

Las dos ultimas fueron verificadas en el codigo
y las compilaciones, sin generar otro reporte QA
en produccion para comprobarlas visualmente.

## 10. Smoke tests de produccion

Se ejecutaron dos rondas de comprobaciones HTTP.

| Comprobacion | HTTP esperado | Inicial | Final |
|---|---|---|---|
| Frontend Vercel | 200 | OK | OK |
| API privada Render | 401 | OK | OK |
| API privada via Vercel | 401 | OK | OK |

Resultado final: 3/3 comprobaciones aprobadas.

El endpoint rechaza solicitudes anonimas y no devuelve
el historial privado de reportes.

## 11. Limitaciones y pendientes independientes

- Sin devoluciones ni cancelaciones automaticas.
- Sin notificaciones automaticas de moderacion.
- Sin carga de evidencias adjuntas.
- Sin paginacion del historial.
- Sin plazo automatico de resolucion.
- Sin limite adicional de frecuencia tras cerrar reportes.
- Pendiente uniformar fechas administrativas UTC y hora local.
- Pendiente definir politicas operativas de retencion.
- Se observo una imagen de portada de perfil que no carga.
  Su diagnostico corresponde a una tarea independiente.

## 12. Estado final

Implementacion: COMPLETADA.
Regresion automatizada original: APROBADA.
Validacion manual local: APROBADA.
Validacion funcional en produccion: APROBADA.
Integracion en GitHub: COMPLETADA.
Migraciones PostgreSQL: COMPLETADAS.
Despliegue Render: COMPLETADO.
Despliegue Vercel: COMPLETADO.
Smoke test definitivo: APROBADO.

Pendientes administrativos:

- Publicar esta documentacion de cierre.
- Eliminar las ramas de trabajo ya integradas.
- Confirmar el identificador de la historia en Jira.
- Actualizar y cerrar la historia correspondiente.

No se requieren cambios funcionales adicionales
para el alcance implementado y validado.

---

# Registro consolidado de avance — BeatsCloud

**Corte:** 28-11-2026, al cierre técnico de DDPB-62.
**Período:** chat anterior (25–28 de noviembre) y chat actual.
**Alcance:** hitos y resultados recuperables de las conversaciones y salidas de terminal; no se reconstruyen detalles que no pudieron verificarse.

## 1. Punto de continuidad

- Repositorio: `felipe-urtubia/BeatsCloud`.
- Entorno local: Windows PowerShell, entorno virtual `.venv`, Django, React, PostgreSQL.
- Backend: https://beatscloud.onrender.com/ (Render).
- Frontend: https://beats-cloud.vercel.app/ (Vercel).
- Pasarela: Webpay Plus; las pruebas de esta etapa no acreditan cobros comerciales reales.
- Rama actual: `main`, sincronizada con `origin/main`, sin cambios pendientes al cierre.
- Último commit: `b3bd5b8` (documentación). Versión funcional comprobada en producción: `2ede502`.
- Conservar los registros específicos `DISENO_DDPB62.md` y `CIERRE_DDPB62.md`, además de `REGISTRO_CAMBIOS_BEATSCLOUD.md`.
- Metodología: scripts agrupados, validaciones con bases temporales, no repetir pruebas aprobadas sin cambios relevantes, no publicar secretos ni efectuar pagos reales sin autorización.

## 2. Avance del chat anterior

### 2.1. D10 — Licencias verificables y cierre seguro de cuentas

- Implementación de licencias comerciales asociadas a compras y transacciones, verificación de hash en servidor y presentación en la SPA.
- Protección de evidencia comercial y datos financieros durante cierre de cuentas; medidas de seguridad para autenticación, recuperación de contraseña, administración, edición y almacenamiento R2.
- Migraciones 0034 (Licencia), 0035 (origen de adquisición de compra) y 0036 (fecha de cierre de cuenta).
- Respaldo PostgreSQL antes de migrar; migraciones locales aplicadas y Django check correcto.
- Commit de implementación `15841a9`: 57 archivos, 13.292 inserciones y 769 eliminaciones. Rama `feat/d10-licencias-verificables` publicada e integrada posteriormente.
- Pendiente independiente: validación comercial real de Webpay; no inferir certificación comercial a partir de las pruebas locales.

### 2.2. DDPB-70 — Filtros, ordenamiento y paginación server-side

- Conservación de la API de catálogo, sin duplicar fuentes de datos.
- `app/catalog_filters.py`, `app/test_catalog_server_side.py` y modificación de `app/api_shim.py`.
- Filtros combinados, rangos de precio, BPM, ordenamiento y paginación en PostgreSQL; validación de parámetros inválidos.
- Frontend conectado a filtros del servidor, controles BPM y cancelación de consultas anteriores; `catalogQuery.ts` y `catalogQuery.test.mjs`.
- 14 pruebas backend nuevas; 53/53 pruebas focalizadas aprobadas; 6 pruebas frontend nuevas; regresión integral de 713 pruebas reportada como aprobada.
- Django check, consistencia de migraciones y compilación React aprobados en los bloques recuperados. No se ha recuperado el hash exacto de cierre de esta historia en las evidencias revisadas.

### 2.3. DDPB-67 / D7 — Flujo post-pago en la SPA

- Gestión de retornos de Webpay aprobado, rechazado, cancelado, abandonado y estados bajo revisión.
- El retorno por URL no acredita por sí mismo la compra; sincronización y comprobante privado por `buy_order`, protección de descargas y reproducción, navegación sin recarga innecesaria.
- 722/722 backend, 78/78 Node y 8/8 Playwright; total 808 pruebas de esas suites.
- Validaciones en entorno TEST, despliegues Render y Vercel, documentación `1aa05f1` y ramas limpiadas, según cierre recuperado del chat previo.
- Cierre Jira aceptado según conversación anterior. No equivale a un cobro comercial real.

### 2.4. DDPB-63 — Reportes de incumplimiento de suscripciones

- API privada para creación, consulta y seguimiento de reportes de membresías; prevención de duplicados, validaciones de titularidad, rol y cuenta activa.
- Gestión administrativa, cambio de estado y resolución, protección de datos y conservación de contratos y pagos.
- React: formularios, historial, filtros, actualización de estados y cancelación de solicitudes al cambiar de cuenta; sin almacenamiento local de reportes.
- Migraciones 0037 y 0038; validación manual local con dos artistas y un productor, contratación simulada, creación, revisión y resolución de reporte, aislamiento entre artistas.
- PR #15: implementación `56ee3ef`, merge `11facf8`; mejoras posteriores, Vercel `4988fb7`; documentación de cierre `de38b81`. Tres PR reportadas en el cierre anterior.
- 775/775 Django, 78/78 Node, 8/8 Playwright Webpay y 8/8 Playwright reportes: 869/869. Smoke 3/3 (200/401/401).
- Cierre técnico y Jira confirmado en conversación anterior. Esta versión constituye la línea base de DDPB-62.

### 2.5. Antecedente DDPB-55

Se revisó el flujo de descarga después del pago: compra Webpay, biblioteca de archivos comprados, R2 y bloqueo a no compradores. Existía antecedente de descarga autorizada; la comprobación con la cuenta compradora estaba pendiente en el punto recuperado. No se presupone un cierre posterior sin evidencia adicional.

## 3. DDPB-62 — Pago seguro de suscripciones (inicio en chat previo)

**Historia:** Como artista, quiero pagar por una suscripción para acceder a los servicios ofrecidos por el productor.

### Diseño y persistencia

- Base `de38b818e6cfde3f30defb618c36a5deecd2d03a`; rama `feat/pago-suscripciones-ddpb62`.
- Línea base 869/869, 38 migraciones, 21 observaciones técnicas y 70 escenarios propuestos en `DISENO_DDPB62.md`.
- Reutilizar `Usuario`, `Suscripcion`, `WebpayTransaction`; conservar importe, snapshot y duración pactada; `fulfilled_at` como inicio de vigencia.
- No modificar condiciones históricas ni inventar términos cuando falta el snapshot; sin nuevas migraciones.
- Cotización firmada con vigencia de 600 segundos, ligada a comprador, productor, plan y condiciones; confirmación explícita antes de pagar.
- Validación estricta de JSON, claves y tipos, tamaño y profundidad (32 niveles); preservación del checkout del carrito.
- Validación de titularidad, rol, cuenta activa, CSRF, concurrencia y bloqueos; evitar doble contratación y reintentos de cobro automáticos.

### Backend y Webpay

| Método | Ruta |
|---|---|
| POST | `/api/pago/` |
| GET | `/api/subscription-payments/quote/` |
| GET | `/api/subscription-payments/history/` |
| GET | `/api/subscription-payments/receipt/` |
| POST | `/api/subscription-payments/recover/` |
| GET | `/api/subscription-contracts/received/` |

- Cotización y checkout protegen la identidad y las condiciones del plan; conciliación verifica respuesta, monto, orden y sesión.
- OBS-21: aceptar únicamente códigos de respuesta de tipo entero real; no aceptar booleanos, fracciones ni respuestas inconsistentes como aprobación.
- Servicio común de entrega idempotente: preserva `fulfilled_at`, no activa transacciones archivadas/canceladas ni entrega dos veces.
- Recuperación consulta estado mediante el token almacenado, sin iniciar ni confirmar un nuevo pago; limita frecuencia por cuenta, protege registros privados y exige coincidencia con la orden original.
- Historial y recibos privados del artista, estados comerciales, períodos y condiciones originales; productor consulta contratos entregados, con filtros, búsqueda y paginación.
- Comprobante interno, no factura tributaria. No se implementan renovación automática, reembolso automático ni liquidación bancaria.
- Suites focalizadas aprobadas progresivamente (266, 279 y 292 pruebas); no sumarlas a la regresión final porque se superponen.

### Archivos principales

- `app/subscription_payment_records.py`, `app/subscription_payment_requests.py`, `app/subscription_quotes.py`, `app/subscription_payments_api.py`, `app/subscription_fulfillment.py`, `app/subscription_recovery_api.py`, `app/subscription_history_api.py`.
- Integración en `app/api_shim.py`, `app/urls.py`, `app/views.py`, `app/webpay_checkout_guard.py`, `app/webpay_reconciliation.py` y plantilla `app/templates/app/suscripcion.html`.
- Pruebas permanentes de solicitudes, cotización, checkout, contratos, recuperación, historial y respuestas Webpay.

## 4. DDPB-62 — Trabajo del chat actual

### Bloques 5.1 y 5.2: React

- Tipos y servicios en `subscriptionPayments.ts` y `django.service.ts`.
- Métodos: `subscriptionQuote`, `initSubscriptionPayment`, `subscriptionHistory`, `subscriptionReceipt`, `recoverSubscriptionPayment`, `subscriptionReceived`.
- Validación de identidad, CSRF, AbortSignal y protección frente al cambio de cuenta.
- Componentes `SubscriptionCheckoutDDPB62.tsx` y `SubscriptionHistoryDDPB62.tsx`; integración en `AppContext.tsx`, `ArtistProfilePage.tsx` y `ProducerProfilePage.tsx`.
- Confirmación de condiciones, historial, comprobante, recuperación de pagos y contratos recibidos; se conservaron reportes y carrito.
- Siete pruebas Node nuevas: identificador estricto, vínculo de cotización, vigencia conservadora, vencimiento, aceptación y doble inicio, identidad y condiciones.
- Bloque 5.1: 78/78 Node y build correcto. Bloque 5.2: 85/85 Node y build de 1.944 módulos.

### Bloque 6: regresión e integración

| Suite | Aprobadas |
|---|---:|
| Django completo | 931/931 |
| Node.js | 85/85 |
| Playwright Webpay D7 | 8/8 |
| Playwright reportes | 8/8 |
| Playwright DDPB-62 | 4/4 |
| Integración real React + Django + PostgreSQL con Webpay simulado | 1/1 |
| **Total local sin duplicar suites** | **1.037/1.037** |

- Regresión Django 354,774 segundos; sin errores de system check ni nuevas migraciones.
- Cuatro escenarios DDPB-62 de navegador: historial y comprobante; recuperación sin cobro nuevo; rechazo de identidad incorrecta; filtros y búsqueda del productor.
- `app/ddpb62_live_browser.py` y `frontend/client/tests/ddpb62LiveCheckout.browser.mjs`: prueba integrada ejecutada explícitamente con base PostgreSQL temporal independiente, destruida al finalizar (15,623 s). Migraciones 0001–0038 aplicadas en base temporal.
- Verificación de cotización, aceptación explícita, único inicio de pago, envío de formulario, retorno real de Django, membresía activada, comprobante del artista y contrato recibido del productor. Un create y un commit simulados de Webpay; persistencia confirmada.
- Incremento respecto de la línea base: 168 pruebas adicionales (869 a 1.037).
- `CIERRE_DDPB62.md` generado con evidencia local y limitaciones.

### Incidencias y correcciones

- PowerShell bloqueó un script descargado sin firma; se desbloqueó con `Unblock-File`.
- Se evitó sobrescribir un archivo React preexistente y se reutilizaron los servicios compatibles.
- Fixtures de historial: tokens únicos para evitar duplicados en pruebas.
- Git bloqueó el primer commit por una línea vacía al EOF en `app/test_subscription_payment_requests.py`; se corrigió y se comprobó que el AST de Python no cambió.
- Advertencias LF/CRLF de Git en Windows no fueron fallos funcionales.
- Se corrigió texto público de HomePage que anunciaba suscripciones recurrentes, aclarando pago por período sin renovación automática.

### Bloque 7: Git y despliegue

| Commit | Descripción |
|---|---|
| `575b82d` | Implementación de pagos seguros e historial comercial DDPB-62. 41 archivos, +6.719/-248. |
| `2ede502` | Aclarar modalidad de pago por período; 85/85 Node y build aprobados. |
| `b3bd5b8` | Registrar despliegue y validación final; exclusivamente documental. |

- Publicación de rama en GitHub, verificación de igualdad con remoto e integración fast-forward a `main` sin conflictos (42 archivos, +6.720/-249).
- Render inicialmente ejecutaba `11facf8`; la nueva ruta devolvió HTTP 404. Se desplegó manualmente `2ede502`, éxito el 28-11-2026 a las 20:36 GMT-3, duración 59,2 s.
- Vercel compiló `2ede502` (Ready, 16 s), inicialmente Production Staged. Se promovió a Production Current y se confirmó dominio `beats-cloud.vercel.app`.
- Smoke final: 9/9. Portada pública 200; cotización, historial, recibo y contratos recibidos 401 sin autenticar, tanto directamente en Render como vía proxy Vercel. Sin pagos reales ni modificaciones de datos.
- Se agregó evidencia de producción a `CIERRE_DDPB62.md` y se publicó `b3bd5b8` en `main`.
- Rama `feat/pago-suscripciones-ddpb62` eliminada localmente y en GitHub tras confirmar integración. `main` limpia y sincronizada. El commit funcional validado en producción fue `2ede502`; no se verificó un despliegue adicional del commit exclusivamente documental.

## 5. Pendientes y límites que deben conservarse

- Validar la operación comercial real de Transbank, incluyendo configuración de entorno cuando corresponda; no se efectuó ningún cobro real en el proceso DDPB-62.
- Verificar que el límite de recuperación se aplique entre múltiples procesos/instancias; una caché local no demuestra control distribuido.
- Las pruebas anónimas HTTP 401 no sustituyen pruebas de una sesión autenticada real en producción ni acreditan una operación comercial completa.
- Los recibos son internos y no documentos tributarios; no hay renovación automática, reembolso automático ni liquidación bancaria.
- DDPB-62 tiene cierre técnico completado; no se ha confirmado el cambio de estado en Jira. Marcar Done solo si los criterios aceptan las limitaciones descritas.
- No volver a ejecutar todas las suites ni modificar DDPB-62 sin una necesidad concreta. Próxima historia: aún no definida en el chat actual.

## 6. Referencias de trazabilidad

- Documentación del repositorio: `DISENO_DDPB62.md`, `CIERRE_DDPB62.md`, y commits indicados.
- Terminal anterior: `Texto pegado(20261126-032036).txt`, `Texto pegado(20261126-055847).txt`, `Texto pegado(20261126-060547).txt`, `Texto pegado(20261128-003124).txt`, `Texto pegado(20261128-204554).txt`, `Texto pegado(20261128-053112).txt`.
- Terminal actual: `Texto pegado(20261128-230345).txt`, `Texto pegado(20261128-230857).txt`, `Texto pegado(20261128-231817).txt`, `Texto pegado(20261128-232816).txt`, y salidas de prueba integrada, commit, integración, smoke final y cierre documental compartidas en el chat.
- Capturas de Render y Vercel compartidas en el chat actual.
- Algunos hitos previos se recuperaron de resúmenes de conversaciones anteriores; no se ha reconstruido cada comando o commit histórico no disponible. Este registro es consolidado, no una copia íntegra de ambos chats.


---

## 28-11-2026 - DDPB-61 - CIERRE TECNICO VALIDADO

### Historia de usuario

Como productor, quiero ingresar en que consiste
la suscripcion para darle un valor.

### Funcionalidades verificadas

- Creacion de planes de suscripcion.
- Nombre, descripcion y beneficios.
- Precio entero positivo en CLP.
- Duracion en meses o anios.
- Persistencia en PostgreSQL.
- Edicion de planes propios.
- Visualizacion desde cuentas de artista.
- Desactivacion y reactivacion.
- Restricciones de autenticacion, rol y titularidad.
- Conservacion de la duracion contractual anterior.

### Evidencias tecnicas

- app/models.py.
- app/subscription_plans.py.
- app/api_shim.py.
- app/test_subscription_contracts.py.
- frontend/client/src/components/ProducerProfilePage.tsx.

### Resultados de validacion

- Pruebas existentes: 12/12 aprobadas.
- Pruebas complementarias temporales: 6/6 aprobadas.
- Total especifico DDPB-61: 18/18.
- Migraciones aplicadas en base temporal: 38/38.
- Django system check: sin errores.
- Bases temporales eliminadas correctamente.
- Formulario verificado visualmente en produccion.
- Creacion, persistencia y edicion verificadas en React local.
- Visualizacion desde artista verificada.
- Desactivacion y reactivacion verificadas.
- Plan de prueba conservado inactivo en PostgreSQL local.

### Alcance

- Funcionalidad existente reutilizada.
- Sin modificaciones de codigo funcional.
- Sin nuevas migraciones.
- Sin nuevas dependencias.
- Sin pagos reales.
- Sin modificaciones de datos de produccion.
- Descripcion y beneficios opcionales.
- No requiere un nuevo despliegue funcional.
- Las 12 pruebas existentes forman parte de la
  cobertura anterior y no se suman nuevamente al total general.

Estado: cierre tecnico completado.


---

## 28-11-2026 - MEJORA VISUAL - CONTRATACIONES RECIBIDAS

### Mejoras implementadas

- Historial de contrataciones ubicado debajo de los planes.
- Rediseno visual acorde con la identidad de BeatsCloud.
- Tarjetas comerciales con importes destacados.
- Indicadores de vigencia diferenciados.
- Filtros y buscador adaptables.
- Condiciones originales organizadas.
- Paginacion mejorada.
- Historial del artista conservado.

### Validacion

- Frontend: 85/85 pruebas aprobadas.
- Navegador: 4/4 pruebas aprobadas.
- TypeScript y Vite: compilacion aprobada.
- Validacion visual local satisfactoria.
- Sin cambios en backend ni PostgreSQL.
- Sin nuevas migraciones ni dependencias.
- Sin pagos reales.
- Despliegue de esta mejora pendiente de verificar.

Estado: mejora visual implementada y validada localmente.


---

## 28-11-2026 - MEJORA UX - SELECTOR DE CUENTAS

### Mejoras implementadas

- Menu permanece abierto al agregar otra cuenta.
- Confirmacion visual de cuenta agregada.
- Actualizacion inmediata de cuentas autorizadas.
- Conservacion de la identidad activa.
- Cambio de cuenta solamente mediante Cambiar.
- Correccion de caracteres danados.
- Cierre del menu mediante clic exterior o Escape.
- Limpieza de contrasena despues de cada intento.
- Credenciales incorrectas no invalidan la sesion actual.
- Se conserva la invalidacion de sesiones vencidas.

### Validacion

- Backend Django: 55/55.
- Frontend React: 85/85.
- Navegador selector de cuentas: 4/4.
- Navegador suscripciones: 4/4.
- Total de esta validacion: 148/148.
- Compilacion TypeScript y Vite aprobada.
- Validacion manual local satisfactoria.
- Sin nuevas migraciones.
- Sin pagos reales.

Estado: implementado y validado localmente.
Pendiente: integracion y despliegue conjunto.


---

## 28-11-2026 23:19 - AVATAR PREDETERMINADO Y CONSOLIDACION DE MEJORAS

### DDPB-62 - Pago de suscripciones

- Implementacion tecnica completada.
- 1037/1037 pruebas locales aprobadas.
- Smoke test de produccion: 9/9.
- Commit funcional: 2ede502.
- Cierre documental: b3bd5b8.
- Registro historico consolidado: f0790ed.
- Historia cerrada en Jira segun confirmacion del usuario.

### DDPB-61 - Configuracion de suscripciones

- Creacion, edicion y publicacion de planes.
- Nombre, descripcion, beneficios, precio y duracion.
- Persistencia en PostgreSQL.
- Desactivacion y reactivacion verificadas.
- Visualizacion desde cuentas de artista.
- 12 pruebas existentes y 6 complementarias aprobadas.
- Total especifico: 18/18.
- Validacion manual local satisfactoria.
- Plan de prueba conservado inactivo.
- Sin modificaciones de codigo funcional.
- Commit documental: d592a12.

### Mejora 1 - Contrataciones recibidas

- Historial ubicado debajo de los planes publicados.
- Rediseno visual oscuro con detalles dorados.
- Buscador y filtros reorganizados.
- Tarjetas de contrataciones mejoradas.
- Importes y estados de vigencia destacados.
- Condiciones contractuales originales conservadas.
- Paginacion y adaptabilidad mejoradas.
- Historial del artista conservado.
- Error inicial de codificacion PowerShell corregido.
- Script V2 con proteccion UTF-8 mediante Base64.
- 85/85 pruebas frontend.
- 4/4 pruebas de navegador.
- Validacion visual local aprobada.
- Commit: 97e44f5.
- Integrado en main.

### Mejora 2 - Selector de cuentas

- Menu permanece abierto al agregar una cuenta.
- Confirmacion visual de incorporacion.
- Actualizacion inmediata de cuentas autorizadas.
- Conservacion de la identidad activa.
- Cambio de identidad solo al seleccionar Cambiar.
- Correccion de la palabra Contrasena y otros textos.
- Limpieza de credenciales despues de cada intento.
- Cierre mediante clic exterior o Escape.
- Credenciales adicionales invalidas no cierran
  la sesion actual.
- Sesiones realmente vencidas siguen invalidandose.
- Backend: 55/55 pruebas aprobadas.
- Frontend: 85/85 pruebas aprobadas.
- Selector: 4/4 pruebas de navegador.
- Suscripciones: 4/4 pruebas de navegador.
- Total de validacion: 148/148.
- Validacion manual local satisfactoria.
- Commit: a15207d.
- Rama: fix/selector-cuentas-ux.

### Mejora 3 - Avatar predeterminado

- Imagen automatica para usuarios sin fotografia.
- Compatible con artistas y productores.
- Aplicable a usuarios nuevos y existentes.
- No exige fotografia durante el registro.
- No exige configurar manualmente el perfil.
- Conserva las fotografias personalizadas.
- Respeta los cambios de fotografia del usuario.
- Recurso SVG incluido en el frontend.
- Sustitucion del servicio externo DiceBear.
- Avatar consistente en perfiles, tarjetas y comentarios.
- Diseno oscuro con detalles dorados.
- Audifonos con arco, copas, almohadillas y cable.
- Sin almacenamiento adicional en PostgreSQL.
- Sin nuevas dependencias ni migraciones.

### Archivos de la mejora del avatar

- frontend/client/src/assets/default-profile-avatar.svg
- frontend/client/src/api/defaultProfileAvatar.test.mjs
- frontend/client/src/api/mappers.ts
- frontend/client/src/api/types.ts
- frontend/client/src/context/AppContext.tsx
- frontend/client/tests/accountSwitcher.browser.mjs
- frontend/client/package.json

### Validacion final del avatar

- Frontend: 90/90.
- Cinco nuevas pruebas especificas del avatar.
- Selector de cuentas: 4/4.
- Suscripciones: 4/4.
- Total de esta validacion: 98/98.
- Compilacion TypeScript y Vite aprobada.
- Diseno de audifonos aceptado por el usuario.

### Punto de continuidad

- Rama acumulativa: feat/avatar-predeterminado.
- Conserva las mejoras de contrataciones y selector.
- Main contiene el rediseno de contrataciones.
- Selector y avatar pendientes de integracion final.
- No se realizaron pagos reales.
- No se modificaron datos de produccion.
- No se requieren nuevas migraciones.
- No sumar las pruebas repetidas como pruebas nuevas.

### Pendientes generales

- Confirmar cierre DDPB-61 en Jira.
- Integracion final de las mejoras acumuladas.
- Actualizacion de Render y Vercel.
- Smoke test conjunto en produccion.
- Validacion comercial real con Transbank.
- Verificacion del limite de recuperacion entre procesos.
- Limpieza de ramas despues del despliegue.

Estado: mejoras acumuladas y validadas localmente.
Pendiente: despliegue conjunto en produccion.


---

## 28-11-2026 23:25 - MEJORA 4 - PORTADA PREDETERMINADA

### Problema identificado

- Los perfiles sin imagen de fondo mostraban
  una imagen rota en la parte superior.
- Se detecto durante la revision visual
  del avatar predeterminado.

### Solucion implementada

- Portada automatica para artistas y productores.
- Compatible con usuarios nuevos y existentes.
- No requiere subir imagen durante el registro.
- No requiere configurar manualmente el perfil.
- Conservacion de portadas personalizadas.
- Sustitucion automatica de portadas que no cargan.
- Recurso SVG local integrado en React.
- Componente reutilizable ProfileBanner.
- Sin dependencia de servicios externos para
  la portada predeterminada.
- Sin cambios en PostgreSQL.
- Sin nuevas dependencias ni migraciones.

### Diseno visual

- Fondo oscuro con degradados.
- Ondas musicales doradas.
- Audifonos como elemento principal.
- Identidad visual BeatsCloud.
- Integracion visual con el avatar predeterminado.
- Se mantienen los colores distintivos de cada rol.
- Diseno final conservado sin cambios adicionales.

### Archivos incorporados

- frontend/client/src/assets/default-profile-banner.svg
- frontend/client/src/components/ProfileBanner.tsx

### Archivos modificados

- frontend/client/src/api/mappers.ts
- frontend/client/src/context/AppContext.tsx
- frontend/client/src/components/ArtistProfilePage.tsx
- frontend/client/src/components/ProducerProfilePage.tsx
- frontend/client/src/api/defaultProfileAvatar.test.mjs
- frontend/client/tests/subscriptionPaymentsDDPB62.browser.mjs

### Validacion tecnica

- Frontend: 93/93 pruebas aprobadas.
- Tres nuevas pruebas especificas de portada.
- Selector de cuentas: 4/4.
- Suscripciones: 4/4.
- Total de esta ejecucion: 101/101.
- Compilacion TypeScript y Vite aprobada.
- Carga automatica de portada verificada.
- Prioridad de portadas personalizadas verificada.
- Recuperacion ante imagen rota verificada.
- Mejoras anteriores sin regresiones detectadas
  en las pruebas ejecutadas.

### Validacion visual

- Captura local del perfil de artista revisada.
- Avatar y portada cargan correctamente.
- Identidad visual consistente.
- Diseno final aceptado.

### Consolidacion de mejoras acumuladas

1. Rediseno de contrataciones recibidas.
   Commit: 97e44f5.

2. Selector de cuentas y estabilidad de sesion.
   Commit: a15207d.

3. Avatar automatico con audifonos.
   Commit: e14dca1.

4. Portada musical predeterminada.
   Rama: feat/portada-predeterminada.

### Punto de continuidad

- Historial anterior conservado.
- Rama acumulativa: feat/portada-predeterminada.
- Las cuatro mejoras quedan reunidas en esta rama.
- No sumar pruebas repetidas como pruebas nuevas.
- No se realizaron pagos reales.
- No se modificaron datos de produccion.

### Pendientes

- Integracion final en main.
- Despliegue conjunto en Render y Vercel.
- Smoke test final de produccion.
- Validacion visual en produccion.
- Limpieza de ramas despues de verificar despliegues.
- Validacion comercial real con Transbank.

Estado: implementado y validado localmente.
Pendiente: integracion y despliegue conjunto.


---

## 28-11-2026 23:44 - MEJORA 5 - PORTADAS AUTOMATICAS POR CATEGORIA Y CORS R2

### Incidente Cloudflare R2

- Error Failed to fetch durante subida de audio WAV.
- Bloqueo CORS identificado en consola.
- Origen local 127.0.0.1:3000 no autorizado.
- Se incorporo http://127.0.0.1:3000 a AllowedOrigins.
- Se conservaron todos los permisos anteriores.
- El usuario confirmo que la subida funciona.
- Sin cambios de credenciales ni acceso publico.
- Sin cambios en el codigo de subida.

### Portadas automaticas

- Instrumental: azul y disco.
- Loop: dorado y onda musical.
- Acapella: violeta y microfono.
- Drumkit: verde y bateria.
- Portadas SVG locales.
- Prioridad de imagenes personalizadas.
- Sustitucion de imagenes rotas.
- Actualizacion segun categoria.
- Vista previa en formulario de subida.
- Integracion en catalogo, perfiles, inicio,
  reproductor, carrito y detalle de canciones.
- Sin nuevas dependencias ni migraciones.

### Validacion

- Frontend React: 97/97.
- Selector de cuentas: 4/4.
- Suscripciones: 4/4.
- Portadas por categoria: 3/3.
- Total: 108/108 pruebas aprobadas.
- Compilacion TypeScript y Vite aprobada.
- Timeout inicial de prueba de navegador corregido.
- Compatibilidad de prueba con SVG Base64 y URL.
- No contabilizar pruebas repetidas como nuevas.

### Pendientes

- Revision visual manual.
- Commit y respaldo en GitHub.
- Integracion en main.
- Despliegue conjunto en Render y Vercel.

Rama: feat/portadas-track-categorias.
Base: b6ab9c1.


---

## 28-11-2026 23:54 - CIERRE VISUAL - MEJORA 5

- Usuario confirma funcionamiento visual.
- Cuatro portadas automaticas por categoria.
- Imagenes personalizadas conservadas.
- Fallback de imagenes rotas verificado.
- Vista previa automatica disponible.
- 97/97 pruebas frontend aprobadas.
- 4/4 pruebas selector de cuentas aprobadas.
- 4/4 pruebas suscripciones aprobadas.
- 3/3 pruebas de portadas aprobadas.
- Total de esta validacion: 108/108.
- Compilacion TypeScript y Vite aprobada.
- Correccion CORS de Cloudflare R2 documentada.
- Historial anterior conservado.
- Sin modificaciones adicionales al backend.
- Sin nuevas migraciones ni dependencias.

Estado: mejora implementada y validada localmente.

Pendiente: integracion final y despliegue
conjunto en Render y Vercel.


---

## 29-11-2026 - MEJORA 6 - LIMPIEZA SEGURA DEL PROYECTO

### Objetivo

- Eliminar codigo obsoleto y archivos innecesarios.
- Conservar funcionalidades, seguridad y recursos multimedia.
- Evitar cambios destructivos en datos y produccion.

### Auditoria

- Revision del repositorio GitHub y entorno local.
- Busqueda de referencias e importaciones.
- Verificacion de funciones y plantillas Django.
- Auditoria de 166 rutas registradas.
- Comparacion de pruebas mediante AST de Python.
- Revision de archivos temporales ignorados por Git.

### Frontend

Archivos eliminados:

- frontend/client/src/api/beats.service.ts
- frontend/client/src/api/client.ts
- frontend/client/src/api/tracks.service.ts
- frontend/client/src/components/HomePage.tsx
- frontend/client/src/components/Navbar.tsx
- frontend/client/src/utils/audioAnalyzer.ts

Se conservaron DiscoverPage, TopBar, Sidebar y
django.service.ts como componentes activos.

Se actualizo un comentario obsoleto en mappers.ts.

### Backend

Funciones eliminadas:

- views.login_view
- views.logout
- api_shim.ser_user
- api_shim._corsify
- api_shim.wrap_with_api

Constante obsoleta eliminada:

- ALLOWED_ORIGIN

Plantillas eliminadas:

- app/templates/recuperar_contrasena_success.html
- app/templates/registration/password_reset_form.html

Se conserva app/password_reset_form.html.

Las 166 rutas Django permanecen intactas.

### Consolidacion de pruebas

- Eliminado app/test_webpay_response_code.py.
- Conservado app/test_webpay_obs21_strict.py.
- Cinco pruebas con cuerpos identicos.
- Una prueba conservada con cobertura superior.
- Validacion adicional de response_code None conservada.
- Pruebas R2 similares conservadas por verificar
  endpoints diferentes.
- Sin perdida de escenarios de Webpay identificados.

### Incidentes durante la limpieza

- Variable D7_PLAYWRIGHT_DIR inicialmente ausente.
- Se reutilizo la instalacion existente de Playwright.
- Dos selectores antiguos en subscriptionReports.browser.mjs
  provocaban timeout durante el cambio de cuenta.
- Selectores actualizados a Menu de cuentas.
- Comprobaciones de cancelacion y aislamiento conservadas.
- Error WinError 5 al eliminar un directorio temporal.
- Se adapto la limpieza para eliminar archivos individuales.
- Error de indentacion en la auditoria mediante Django shell.
- Auditoria corregida con inicializacion directa de Django.

### Temporales

- 203 archivos temporales eliminados en la limpieza final.
- 0 archivos bloqueados.
- 2.02 MiB liberados.
- Directorios, respaldos y compilacion conservados.
- Los archivos de cache pueden regenerarse normalmente.

### Cloudflare R2

- Actualizado r2-cors.json.
- Cinco origenes registrados.
- Metodos GET y PUT conservados.
- Cabeceras y maxAgeSeconds conservados.
- Sin comodines.
- Sin cambios de credenciales.
- Sin aplicar cambios al bucket Cloudflare.
- Verificar politica activa antes de aplicar este archivo.

### Validacion integral definitiva

- Django: 926/926.
- React: 97/97.
- Selector de cuentas: 4/4.
- Suscripciones: 4/4.
- Portadas automaticas: 3/3.
- Retornos Webpay: 8/8.
- Reportes de incumplimiento: 8/8.
- Integracion DDPB62: 1/1.

TOTAL: 1051/1051 pruebas aprobadas.

- Sin fallos ni pruebas omitidas reportadas.
- Backend ejecutado en 447.527 segundos.
- Integracion DDPB62 ejecutada en 17.488 segundos.
- PostgreSQL local con base de pruebas independiente.
- Webpay simulado, sin cargos comerciales reales.
- Compilacion TypeScript y Vite aprobada.
- 1950 modulos procesados.
- Django system check sin problemas.
- Sin nuevas migraciones.
- Advertencia staticfiles ausente no bloqueante.
- Git diff check aprobado.

### Resultado

- 9 archivos versionados obsoletos eliminados.
- 5 funciones obsoletas eliminadas.
- 1 constante obsoleta eliminada.
- 14 archivos afectados antes de documentar.
- 1210 lineas eliminadas y 10 insertadas.
- Reduccion neta de 1200 lineas antes de documentar.
- Sin eliminacion de canciones ni imagenes.
- Sin cambios en dependencias.
- Cinco mejoras anteriores conservadas.

Estado: sexta mejora implementada y validada localmente.

Rama: feat/limpieza-proyecto.
Base: e8f1ccb.

Pendientes:

- Respaldo de la rama en GitHub.
- Integracion conjunta de mejoras en main.
- Despliegue final en Render y Vercel.
- Validacion funcional en produccion.


---

## 29-11-2026 - MEJORA 7 - SEGUNDA LIMPIEZA SEGURA

### Objetivo

- Eliminar recursos antiguos sin consumidores.
- Reducir importaciones y funciones obsoletas.
- Mantener las funcionalidades y seguridad existentes.
- Proteger archivos multimedia, datos y configuraciones.

### Auditoria

- Revision del commit ced6500 en GitHub.
- Comprobacion local de referencias.
- Analisis de 242 funciones Python.
- Analisis de 96 exportaciones frontend.
- Auditoria de 166 rutas Django.
- Comparacion estructural mediante AST.
- Comparacion SHA-256 de la compilacion frontend.

### Archivos eliminados

- app/static/app/css/login.css
- app/static/app/css/perfil_productor.css
- app/static/app/css/subir.css
- app/static/app/js/audioplayer.js
- app/templates/registration/password_reset_confirm.html
- app/templates/registration/password_reset_email.html
- app/templates/registration/recuperar_contrasena.html
- frontend/client/tailwind.config.js

Total: 8 archivos eliminados.

Las plantillas activas de recuperacion de cuentas
permanecen disponibles.

Se conserva Tailwind CSS 4 mediante Vite.
Los 15 archivos compilados permanecen identicos
byte a byte tras eliminar la configuracion antigua.

### Depuracion de importaciones Python

- views.py: de 94 a 59 importaciones.
- api_shim.py: de 54 a 53 importaciones.
- 31 importaciones repetidas eliminadas.
- 4 importaciones sin uso eliminadas.
- 1 importacion sombreada eliminada.
- Total: 36 importaciones Python eliminadas.
- 13 nombres conservados por precaucion.
- Funciones y clases conservadas durante esta etapa.

### Funciones obsoletas eliminadas

- api_shim._owned_track_or_404
- audioFullUrl
- audioPreviewUrl
- mapVentaToCartItem
- mapHistorialCompra

### Constantes e importaciones TypeScript

- Eliminada constante TIPO_USU.
- Conservado tipo TipoUsu.
- Eliminadas importaciones DVenta y DHistorialCompra
  exclusivamente en mappers.ts.
- Conservadas las interfaces DTO originales.

### Funcionalidades protegidas

- Reproduccion completa y previews.
- Descargas protegidas.
- Historial de compras confirmadas.
- Historial de ventas.
- Edicion y eliminacion segura de pistas.
- Licencias comerciales.
- Recuperacion de contrasenas.
- Selector de cuentas y suscripciones.
- Pagos Webpay y reportes de incumplimiento.
- Archivos multimedia y almacenamiento Cloudflare R2.

### Validacion integral

- Django: 926/926.
- React: 97/97.
- Selector de cuentas: 4/4.
- Suscripciones: 4/4.
- Portadas automaticas: 3/3.
- Retornos Webpay: 8/8.
- Reportes de incumplimiento: 8/8.
- Integracion DDPB62: 1/1.

TOTAL: 1051/1051 pruebas aprobadas.

- Suite Django: 359.136 segundos.
- Integracion DDPB62: 15.223 segundos.
- 17 comprobaciones de bloqueo PostgreSQL.
- Reportes independientes: HTTP 201 y 201.
- Reportes simultaneos duplicados: HTTP 201 y 409.
- Base de pruebas PostgreSQL independiente.
- Webpay simulado, sin cobros comerciales reales.
- 1950 modulos compilados mediante Vite.
- 15 archivos compilados identicos mediante SHA-256.
- Django system check sin problemas.
- Sin nuevas migraciones.
- Advertencia staticfiles ausente no bloqueante.
- Git diff check aprobado.

### Resultado de la septima mejora

- 8 archivos obsoletos eliminados.
- 5 funciones obsoletas eliminadas.
- 1 constante obsoleta eliminada.
- 38 importaciones eliminadas.
- 12 archivos afectados antes de documentar.
- 209 lineas eliminadas y 3 insertadas.
- Reduccion neta de 206 lineas.

### Balance acumulado de ambas limpiezas

- 17 archivos obsoletos eliminados.
- 10 funciones obsoletas eliminadas.
- 2 constantes obsoletas eliminadas.
- 38 importaciones eliminadas.
- 1419 lineas eliminadas antes de documentacion.
- 203 archivos temporales eliminados previamente.
- 166 rutas conservadas.
- Ninguna cancion ni imagen eliminada.
- Sin eliminacion de migraciones ni dependencias.

### Estado

Septima mejora implementada y validada localmente.

Rama: feat/limpieza-adicional.
Base: ced6500.

El proyecto conserva las seis mejoras anteriores.

Pendientes:

- Confirmar respaldo remoto de esta rama.
- Integracion conjunta en main.
- Despliegue definitivo en Render y Vercel.
- Validacion funcional en produccion.


---

## 29-11-2026 - CIERRE DE PRODUCCION - SIETE MEJORAS

### Mejoras completadas

1. Diseno de contrataciones recibidas.
2. Selector de cuentas.
3. Avatar predeterminado.
4. Banner predeterminado.
5. Portadas automaticas por categoria.
6. Primera limpieza segura del proyecto.
7. Segunda limpieza segura del proyecto.

### Integracion Git

- Integracion fast-forward en main.
- Commit funcional: 4b02523078946626853ccddcb3d5952f49441f85.
- Siete ramas locales eliminadas.
- Siete ramas remotas eliminadas.
- Historial completo de commits conservado.
- Repositorio local y remoto sincronizados.

### Incidente local resuelto

Durante la integracion, Git no pudo eliminar
el directorio app/static/app/js.

Se verifico que estaba vacio y no contenia
archivos versionados.

El directorio presentaba atributo ReadOnly.
Se retiro dicho atributo y se elimino
exclusivamente el directorio vacio.

Resultado: incidente resuelto sin modificaciones
del codigo ni eliminacion adicional de archivos.

### Despliegue Render

- Servicio: BeatsCloud.
- Backend: Django y Gunicorn.
- Commit: 4b02523.
- Estado: Deploy succeeded / Live.
- Duracion: 56.8 segundos.
- Fecha: 29-11-2026.
- Despliegue manual exitoso.
- Respuesta HTTP 200.

URL: https://beatscloud.onrender.com

### Despliegue Vercel

- Proyecto: beats-cloud.
- Frontend: React, TypeScript y Vite.
- Commit: 4b02523.
- Rama: main.
- Entorno: Production.
- Estado: Ready.
- Duracion: 16 segundos.
- Despliegue automatico exitoso.

URL: https://beats-cloud.vercel.app

### Validacion local

- Django: 926/926.
- React: 97/97.
- Pruebas de navegador: 27/27.
- Integracion DDPB62: 1/1.
- Total: 1051/1051.

### Smoke test de produccion

- Backend Django: HTTP 200.
- Frontend React: HTTP 200.
- Cotizacion protegida: HTTP 401.
- Historial protegido: HTTP 401.
- Comprobante protegido: HTTP 401.
- Contrataciones protegidas: HTTP 401.
- Proxy historial: HTTP 401.
- Proxy comprobante: HTTP 401.
- Proxy contrataciones: HTTP 401.

Resultado: 9/9 comprobaciones aprobadas.

Total acumulado de comprobaciones:
1060/1060 aprobadas.

### Validacion funcional

El usuario confirma el funcionamiento correcto
de la plataforma en produccion tras el despliegue.

No se detectaron regresiones durante
las comprobaciones realizadas.

### Recursos protegidos

- Canciones y archivos multimedia.
- Imagenes y portadas.
- PostgreSQL.
- Cloudflare R2.
- Migraciones.
- Dependencias necesarias.
- Configuraciones de produccion.

### Limitaciones

- No se realizaron pagos comerciales reales.
- La validacion automatizada de Webpay
  utiliza respuestas simuladas.
- Las comprobaciones no constituyen
  una garantia absoluta de ausencia de errores.

### Estado final

SIETE MEJORAS COMPLETADAS.

Integracion, limpieza de ramas, despliegue
y validacion de produccion completados.

No quedan incidencias identificadas pendientes
dentro del alcance de estas siete mejoras.

## 2026-11-30 - Responsabilidad del productor, multas y devoluciones

### Objetivo y alcance

- Historia de responsabilidad del productor por los beneficios de una suscripcion contratada. No se asigna un identificador Jira no confirmado.
- Rama: `feat/responsabilidad-productor`. Base: `534d0abb06ad6bdf0621c7bcbadf9878594b5002`.
- Flujo: reporte del artista, revision administrativa, descargo del productor, decision expresa de incumplimiento, registro de obligaciones y seguimiento privado.
- El incumplimiento no genera un cobro automatico. Una resolucion ordinaria de un reporte no equivale a una decision de incumplimiento sancionable.

### Implementacion por bloques

| Bloque | Resultado |
| --- | --- |
| 1 | Auditoria del estado inicial, PostgreSQL, SDK Webpay y creacion de rama. |
| 2-3 | Modelo SubscriptionBreachResolution, migracion 0039, restricciones e integridad; 73 pruebas aprobadas. |
| 4 | Descargos privados de productor, migracion 0040; 86 pruebas aprobadas tras ajustar la expectativa de cuenta cerrada a HTTP 401. |
| 5 | Decision administrativa explicita, migracion 0041; 96 pruebas aprobadas. |
| 6A | Aceptacion expresa y versionada del productor, migracion 0042; 108 pruebas aprobadas. |
| 6B | Politica incorporada a la cotizacion firmada y al contrato historico; 179 pruebas aprobadas. |
| 6C | Registro de multa y devolucion pendientes, sin ejecutar movimientos; 192 pruebas aprobadas. |
| 6D | Servicio de devolucion y conciliacion, validaciones de identidad, importe y estado; 207 pruebas aprobadas. |
| 6E | Revocacion de acceso tras devolucion confirmada, historial conservado; 261 pruebas aprobadas tras aislar consultas de base en pruebas unitarias de fechas. |
| 6F | Adaptador SDK restringido a TEST, con LIVE bloqueado; 271 pruebas aprobadas. |
| 6G | Administracion economica de solo lectura y operaciones individuales con confirmacion; 281 pruebas aprobadas. |
| 7A | Estado reembolsada, comprobantes y filtro del productor; 97 Node y 6 navegador aprobadas. |
| 7B | Interfaz de descargos y proteccion de identidad; 97 Node y 10 navegador aprobadas tras corregir orden de rutas del simulador (HTTP 201/409). |
| 7C | Interfaz de aceptacion comercial del productor; 97 Node y 15 navegador aprobadas. |
| 7D | Seguimiento economico privado paginado; 289 Django, 97 Node y 18 navegador aprobadas. |
| 7E | Condiciones visibles en checkout React y Django; 292 Django, 99 Node y 18 navegador aprobadas. |
| 7F | Aceptacion del artista vinculada al digest de la politica y evidencia historica en el pedido; 298 Django, 99 Node y 18 navegador aprobadas. |
| 8A | Checkout con politica valida y rechazo de politica incorrecta; 20 navegador aprobadas. |
| 8B | Suite integral del proyecto, integracion simulada y verificacion de integridad: 1214/1214 aprobadas. |

### Migraciones y APIs

- `0039_subscription_breach_resolution`: obligacion economica unica por reporte y pago; importes positivos y estados de confirmacion protegidos.
- `0040_subscription_report_defense`: descargo unico e inmutable por reporte en revision.
- `0041_subscription_breach_decision`: decision administrativa explicita y justificacion de revision del descargo.
- `0042_subscription_penalty_policy_acceptance`: aceptacion del productor con version, texto, digest, importe y fecha.
- `/api/subscription-defenses/`: lectura y envio de descargos de productor, con identidad y CSRF.
- `/api/subscription-penalty-policy/`: consulta y aceptacion de condiciones del productor; rechazo de versiones o digest incompatibles.
- `app/subscription_obligations_api.py`: seguimiento economico privado de solo lectura, con separacion por rol y paginacion.
- Cotizaciones y checkout: evidencia de politica aceptada por el productor y aceptacion explicita del artista; comprobacion de cotizacion firmada bajo bloqueo. No se agregan condiciones a compras anteriores.
- Historial y comprobantes: estado `refunded` tras confirmacion; conservacion de las condiciones originales y fechas de contratacion. No se reactiva una contratacion anterior al reembolsar la ultima.

### Seguridad y reglas economicas

- Revision por superusuario activo y sin conflicto de interes; no creacion arbitraria de sanciones desde el administrador.
- Multa derivada exclusivamente de la politica aceptada y verificable; importe de devolucion igual al pago original en el diseno implementado.
- Unica obligacion por transaccion; bloqueo transaccional y verificacion de identidad, monto y condiciones historicas.
- Procesamiento de devoluciones desactivado por defecto; adaptador restringido a TEST; LIVE bloqueado. No se reenvia una devolucion incierta: conciliacion de solo consulta.
- Los estados pendientes, en procesamiento o en revision no se presentan como dinero devuelto. Una devolucion confirmada retira la vigencia, manteniendo el historial.
- Sin tokens Webpay ni referencias internas de procesamiento en el seguimiento privado de usuarios.
- Proteccion contra cambios de cuenta, solicitudes repetidas, CSRF y acceso a registros ajenos.

### Evidencia integral (bloque 8B)

| Suite | Aprobadas |
| --- | ---: |
| Django/PostgreSQL temporal | 1071/1071 |
| Node | 99/99 |
| Cambio de cuentas | 4/4 |
| Contrataciones y responsabilidad | 20/20 |
| Portadas por categoria | 3/3 |
| Retorno Webpay | 8/8 |
| Reportes | 8/8 |
| Integracion DDPB-62 con proveedor simulado | 1/1 |
| Total | 1214/1214 |

- Backend: 821.804 segundos; integracion: 19.342 segundos; compilacion Vite: 5.91 segundos, 1956 modulos.
- `manage.py check`: sin incidencias. `makemigrations --check --dry-run`: sin cambios detectados.
- Bases PostgreSQL temporales eliminadas. Metodos economicos del proveedor bloqueados o simulados; sin pagos, multas ni devoluciones reales.
- Integridad de archivos conservada por el ejecutor de pruebas. Advertencia LF/CRLF de Git y ausencia de staticfiles en pruebas no impidieron la aprobacion.
- No se modifico la base habitual ni se realizo despliegue durante la validacion.

### Pendientes y limites de habilitacion

- No hay politica comercial definitiva habilitada: falta aprobar su texto, importe de multa, condiciones de devolucion y procedimiento de cobro. Los importes de pruebas son ficticios.
- El cobro efectivo de multas no esta implementado; su registro y seguimiento no acreditan recaudacion.
- Las devoluciones LIVE estan bloqueadas. Falta validacion con Transbank en ambiente de integracion real, evidencia suficiente del proveedor y aprobacion comercial antes de habilitar operaciones reales.
- No se ha definido plazo de descargos, procedimiento de notificacion o apelacion; la revision administrativa no acredita por si sola dichos procedimientos.
- El diseno usa devolucion integral y conciliacion conservadora; estas decisiones tecnicas no sustituyen la aprobacion de las condiciones comerciales.
- Falta integrar en main, aplicar migraciones mediante despliegue autorizado y realizar smoke tests de produccion. El cierre de desarrollo no equivale a habilitacion comercial.


---

## DDPB-60 - Cierre tecnico y validacion de produccion

Fecha: 2026-11-30.

### Integracion

- Rama: feat/responsabilidad-productor.
- Commit de implementacion: 6c6f1b94c638957d36683643e6821e2bbdf41db7.
- Integracion fast-forward en main.
- 54 archivos integrados.
- 3686 inserciones y 32 eliminaciones.
- Repositorio local y remoto sincronizados.

### Validacion integral

- Django y PostgreSQL: 1071/1071.
- Node: 99/99.
- Navegador, contrataciones y responsabilidad: 20/20.
- Cambio de cuentas: 4/4.
- Portadas de pistas: 3/3.
- Retorno Webpay: 8/8.
- Reportes de incumplimiento: 8/8.
- Integracion DDPB-62: 1/1.
- Total de pruebas locales: 1214/1214.
- Compilacion TypeScript y Vite aprobada.

### Produccion

- Render: Live, commit 6c6f1b9.
- Vercel: Ready, Production Current, commit 6c6f1b9.
- Migracion 0039: aplicada correctamente.
- Migracion 0040: aplicada correctamente.
- Migracion 0041: aplicada correctamente.
- Migracion 0042: aplicada correctamente.
- Smoke test: 17/17 comprobaciones aprobadas.
- Endpoints privados protegidos mediante autenticacion.
- Validacion funcional manual confirmada por el usuario.
- Total de pruebas y comprobaciones automatizadas: 1231.
- Sin operaciones economicas reales.

### Estado funcional

- Reportes y descargos privados.
- Resolucion administrativa de incumplimientos.
- Registro de obligaciones economicas.
- Aceptacion contractual del productor y del artista.
- Seguimiento privado de multas y devoluciones.
- Prevencion de operaciones duplicadas.
- Revocacion de beneficios ante devolucion confirmada.
- Servicio de devoluciones validado con proveedor simulado.

### Pendientes comerciales

- Definir y aprobar las condiciones comerciales definitivas.
- Definir importe y mecanismo autorizado de cobro de multas.
- Validar devoluciones comerciales con Webpay.
- Mantener deshabilitadas las operaciones LIVE hasta su aprobacion.
- No considerar una multa registrada como efectivamente cobrada.

Estado: implementacion tecnica integrada, desplegada y validada.
Habilitacion economica comercial pendiente.

## 2026-11-30 - DDPB-60: operaciones comerciales seguras

### Implementacion

- Auditoria tecnica y comercial.
- Rama feat/ddpb60-operaciones-comerciales.
- Separacion estricta de Webpay TEST y LIVE.
- Identificacion persistente del entorno y comercio.
- Proteccion del origen historico de las transacciones.
- Politicas comerciales versionadas e inmutables.
- Aceptacion contractual explicita.
- Modelo independiente de pagos de penalizaciones.
- Inicio, confirmacion y recuperacion de multas.
- Prevencion de operaciones duplicadas.
- Devoluciones TEST y LIVE mediante servicios separados.
- Confirmacion administrativa explicita para devoluciones.
- Conciliacion y comprobantes internos verificables.
- API privadas con autenticacion y aislamiento de cuentas.
- Interfaz React para penalizaciones y comprobantes.
- Validacion del importe y entorno aceptados.
- Proteccion del historial financiero en PostgreSQL.
- Pruebas de concurrencia con conexiones independientes.
- Operaciones comerciales deshabilitadas por defecto.

### Migraciones

- 0043: origen de pagos Webpay.
- 0044: restricciones de origen.
- 0045: inmutabilidad del origen.
- 0046: registro global de versiones comerciales.
- 0047: pagos independientes de penalizaciones.
- 0048: inmutabilidad de intentos de pago.
- 0049: proteccion del historial comercial.

Las siete migraciones fueron aplicadas correctamente
en PostgreSQL de produccion, segun los logs de Render.

### Evidencia de pruebas

| Validacion | Aprobadas | Fallidas |
| --- | ---: | ---: |
| Django | 1278 | 0 |
| JavaScript | 117 | 0 |
| Navegador | 48 | 0 |
| Comprobaciones HTTP de produccion | 21 | 0 |
| Total | 1464 | 0 |

- Suite Django ejecutada en PostgreSQL temporal.
- Proveedores externos simulados durante las pruebas.
- Compilacion TypeScript y Vite aprobada.
- Diez rutas privadas verificadas en backend y frontend.
- Respuestas HTTP 401 correctas sin autenticacion.
- Frontend principal disponible con HTTP 200.
- Sin cobros ni devoluciones reales durante las pruebas.

### Integracion y despliegue

- Commit base: 85c307374c3c9afbf1f4e10fbdbd1f05860d768d.
- Commit de implementacion: 24fd1515c6776d2a0d65aeebddd50eb0f42be71e.
- 65 archivos modificados.
- 4667 inserciones y 31 eliminaciones.
- Integracion fast-forward en main.
- Publicacion en GitHub completada.
- Render: Deploy succeeded / Live.
- Vercel: Ready / Production.
- Backend: https://beatscloud.onrender.com
- Frontend: https://beats-cloud.vercel.app
- Migraciones 0043 a 0049 confirmadas en produccion.

### Pendiente comercial

- Autorizacion de Transbank para el uso comercial previsto.
- Definicion y aprobacion de la politica comercial definitiva.
- Credenciales y configuracion Webpay LIVE autorizadas.
- Validacion controlada del cobro efectivo de penalizaciones.
- Validacion controlada de devoluciones reales.
- Conciliacion de operaciones reales y evidencia financiera.
- Procedimiento para operaciones fuera de los plazos
  admitidos por el proveedor.

Estado: implementacion tecnica desplegada y validada
mediante simulaciones y comprobaciones de produccion.
Activacion y validacion comercial real pendientes.

<!-- DDPB-90-20261201-8B-BEGIN -->
## 2026-12-01 — DDPB-90: métodos de pago (integración PayPal)

**Estado de este corte:** desarrollo e integración local aprobados mediante pruebas; pendiente integración Git, despliegue y habilitación comercial. Rama `feat/ddpb90-metodos-pago`, commit base `fa76876`.

### Alcance y decisiones técnicas

- Se incorpora una arquitectura multiproveedor con `PaymentOrder` y `PaymentAttempt`, distinguiendo proveedor, entorno TEST/LIVE, moneda, referencias y estados persistentes. La orden contiene los términos originales de la compra o suscripción; los montos son calculados y verificados por el servidor.
- PayPal se integra de manera separada de Webpay, que conserva su flujo y contratos previos. Mercado Pago y criptomonedas no se acreditan como integraciones operativas por este registro.
- El flujo Sandbox de PayPal fue comprobado con una orden de prueba aislada de USD 1, aprobación y captura, sin dinero real ni entrega comercial. Se separó la finalización TEST de las compras comerciales LIVE.
- Se adoptó conversión CLP/USD con tasa configurada en servidor, cotización firmada de 300 segundos, redondeo a centavos y persistencia de la tasa aceptada. No se presenta esa tasa como cotización bancaria en tiempo real.
- Se añadieron reservas transaccionales previas a las solicitudes externas, restricciones de propiedad e idempotencia, bloqueo de operaciones cruzadas con Webpay, verificación de importe, moneda, comerciante, orden y captura, y recuperación de resultados inciertos sin repetir automáticamente el cargo.

### Backend y persistencia (bloques 5, 6B, 6C, 6D y 6E)

- Cliente Sandbox, cotización, creación, confirmación y recuperación; rutas protegidas y finalización TEST sin otorgar compras, licencias ni suscripciones reales.
- Historiales comerciales de compra y venta vinculados al intento de pago; licencias PayPal verificables mediante HMAC en servidor, con origen diferenciado de Webpay y protección de evidencia inmutable.
- Entrega comercial transaccional de carrito: comprobación de captura LIVE, registro de compras/ventas, emisión de licencias y retiro de elementos del carrito. Pruebas de concurrencia, reintentos y rollback.
- Suscripciones: conservación de condiciones originales, persistencia de contrato, activación única, vencimiento calendario, comprobantes privados y reconocimiento de devoluciones confirmadas sin invalidar renovaciones posteriores.
- Reportes de incumplimiento y descargos multiproveedor, decisión administrativa, obligaciones económicas y evidencia original de la política aceptada.
- Devoluciones PayPal: reserva, procesamiento, adaptador LIVE, consulta de evidencia, conciliación de solo lectura y actualización de vigencia tras devolución confirmada.
- Multas PayPal: reserva, cotización, aceptación persistente, orden, captura, adaptador LIVE, comprobantes, consulta privada de estado y conciliación. Acciones limitadas al productor responsable; devoluciones limitadas a superadministración.
- Configuración LIVE independiente de Sandbox; credenciales y callbacks HTTPS separados, indicadores deshabilitados por defecto. Cliente comercial con validación de referencias, comerciante, importes y aprobación. Orquestador persiste el intento antes de operar y confirma antes de la entrega.
- API comercial LIVE separada de Sandbox: disponibilidad, reserva, estado, cancelación sin inicio, cotización, inicio, confirmación/entrega y recuperación. API económica: operaciones de multas y devoluciones, más consulta de estado de multa; autenticación, control de roles, CSRF y validación de datos. Historiales privados disponibles para lectura aunque los pagos estén deshabilitados.

### Migraciones incorporadas

| Migración | Finalidad |
| --- | --- |
| 0050–0052 | Órdenes, intentos multiproveedor y evidencia de captura PayPal |
| 0053–0055 | Finalización Sandbox, integridad TEST e inmutabilidad de evidencia |
| 0056–0059 | Historial comercial, licencias, entrega de carrito y tasa CLP/USD |
| 0060–0062 | Persistencia contractual, activación y origen multiproveedor de reportes |
| 0063–0065 | Obligaciones, reserva y ejecución de devoluciones |
| 0066–0069 | Reserva, intención de pago, orden y captura de multas |

Las 20 migraciones (0050 a 0069) se aplicaron en bases temporales de pruebas PostgreSQL. `makemigrations --check --dry-run` no detectó cambios pendientes. No se aplicaron a la base principal en estos bloques.

### Frontend React (bloques 7A y 7B)

- 7A.1: consulta de disponibilidad LIVE de solo lectura, con cierre seguro ante errores, respuestas inválidas, Sandbox o ausencia de autorización.
- 7A.2 y 7A.2.1: aviso visual en carrito y confirmación de suscripción, conservando Webpay. Corrección de transporte Unicode PowerShell/Python; compilación TypeScript y Vite aprobadas.
- 7A.3: reserva, cotización USD, aceptación explícita, redirección validada, referencia local de orden por cuenta, confirmación manual y recuperación. Vinculación de cuenta activa y bloqueo de nuevos intentos ante estado incierto.
- 7B.1: historial de suscripciones PayPal para comprador, comprobantes de suscripción, estados económicos en perfiles y comprobantes de multas/devoluciones según rol; separación de Webpay y validación de identidad, moneda, estado e importe. Los comprobantes internos no certifican liquidación bancaria ni sustituyen documentos tributarios.
- 7B.2: gestión de multas en perfil del productor, estado persistido en servidor, cotización y aceptación, inicio y confirmación explícitos, conciliación y comprobantes. No depende del almacenamiento del navegador para recuperar la multa.

### Validación final (8A y 8B)

| Suite / control | Resultado |
| --- | --- |
| Django (app y beatcloud) | 1688/1688, 0 fallos; 773.483 s |
| Node / React | 166/166, 0 fallos |
| Navegador Microsoft Edge / Playwright | 16/16, 0 fallos |
| Total de pruebas de las suites finales | **1870/1870** |
| TypeScript (`npm run lint`) | Aprobado |
| Vite (`npm run build`) | Aprobado; 1968 módulos |
| Django system check | 0 incidencias |
| Inventario de cambios antes de documentación | 126 archivos |
| Configuración local | 26 campos PayPal, 13 indicadores en false |

- 8A: PostgreSQL local, base temporal `test_ddpb90_8a_ff34cb685fea`, HTTP externo bloqueado, credenciales simuladas, eliminación de la base temporal. Regresiones Webpay, seguridad, concurrencia, contratos y licencias incluidas en la suite integral. Los mensajes de rechazo y errores simulados no provocaron fallos de prueba.
- 8B: retorno Webpay 8/8 (aprobado con carrito vacío y retiro selectivo, rechazo, cancelación, abandono, revisión, URL manipulada y comprobante ajeno); cambio de cuenta 4/4; PayPal 4/4 (deshabilitado, rechazo Sandbox, cotización/cancelación y recuperación). Navegador real con API simulada, sin base de datos ni pagos. No se ejecutó el inicio/captura PayPal real en el navegador.
- Los 126 archivos y `.env` conservaron su contenido durante 8A y 8B; `.env` permanece ignorado por Git. No se registran valores de credenciales, tokens o secretos en esta documentación.
- Evidencia: salidas locales de los bloques y scripts `DDPB90-8A-Pruebas-Integrales.ps1` y `DDPB90-8B-Navegador-Aislado.ps1`. Los resultados anteriores son los informados en las ejecuciones del usuario; no se suman las pruebas parciales para evitar duplicidades.

### Pendientes y límites de la validación

- Revisar y registrar los cambios en Git, integrar a `main`, respaldar la base antes de migraciones de producción y comprobar despliegues Render/Vercel con PayPal deshabilitado.
- No existe evidencia de una compra LIVE real, devolución LIVE real, multa LIVE real, liquidación bancaria ni pago a productores por PayPal. Las operaciones LIVE aprobadas en pruebas usan respuestas simuladas. La prueba Sandbox no demuestra operación comercial real.
- Mantener los indicadores en false hasta configurar y validar credenciales comerciales, cuenta receptora, tasa, callbacks, tratamiento de estados inciertos y procedimiento operativo de conciliación. Los intentos sin referencia de proveedor pueden requerir intervención manual. No repetir un cargo incierto.
- El historial PayPal de suscripciones recibidas por el productor y una interfaz administrativa dedicada a devoluciones PayPal no se certifican en este corte; existen servicios y rutas privadas para devoluciones. Revisar la exposición de compras, ventas y licencias PayPal en las consultas comunes y la vigencia efectiva de membresías antes de habilitar LIVE.
- No se acredita integración activa de otros proveedores ni una auditoría de seguridad externa. El estado de cierre Jira debe reflejar estos límites y los criterios de aceptación reales de DDPB-90.

**Resultado del corte:** integración local validada, PayPal LIVE deshabilitado, sin cobros reales, sin migraciones a la base principal, sin commit ni push al finalizar 8B.
<!-- DDPB-90-20261201-8B-END -->

## 2026-12-02 — DDPB-90: integración multiproveedor TEST, reportes y devoluciones académicas

<!-- DDPB90-20261202-10J8G3B7C-CIERRE-LOCAL -->

**Estado:** validación funcional y visual local completada; integración remota, despliegue público y cierre Jira pendientes. Base de trabajo local: `main`, commit `51116a5`. Los cambios de esta etapa todavía no se han publicado al registrar esta entrada.

### Alcance y decisiones
- BeatsCloud es una plataforma académica de demostración. Webpay Plus TEST y PayPal Sandbox se mantienen como alternativas para compras de beats y membresías. No se habilita PayPal LIVE ni se realizan operaciones con dinero real.
- Se conserva la infraestructura existente y se separan expresamente las evidencias TEST de las obligaciones comerciales.
- Se unifican biblioteca, historial de membresías y seguimiento de devoluciones. Se sincroniza la navegación privada de Membresías VIP y se valida el retorno Webpay con la referencia exacta de la operación y su comprobante privado.
- Los reportes PayPal TEST se vinculan a la contratación original verificada. El artista presenta el reporte; el administrador inicia revisión; el productor registra descargo; el administrador resuelve con decisión explícita. No se generan obligaciones comerciales por reportes académicos.
- Las solicitudes y confirmaciones de devolución simulada son registros independientes, protegidos frente a duplicados y modificaciones posteriores. El importe se obtiene del servidor. La confirmación es interna: no representa una devolución de PayPal ni un abono bancario.
- Una solicitud pendiente conserva la vigencia. Una confirmación revoca los beneficios de la orden exacta, sin alterar importes, fechas originales ni historial; las demás contrataciones y renovaciones posteriores quedan preservadas.
- Se incorporan consultas privadas de seguimiento para artista y productor, paginación y separación TEST/LIVE.
- La presentación diferencia estados vigente, vencida y revocada, conserva los datos originales del contrato, muestra contadores separados, corrige colores de historial y separa la sección académica del productor. La pantalla administrativa informa correctamente el efecto de la confirmación sobre la vigencia.

### Migraciones nuevas
- `0070_academic_subscription_report_origin.py`: origen de reportes PayPal TEST mediante validación independiente en PostgreSQL; reglas comerciales conservadas.
- `0071_academic_subscription_refund_request.py`: solicitud académica de devolución, integridad e inmutabilidad.
- `0072_academic_subscription_refund_confirmation.py`: confirmación académica independiente, vinculada a la solicitud.
- Las tres migraciones se comprobaron en bases temporales; no se aplicaron a la base principal durante estas pruebas.

### Evidencia automatizada (ejecuciones, no casos únicos acumulados)
| Bloque | Evidencia |
| --- | --- |
| 10J.8G.2A | 1783 Django + 187 frontend + 24 adicionales: 1994 ejecuciones aprobadas. |
| 10J.8G.3B.2C | 124 pruebas focalizadas aprobadas; migración 0070 validada. |
| 10J.8G.3B.3 | 7 pruebas de moderación aprobadas. |
| 10J.8G.3B.4A | 6 pruebas de solicitudes aprobadas; migración 0071 validada. |
| 10J.8G.3B.4B | 34 pruebas de confirmación y administración aprobadas; migración 0072 validada. |
| 10J.8G.3B.4C | 67 pruebas de revocación y regresión aprobadas. |
| 10J.8G.3B.4D | 15 Django + 20 JavaScript aprobadas; build 4,31 s. |
| 10J.8G.3B.5 | 1822 Django (766,110 s) + 187 frontend + 28 adicionales = 2037 ejecuciones aprobadas; build 3,10 s. |
| 10J.8G.3B.7B | 82 Django + 38 JavaScript = 120 ejecuciones aprobadas después de las correcciones; build 3,29 s. |
| 10J.8G.3B.7C | Build 2,83 s; entorno HTTP local y datos sintéticos de presentación verificados. |

La cobertura adicional puede solaparse con las suites generales. La regresión integral 3B.5 precede a los ajustes de presentación 3B.7B, comprobados después mediante regresión focalizada y navegador. Se aprobaron las comprobaciones Django y de consistencia de migraciones. Las pruebas negativas simuladas y las advertencias de staticfiles no impidieron la aprobación.

### Evidencia funcional en navegador
- Cuatro operaciones TEST autorizadas o completadas en sesiones de integración anteriores: compra de beat y contratación de membresía con Webpay TEST, y compra de beat y contratación con PayPal Sandbox. Se observaron las confirmaciones y los registros unificados; no constituyen operaciones comerciales.
- 10J.8G.3B.6B: nueve etapas funcionales comprobadas con contrataciones sintéticas en PostgreSQL temporal: reporte, revisión, descargo, resolución, solicitud, confirmación, pérdida de vigencia PayPal, conservación de Webpay y seguimiento en ambos perfiles. Devolución interna de ejemplo: 5000 CLP / 5,00 USD ficticios.
- 10J.8G.3B.7C: siete correcciones visuales comprobadas. Contadores finales de ejemplo: 1 vigente, 0 vencidas, 1 revocada y 2 planes contratados. Webpay permanece vigente; PayPal TEST revocado; historial, reporte y descargo conservados. Texto administrativo de confirmación revisado sin volver a ejecutar la devolución.
- Para las pruebas de reportes y presentación se usó exclusivamente HTTP de loopback (127.0.0.1, frontend 3000 y Django 8000), con adaptación de configuración en memoria, CSRF activo, datos sintéticos, sin credenciales reales, R2 deshabilitado y HTTP externo bloqueado en backend. No se cambió la configuración TLS del despliegue. Las pruebas locales HTTPS anteriores encontraron un certificado autofirmado no confiable; la instalación de confianza temporal fue cancelada por Windows.

### Pendientes antes del cierre definitivo
- Revisar el conjunto de cambios local y excluir secretos, medios, bases, archivos de entorno y artefactos temporales del commit.
- Guardar e integrar los cambios aprobados en GitHub; preparar respaldo y comprobar la configuración TEST antes de aplicar las migraciones en Render.
- Verificar los despliegues existentes Render/Vercel con HTTPS y ambos proveedores de prueba, sin habilitar LIVE. Comprobar también los comprobantes, reproducción y descarga de beats en las rutas que corresponda, si no se cuenta con evidencia previa suficiente.
- Registrar la evidencia del despliegue público y actualizar DDPB-90 en Jira únicamente después de la validación correspondiente.


## 2026-12-02 - DDPB-90: CIERRE TECNICO Y FUNCIONAL DEFINITIVO

<!-- DDPB90-20261202-CIERRE-DEFINITIVO -->

### Alcance

- Plataforma academica Capstone BeatsCloud.
- Webpay Plus TEST y PayPal Sandbox disponibles simultaneamente.
- Compras de beats y contrataciones VIP con ambos proveedores.
- PayPal LIVE permanece deshabilitado.
- Sin cobros reales ni liquidaciones comerciales.
- Se conserva la infraestructura existente.

### Implementacion y mejoras finales

- Integracion de compras y membresias PayPal con los flujos existentes.
- Comprobantes privados disponibles desde biblioteca y detalle.
- Diseno unificado de comprobantes Webpay y PayPal.
- Identificacion explicita del proveedor y ambiente original.
- Conservacion de referencias, importes, fechas y firmas.
- Los comprobantes TEST no acreditan validez comercial.
- Registros historicos de ambiente desconocido no se reclasifican.
- Historial unificado de membresias y contrataciones.
- Navegacion VIP sincronizada con la URL.
- Retorno automatico PayPal hacia biblioteca o membresias.
- Confirmacion de pago vinculada a cuenta, orden e intento.
- Proteccion contra capturas y compras duplicadas.
- Consulta privada de pagos pendientes Webpay.
- Cancelacion segura de pedidos PayPal.
- Confirmacion de cancelacion descartable mediante Cerrar.
- Recuperacion del pedido PayPal pendiente anterior al despliegue.
- Ocultamiento del panel Webpay cuando no existen pagos pendientes.
- Conservacion del carrito al cancelar.
- Eliminacion de contadores visibles de cotizaciones.
- Conservacion de vencimiento interno de cotizaciones.
- Actualizacion USD sobre la misma reserva verificable.
- Nueva aceptacion explicita del importe actualizado.
- Conservacion de bloqueos ante estados inciertos.
- Validacion de duracion y vencimiento de membresias.
- Renovacion manual sin cargos automaticos.
- Eliminacion del banner superior DEMO.
- Eliminacion de la etiqueta EN VIVO de inicio.
- Conservacion de avisos TEST en las pantallas de pago.

### Reportes y devoluciones

- Reporte de incumplimiento por parte del artista.
- Revision administrativa.
- Descargo del productor.
- Resolucion administrativa.
- Solicitud y confirmacion de devolucion academica.
- Revocacion exclusiva de beneficios de la orden afectada.
- Conservacion de otras membresias y compras.
- Historial y condiciones originales preservados.
- La devolucion academica PayPal no representa un abono bancario.

### Migraciones

Se integraron las migraciones academicas 0070, 0071 y 0072
documentadas en la entrada anterior.

Se preparo un respaldo PostgreSQL de Render antes de la
actualizacion correspondiente.

Los ajustes finales de comprobantes, cancelacion y cotizaciones
no requirieron nuevas migraciones.

La comprobacion final makemigrations no detecto cambios pendientes.

### Integracion Git

| Commit | Cambio |
| --- | --- |
| 51116a5 | Unificacion de compras y membresias PayPal TEST |
| b440c9b | Reportes y devoluciones academicas multiproveedor |
| cb6855f | Comprobantes academicos en biblioteca y detalle |
| 914706e | Checkout, comprobantes y retorno automatico |
| c4711d8 | Cancelacion segura PayPal y confirmacion descartable |
| b5083f6 | Cotizaciones sin contador y actualizacion segura |
| 8222723 | Identificacion Webpay TEST en comprobantes e historial |

Commit funcional final:
8222723d2e54ca248d25f0e72de5242d8914e549

### Despliegue publico

- Backend: https://beatscloud.onrender.com
- Frontend: https://beats-cloud.vercel.app
- Render: Deploy succeeded / Live.
- Vercel: Ready / Production / Current.
- Ambos servicios utilizan el commit funcional 8222723.
- Render: despliegue completado en 59,4 segundos.
- Vercel: compilacion completada en 16 segundos.
- Evidencia visual del 02-12-2026.

### Validaciones funcionales en navegador

- Compra de beats mediante Webpay TEST.
- Compra de beats mediante PayPal Sandbox.
- Contratacion VIP mediante ambos proveedores.
- Retorno a biblioteca y seccion de membresias.
- Reproduccion de audio adquirido mas alla del preview.
- Disponibilidad de opciones de descarga y comprobantes.
- Historial unificado de membresias.
- Flujo de reportes y devoluciones validado previamente.
- Cancelacion Webpay y PayPal confirmada por el usuario.
- Recuperacion de una orden PayPal anteriormente pendiente.
- Eliminacion visual del contador confirmada por el usuario.
- Identificacion Webpay Plus TEST en compras y membresias.
- Conservacion de referencias e importes historicos.
- Conservacion de seis pistas compradas en la ultima evidencia.

### Evidencia de membresias

Webpay TEST:
- Plan: produccion musical de alto nivel.
- Importe ficticio: 20000 CLP.
- Duracion: un mes.
- Inicio: 02-12-2026.
- Vencimiento original: 02-01-2027.
- Comprobante e historial verificados visualmente.

PayPal Sandbox:
- Plan: Produccion musical vip.
- Importe ficticio: 43000 CLP / 43 USD.
- Duracion: tres meses.
- Inicio: 02-12-2026.
- Vencimiento original: 02-03-2027.
- Comprobante e historial verificados visualmente.

### Regresion integral final

| Suite | Ejecutadas | Aprobadas | Fallos |
| --- | ---: | ---: | ---: |
| Django app y beatcloud | 1837 | 1837 | 0 |
| Frontend npm test | 251 | 251 | 0 |
| Node adicionales | 28 | 28 | 0 |
| TOTAL | 2116 | 2116 | 0 |

- Django: 682,345 segundos.
- TypeScript y Vite: compilacion aprobada.
- Build final: 4,05 segundos.
- Modulos transformados: 1987.
- Django system check: cero incidencias.
- Migraciones pendientes: ninguna.
- Pruebas de concurrencia PostgreSQL aprobadas.
- Pruebas de aislamiento entre cuentas aprobadas.
- Pruebas de cancelacion y recuperacion aprobadas.
- Pruebas de integridad de comprobantes aprobadas.
- Pruebas de vencimiento y renovacion manual aprobadas.
- PostgreSQL local con bases y rol temporales exclusivos.
- HTTP externo bloqueado desde Python.
- Credenciales y respuestas de proveedores simuladas.
- Bases y rol temporales eliminados correctamente.
- Repositorio original y archivo .env preservados.
- Sin pagos reales, commit, push ni despliegue durante la regresion.

Las pruebas parciales anteriores no se suman al total final
para evitar duplicidades.

### Incidentes resueltos

- Ancla Unicode del parche de cancelacion incompatible con
  PowerShell 5.1: corregida mediante transporte UTF-8.
- Orden PayPal pendiente tras cancelacion: resuelta.
- Asociacion y presentacion de comprobantes: corregidas.
- Contadores innecesarios: eliminados.
- Identificacion comercial incorrecta en comprobantes TEST:
  corregida sin modificar firmas ni transacciones.
- Archivo MP3 invalido: rechazo de carga comprobado;
  no se considero necesario alterar la validacion de audio.

### Advertencias no bloqueantes

- Finales de linea LF/CRLF de Windows.
- Directorio staticfiles ausente en entorno temporal.
- Chunk principal Vite: 500,99 kB; gzip: 141,38 kB.
- El limite de advertencia Vite permanece en 500 kB.
- Optimizacion mediante division de codigo: mejora futura.

### Limites de la validacion

- No se acredita funcionamiento comercial LIVE.
- No se realizaron pagos ni devoluciones reales.
- No se acredita una auditoria externa de seguridad.
- La regresion final no incluye una nueva suite Playwright.
- Las validaciones manuales corresponden a sesiones anteriores
  y a las capturas del despliegue final.
- La descarga efectiva de cada archivo no se certifica
  individualmente en este corte.
- La vigencia real futura se verifica mediante pruebas
  automatizadas, sin alterar fechas de contratos existentes.

### Resultado del cierre

Implementacion academica multiproveedor completada.
Regresion integral final: 2116/2116 aprobadas.
Despliegue publico y comprobantes TEST verificados.

DDPB-90 queda tecnicamente aprobado para cierre Jira
dentro del alcance academico acordado.

<!-- DDPB90-20261202-CIERRE-DEFINITIVO-END -->

## 2026-12-02 - OPTIMIZACION DEL JAVASCRIPT INICIAL

<!-- BEATSCLOUD-20261202-OPTIMIZACION-JS -->

### Objetivo

Reducir el peso del JavaScript necesario para iniciar
BeatsCloud y eliminar la advertencia de Vite por chunks
superiores a 500 kB, sin aumentar artificialmente el limite.

### Implementacion

Carga diferida mediante React.lazy y Suspense:

- TrackDetailModal.
- UploadTrackModal.
- AuthModal.
- AccountDeletionModal.
- AccountActivationPage.
- PasswordResetPage.

Se conservan el reproductor global, la navegacion,
los retornos de pagos y las protecciones existentes.

### Archivos modificados

- frontend/client/package.json
- frontend/client/src/App.tsx
- frontend/client/src/main.tsx
- frontend/client/tests/lazyLoading.test.mjs

Sin nuevas dependencias ni modificaciones del backend.

### Resultados de medicion

| Indicador | Antes kB | Despues kB | Reduccion |
| --- | ---: | ---: | ---: |
| JavaScript principal | 500,989 | 415,008 | 17,16% |
| Principal gzip | 141,163 | 121,031 | 14,26% |
| JavaScript de inicio | 510,271 | 424,290 | 16,85% |
| Inicio gzip | 144,094 | 123,960 | 13,97% |
| JavaScript total | 711,385 | 715,263 | -0,55% |
| JavaScript total gzip | 201,752 | 211,955 | -5,06% |

La cantidad total de archivos JavaScript aumento de 13 a 27.
Los archivos necesarios para el inicio permanecen en tres.

La optimizacion reduce la carga inicial, aunque aumenta
ligeramente el volumen total de los archivos generados.

No se midieron tiempos reales de carga ni Core Web Vitals.

### Pruebas automatizadas

- Frontend npm: 254/254.
- Node adicionales: 28/28.
- Total: 282/282 aprobadas.
- TypeScript aprobado.
- Vite aprobado.
- Limite original de 500 kB conservado.
- Compilacion local sin advertencia de chunks grandes.
- Seis componentes fuera del grafo inicial.

### Incidentes corregidos

- Argumento manifest no transmitido correctamente por npm.
- Generacion directa del manifiesto mediante Vite.
- Prueba textual incompatible con finales CRLF de Windows.
- Normalizacion de saltos de linea sin alterar el JSX.
- API local inicialmente no disponible por servidores detenidos.

### Validacion integrada local

- Copia temporal independiente del repositorio.
- PostgreSQL temporal con dos cuentas sinteticas y un beat.
- HTTP loopback y CSRF activo.
- R2 deshabilitado.
- PayPal deshabilitado durante la prueba.
- HTTP externo bloqueado en backend.
- Sin credenciales reales ni ordenes de pago.
- Carga inicial de tres archivos JavaScript comprobada.
- Descarga diferida observada en cinco componentes.
- AccountDeletionModal separado en la compilacion.
- Pantallas de activacion y recuperacion comprobadas.
- Formularios destructivos bloqueados o no enviados.
- Base y rol PostgreSQL temporales eliminados.
- Archivo .env y datos originales preservados.

### Integracion y despliegue

Commit base: e999ad3.

Commit de optimizacion:
6ffcc3ed1597f575858434ac56921198e51463e4

- Cuatro archivos integrados mediante fast-forward.
- 89 inserciones y 27 eliminaciones.
- Main local y remoto sincronizados.
- Vercel Ready / Latest / Production / Current.
- Despliegue completado en 20 segundos.
- Funcionamiento publico confirmado por el usuario.
- Validacion final de apertura y cierre de interfaces realizada.
- Sin modificaciones ni despliegue manual necesario en Render.

La ausencia de advertencia de tamano se comprobo en local.
El detalle de Build Logs de Vercel no se adjunto expandido.

### Estado final

Optimizacion JavaScript completada.
DDPB-90 permanece cerrada.

Las 1837 pruebas Django del cierre anterior no se repitieron
porque esta mejora afecta exclusivamente al frontend.

### Mejoras futuras

- Integracion de Mercado Pago como tercer proveedor.
- Medicion de rendimiento real y Core Web Vitals.

Mercado Pago no esta habilitado en esta version.
Webpay Plus TEST y PayPal Sandbox permanecen disponibles.
PayPal LIVE permanece deshabilitado.

<!-- BEATSCLOUD-20261202-OPTIMIZACION-JS-END -->

## 2026-12-02 - DDPB-59: LIMITE DE PRECIO DE SUSCRIPCIONES

<!-- DDPB59-20261202-CIERRE -->

### Historia de usuario

Como productor quiero darle precio a la suscripcion
no mayor a los 250000 CLP para ofrecer distintos servicios.

### Auditoria inicial

- Backend permitia precios de hasta 99.999.999 CLP.
- React utilizaba el mismo limite incorrecto.
- Formulario Django tradicional sin precio maximo.
- Creacion, edicion, permisos y persistencia ya existian.

### Implementacion

- Precio entero permitido entre 1 y 250.000 CLP inclusive.
- Validacion de creacion y edicion en backend.
- Validacion compartida en frontend React.
- Atributos min, max y step en formularios.
- Mensaje explicito del rango permitido.
- Limite aplicado tambien al formulario Django tradicional.
- Cotizaciones firmadas sujetas al nuevo limite.
- Conservacion de permisos y titularidad del productor.
- Sin cambios en precios de beats, multas o devoluciones.

### Archivos incorporados o modificados

- app/subscription_plans.py
- app/templates/app/ingresar_suscripcion.html
- app/test_subscription_plan_prices.py
- app/test_subscription_price_integration.py
- frontend/client/package.json
- frontend/client/src/components/ProducerProfilePage.tsx
- frontend/client/src/utils/subscriptionPlanPrice.ts
- frontend/client/tests/subscriptionPlanPrice.test.mjs

### Pruebas automatizadas

- Cuatro pruebas unitarias backend especificas.
- Ocho pruebas nuevas de integracion.
- Tres pruebas frontend especificas.
- Regresion dirigida Django: 402/402.
- Regresion frontend: 257/257.
- Total: 659/659 pruebas aprobadas.
- Las cuatro pruebas iniciales no se contabilizan dos veces.
- Django system check aprobado.
- Makemigrations --check: sin cambios.
- TypeScript y Vite aprobados.

### Validaciones funcionales

- Precio de 1 CLP aceptado por validador del plan.
- Precio de 250.000 CLP aceptado.
- Precio de 250.001 CLP rechazado.
- Precios negativos, cero, vacios y decimales rechazados.
- Creacion y edicion verificadas mediante API.
- Artista sin permiso de creacion.
- Productor sin permiso de edicion sobre planes ajenos.
- Precio visible para el artista.
- Cotizaciones anteriores invalidadas al cambiar condiciones.
- Contratos y precios historicos conservados.
- Regresion automatizada Webpay y PayPal aprobada.

### Validacion integrada en navegador

- PostgreSQL temporal y exclusivo.
- Dos cuentas sinteticas y un beat.
- Plan base de 45.000 CLP.
- Creacion superior al limite bloqueada por navegador.
- Creacion de plan por 250.000 CLP: HTTP 201.
- Edicion superior al limite bloqueada.
- Edicion valida a 249.999 CLP: HTTP 200.
- Artista visualiza precio actualizado.
- Plan base de 45.000 CLP intacto.
- Sin ordenes de pago durante la prueba.
- Base y rol temporales eliminados.
- Archivo .env y repositorio original preservados.

### Auditoria de precios existentes

- Tres planes publicos consultados mediante GET.
- Cero planes publicos fuera del rango.
- Sin modificar precios ni datos existentes.
- Auditoria limitada al catalogo publico anonimo.
- No incluye todos los planes privados o inactivos.

### Integracion y despliegue

Commit base:
df6e3fb0fecb23b63dd06bf5eb6ff1b959694acf

Commit funcional:
c3cbcdb2aa7bf12869b9f0c9eccfe0946e9715d9

- Ocho archivos integrados.
- 199 inserciones y 8 eliminaciones.
- Integracion fast-forward en main.
- Rama feat/ddpb59-limite-precio-suscripciones eliminada.
- Main local y remoto sincronizados.
- Render Deploy succeeded / Live: 54,9 segundos.
- Vercel Ready / Production / Current: 19 segundos.
- Ambos servicios con commit funcional c3cbcdb.
- Render sin migraciones pendientes.
- Funcionamiento publico confirmado por el usuario.

### Seguridad y alcance

- Sin pagos reales ni nuevas compras en esta validacion.
- Sin modificar contrataciones anteriores.
- Sin nuevas dependencias.
- Sin migraciones nuevas.
- Limite aplicado en la capa de aplicacion.
- No se agrego una restriccion SQL al modelo.
- El minimo admitido por cada proveedor es independiente
  del minimo de precio permitido para crear un plan.
- Webpay Plus TEST y PayPal Sandbox conservados.
- PayPal LIVE permanece deshabilitado.

### Estado final

DDPB-59 completada tecnicamente.
Pendiente exclusivamente cierre administrativo en Jira.

<!-- DDPB59-20261202-CIERRE-END -->

## 2026-12-02 - DDPB-23: FILTROS DE BUSQUEDA PARA ARTISTAS

<!-- DDPB23-20261202-CIERRE -->

### Historia de usuario

Yo como artista quiero un filtro para buscar por ciertos
parametros.

### Objetivo

Facilitar la busqueda de recursos musicales mediante
parametros individuales y combinados sobre el catalogo.

### Auditoria inicial

- Commit base: dcfc13f.
- Funcionalidad existente gracias al desarrollo de D9/DDPB-70.
- No fue necesario duplicar implementaciones.
- Filtros procesados en backend PostgreSQL.
- Paginacion y ordenamiento del catalogo disponibles.

### Archivos auditados

- app/catalog_filters.py
- app/test_catalog_server_side.py
- frontend/client/src/components/CatalogPage.tsx
- frontend/client/src/api/catalogQuery.test.mjs

### Funcionalidades verificadas

- Busqueda por nombre de pista.
- Busqueda por productor y palabras clave.
- Filtro por genero musical.
- Filtro por tipo de recurso.
- Filtro por tonalidad.
- Rango minimo y maximo de BPM.
- Filtro por Mood.
- Filtro por disponibilidad de stems.
- Recursos gratuitos y de pago.
- Rangos de precios.
- Combinacion simultanea de filtros.
- Ordenamiento ascendente y descendente.
- Paginacion sin duplicados.
- Mensaje cuando no existen resultados.
- Restablecimiento de filtros.
- Validacion de parametros comprobados en backend.
- Exclusion de pistas ocultas o retiradas.

### Pruebas automatizadas

Backend Django: 14/14 aprobadas.

- test_bpm_order
- test_bpm_range
- test_combined_filters
- test_empty_results
- test_genre
- test_genre_order
- test_hidden_tracks_remain_hidden
- test_invalid_parameters
- test_mood
- test_pagination_without_duplicate_tracks
- test_price
- test_price_name_and_likes_order
- test_resource_type
- test_search

Frontend: 10/10 aprobadas.

- Envio de filtros combinados.
- Omision de filtros no seleccionados.
- Paginacion del servidor.
- Traduccion de rangos de precios.
- Envio de ordenamientos.
- Reinicio de pagina al cambiar consulta.
- Orden alfabetico ascendente por genero.
- Orden alfabetico descendente por genero.
- Ordenamiento por BPM y precio.
- Conservacion del arreglo original del catalogo.

Total de pruebas automatizadas: 24/24.
Pruebas fallidas: 0.

### Entorno de pruebas

- Copia temporal del repositorio.
- PostgreSQL local aislado.
- Bases y rol temporales exclusivos.
- Credenciales simuladas.
- HTTP externo bloqueado.
- Django system check aprobado.
- Sin migraciones nuevas.
- Bases y rol temporales eliminados.
- Repositorio y archivo .env preservados.
- Advertencia staticfiles no bloqueante.

### Validacion publica en navegador

El usuario confirmo las 14 comprobaciones como artista:

- Busqueda por nombre de pista.
- Busqueda por productor.
- Seleccion de genero.
- Tipo de recurso.
- Tonalidad.
- Rango BPM.
- Mood.
- Stems.
- Recursos gratuitos y de pago.
- Rango de precios.
- Filtros combinados.
- Ordenamiento.
- Busqueda sin resultados.
- Restablecimiento de filtros.

Resultado: 14/14 comprobaciones satisfactorias.

### Seguridad e integridad

- Sin modificaciones funcionales.
- Sin cambios en modelos.
- Sin nuevas dependencias.
- Sin nuevas migraciones.
- Sin compras ni pagos durante las pruebas.
- Sin cambios en datos originales.
- Webpay Plus TEST y PayPal Sandbox conservados.
- Sin necesidad de despliegue funcional adicional.

### Estado final

DDPB-23 completada tecnicamente.
Funcionalidad existente auditada y validada.
Pendiente cierre administrativo en Jira.

<!-- DDPB23-20261202-CIERRE-END -->
