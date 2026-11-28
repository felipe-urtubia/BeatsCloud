# DDPB-62 - Pago de suscripciones

## 1. Historia de usuario

Como artista, quiero pagar por una suscripcion para
acceder a los servicios ofrecidos por el productor.

## 2. Linea base

Fecha: 28-11-2026.
Commit: de38b818e6cfde3f30defb618c36a5deecd2d03a.
Rama: feat/pago-suscripciones-ddpb62.

- Django: 775/775.
- Node.js: 78/78.
- Playwright Webpay: 8/8.
- Playwright Reportes: 8/8.
- Total: 869/869.
- Migraciones locales: 38/38.
- Observaciones tecnicas: 21.
- Escenarios de prueba propuestos: 70.

## 3. Arquitectura

Se conserva Django, React, PostgreSQL y Webpay Plus.
Render mantiene el backend y Vercel mantiene el frontend.
No se reemplaza la plataforma de pagos existente.

## 4. Persistencia

Reutilizar Usuario, Suscripcion y WebpayTransaction.
Conservar importe, snapshot y duracion contractual.
Utilizar fulfilled_at como inicio de vigencia.
No modificar contratos historicos.
No inventar condiciones cuando falte el snapshot.
Agregar migraciones solo si existe necesidad demostrada.

## 5. Endpoints propuestos

- POST /api/pago/
- GET /api/subscription-payments/quote/
- GET /api/subscription-payments/history/
- GET /api/subscription-payments/receipt/
- POST /api/subscription-payments/recover/
- GET /api/subscription-contracts/received/

## 6. Seguridad

- Autenticacion obligatoria.
- Validacion de rol y cuenta activa.
- Titularidad de registros comerciales.
- CSRF en operaciones de escritura.
- JSON estricto y campos permitidos.
- Cotizacion firmada con vigencia de 600 segundos.
- Firma vinculada al comprador y condiciones originales.
- Verificar condiciones bajo bloqueo transaccional.
- Validar destinos Webpay segun ambiente.
- Evitar cobros y entregas duplicadas.
- Respuestas privadas sin cache.
- Logs sanitizados.
- No exponer tokens ni credenciales.
- Aislamiento durante cambios de cuenta.
- Limitar solicitudes de recuperacion.
- Validar estrictamente response_code.
- Rechazar booleanos y codigos fraccionarios.

## 7. Recuperacion

Consultar status mediante el token almacenado.
No ejecutar create ni commit durante recuperacion.
Verificar estado, codigo, monto, orden y sesion.
Consultar proveedor fuera del bloqueo PostgreSQL.
Revalidar identidad y orden bajo bloqueo.
Compartir servicio de entrega con retorno normal.
Conservar fecha original si ya existe entrega.
No activar ordenes archivadas o canceladas.
No liberar automaticamente casos ambiguos.
Evitar una segunda contratacion vigente del mismo plan.

## 8. Interfaz del artista

Confirmacion explicita antes del pago.
Visualizacion de precio, duracion y beneficios.
Comprobante privado de contratacion.
Historial de operaciones comerciales.
Recuperacion de pagos propios.
Mensajes claros para estados pendientes y rechazados.
El comprobante interno no es una factura tributaria.

## 9. Interfaz del productor

Historial privado de contrataciones recibidas.
Filtros de vigencia y busqueda.
Importe originalmente contratado.
Fechas de inicio y vencimiento.
Beneficios originales.
Conservar renovaciones y planes desactivados.
Excluir pagos no entregados y archivados.
Importes contratados no equivalen a liquidaciones netas.

## 10. Pruebas

CP-01 a CP-16: cotizacion y checkout.
CP-17 a CP-32: confirmacion y recuperacion.
CP-33 a CP-44: seguridad y concurrencia.
CP-45 a CP-56: historial comercial.
CP-57 a CP-70: interfaz y navegador.

Conservar las pruebas existentes.
Ampliar cobertura de los nuevos comportamientos.
Ejecutar pruebas PostgreSQL con datos aislados.
Simular respuestas del proveedor.
Verificar regresiones de reportes, compras y licencias.

## 11. Compatibilidad y despliegue

Mantener intacta la compra de tracks.
Mantener reportes de incumplimiento existentes.
Revisar checkout tradicional de Django.
Coordinar despliegues de backend y frontend.
No permitir omitir la cotizacion obligatoria.
Validar HTTPS y cookies seguras en produccion.
Revisar configuracion efectiva de Webpay.

## 12. Fuera de alcance

Cobros recurrentes automaticos.
Devoluciones automaticas.
Nuevas plataformas de pago.
Liquidaciones bancarias al productor.
Eliminacion de registros comerciales existentes.

## 13. Estado

Auditoria inicial completada.
Diseno tecnico consolidado.
Implementacion funcional pendiente.
Pruebas nuevas pendientes.
Despliegue pendiente.
Cierre Jira pendiente.

## 14. Cierre del bloque 3

Fecha: 28-11-2026.

### Modelos y persistencia

- Modelos inspeccionados: 3.
- Restricciones PostgreSQL: 38.
- Indices PostgreSQL validos: 12.
- Contratos locales compatibles: 2/2.
- Diferencias de compatibilidad: 0.
- Migraciones nuevas: 0.
- Modelos modificados: 0.

### Implementacion

Modulo: app/subscription_payment_records.py.

Funciones incorporadas:

- contract_snapshot.
- contract_period.

Las funciones preservan las condiciones originales,
excluyen campos adicionales y calculan vigencias
sin modificar registros comerciales.

Los contratos historicos sin snapshot conservan
su vigencia cuando cumplen las reglas existentes.
No se reconstruyen condiciones comerciales ausentes.

### Pruebas

Archivo: app/test_subscription_payment_records.py.

- Comprobaciones preliminares: 29/29.
- Pruebas permanentes nuevas: 22/22.
- Tiempo informado: 0.003 segundos.
- Django System Check: sin problemas.
- Consistencia de migraciones: sin cambios.

Cobertura acumulada en ejecuciones separadas:

- Django: 775 anteriores y 22 nuevas.
- Node.js: 78 anteriores.
- Playwright: 16 anteriores.
- Total acumulado: 891 pruebas aprobadas.

La regresion integral de la nueva version
permanece pendiente.

### Decisiones y limitaciones

No se incorporan restricciones nuevas de base de datos
en este bloque.

La compatibilidad con todos los registros historicos
de produccion permanece pendiente de verificacion.

La observacion OBS-21 sobre conversion permisiva
del codigo de autorizacion se abordara durante
la implementacion comercial y de seguridad.

Las utilidades aun no estan integradas a los endpoints.

### Estado

Bloque 3 completado.
Siguiente bloque: Backend e integracion Webpay.
Sin despliegue, commit ni push en esta etapa.
