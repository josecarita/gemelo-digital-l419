# Puente a internet: gateway_ap → ESP32 puente → EMQX Serverless → Supabase

## Arquitectura

```
7 nodos ──ESP-NOW──► ESP32 gateway_ap ◄──Wi-Fi GEMELO-L419 (HTTP)── ESP32 puente ──Wi-Fi UTEC (MQTT/TLS 8883)──► EMQX Serverless ──regla HTTP──► Supabase ──► interfaz
                     (sin cambios)                                  (puente_emqx.ino)                                (broker)                       (PostgreSQL)  (compañera)
```

- **`gateway_ap.ino` no se modifica.** El puente lee sus datos igual que una laptop: por su red Wi-Fi y su API
  (`/api/datos`, `/api/estado`, `/api/hora`).
- Un ESP32 solo puede estar conectado a una red a la vez, así que el puente **alterna en cada ciclo (30 s)**:
  1. Se conecta a `GEMELO-L419` y descarga los registros nuevos (los que tienen `id` mayor al último publicado).
  2. Se conecta a la red Wi-Fi de la universidad y los publica en EMQX.
- Mientras tanto el gateway sigue guardando todo en su memoria, así que no se pierde nada entre ciclos.
  Los datos llegan a Supabase con unos 30–60 s de retraso.
- El puente le pasa al gateway la hora de internet (`/api/hora`), así las mediciones quedan fechadas.
- El puente recuerda el último `id` publicado (memoria no volátil): si se reinicia, continúa sin duplicar.
- Tópicos y JSON iguales a los de siempre: `utec/gemelo/<grupo>/nodo<id>/<tipo>`.

## Archivos

| Archivo | Para qué |
|---|---|
| `puente_emqx/puente_emqx.ino` | Programa del ESP32 puente. |
| `puente_emqx/supabase_setup.sql` | Tabla `mediciones`, función de inserción, vista `ultimos`, permisos, tiempo real y limpieza. |

## 1. Configurar el puente (`puente_emqx.ino`, bloque CONFIGURACIÓN)

| Constante | Valor |
|---|---|
| `SECRET_GW_SSID`, `SECRET_GW_PASS` | Red del gateway (los mismos valores que `SECRET_AP_SSID` / `SECRET_AP_PASS` del gateway) |
| `SECRET_GW_BSSID` | MAC de la red del gateway = MAC del gateway con el último byte +1 (`AA:BB:CC:DD:EE:01` → `…:02`). Necesario porque puede haber otro gateway con el mismo nombre cerca. |
| `SECRET_NET_SSID`, `SECRET_NET_PASS` | Red con internet de la universidad (2,4 GHz) y su clave |
| `SECRET_MQTT_HOST`, `SECRET_MQTT_USER`, `SECRET_MQTT_PASS`, `SECRET_CA_CERT` | Datos del deployment de EMQX (paso 3) |
| `SECRET_CA_CERT` | Contenido del CA Certificate de EMQX (recomendado) |
| `GRUPO` | Nombre del grupo en los tópicos |
| `CICLO_MS`, `LIMITES` | Cada cuánto se sube y cuántos datos de audio (1 cada 10 s, salvo anomalías) |

**Prueba sin cuenta de EMQX:** compilar con la opción `-DPRUEBA_BROKER_PUBLICO` publica en `test.mosquitto.org`.

## 2. Supabase

1. Crear un proyecto en supabase.com.
2. **SQL Editor → New query**: pegar `supabase_setup.sql` y ejecutar.
3. **Project Settings → API**: anotar la **Project URL**, la clave **anon** (para la interfaz, solo lectura) y la
   clave **service_role** (solo para EMQX; no ponerla en la interfaz ni en GitHub).

## 3. EMQX Serverless

1. Crear un deployment Serverless en cloud.emqx.com.
2. **Access Control → Authentication**: crear el usuario del puente (p. ej. `usuario_puente`) y su clave.
3. **Overview**: anotar la dirección (`xxxx.emqxsl.com`), el puerto 8883 y descargar el CA Certificate.
4. **Data Integration → HTTP Server**: URL `https://xxxx.supabase.co/rest/v1/rpc/insertar_medicion`, método `POST`,
   headers `apikey: <service_role>`, `Authorization: Bearer <service_role>`, `Content-Type: application/json`.
5. Regla:
   ```sql
   SELECT payload, topic FROM "utec/gemelo/+/+/+" WHERE regex_match(topic, '/nodo[0-9]+/')
   ```
   Acción: el conector HTTP con body `{"m": ${payload}, "topico": "${topic}"}`.
6. Probar publicando un JSON de ejemplo desde la consola y verificar la fila en Supabase (**Table Editor → mediciones**).

## 4. Comprobación (Monitor Serie del puente, 115200)

```
# Wi-Fi GEMELO-L419: conectado (1800 ms)
# Leidos del gateway hasta id 640: 12 para publicar
# Wi-Fi <red de la universidad>: conectado (2100 ms)
# MQTT conectando a xxxx.emqxsl.com:8883 ... OK
# Publicados 12 (pendientes 0)
# ciclo 5: leidos=60 publicados=52 filtrados=8 ultimo_id=640 hora=OK (9000 ms)
```

| Mensaje | Significa |
|---|---|
| `Wi-Fi GEMELO-L419: SIN CONEXION` | Gateway apagado, lejos, o `GW_BSSID` incorrecto |
| `Sin registros nuevos en el gateway` | No llegan datos de los nodos al gateway |
| `MQTT ... fallo, estado=-2` | La red no deja salir al puerto 8883, o dirección/certificado incorrectos |
| `MQTT ... fallo, estado=4 o 5` | Usuario o clave de EMQX incorrectos |

## 5. Cómo lee la interfaz (compañera)

Con `@supabase/supabase-js` y la clave **anon**:

```js
import { createClient } from "@supabase/supabase-js";
const supabase = createClient("https://xxxx.supabase.co", "<anon key>");

// Estado actual: último mensaje de cada nodo
const { data: ultimos } = await supabase.from("ultimos").select("nodo, tipo, fecha, anomalias, datos");

// Historial (ej. CO2 de las últimas 2 horas)
const desde = new Date(Date.now() - 2 * 3600e3).toISOString();
const { data: co2 } = await supabase.from("mediciones")
  .select("fecha, datos->co2_ppm, datos->nivel").eq("tipo", "co2").gte("fecha", desde).order("fecha");

// Tiempo real: cada medición nueva
supabase.channel("mediciones")
  .on("postgres_changes", { event: "INSERT", schema: "public", table: "mediciones" }, (p) => console.log(p.new))
  .subscribe();
```

Columnas: `id`, `recibido`, `grupo`, `nodo`, `tipo`, `ts`, `fecha`, `anomalias`, `datos` (JSON completo con los mismos
campos del contrato: `co2_ppm`, `temp_c`, `lux`, `puerta_abierta`, …). La interfaz funciona desde cualquier lugar con
internet; ya no hace falta conectarse a `GEMELO-L419`.

## 6. Límites

- **Supabase gratuito (500 MB):** ~1 registro por segundo son ~85 000 filas/día (~40 MB). El SQL borra cada día lo
  que tenga más de 7 días.
- **Retraso:** 30–60 s, por el ciclo de cambio de red.
- **Capacidad del gateway:** si el puente no puede subir datos durante más de ~40 min, el gateway empieza a descartar
  los más antiguos.
- **El puente ocupa una de las 4 conexiones** de la red del gateway mientras lee.
- **Claves:** Wi-Fi de UTEC, usuario MQTT y `service_role` no deben subirse a GitHub.
