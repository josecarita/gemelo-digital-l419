# Contrato de datos MQTT — Gemelo digital

> Nota: este documento se escribió para la arquitectura anterior (gateway → Mosquitto local). Los **campos de los mensajes siguen vigentes**; en la arquitectura actual los publica el puente en EMQX con el mismo tópico y se agregan `id` y `gw_ms` (ver [`api_gateway.md`](api_gateway.md)). El nodo 3 (gas) se retiró.

Este documento describe cómo llegan los datos de los sensores al servidor y qué formato tienen.
Los ejemplos listos para usar como datos de prueba están en [`ejemplos_mensajes.json`](ejemplos_mensajes.json).

## 1. Cómo llegan los datos

```
Nodos ESP32 ──ESP-NOW──► Gateway ESP32 ──MQTT──► Mosquitto (laptop:1883) ──► interfaz / Telegraf
```

- El gateway **publica** un mensaje MQTT por cada paquete que recibe de un nodo.
- La interfaz **se suscribe** a Mosquitto para recibirlos.
- Cada mensaje trae **un solo sensor**. Los nodos envían por separado y a ritmos distintos.
- QoS 0, sin `retain` (excepto el estado del gateway).

### Tópicos

```
utec/gemelo/<grupo>/nodo<id>/<tipo>
```

| Nodo | Sensor | Tópico | Frecuencia de envío |
|---|---|---|---|
| 1 | CO₂ (MH-Z19) | `utec/gemelo/<grupo>/nodo1/co2` | cada 5 s |
| 2 | Audio (INMP441) | `utec/gemelo/<grupo>/nodo2/audio` | cada ~1 s |
| 3 | Gas (MQ-2) | `utec/gemelo/<grupo>/nodo3/gas` | (nodo aún no implementado) |
| 4 | Luz (BH1750) | `utec/gemelo/<grupo>/nodo4/luz` | cada 10 s, o al momento si cambian las luces |
| 5 | Conteo de personas (MLX90640) | `utec/gemelo/<grupo>/nodo5/termico` | cada 5 s, o al momento si alguien cruza |
| 6 | Puerta (KY-024) | `utec/gemelo/<grupo>/nodo6/magnetico` | cada 10 s, o al momento si se abre/cierra |
| 7 | Ambiente (BME280) | `utec/gemelo/<grupo>/nodo7/ambiente` | cada 10 s |
| — | Estado del gateway | `utec/gemelo/<grupo>/gateway/estado` | al conectar / desconectar |

- `<grupo>` es el valor de `GRUPO` en el gateway (provisional: `grupoX`).
- Para recibir todo: suscribirse a `utec/gemelo/<grupo>/#`.
- **`gateway/estado` NO es JSON**: es texto plano `online` u `offline` (con `retain`; `offline` lo publica el broker automáticamente si el gateway se cae).

## 2. Formato del mensaje

El payload es **un JSON en una sola línea**, codificado en UTF-8.

### Campos comunes (todos los sensores)

| Campo | Tipo | Descripción |
|---|---|---|
| `nodo` | entero | id del nodo (1–7) |
| `mac` | texto | MAC del ESP32 que envió, `"AA:BB:CC:DD:EE:FF"` |
| `seq` | entero | número de paquete del nodo; vuelve a 0 si el nodo se reinicia |
| `ts` | entero o `null` | hora UTC de recepción en **milisegundos Unix** (como `Date.now()`); `null` si el gateway aún no sincronizó NTP |
| `uptime_ms` | entero | ms desde que se encendió el nodo |
| `perdidos` | entero | paquetes perdidos acumulados de ese nodo desde que arrancó el gateway |
| `tipo` | texto | `co2`, `audio`, `gas`, `luz`, `termico`, `magnetico`, `ambiente` |
| `anomalias` | texto | anomalías activas separadas por `\|`, o `"NINGUNA"` |
| `anom_bits` | entero | las mismas anomalías como bits |

### CO₂ — `tipo: "co2"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `co2_ppm` | entero | ppm. `-1` = sensor no responde, `-2` = checksum inválido |
| `delta_30s` | entero | cambio en ppm en los últimos 30 s |
| `temp_c` | entero o `null` | °C aproximada interna del sensor |
| `calentando` | 0/1 | 1 durante los 3 min iniciales (datos no confiables) |
| `nivel` | texto | `NORMAL`, `ALERTA`, `CRITICO`, `CALENTANDO`, `SIN_DATO` |

Anomalías: `FALLO_SENSOR`, `CO2_PICO_RAPIDO`, `CO2_ALERTA_VENTILACION`, `CO2_CRITICO`.

### Audio — `tipo: "audio"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `leq_db` | decimal | dB SPL, nivel equivalente del último segundo |
| `lmax_db` | decimal | dB SPL, máximo de bloques de 32 ms |
| `pico_db` | decimal | dB SPL, pico de muestra |
| `base_db` | decimal | dB SPL, ruido de fondo estimado |
| `freq_dom_hz` | decimal | Hz, frecuencia dominante |
| `tonal` | decimal | 0 a 1 (1 = sonido muy tonal, ej. máquina) |
| `bloques_fuertes` | entero | bloques de 32 ms sobre el umbral |
| `calibrando` | 0/1 | 1 durante los primeros ~5 s |

Anomalías: `FALLO_AUDIO`, `RUIDO_IMPACTO`, `RUIDO_FUERTE_SOSTENIDO`, `RUIDO_MECANICO_CONSTANTE`.

### Gas — `tipo: "gas"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `v_ao` | decimal | V, salida analógica del MQ-2 |
| `rs_r0` | decimal o `null` | índice relativo: 1 = aire limpio, menor = presencia de gas |
| `do_alarma` | 0/1 | 1 si la salida digital del módulo indica gas |
| `calentando` | 0/1 | 1 durante el calentamiento / calibración |

Anomalías: `FALLO_SENSOR`, `GAS_DETECTADO`.

### Luz — `tipo: "luz"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `lux` | decimal | lux promedio (medido en el techo) |
| `lux_min` | decimal | lux mínimo de la ventana |
| `lux_max` | decimal | lux máximo de la ventana |
| `lux_mesa_est` | decimal | lux estimado sobre la mesa |
| `luces_cambio` | entero | `+1` encendido brusco, `-1` apagado brusco, `0` sin cambio |

Anomalías: `FALLO_SENSOR`, `ILUMINACION_BAJA`.

### Conteo de personas — `tipo: "termico"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `entradas` | entero | personas que entraron desde el mensaje anterior |
| `salidas` | entero | personas que salieron desde el mensaje anterior |
| `ocupacion_est` | entero | ocupación estimada acumulada (nunca negativa) |
| `personas_en_vista` | entero | máximo de personas vistas a la vez |
| `cruces_dudosos` | entero | cruces contados con baja confianza |
| `t_fondo` | decimal | °C, temperatura media del fondo |
| `t_max` | decimal | °C, temperatura máxima vista |
| `calibrando` | 0/1 | 1 mientras aprende el fondo (~3 s) |

Anomalías: `FALLO_SENSOR`, `CONTEO_CORREGIDO`, `OBJETO_ESTATICO`.

> `entradas` y `salidas` son **incrementos** (se suman); `ocupacion_est` es el **total** actual.

### Puerta — `tipo: "magnetico"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `puerta_abierta` | 0/1 | estado actual (0 = cerrada, 1 = abierta) |
| `aperturas` | entero | veces que se abrió desde el mensaje anterior |
| `seg_abierta` | decimal | segundos abierta desde el mensaje anterior |
| `campo_raw` | entero | lectura analógica 0–4095 (diagnóstico) |

Anomalías: `FALLO_SENSOR`, `PUERTA_ABIERTA_PROLONGADA`.

### Ambiente — `tipo: "ambiente"`

| Campo | Tipo | Unidad / valores |
|---|---|---|
| `temp_c` | decimal o `null` | °C |
| `hum_pct` | decimal o `null` | % humedad relativa |
| `pres_hpa` | decimal o `null` | hPa |

Anomalías: `FALLO_SENSOR`, `TEMP_FUERA_CONFORT`, `HUMEDAD_ALTA`, `CAMBIO_RAPIDO_TEMP`.

## 3. Reglas importantes

- **`null`**: cualquier campo decimal puede venir `null` si el sensor falla. `ts` es `null` antes de la sincronización NTP: en ese caso usar la hora de llegada.
- **Valores 0/1** llegan como números, no como `true`/`false`.
- **Estado actual de la sala**: guardar el último mensaje de cada tópico.
- **Nodo caído**: si un tópico no recibe mensajes en más de ~1 min, el nodo está desconectado.
- **`seq` que retrocede** = el nodo se reinició.

## 4. Cómo conectarse

- **Grafana** (ya configurado en `servidor_iot/`): Telegraf guarda cada mensaje en InfluxDB, bucket `gemelo`. Measurement = `tipo`; tags = `nodo`, `mac`, `grupo`; los demás campos son fields.
- **Web propia**: un navegador no puede conectarse al puerto 1883 (TCP). Opciones:
  1. Habilitar MQTT sobre WebSockets en `mosquitto.conf` (`listener 9001` + `protocol websockets`, y publicar el puerto 9001 en `docker-compose.yml`), y usar la librería `mqtt.js`.
  2. Hacer un backend (Node/Python) que se suscriba por el 1883 y reenvíe los datos a la web.

## 5. Probar sin el hardware

Ver todo lo que llega:
```bash
mosquitto_sub -h localhost -t "utec/gemelo/grupoX/#" -v
```

Publicar un mensaje de prueba (cualquier ejemplo de [`ejemplos_mensajes.json`](ejemplos_mensajes.json)):
```bash
mosquitto_pub -h localhost -t "utec/gemelo/grupoX/nodo1/co2" -m '{"nodo":1,"mac":"AA:BB:CC:DD:EE:01","seq":152,"ts":1762963200123,"uptime_ms":760512,"perdidos":0,"tipo":"co2","co2_ppm":845,"delta_30s":12,"temp_c":24,"calentando":0,"nivel":"NORMAL","anomalias":"NINGUNA","anom_bits":0}'
```
