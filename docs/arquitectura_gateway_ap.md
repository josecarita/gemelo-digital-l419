# Opción B — Gateway con almacenamiento propio y descarga a la laptop

El gateway ESP32 recibe los datos de los nodos, **los guarda en su memoria flash** y crea **su propia red Wi-Fi**.
Cuando una laptop se conecta a esa red, puede ver las mediciones en vivo y **descargarlas a su disco**.
No se necesita router, internet, broker MQTT ni Docker.

```
 Nodo 1 CO₂ ─┐
 Nodo 2 Audio┤
 Nodo 3 Gas ─┤                 ┌──────────── Gateway ESP32 (gateway_ap.ino) ────────────┐
 Nodo 4 Luz ─┼── ESP-NOW ────► │ cola FreeRTOS → valida → JSON (+id, gw_ms)             │
 Nodo 5 Conteo┤   2,4 GHz      │        │                     │                         │
 Nodo 6 Puerta┤   canal 1      │        ▼                     ▼                         │
 Nodo 7 Ambiente┘              │  flash LittleFS        último dato por nodo            │
                               │  (≈1,3 MB, rota)        (RAM)                          │
                               │        └──── servidor web HTTP :80 ────┘               │
                               │        punto de acceso Wi-Fi "GEMELO-L419"             │
                               └──────────────────────────┬─────────────────────────────┘
                                                          │ Wi-Fi (HTTP)  http://192.168.4.1
                                                          ▼
                               ┌──────────────── Laptop ────────────────────────────────┐
                               │ Navegador: vista en vivo + "Descargar todo (JSONL)"    │
                               │ laptop_descarga.py → datos_gemelo/                     │
                               │      todos.jsonl, co2.csv, luz.csv, audio.csv, ...     │
                               └────────────────────────────────────────────────────────┘
```

## Diferencia con la opción A (la del reporte)

| | Opción A — MQTT | Opción B — almacenamiento en el gateway |
|---|---|---|
| Red | Router del aula; gateway y laptop en la misma red | El gateway crea su red; no necesita router |
| Dónde se guardan los datos | InfluxDB en la laptop (siempre conectada) | Flash del ESP32; la laptop descarga cuando se conecta |
| Software en la laptop | Docker: Mosquitto, Telegraf, InfluxDB, Grafana | Solo Python 3 (o el navegador) |
| Si la laptop se apaga | Se pierden los datos de ese tiempo | Siguen guardándose en el gateway (hasta llenar la flash) |
| Visualización | Dashboard de Grafana | Página simple del gateway; los CSV se analizan en Excel, Python, etc. |
| Hora de los datos | NTP por internet | Hora de la laptop (se envía al conectarse) o estimada |

## Archivos

| Archivo | Para qué |
|---|---|
| `gateway_ap.ino` | Programa del gateway (mismo `paquetes.h` y mismo JSON que `gateway.ino`, más `id` y `gw_ms`) |
| `paquetes.h` | Copia idéntica al de los nodos |
| `laptop_descarga.py` | Script de la laptop que descarga y guarda los datos (sin librerías extra) |

## Pasos

1. **Gateway:** abrir `gateway_ap.ino`, copiar `secrets.example.h` como `secrets.h`, completar `SECRET_AP_SSID` y `SECRET_AP_PASS`, revisar `AP_CANAL`, y subirlo al ESP32 del gateway.
   En el monitor serie (115200) debe aparecer `Red propia: SSID=GEMELO-L419 canal=1 IP=192.168.4.1`
   y la **MAC STA**, que debe coincidir con `MAC_GATEWAY` de los nodos.
2. **Nodos:** en cada `nodo_*.ino` cambiar solo
   `#define SECRET_GATEWAY_SSID "GEMELO-L419"   // en secrets.h del nodo`
   (los nodos buscan esa red para usar su canal; `CANAL_DEFECTO = 1` ya coincide). No se necesita nada más.
3. **Laptop:** conectarse a la red Wi-Fi `GEMELO-L419` (clave: la de `SECRET_AP_PASS` en `secrets.h`). Mientras esté conectada a esa red,
   la laptop no tendrá internet por Wi-Fi.
4. **Ver en vivo:** abrir `http://192.168.4.1` en el navegador. Al abrirla, la página envía la hora de la laptop al gateway.
5. **Descargar:** `python laptop_descarga.py` (descarga cada 10 s; `--una-vez` para descargar y salir).
   Los datos quedan en `datos_gemelo/`: `todos.jsonl` y un CSV por sensor, con la columna `fecha_utc`.
   Se puede cerrar y volver a ejecutar: continúa desde el último registro descargado.

## API del gateway

| Ruta | Respuesta |
|---|---|
| `GET /` | Página con el último dato de cada nodo (se actualiza cada 2 s) |
| `GET /api/estado` | Registros guardados, uso de la flash, hora, paquetes descartados |
| `GET /api/ultimos` | Último mensaje de cada nodo (JSON) |
| `GET /api/datos?desde=N&max=M` | Registros con `id > N`, uno por línea (JSONL) |
| `GET /api/hora?epoch_ms=T` | Fija la hora del gateway con la de la laptop |
| `GET /api/borrar?confirmar=si` | Borra los datos guardados en el gateway |

## Capacidad y limitaciones

- La flash disponible es de ≈1,3 MB (esquema de particiones por defecto). Cada registro ocupa ≈260 B, así que caben
  ≈4 600 registros. Con los 7 nodos (el de audio envía cada ~1 s) son **≈40 minutos** sin descargar; luego se descartan
  los más antiguos. Para más autonomía: dejar la laptop descargando, enviar el audio con menos frecuencia, elegir en el
  Arduino IDE *Tools → Partition Scheme → No OTA (2MB APP/2MB SPIFFS)* y subir `MAX_ARCHIVO`, o agregar una microSD.
- Los datos se escriben en la flash cada 5 s o cada 4 KB: si se corta la energía se pierden como máximo esos últimos segundos.
- Sin internet no hay NTP: los registros anteriores a la primera conexión de la laptop llegan con `ts = null` y el script
  estima su hora con el reloj del gateway (`gw_ms`, columna `ts_estimado = 1`). Si el gateway se reinicia antes de que la
  laptop se conecte, esa estimación no es posible para los registros previos al reinicio.
- La red del gateway admite pocas conexiones a la vez (hasta 4 dispositivos por defecto).
- `MODO_AP 0` permite usar la misma lógica conectando el gateway a una red existente (con NTP); la laptop entra por la IP
  que muestra el monitor serie o por `http://gemelo-gateway.local`.
