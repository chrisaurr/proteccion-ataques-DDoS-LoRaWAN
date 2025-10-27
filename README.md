# LoRaWAN Webhook DDoS Protection

Protección completa contra ataques DDoS para webhooks LoRaWAN con rate limiting por dispositivo, circuit breaker global y fallback en memoria.

## 🎯 Características

- ✅ **Rate limiting por `dev_eui`**: 15 peticiones / 10 minutos (configurable)
- ✅ **Bloqueo temporal**: 15 minutos tras exceder el límite
- ✅ **Redis con fallback en memoria**: Funciona aunque Redis falle
- ✅ **Circuit breaker global**: Protección contra picos masivos del sistema
- ✅ **Procesamiento asíncrono**: Background workers para lógica intensiva
- ✅ **Validación de payload**: Rechaza payloads inválidos (4xx)
- ✅ **Logs JSON estructurados**: Para análisis y debugging
- ✅ **Métricas en tiempo real**: Endpoint `/metrics`
- ✅ **API de administración**: Desbloqueo manual de dispositivos

## 📋 Requisitos

- Docker y Docker Compose
- Python 3.11+ (para desarrollo local)
- Redis 7+ (incluido en docker-compose)

## 🚀 Instalación y Demo

### 1. Clonar y preparar

```bash
cd /home/chris/PycharmProjects/ApiSeguridad

# Opcional: crear archivo .env personalizado
cp .env.example .env
```

### 2. Levantar la infraestructura

```bash
# Construir y levantar servicios
docker-compose up --build -d

# Verificar que todo esté corriendo
docker-compose ps

# Ver logs en tiempo real
docker-compose logs -f webhook
```

### 3. Verificar salud del sistema

```bash
# Health check
curl http://localhost:8000/health

# Debería retornar:
# {
#   "status": "healthy",
#   "redis": "healthy",
#   "fallback_mode": false,
#   "timestamp": "2025-10-04T..."
# }
```

### 4. Ejecutar simulación de ataque DDoS

**Opción A: Script Python (recomendado)**

```bash
# Instalar dependencias del script
pip install requests redis

# Ejecutar simulación: 30 requests en ~60s
python3 scripts/attack_sim.py

# O con parámetros personalizados: 20 requests con delay de 1s
python3 scripts/attack_sim.py 20 1.0
```

**Opción B: Script Bash**

```bash
chmod +x scripts/attack_sim.sh
./scripts/attack_sim.sh
```

### 5. Observar el resultado esperado

El script enviará 30 requests desde el mismo `dev_eui` (`70B3D57ED0070407`):

```
======================================================================
  LoRaWAN Webhook DDoS Protection - Attack Simulation
======================================================================
Target: http://localhost:8000/webhook
Device: 70B3D57ED0070407
======================================================================

[✓] Request #01 | Status: 200 | ...
[✓] Request #02 | Status: 200 | ...
...
[✓] Request #15 | Status: 200 | ...
[✗] Request #16 | Status: 429 | ...
    └─ Rate limit exceeded: 15/15 requests in 600s. Blocked for 900s

!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
  RATE LIMIT TRIGGERED - Device is now blocked!
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

[✗] Request #17 | Status: 429 | ...
...
[✗] Request #30 | Status: 429 | ...

======================================================================
  SIMULATION COMPLETE - Summary
======================================================================

Total requests sent: 30
Duration: 60.2s

Status code distribution:
  200: 15 requests ( 50.0%)
  429: 15 requests ( 50.0%)

✓ Rate limiting activated after request #16
  (15 requests were accepted before blocking)

[REDIS] Device 70B3D57ED0070407 is BLOCKED
        TTL: 897 seconds (15.0 minutes)
```

### 6. Verificar Redis directamente

```bash
# Conectar a Redis
docker exec -it lorawan-redis redis-cli

# Verificar clave de bloqueo
GET blocked:70B3D57ED0070407
# Debería retornar: "blocked"

# Ver TTL (tiempo restante en segundos)
TTL blocked:70B3D57ED0070407
# Debería retornar: ~900 (15 minutos)

# Ver todas las claves de bloqueo
KEYS blocked:*

# Ver solicitudes contadas
ZRANGE requests:70B3D57ED0070407 0 -1 WITHSCORES

# Salir
exit
```

### 7. Revisar métricas del sistema

```bash
curl http://localhost:8000/metrics | jq

# Respuesta:
# {
#   "rate_limiter": {
#     "type": "redis",
#     "blocked_devices": 1,
#     "config": {
#       "max_requests": 15,
#       "window_seconds": 600,
#       "block_duration_seconds": 900
#     }
#   },
#   "circuit_breaker": {
#     "current_rps": 0.5,
#     "max_rps": 100,
#     "degraded_mode": false,
#     "requests_in_window": 30,
#     "window_seconds": 60
#   },
#   "timestamp": "2025-10-04T..."
# }
```

### 8. Desbloquear dispositivo manualmente (admin)

```bash
# Desbloquear el dispositivo
curl -X POST http://localhost:8000/admin/unblock/70B3D57ED0070407

# Respuesta:
# {
#   "status": "unblocked",
#   "dev_eui": "70B3D57ED0070407"
# }

# Verificar que ahora acepta requests
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "end_device_ids": {"dev_eui": "70B3D57ED0070407"},
    "uplink_message": {"f_port": 2, "decoded_payload": {"test": true}}
  }'
```

## 🧪 Tests Unitarios

```bash
# Instalar dependencias de desarrollo
pip install -r requirements.txt

# Ejecutar todos los tests
pytest tests/ -v

# Ejecutar solo tests del rate limiter
pytest tests/test_rate_limiter.py -v

# Tests con coverage
pytest tests/ --cov=app --cov-report=html
```

## ⚙️ Configuración

Edita el archivo `.env` o variables de entorno en `docker-compose.yml`:

```bash
# Rate limiting por dispositivo
MAX_REQUESTS_PER_WINDOW=15      # Máximo de requests permitidos
WINDOW_SECONDS=600               # Ventana de tiempo (10 min)
BLOCK_DURATION_SECONDS=900       # Duración del bloqueo (15 min)

# Circuit breaker global
GLOBAL_MAX_RPS=100               # Máximo RPS global del sistema

# Redis
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_DB=0
```

**Escenarios de ejemplo:**

```bash
# Más estricto: 5 requests / 5 minutos, bloqueo de 30 min
MAX_REQUESTS_PER_WINDOW=5
WINDOW_SECONDS=300
BLOCK_DURATION_SECONDS=1800

# Más permisivo: 30 requests / 15 minutos, bloqueo de 10 min
MAX_REQUESTS_PER_WINDOW=30
WINDOW_SECONDS=900
BLOCK_DURATION_SECONDS=600
```

Reinicia los servicios tras cambiar la configuración:

```bash
docker-compose down
docker-compose up -d
```

## 📊 Endpoints de la API

### Webhook principal

```bash
POST /webhook
Content-Type: application/json

# Formato TTN (wrapped)
{
  "data": {
    "end_device_ids": {"dev_eui": "70B3D57ED0070407"},
    "uplink_message": {...}
  }
}

# Formato directo
{
  "end_device_ids": {"dev_eui": "70B3D57ED0070407"},
  "uplink_message": {...}
}

# Respuestas:
# 200 OK - Aceptado y encolado para procesamiento
# 422 Unprocessable Entity - Payload inválido
# 429 Too Many Requests - Rate limit excedido (bloqueado)
# 503 Service Unavailable - Circuit breaker activado
```

### Salud y métricas

```bash
GET /health          # Estado del servicio y Redis
GET /metrics         # Métricas de rate limiter y circuit breaker
```

### Administración

```bash
POST /admin/unblock/{dev_eui}   # Desbloquear dispositivo manualmente
```

## 🔍 Logs

Los logs están en formato JSON para facilitar análisis:

```bash
# Ver logs del webhook
docker-compose logs -f webhook

# Logs de eventos clave:
# - redis_connected / redis_connection_failed
# - request_accepted
# - rate_limit_exceeded
# - device_blocked
# - circuit_breaker_opened / circuit_breaker_closed
# - processing_started / processing_completed
```

Ejemplo de log de bloqueo:

```json
{
  "event": "device_blocked",
  "dev_eui": "70B3D57ED0070407",
  "request_count": 15,
  "max_allowed": 15,
  "window_seconds": 600,
  "block_duration": 900,
  "store": "redis",
  "timestamp": "2025-10-04T10:35:22.123456Z"
}
```

## 🛡️ Modo Fallback (sin Redis)

Si Redis no está disponible, el sistema automáticamente usa almacenamiento en memoria:

```bash
# Simular caída de Redis
docker-compose stop redis

# Hacer request - aún funciona
curl -X POST http://localhost:8000/webhook -H "Content-Type: application/json" \
  -d '{"end_device_ids": {"dev_eui": "TEST123"}, "uplink_message": {"f_port": 2}}'

# Ver logs - verás "fallback_mode": true
docker-compose logs webhook | grep fallback

# Restaurar Redis
docker-compose start redis
```

⚠️ **Nota**: El estado en memoria se pierde al reiniciar el contenedor.

## 📐 Arquitectura

```
┌─────────────────┐
│  LoRaWAN Node   │
│  (Heltec v3)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Gateway        │
│  (SenseCAP M2)  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Network Server │
│  (TTN / ChirpS) │
└────────┬────────┘
         │
         ▼ HTTP POST
┌─────────────────────────────────────────┐
│         FastAPI Webhook                 │
│  ┌───────────────────────────────────┐  │
│  │  1. Validate Payload              │  │
│  │  2. Check Circuit Breaker         │  │
│  │  3. Check Rate Limit (dev_eui)    │  │
│  │     ├─ Redis (primary)            │  │
│  │     └─ Memory (fallback)          │  │
│  │  4. Enqueue Background Processing │  │
│  │  5. Return 200 / 429 / 503        │  │
│  └───────────────────────────────────┘  │
└─────────────────────────────────────────┘
         │
         ▼
┌─────────────────┐
│  Redis Store    │
│  (Persistent)   │
└─────────────────┘
```

## 🔧 Desarrollo Local (sin Docker)

```bash
# Instalar dependencias
pip install -r requirements.txt

# Levantar Redis localmente
docker run -d -p 6379:6379 redis:7-alpine

# Ejecutar la app
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# En otra terminal, ejecutar tests
pytest tests/ -v

# Ejecutar simulación
python3 scripts/attack_sim.py
```

## ⚡ Limitaciones y Consideraciones

1. **Ataques con múltiples dev_eui**: Si un atacante tiene acceso a muchos dispositivos distintos, el rate limiting por dispositivo no será suficiente. En ese caso, el **circuit breaker global** protege el sistema entrando en modo degradado.

2. **Persistencia en memoria**: El fallback en memoria no persiste entre reinicios. Para producción, asegura que Redis esté siempre disponible (usa Redis Sentinel o Redis Cluster).

3. **Nodos comprometidos**: Esta solución asume que los nodos envían uplinks legítimos pero con frecuencia excesiva. Si el firmware del nodo está comprometido, considera:
   - Revocar credenciales del dispositivo en el NS
   - Usar firewalls en el gateway (si tienes acceso)
   - Implementar análisis de anomalías en el payload

4. **Network Server**: Esta protección está en el **servidor de aplicación**. El NS (TTN) también tiene sus propios límites. Consulta la documentación de tu NS para límites adicionales.

## 🎓 Escenarios de Demo para Presentación

### Demo 1: Bloqueo básico por rate limiting

```bash
# Terminal 1: Ver logs en tiempo real
docker-compose logs -f webhook

# Terminal 2: Ejecutar ataque
python3 scripts/attack_sim.py 30 2

# Mostrar:
# - Requests 1-15: Aceptados (200)
# - Request 16+: Bloqueados (429)
# - Log "device_blocked" en terminal 1
# - Verificar Redis: TTL de blocked:70B3D57ED0070407
```

### Demo 2: Fallback en memoria tras caída de Redis

```bash
# Terminal 1: Logs
docker-compose logs -f webhook

# Terminal 2: Parar Redis
docker-compose stop redis

# Terminal 3: Enviar requests
for i in {1..5}; do
  curl -X POST http://localhost:8000/webhook \
    -H "Content-Type: application/json" \
    -d '{"end_device_ids": {"dev_eui": "FALLBACK_TEST"}, "uplink_message": {"f_port": 2}}'
  echo ""
done

# Mostrar:
# - Logs muestran "fallback_mode": true
# - Requests aún se procesan correctamente
# - Sistema sigue funcionando
```

### Demo 3: Desbloqueo manual (admin)

```bash
# Bloquear dispositivo
python3 scripts/attack_sim.py 20 1

# Verificar bloqueo
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d '{"end_device_ids": {"dev_eui": "70B3D57ED0070407"}, "uplink_message": {"f_port": 2}}'
# Debería retornar 429

# Desbloquear
curl -X POST http://localhost:8000/admin/unblock/70B3D57ED0070407

# Probar de nuevo
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d '{"end_device_ids": {"dev_eui": "70B3D57ED0070407"}, "uplink_message": {"f_port": 2}}'
# Ahora debería retornar 200
```

## 📞 Soporte

Para problemas o preguntas:

1. Revisa los logs: `docker-compose logs webhook`
2. Verifica la configuración: `cat .env`
3. Comprueba Redis: `docker exec -it lorawan-redis redis-cli PING`
4. Ejecuta tests: `pytest tests/ -v`

## 📄 Licencia

Este proyecto es de código abierto para uso educativo y de investigación en seguridad defensiva.

---

**¡Demo lista para ejecutar! 🚀**# proteccion-ataques-DDoS-LoRaWAN
