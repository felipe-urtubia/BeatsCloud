# DDPB-62 — Evidencia de validación local

Base: de38b818e6cfde3f30defb618c36a5deecd2d03a. Rama: feat/pago-suscripciones-ddpb62.

## Regresión integral previa
- Django: 931/931; PostgreSQL temporal, 354,774 s.
- Node.js: 85/85; TypeScript y Vite correctos (1944 módulos).
- Navegador con respuestas HTTP simuladas: Webpay D7 8/8, reportes 8/8, DDPB-62 4/4.
- Total de la regresión: 1036/1036. Las 292 pruebas parciales no se suman nuevamente.
- Django check sin incidencias y sin migraciones pendientes de generar.

## Validación integrada adicional
- app.ddpb62_live_browser: 1/1; ejecutar explícitamente con el script DDPB62-Prueba-Integrada.ps1 y PostgreSQL local temporal.
- React compilado y Django real; proveedor Webpay simulado. Confirmación de cotización, un inicio de pago, retorno, persistencia, comprobante y contrato recibido.
- Total contando esta prueba adicional: 1037/1037, no implica pagos reales ni certificación de producción.

## Limitaciones y pendientes de producción
- Prueba comercial real con Transbank, configuración de credenciales y URLs del entorno: no ejecutadas.
- Comprobar que el límite de recuperación funcione entre procesos (caché compartida o control persistente); no confundir una prueba local con un control distribuido.
- Los comprobantes son internos, no documentos tributarios. No hay renovación automática, reembolso automático ni liquidación bancaria.
- No reconstruir condiciones históricas ausentes. No exponer tokens ni secretos; revisar también logs de producción.
- Despliegue, smoke test, verificación del entorno y cierre Jira quedan pendientes de autorización y evidencia.
