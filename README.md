# Gemelo Digital del Aula L419 – UTEC

Red de sensores IoT con ESP32 que mide en tiempo real las condiciones del aula L419 y guarda su historial en la nube.

![Estado: prototipo en desarrollo](https://img.shields.io/badge/estado-prototipo%20en%20desarrollo-orange)
![ESP32](https://img.shields.io/badge/hardware-ESP32-blue)
![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)

## Overview

This repository contains the current progress of an IoT instrumentation system for classroom L419 at UTEC (Lima, Peru),
built as the first layer of a digital twin. Six ESP32 sensor nodes measure CO₂, noise, illuminance, occupancy, door
state and temperature/humidity/pressure, and send binary packets over ESP-NOW to a shared ESP32 gateway that stores them
in flash and serves them over a local HTTP API. A second ESP32 (the *bridge*) reads the gateway, publishes each record
to EMQX Serverless over MQTT/TLS, and an EMQX rule stores it in Supabase (PostgreSQL), where a web dashboard reads it.
The system was specified with NASA systems engineering practices and modeled in SysML with Gaphor.
**Status: working prototype.** It is not yet a complete digital twin: permanent installation, on-site calibration,
analytics and prediction are still pending.

---

## Contenido

1. [Qué es y para qué sirve](#qué-es-y-para-qué-sirve)
2. [Arquitectura](#arquitectura)
3. [Sensores, nodos y materiales](#sensores-nodos-y-materiales)
4. [Cómo funciona, paso a paso](#cómo-funciona-paso-a-paso)
5. [Formato de los datos](#formato-de-los-datos)
6. [API HTTP del gateway](#api-http-del-gateway)
7. [Decisión de diseño: gateway común y puente separado](#decisión-de-diseño-gateway-común-y-puente-separado)
8. [Cómo replicarlo](#cómo-replicarlo)
9. [Pruebas y resultados](#pruebas-y-resultados)
10. [Limitaciones y próximos pasos](#limitaciones-y-próximos-pasos)
11. [Evolución del proyecto](#evolución-del-proyecto)
12. [Ingeniería de sistemas](#ingeniería-de-sistemas)
13. [Equipo y créditos](#equipo-y-créditos)
14. [Estructura del repositorio](#estructura-del-repositorio)

---

## Qué es y para qué sirve

Hoy no se registra nada de lo que pasa en el aula L419: no se sabe si el CO₂ sube en una clase llena, si la luz sobre las
mesas alcanza el mínimo recomendado, cuánta gente entra o cuánto tiempo queda la puerta abierta. Sin datos, las decisiones
sobre ventilación, iluminación o aforo se toman a ojo.

El proyecto instrumenta el aula con sensores para tener:

- **Estado en tiempo real** de seis grupos de variables: calidad del aire (CO₂), ruido, iluminación, ocupación, estado de la
  puerta y ambiente (temperatura, humedad y presión).
- **Historial** de mediciones y de *anomalías* (por ejemplo `CO2_CRITICO`, `ILUMINACION_BAJA`, `PUERTA_ABIERTA_PROLONGADA`).
- **Acceso** desde la red local del aula y, de forma opcional, desde cualquier lugar con internet.

Es la capa de adquisición de un gemelo digital. Todavía no incluye un modelo que simule o prediga el comportamiento del aula.

## Arquitectura

![Diagrama de bloques](docs/img/diagrama_bloques.png)

```mermaid
flowchart LR
    subgraph AULA["Aula L419 (sin internet)"]
        N1["Nodo 1<br/>CO₂ · MH-Z1911A"]
        N2["Nodo 2<br/>Ruido · INMP441"]
        N4["Nodo 4<br/>Luz · BH1750"]
        N5["Nodo 5<br/>Ocupación · MLX90640"]
        N6["Nodo 6<br/>Puerta · KY-024"]
        N7["Nodo 7<br/>Ambiente · BME280"]
        GW["gateway_ap (ESP32)<br/>flash + red Wi-Fi + API HTTP"]
        PU["puente_emqx (ESP32)"]
        LAP["Laptop / otros grupos<br/>(opcional)"]
        N1 & N2 & N4 & N5 & N6 & N7 -- "ESP-NOW 2,4 GHz, canal 1" --> GW
        PU -- "Wi-Fi + HTTP cada 30 s" --> GW
        LAP -. "Wi-Fi + HTTP" .-> GW
    end
    subgraph NUBE["En internet (capa opcional)"]
        EMQX["EMQX Serverless<br/>MQTT/TLS 8883"]
        SB["Supabase<br/>PostgreSQL"]
        UI["Interfaz web"]
        EMQX -- "regla automática" --> SB
        SB -- "lectura + tiempo real" --> UI
    end
    PU -- "Wi-Fi de la universidad<br/>MQTT/TLS" --> EMQX
```

| Tramo | Tecnología | Qué viaja |
|---|---|---|
| Nodo → gateway | ESP-NOW (2,4 GHz, canal 1) | Paquete binario con cabecera de 11 bytes |
| Gateway → puente | Wi-Fi propio del gateway + HTTP | Registros JSON numerados (`/api/datos?desde=N`) |
| Puente → EMQX | Wi-Fi de la universidad + MQTT sobre TLS (8883) | Un JSON por registro en `utec/gemelo/<grupo>/nodo<id>/<tipo>` |
| EMQX → Supabase | Regla de EMQX + conector HTTP | Fila en la tabla `mediciones` |
| Supabase → interfaz | API de Supabase (solo lectura) + Realtime | Últimos valores e historial |

## Sensores, nodos y materiales

Un ESP32 por sensor. El `id` de cada nodo coincide con `NODO_ID` en su firmware.

| Nodo | Sensor | Interfaz | Mide | Anomalías que reporta |
|---|---|---|---|---|
| 1 | MH-Z1911A (NDIR) | UART | CO₂ en ppm; nivel `NORMAL` / `ALERTA` / `CRITICO` | pico rápido, ventilación, crítico, fallo |
| 2 | INMP441 | I2S | Ruido en dB (Leq, máximo, pico), impactos, ruido sostenido | impacto, sostenido, mecánico, fallo |
| 3 | ~~MQ-2 (gas)~~ | — | **Retirado**; el `id` queda reservado | — |
| 4 | BH1750 (GY-302) | I2C | Lux en el techo y estimación sobre la mesa; cambio de luces | iluminación baja, fallo |
| 5 | MLX90640 32×24 | I2C | Entradas, salidas y ocupación estimada (cámara térmica en el marco de la puerta) | conteo corregido, objeto estático, fallo |
| 6 | KY-024 (Hall) + imán | ADC | Puerta abierta/cerrada, aperturas, tiempo abierta | puerta abierta prolongada, fallo |
| 7 | BME280 | I2C | Temperatura, humedad relativa, presión | fuera de confort, humedad alta, cambio rápido, fallo |

Cada nodo mide cada 1 a 10 s según la variable, resume la ventana de lecturas (promedio, mínimo y máximo) y calcula sus
anomalías antes de enviar. Los umbrales están al inicio de cada sketch (por ejemplo CO₂: alerta 1000 ppm, crítico 1500 ppm;
luz sobre la mesa: mínimo 300 lx; confort térmico: 20–26 °C).

### Lista de materiales

| Cant. | Componente | Uso |
|---|---|---|
| 8 | ESP32 DevKit V1 (ESP-WROOM-32) | 6 nodos + 1 gateway + 1 puente |
| 1 | MH-Z1911A | CO₂ (nodo 1) |
| 1 | INMP441 | Micrófono I2S (nodo 2) |
| 1 | BH1750 (GY-302) | Iluminancia (nodo 4) |
| 1 | MLX90640 32×24 | Cámara térmica (nodo 5) |
| 1 | KY-024 + imán | Sensor Hall de la puerta (nodo 6) |
| 1 | BME280 (GY-BME280) | Temperatura, humedad y presión (nodo 7) |
| 8 | Fuente USB de 5 V + cable | Alimentación de cada ESP32 |
| — | Cables Dupont, protoboard | Conexiones de prueba |
| 6 | Cajas impresas en 3D | Montaje de los nodos (diseño de Fabricio Olaguibel y Raúl Uribe) |

<p align="center">
  <img src="docs/img/caja_abierta.jpg" alt="Render de la caja de un nodo, abierta" width="45%">
  <img src="docs/img/caja_cerrada.jpg" alt="Render de la caja de un nodo, cerrada" width="45%">
</p>

## Cómo funciona, paso a paso

![Diagrama de flujo de una medición](docs/img/diagrama_flujo.png)

1. **Nodo.** El sensor mide cada 1–10 s. El ESP32 calcula promedios y anomalías, arma un paquete binario
   ([`paquetes.h`](firmware/common/paquetes.h)) y lo envía por ESP-NOW a la MAC del gateway. Al arrancar busca la red
   del gateway para usar su mismo canal; si no la encuentra usa el canal 1.
2. **Gateway** ([`gateway_ap.ino`](firmware/gateway_ap/gateway_ap.ino)). Recibe el paquete, valida versión, tipo y tamaño,
   detecta paquetes perdidos con `seq`, lo convierte en JSON con un `id` consecutivo y lo guarda en flash (LittleFS, dos
   archivos que rotan; ≈40 min de datos con todos los nodos). Crea su propia red Wi-Fi, sirve una página de monitoreo en
   vivo y la API HTTP. Tras un reinicio recupera el último `id` e informa el motivo del reinicio.
3. **Puente** ([`puente_emqx.ino`](firmware/puente_emqx/puente_emqx.ino)). Cada 30 s se conecta a la red del gateway (por
   BSSID), le entrega la hora de internet (`/api/hora`) y descarga los registros nuevos (`/api/datos?desde=<último id>`).
   Luego cambia a la red de la universidad y publica cada registro en EMQX por MQTT/TLS. Guarda el último `id` publicado en
   NVS para no duplicar tras un reinicio y limita el audio a un dato cada 10 s (salvo que traiga una anomalía).
4. **EMQX Serverless.** Recibe los mensajes en `utec/gemelo/<grupo>/nodo<id>/<tipo>`. Una regla los reenvía a Supabase.
5. **Supabase.** La función `insertar_medicion` guarda cada mensaje en la tabla `mediciones`. La vista `ultimos` da el
   estado actual del aula. Los datos con más de 7 días se borran automáticamente.
6. **Interfaz web.** Lee Supabase con una clave de solo lectura y recibe las filas nuevas en tiempo real. También puede leer
   directamente al gateway cuando está en su red.

<p align="center">
  <img src="docs/img/interfaz_emqx.jpg" alt="Interfaz web conectada a EMQX" width="90%">
</p>

## Formato de los datos

### Paquete ESP-NOW (binario)

Todos los paquetes empiezan con la misma cabecera de **11 bytes** (`struct Cabecera` en
[`firmware/common/paquetes.h`](firmware/common/paquetes.h)), seguida del cuerpo propio de cada sensor:

| Campo | Tipo | Bytes | Descripción |
|---|---|---|---|
| `version` | `uint8_t` | 1 | Versión del protocolo (`PROTO_VERSION = 1`) |
| `tipo` | `uint8_t` | 1 | `1` CO₂, `2` audio, `3` gas, `4` luz, `5` térmico, `6` magnético, `7` ambiente |
| `nodo_id` | `uint8_t` | 1 | Identificador único del nodo |
| `seq` | `uint32_t` | 4 | Contador de paquetes; el gateway lo usa para contar pérdidas |
| `uptime_ms` | `uint32_t` | 4 | `millis()` del nodo |

`paquetes.h` debe ser **idéntico** en todos los nodos y en el gateway. Cada sketch lleva una copia en su carpeta (el IDE de
Arduino lo exige); la versión de referencia está en `firmware/common/`.

### Mensaje JSON

El gateway convierte cada paquete en una línea JSON. Ejemplo real de un mensaje del nodo de CO₂:

```json
{"id":11001,"nodo":1,"seq":706,"ts":1795553454735,"gw_ms":3238958,"perdidos":0,"tipo":"co2",
 "co2_ppm":634,"delta_30s":-10,"temp_c":31,"calentando":0,"nivel":"NORMAL",
 "anomalias":"NINGUNA","anom_bits":0}
```

| Campo común | Significado |
|---|---|
| `id` | Número consecutivo asignado por el gateway |
| `nodo`, `tipo`, `seq` | Copiados de la cabecera |
| `ts` | Hora UTC de recepción en ms Unix (`null` si el gateway aún no tiene hora; el puente la estima con `gw_ms`) |
| `gw_ms` | `millis()` del gateway al recibir |
| `perdidos` | Paquetes perdidos acumulados de ese nodo |
| `anomalias` / `anom_bits` | Anomalías activas como texto (`A\|B`) y como bits |

El gateway también incluye un campo `mac` con la dirección del nodo emisor. Los campos de cada sensor están en
[`docs/formato_mensajes.md`](docs/formato_mensajes.md) y hay ejemplos en
[`docs/ejemplos_mensajes.json`](docs/ejemplos_mensajes.json).

## API HTTP del gateway

Disponible en `http://192.168.4.1` (o `http://gemelo-gateway.local`) para cualquier dispositivo conectado a la red Wi-Fi
del gateway. Todas las rutas son `GET` y tienen CORS habilitado.

| Ruta | Respuesta | Uso |
|---|---|---|
| `/` | HTML | Página de monitoreo en vivo: último mensaje de cada nodo, registros guardados, memoria, motivo del último reinicio |
| `/api/ultimos` | JSON | Último mensaje de cada nodo y segundos desde que llegó (`hace_s`) |
| `/api/datos?desde=N&max=M` | JSONL | Registros con `id > N` (máximo `M`); `&descargar=1` lo baja como archivo |
| `/api/estado` | JSON | `id_ultimo`, uso de flash, descartados, si tiene hora, `gw_ms` |
| `/api/hora?epoch_ms=T` | JSON | Entrega la hora al gateway (no tiene internet) |

Detalle y ejemplos: [`docs/api_gateway.md`](docs/api_gateway.md). Para trabajar sin hardware,
[`tools/simulador_gateway.py`](tools/simulador_gateway.py) imita esta API en `http://localhost:8000`, y
[`tools/laptop_descarga.py`](tools/laptop_descarga.py) descarga los datos del gateway real a CSV.

<p align="center">
  <img src="docs/img/gateway_monitor.png" alt="Página de monitoreo del gateway" width="45%">
</p>

## Decisión de diseño: gateway común y puente separado

El gateway podría haber publicado directamente en EMQX, pero **no se hizo así a propósito**.

- `gateway_ap` es **código común de todos los grupos del curso**: cada grupo lee los mismos datos de forma local desde su
  red y su API, y agrega lo que necesita. Meter ahí la salida a internet (credenciales de la universidad y de EMQX, TLS,
  reintentos) lo habría convertido en código de un solo grupo, habría roto esa base compartida y, si la red de la
  universidad fallaba, podía dejar a los demás sin acceso local a los datos.
- Por eso la salida a internet vive en un **ESP32 aparte, el puente**, que lee al gateway igual que lo haría una laptop:
  por su red Wi-Fi y su API. El gateway no sabe que el puente existe.
- **La nube queda como una capa opcional.** Si el puente o internet fallan, el gateway sigue recibiendo y guardando; cuando
  el puente vuelve, continúa desde el último `id` publicado.
- **Costo:** un ESP32 más y 30–60 s de retraso, porque un ESP32 solo puede estar conectado a una red Wi-Fi a la vez y el
  puente tiene que alternar entre la red del gateway y la de la universidad.

## Cómo replicarlo

### 1. Hardware y conexiones

| Nodo | Pines del ESP32 |
|---|---|
| CO₂ (MH-Z1911A) | UART2: RX = GPIO 16 (al TX del sensor), TX = GPIO 17 (al RX del sensor) |
| Ruido (INMP441) | I2S: SCK = GPIO 26, WS = GPIO 25, SD = GPIO 33 |
| Luz, ocupación, ambiente | I2C: SDA = GPIO 21, SCL = GPIO 22 |
| Puerta (KY-024) | Salida AO a GPIO 34 (tiene que ser un pin de ADC1, porque ADC2 no funciona con la radio activa) |

Todos los ESP32 se alimentan por USB de 5 V. Si un sensor I2C no responde, escanear el bus antes de tocar el código
(ver [problemas resueltos](#problemas-resueltos)).

### 2. Software

- **Arduino IDE 2** (o `arduino-cli`) con el núcleo **esp32 de Espressif** (probado con 3.3.x). Placa: *ESP32 Dev Module*.
- Librerías (Gestor de librerías):

  | Sketch | Librería |
  |---|---|
  | `nodo_luz` | **BH1750** (Christopher Laws) |
  | `nodo_termico` | **Adafruit MLX90640** |
  | `nodo_ambiente` | **Adafruit BME280** (+ Adafruit Unified Sensor, Adafruit BusIO) |
  | `puente_emqx` | **PubSubClient** (Nick O'Leary) |
  | resto | Solo librerías del núcleo ESP32 (`esp_now`, `WiFi`, `WebServer`, `LittleFS`, `HTTPClient`, `Preferences`) |

### 3. Configurar `secrets.h`

Cada carpeta de firmware tiene un `secrets.example.h`. Copiarlo como `secrets.h` **en la misma carpeta** y completarlo.
`secrets.h` está en `.gitignore`.

```cpp
// firmware/gateway_ap/secrets.h
#define SECRET_AP_SSID   "GEMELO-L419"
#define SECRET_AP_PASS   "una-clave-de-8-o-mas"

// firmware/nodos/<nodo>/secrets.h
#define SECRET_GATEWAY_MAC   {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x01}   // MAC STA del gateway
#define SECRET_GATEWAY_SSID  "GEMELO-L419"

// firmware/puente_emqx/secrets.h
#define SECRET_GW_SSID   "GEMELO-L419"
#define SECRET_GW_PASS   "una-clave-de-8-o-mas"
#define SECRET_GW_BSSID  {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x02}      // MAC del gateway con el último byte + 1
#define SECRET_NET_SSID  "red-con-internet"
#define SECRET_NET_PASS  "clave"
#define SECRET_MQTT_HOST "xxxxxxxx.ala.us-east-1.emqxsl.com"
#define SECRET_MQTT_USER "usuario_que_solo_publica"
#define SECRET_MQTT_PASS "clave"
static const char SECRET_CA_CERT[] = R"CA(-----BEGIN CERTIFICATE-----
...
-----END CERTIFICATE-----)CA";
```

### 4. Orden de carga del firmware

1. **Gateway** (`firmware/gateway_ap`). En el monitor serie (115200) anotar la MAC STA y comprobar
   `Red propia: SSID=... canal=1 IP=192.168.4.1`.
2. **Nodos** (`firmware/nodos/nodo_*`), con la MAC del gateway en su `secrets.h`. Revisar en `http://192.168.4.1` que
   aparezca cada nodo. El nodo térmico necesita la puerta despejada unos 3 s al encender (calibra el fondo) y el de audio,
   silencio los primeros 5 s.
3. **Nube** (opcional): crear la tabla en Supabase y la regla en EMQX siguiendo [`cloud/README.md`](cloud/README.md).
4. **Puente** (`firmware/puente_emqx`), con el BSSID del gateway y los datos de EMQX. Para probar sin cuenta de EMQX, compilar
   con `-DPRUEBA_BROKER_PUBLICO` (publica en `test.mosquitto.org`).

### 5. Supabase y EMQX (resumen)

- **Supabase:** ejecutar [`cloud/supabase_setup.sql`](cloud/supabase_setup.sql) en el SQL Editor. Crea la tabla
  `mediciones`, la función `insertar_medicion`, la vista `ultimos`, la lectura pública de solo lectura, la publicación en
  tiempo real y el borrado diario de datos con más de 7 días.
- **EMQX Serverless** (plan gratuito, gasto máximo $0): un usuario que solo publica (puente) y otro que solo se suscribe
  (interfaz); un conector HTTP hacia `https://xxxx.supabase.co/rest/v1/rpc/insertar_medicion` y la regla

  ```sql
  SELECT payload, topic FROM "utec/gemelo/+/+/+" WHERE regex_match(topic, '/nodo[0-9]+/')
  ```

  con el cuerpo `{"m": ${payload}, "topico": "${topic}"}`.

## Pruebas y resultados

Se probaron los seis sensores por separado y luego la cadena completa por tramos.

| Prueba | Resultado |
|---|---|
| Sensores individuales (6) | Todos entregan lecturas coherentes. El BME280 reportó al inicio `FALLO_SENSOR`; se corrigió la conexión I2C |
| **TC-07**: BH1750 → ESP32 → broker MQTT → cliente remoto | Un mensaje cada 5 s, sin pérdidas. **Aprobado** |
| Gateway con varios nodos (nodos → ESP-NOW → flash) | **2 849 registros** guardados, **0 descartados** |
| **TC-08**: descarga del puente cada 30 s y publicación en EMQX | Los datos llegaron a EMQX; se detectó la falla con lotes grandes (ver limitaciones) |
| **TC-09**: regla EMQX → Supabase → interfaz remota | Datos visibles en la interfaz remota; persistencia en Supabase en verificación |

<p align="center">
  <img src="docs/img/montaje_bh1750_esp32.jpg" alt="Montaje de prueba BH1750 + ESP32" width="32%">
  <img src="docs/img/interfaz_gateway_local.jpg" alt="Interfaz leyendo al gateway por HTTP" width="64%">
</p>

### Problemas resueltos

| Síntoma | Causa | Solución |
|---|---|---|
| El BH1750 leía −2 lx | Cables I2C defectuosos (el escáner no encontraba el sensor) | Cambiar los cables; el sensor apareció en 0x23 |
| El BME280 enviaba `FALLO_SENSOR` (valores `null`) | Mala conexión de SDA/SCL | Rehacer la conexión |
| El puente se conectaba al gateway de otro grupo | Dos gateways con el mismo nombre de red | Conectar por **BSSID** |
| EMQX rechazaba la conexión (código 4) | Usuario o clave incorrectos | Revisar las credenciales del usuario que publica |

## Limitaciones y próximos pasos

**Problema abierto:** el puente se atrasa o se detiene cuando descarga lotes de 150 registros, porque se agota la memoria
que necesita la conexión TLS. Está en revisión una mejora: lotes más pequeños, ciclo adaptable cuando hay atraso, pausas
entre publicaciones y reinicio automático si no publica en 5 minutos.

Otras limitaciones:

- Es un **prototipo en mesa**: falta la instalación definitiva de los nodos en el aula.
- Falta **calibrar en sitio** contra instrumentos patrón (TC-01) y la autonomía con batería (TC-06).
- La nube agrega 30–60 s de retraso; si el puente no publica durante más de ~40 min, el gateway empieza a descartar los
  datos más antiguos.
- Supabase guarda solo 7 días (plan gratuito).
- Aún no hay análisis ni predicción: todavía no es un gemelo digital completo.

Próximos pasos: corregir el puente, verificar la continuidad del historial en Supabase, instalar y calibrar los seis nodos
en conjunto y plantear un modelo predictivo para anticipar condiciones anómalas.

## Evolución del proyecto

**Primera arquitectura (entrega EC3).** El gateway publicaba por MQTT a un servidor en una laptop dentro del aula, con
Mosquitto (puerto 1883 sin cifrar), Telegraf, InfluxDB y Grafana. El código se conserva en
[`legacy/servidor_local/`](legacy/). Se reemplazó porque:

- dependía de que una laptop estuviera encendida en el aula y en la misma red que el gateway;
- los datos solo se podían ver desde esa red local;
- el broker no usaba cifrado ni usuarios separados.

En la versión actual el gateway guarda los datos por sí mismo y la salida a internet pasa por el puente, EMQX (TLS, usuarios
separados) y Supabase, accesibles desde cualquier lugar.

**Nodo de gas retirado.** El diseño original tenía siete nodos, incluido el nodo 3 con un sensor MQ-2 de gas y humo. Salió del
alcance de la versión final junto con su requisito (REQ-19). Su `id` queda reservado para no renumerar los demás nodos, por
eso los nodos son 1, 2, 4, 5, 6 y 7.

## Ingeniería de sistemas

El proyecto sigue el **NASA Systems Engineering Handbook** (NASA/SP-2016-6105 Rev. 2): las necesidades de los interesados se
traducen en requisitos técnicos, estos se descomponen en funciones lógicas y las funciones se asignan a una solución física,
con trazabilidad en ambos sentidos.

**Fases del ciclo de vida de la NASA y estado del proyecto:**

| Fase | Propósito | Evidencia | Estado |
|---|---|---|---|
| Pre-Fase A | Identificar la necesidad y explorar alternativas | Entrevista con el área de Infraestructura; decisión de construir un gemelo digital del aula | Completada |
| Fase A | Concepto y requisitos de alto nivel | Requisitos de sistema SR-01 a SR-11, alcance y MVP | Completada |
| Fase B | Diseño preliminar | Subsistemas, requisitos derivados, contexto y estructura lógica | Completada |
| Fase C | Diseño detallado y fabricación | Asignación de pines, firmware de nodos, gateway y puente, diseño de cajas | Completada |
| Fase D | Integración, pruebas y puesta en operación | Pruebas de los seis sensores, TC-07, gateway con varios nodos, publicación en EMQX e interfaz remota | **En curso** |
| Fase E | Operación y sostenimiento | Operación continua en el L419 | Pendiente |
| Fase F | Cierre | Documentación final y lecciones aprendidas | Pendiente |

### Modelo SysML en Gaphor

El modelo [`docs/sysml/Gemelo_Digital_L419_v4.gaphor`](docs/sysml/Gemelo_Digital_L419_v4.gaphor) se hizo en
[Gaphor](https://gaphor.org) y se organiza en tres niveles de abstracción (concepto, lógico y tecnológico) por tres pilares
(requisitos, comportamiento y estructura). Contiene **30 diagramas**, **31 requisitos técnicos** (REQ) derivados de **11
requisitos de sistema** (SR) y **9 casos de prueba** (TC-01 a TC-09), con relaciones *derive*, *satisfy*, *verify* y *trace*.

| Nivel | Diagramas principales |
|---|---|
| Concepto | Requisitos del interesado, casos de uso (operación IoT y administración), dominio y contexto |
| Lógico | Requisitos lógicos, trazabilidad SR → REQ, estructura y comportamiento funcional, estados del gateway |
| Tecnología | Requisitos técnicos, verificación (casos de prueba), IBD de cada nodo, del gateway, del puente y de los servicios en internet, flujo del nodo de luz |

![Navegación del modelo SysML](docs/sysml/diagramas/0_navegacion/Model_Navigation.png)

<p align="center">
  <img src="docs/sysml/diagramas/3_tecnologia/IBD_Gateway_ESP32.png" alt="IBD del gateway" width="49%">
  <img src="docs/sysml/diagramas/3_tecnologia/IBD_Puente_ESP32.png" alt="IBD del puente" width="49%">
</p>

Todos los diagramas exportados están en [`docs/sysml/diagramas/`](docs/sysml/diagramas/).

### Grafos de razonamiento

Para cada variable se construyó un grafo dirigido **causa → evento → efecto**, con recomendaciones para mitigar cada causa,
y un grafo integrado que muestra las causas comunes (por ejemplo, alta ocupación con ventilación inadecuada dispara a la vez
CO₂ alto, temperatura fuera de rango y humedad alta). Son la base de las reglas de anomalías de los nodos y de un futuro
sistema de recomendaciones. Imágenes y script generador en [`docs/grafos/`](docs/grafos/)
(G4, gas y humo, corresponde al nodo retirado).

![Grafo integrado](docs/grafos/G9_integrado.png)

### Gestión con Asana

El trabajo se organizó en un proyecto de **Asana** con una sección por etapa (alcance y requisitos, arquitectura, modelado en
Gaphor, simulación y datos, integración, testeo y validación, demostración, entregables y próximos pasos), un responsable
por tarea y fechas de entrega. El ciclo de vida de la NASA dio la estructura por fases; el día a día fue iterativo, con
reuniones de coordinación.

![Tablero de Asana (1/2)](docs/img/asana_tablero_1.jpg)
![Tablero de Asana (2/2)](docs/img/asana_tablero_2.jpg)

## Equipo y créditos

**Grupo 4 — Proyectos Interdisciplinarios 3 (PI3), UTEC, 2026**

| Integrante | Carrera | Rol |
|---|---|---|
| **José Carlos Carita Condorhuaman** | Ing. Electrónica | Sensores, firmware, comunicaciones e integración con la nube; grafos de razonamiento; modelo SysML en Gaphor |
| **Alessandra Silva** | Cs. de la Computación | Interfaz web (dashboard) y gestión en Asana |
| **Fabricio Olaguibel** | Ing. Mecatrónica | Cajas e integración de los nodos |
| **Raúl Uribe** | Ing. Mecatrónica | Cajas e integración de los nodos |

**Créditos**

- El **gateway** (`gateway_ap`) y la **base del firmware de los nodos** parten del código de compañeros de **otro grupo del
  curso PI3**. Nuestro grupo lo actualizó para que todos los grupos accedan a los datos de forma local y cada uno agregue lo
  que necesite; el puente, la integración con la nube y la documentación son propios del Grupo 4.
- La **interfaz web** es de **Alessandra Silva**; su código no está en este repositorio (aquí solo hay capturas).
- Cada grupo del curso eligió un enfoque para el gemelo digital; el nuestro fue **IoT**.

Contacto: José Carita — [GitHub](https://github.com/josecarita) · [Web](https://josecarita.github.io/) ·
[LinkedIn](https://www.linkedin.com/in/jose-carita/)

Licencia: [MIT](LICENSE).

## Estructura del repositorio

```
firmware/
  common/paquetes.h          formato binario común (referencia)
  nodos/nodo_co2/ ...        un sketch por sensor (co2, audio, luz, termico, magnetico, ambiente)
  gateway_ap/                gateway común: ESP-NOW -> flash -> red Wi-Fi + API HTTP
  puente_emqx/               puente: gateway (HTTP) -> EMQX (MQTT/TLS)
cloud/                       SQL de Supabase y configuración de EMQX (sin credenciales)
tools/                       simulador de la API del gateway y descarga a CSV
docs/
  img/                       diagramas, fotos y capturas
  sysml/                     modelo Gaphor y sus 30 diagramas exportados
  grafos/                    grafos causa -> evento -> efecto
  api_gateway.md, formato_mensajes.md, guia_puente_emqx_supabase.md, arquitectura_gateway_ap.md
legacy/servidor_local/       arquitectura anterior (Mosquitto, Telegraf, InfluxDB, Grafana)
```
