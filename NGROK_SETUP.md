# Configuración de ngrok para Recibir Webhooks de TTN

Guía paso a paso para exponer tu API local y recibir webhooks de The Things Network sin desplegar en VPS.

## 📥 1. Instalar ngrok

### Linux (tu caso)

```bash
# Opción A: Descargar y extraer
curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | \
  sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null && \
  echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | \
  sudo tee /etc/apt/sources.list.d/ngrok.list && \
  sudo apt update && sudo apt install ngrok

# Opción B: Descarga directa
wget https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz
tar xvzf ngrok-v3-stable-linux-amd64.tgz
sudo mv ngrok /usr/local/bin/
```

### Verificar instalación

```bash
ngrok version
# Debería mostrar: ngrok version 3.x.x
```

## 🔑 2. Crear cuenta y autenticar (Gratis)

```bash
# 1. Crear cuenta en https://dashboard.ngrok.com/signup
#    (Usa tu email, GitHub o Google)

# 2. Obtener tu token de autenticación
#    Ve a: https://dashboard.ngrok.com/get-started/your-authtoken

# 3. Configurar el token
ngrok config add-authtoken TU_TOKEN_AQUI
```

## 🚀 3. Levantar tu API con Docker

```bash
# Ir al directorio del proyecto
cd /home/chris/PycharmProjects/ApiSeguridad

# Levantar servicios (Redis + Webhook)
docker-compose up --build -d

# Verificar que esté corriendo
docker-compose ps

# Deberías ver:
# lorawan-webhook   running   0.0.0.0:8000->8000/tcp
# lorawan-redis     running   0.0.0.0:6379->6379/tcp

# Probar localmente
curl http://localhost:8000/health
```

## 🌐 4. Exponer con ngrok

```bash
# Exponer puerto 8000 con HTTPS
ngrok http 8000
```

**Salida esperada:**

```
ngrok

Session Status                online
Account                       tu_email@example.com (Plan: Free)
Version                       3.6.0
Region                        United States (us)
Latency                       45ms
Web Interface                 http://127.0.0.1:4040
Forwarding                    https://f4b2-181-45-123-45.ngrok-free.app -> http://localhost:8000

Connections                   ttl     opn     rt1     rt5     p50     p90
                              0       0       0.00    0.00    0.00    0.00
```

**🎯 URL pública:** `https://f4b2-181-45-123-45.ngrok-free.app`

⚠️ **IMPORTANTE:** Esta URL cambia cada vez que reinicias ngrok (en plan gratuito).

## 📡 5. Configurar Webhook en TTN

### Paso a paso en TTN Console:

1. **Ir a tu aplicación en TTN**
   - https://console.cloud.thethings.network/
   - Selecciona tu aplicación (ej: `basura-monitor`)

2. **Agregar Webhook**
   - Ve a: `Integrations` → `Webhooks` → `+ Add webhook`
   - Selecciona: `Custom webhook`

3. **Configurar el webhook:**
   ```
   Webhook ID:           lorawan-api-local
   Webhook format:       JSON
   Base URL:             https://f4b2-181-45-123-45.ngrok-free.app
   Downlink API key:     (dejar vacío)

   ✅ Enabled

   Uplink message:
     Path:               /webhook
     Method:             POST
   ```

4. **Guardar**
   - Click en `Add webhook`

## ✅ 6. Probar la conexión

### Opción A: Enviar uplink desde un nodo real

Si tienes tu Heltec LoRa32 v3 configurado, envía un uplink y verás:

```bash
# En la terminal donde corre ngrok verás:
POST /webhook              200 OK

# En los logs de Docker:
docker-compose logs -f webhook

# Deberías ver:
# {"event":"request_accepted","dev_eui":"70B3D57ED0070407",...}
```

### Opción B: Simular uplink desde TTN Console

1. Ve a tu dispositivo en TTN
2. `Messaging` → `Schedule downlink` (o usa el simulador de uplink si está disponible)
3. O usa la herramienta de test de webhook en TTN

### Opción C: Enviar request manual con curl

```bash
curl -X POST https://f4b2-181-45-123-45.ngrok-free.app/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "data": {
      "end_device_ids": {
        "dev_eui": "70B3D57ED0070407"
      },
      "received_at": "2025-10-04T09:29:27.140406923Z",
      "uplink_message": {
        "f_port": 2,
        "decoded_payload": {"byte0": 0, "byte1": 1},
        "rx_metadata": [{"rssi": -14, "snr": 13.2}],
        "settings": {"data_rate": {"lora": {"spreading_factor": 7}}}
      }
    }
  }'
```

## 🔍 7. Monitorear requests en tiempo real

ngrok incluye una interfaz web para ver todas las peticiones:

```bash
# Abrir en tu navegador:
http://localhost:4040

# Verás:
# - Todas las peticiones HTTP
# - Headers completos
# - Request/Response bodies
# - Tiempos de respuesta
```

**Muy útil para debugging!**

## 🧪 8. Ejecutar la demo de ataque DDoS

Una vez que ngrok esté corriendo y TTN configurado:

```bash
# Modificar el script para usar la URL de ngrok
# Edita scripts/attack_sim.py línea 11:
WEBHOOK_URL = "https://f4b2-181-45-123-45.ngrok-free.app/webhook"

# Ejecutar simulación
python3 scripts/attack_sim.py 30 2

# Observar:
# - Requests 1-15: 200 OK
# - Request 16+: 429 Too Many Requests
# - En ngrok web UI (localhost:4040) verás todas las peticiones
```

## 🛠️ Comandos útiles

```bash
# Ver logs de ngrok (si corre en segundo plano)
ngrok http 8000 --log=stdout

# Especificar región (para menor latencia)
ngrok http 8000 --region us  # us, eu, ap, au, sa, jp, in

# Ejecutar en background
ngrok http 8000 > /dev/null &

# Matar ngrok
pkill ngrok

# Ver procesos de ngrok
ps aux | grep ngrok
```

## 📌 URL fija con ngrok (Opcional - Requiere plan de pago)

Si necesitas una URL que NO cambie:

```bash
# Crear dominio estático en: https://dashboard.ngrok.com/cloud-edge/domains
# Ejemplo: tu-proyecto.ngrok-free.app

# Usar con:
ngrok http 8000 --domain=tu-proyecto.ngrok-free.app
```

**Costo:** ~$8/mes (estudiantes pueden tener descuento)

## 🔄 Workflow completo para demos

```bash
# 1. Levantar servicios
cd /home/chris/PycharmProjects/ApiSeguridad
docker-compose up -d

# 2. Exponer con ngrok
ngrok http 8000

# 3. Copiar la URL HTTPS que aparece (ej: https://abc123.ngrok-free.app)

# 4. Actualizar webhook en TTN con esa URL
#    https://abc123.ngrok-free.app/webhook

# 5. Abrir dashboard de ngrok en navegador
#    http://localhost:4040

# 6. En otra terminal, ver logs
docker-compose logs -f webhook

# 7. Enviar uplink desde nodo o ejecutar simulador
python3 scripts/attack_sim.py 30 2

# 8. Observar en:
#    - Terminal de ngrok: peticiones entrantes
#    - Dashboard ngrok (localhost:4040): detalles completos
#    - Logs de Docker: procesamiento y bloqueos
#    - Redis: blocked:dev_eui
```

## ⚠️ Troubleshooting

### "command not found: ngrok"

```bash
# Verifica la instalación
which ngrok

# Si no está, reinstala:
sudo snap install ngrok
```

### "ERR_NGROK_108: Tunnel not found"

```bash
# Autenticarse de nuevo
ngrok config add-authtoken TU_TOKEN
```

### "Connection refused" en ngrok

```bash
# Verificar que tu API esté corriendo
curl http://localhost:8000/health

# Si falla, revisar Docker:
docker-compose ps
docker-compose logs webhook
```

### TTN no envía webhooks

1. Verifica que el webhook esté `Enabled` en TTN
2. Revisa que la URL sea HTTPS (no HTTP)
3. Comprueba en TTN Console → Webhooks → tu_webhook → `Requests` para ver errores

### ngrok página de advertencia

ngrok free puede mostrar una página de advertencia antes de llegar a tu API.

**Solución:**
- Usa una cuenta autenticada
- O acepta la advertencia y continúa (solo afecta al navegador, no a webhooks)

## 🎓 Para la presentación/demo

**Guión sugerido:**

1. "Tengo la API corriendo localmente con Docker"
   ```bash
   docker-compose ps
   ```

2. "Expongo el puerto con ngrok para que TTN pueda alcanzarlo"
   ```bash
   ngrok http 8000
   ```

3. "Configuro el webhook de TTN con la URL pública que me dio ngrok"
   - Mostrar TTN Console

4. "Ahora simulo un ataque DDoS: 30 requests en 60 segundos"
   ```bash
   python3 scripts/attack_sim.py 30 2
   ```

5. "Vemos que a partir del request 16, el sistema bloquea al dispositivo"
   - Mostrar salida del script
   - Mostrar dashboard ngrok (localhost:4040)
   - Mostrar logs de Docker

6. "Verifico en Redis que el dispositivo está bloqueado por 15 minutos"
   ```bash
   docker exec -it lorawan-redis redis-cli
   GET blocked:70B3D57ED0070407
   TTL blocked:70B3D57ED0070407
   ```

---

**¡Listo! Ahora puedes recibir webhooks de TTN en tu máquina local sin necesidad de VPS.**