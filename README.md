# Classroom L419 Digital Twin – UTEC

ESP32 IoT sensor network that measures the conditions of classroom L419 in real time and stores their history in the cloud.

![Status: prototype in development](https://img.shields.io/badge/status-prototype%20in%20development-orange)
![ESP32](https://img.shields.io/badge/hardware-ESP32-blue)
![MIT license](https://img.shields.io/badge/license-MIT-green)

**Status: working prototype.** This is the data-acquisition layer of a digital twin, not a complete digital twin yet:
permanent installation, on-site calibration, analytics and prediction are still pending.

> Code comments, firmware messages, the diagrams and the supporting documents in `docs/` are in Spanish, the language of
> the course.

---

## Contents

1. [What it is and why](#what-it-is-and-why)
2. [Architecture](#architecture)
3. [Sensors, nodes and bill of materials](#sensors-nodes-and-bill-of-materials)
4. [How it works, step by step](#how-it-works-step-by-step)
5. [Data format](#data-format)
6. [Gateway HTTP API](#gateway-http-api)
7. [Design decision: shared gateway and separate bridge](#design-decision-shared-gateway-and-separate-bridge)
8. [How to replicate it](#how-to-replicate-it)
9. [Tests and results](#tests-and-results)
10. [Limitations and next steps](#limitations-and-next-steps)
11. [Project evolution](#project-evolution)
12. [Systems engineering](#systems-engineering)
13. [Team and credits](#team-and-credits)
14. [Repository structure](#repository-structure)

---

## What it is and why

Nothing that happens in classroom L419 is recorded today: nobody knows whether CO₂ rises during a full class, whether the
light on the desks reaches the recommended minimum, how many people come in, or how long the door stays open. Without data,
decisions about ventilation, lighting or room capacity are made by guesswork.

The project instruments the classroom with sensors to provide:

- **Real-time status** of six groups of variables: air quality (CO₂), noise, lighting, occupancy, door state and ambient
  conditions (temperature, humidity and pressure).
- **History** of measurements and *anomalies* (for example `CO2_CRITICO`, `ILUMINACION_BAJA`, `PUERTA_ABIERTA_PROLONGADA`).
- **Access** from the classroom's local network and, optionally, from anywhere with internet.

It is the acquisition layer of a digital twin. It does not yet include a model that simulates or predicts the behavior of
the classroom.

## Architecture

![Block diagram](docs/img/diagrama_bloques.png)

```mermaid
flowchart LR
    subgraph ROOM["Classroom L419 (no internet)"]
        N1["Node 1<br/>CO₂ · MH-Z1911A"]
        N2["Node 2<br/>Noise · INMP441"]
        N4["Node 4<br/>Light · BH1750"]
        N5["Node 5<br/>Occupancy · MLX90640"]
        N6["Node 6<br/>Door · KY-024"]
        N7["Node 7<br/>Ambient · BME280"]
        GW["gateway_ap (ESP32)<br/>flash + Wi-Fi network + HTTP API"]
        BR["puente_emqx (ESP32 bridge)"]
        LAP["Laptop / other teams<br/>(optional)"]
        N1 & N2 & N4 & N5 & N6 & N7 -- "ESP-NOW 2.4 GHz, channel 1" --> GW
        BR -- "Wi-Fi + HTTP every 30 s" --> GW
        LAP -. "Wi-Fi + HTTP" .-> GW
    end
    subgraph CLOUD["Internet (optional layer)"]
        EMQX["EMQX Serverless<br/>MQTT/TLS 8883"]
        SB["Supabase<br/>PostgreSQL"]
        UI["Web dashboard"]
        EMQX -- "automatic rule" --> SB
        SB -- "reads + realtime" --> UI
    end
    BR -- "University Wi-Fi<br/>MQTT/TLS" --> EMQX
```

| Link | Technology | Payload |
|---|---|---|
| Node → gateway | ESP-NOW (2.4 GHz, channel 1) | Binary packet with an 11-byte header |
| Gateway → bridge | Gateway's own Wi-Fi + HTTP | Numbered JSON records (`/api/datos?desde=N`) |
| Bridge → EMQX | University Wi-Fi + MQTT over TLS (8883) | One JSON per record on `utec/gemelo/<group>/nodo<id>/<type>` |
| EMQX → Supabase | EMQX rule + HTTP connector | One row in the `mediciones` table |
| Supabase → dashboard | Supabase API (read-only) + Realtime | Latest values and history |

## Sensors, nodes and bill of materials

One ESP32 per sensor. Each node's `id` matches `NODO_ID` in its firmware.

| Node | Sensor | Interface | Measures | Reported anomalies |
|---|---|---|---|---|
| 1 | MH-Z1911A (NDIR) | UART | CO₂ in ppm; level `NORMAL` / `ALERTA` / `CRITICO` | fast rise, ventilation, critical, failure |
| 2 | INMP441 | I2S | Noise in dB (Leq, max, peak), impacts, sustained noise | impact, sustained, mechanical, failure |
| 3 | ~~MQ-2 (gas)~~ | — | **Removed**; its `id` is reserved | — |
| 4 | BH1750 (GY-302) | I2C | Lux at the ceiling and estimate on the desks; lights switching | low illuminance, failure |
| 5 | MLX90640 32×24 | I2C | Entries, exits and estimated occupancy (thermal camera on the door frame) | corrected count, static object, failure |
| 6 | KY-024 (Hall) + magnet | ADC | Door open/closed, openings, time open | door open too long, failure |
| 7 | BME280 | I2C | Temperature, relative humidity, pressure | out of comfort range, high humidity, fast change, failure |

Each node samples every 1 to 10 s depending on the variable, summarizes the window of readings (mean, minimum and maximum)
and computes its anomalies before sending. Thresholds are at the top of each sketch (for example CO₂: alert at 1000 ppm,
critical at 1500 ppm; light on the desks: minimum 300 lx; thermal comfort: 20–26 °C).

### Bill of materials

| Qty. | Component | Use |
|---|---|---|
| 8 | ESP32 DevKit V1 (ESP-WROOM-32) | 6 nodes + 1 gateway + 1 bridge |
| 1 | MH-Z1911A | CO₂ (node 1) |
| 1 | INMP441 | I2S microphone (node 2) |
| 1 | BH1750 (GY-302) | Illuminance (node 4) |
| 1 | MLX90640 32×24 | Thermal camera (node 5) |
| 1 | KY-024 + magnet | Door Hall sensor (node 6) |
| 1 | BME280 (GY-BME280) | Temperature, humidity and pressure (node 7) |
| 8 | 5 V USB power supply + cable | Power for each ESP32 |
| — | Dupont wires, breadboard | Test wiring |
| 6 | 3D-printed enclosures | Node housings (designed by Fabricio Olaguibel, fabricated by Raúl Uribe) |

<p align="center">
  <img src="docs/img/caja_abierta.jpg" alt="Render of a node enclosure, open" width="45%">
  <img src="docs/img/caja_cerrada.jpg" alt="Render of a node enclosure, closed" width="45%">
</p>

## How it works, step by step

![Flow of one measurement (in Spanish)](docs/img/diagrama_flujo.png)

1. **Node.** The sensor samples every 1–10 s. The ESP32 computes averages and anomalies, builds a binary packet
   ([`paquetes.h`](firmware/common/paquetes.h)) and sends it over ESP-NOW to the gateway's MAC address. At boot it looks
   for the gateway's network to use the same channel; if it cannot find it, it uses channel 1.
2. **Gateway** ([`gateway_ap.ino`](firmware/gateway_ap/gateway_ap.ino)). It receives the packet, checks version, type and
   size, detects lost packets with `seq`, converts it to JSON with a sequential `id` and stores it in flash (LittleFS, two
   rotating files; ≈40 min of data with all nodes). It creates its own Wi-Fi network and serves a live monitoring page and
   the HTTP API. After a reboot it recovers the last `id` and reports the reset reason.
3. **Bridge** ([`puente_emqx.ino`](firmware/puente_emqx/puente_emqx.ino)). Every 30 s it joins the gateway's network (by
   BSSID), gives it the internet time (`/api/hora`) and downloads the new records (`/api/datos?desde=<last id>`). It then
   switches to the university network and publishes each record to EMQX over MQTT/TLS. It stores the last published `id`
   in NVS so nothing is duplicated after a reboot, and limits audio to one record every 10 s (unless it carries an anomaly).
4. **EMQX Serverless.** Receives the messages on `utec/gemelo/<group>/nodo<id>/<type>`. A rule forwards them to Supabase.
5. **Supabase.** The `insertar_medicion` function stores each message in the `mediciones` table. The `ultimos` view gives
   the current state of the classroom. Data older than 7 days is deleted automatically.
6. **Web dashboard.** Reads Supabase with a read-only key and receives new rows in real time. It can also read the gateway
   directly when connected to its network.

<p align="center">
  <img src="docs/img/interfaz_emqx.jpg" alt="Web dashboard connected to EMQX" width="90%">
</p>

## Data format

### ESP-NOW packet (binary)

Every packet starts with the same **11-byte** header (`struct Cabecera` in
[`firmware/common/paquetes.h`](firmware/common/paquetes.h)), followed by the sensor-specific body:

| Field | Type | Bytes | Description |
|---|---|---|---|
| `version` | `uint8_t` | 1 | Protocol version (`PROTO_VERSION = 1`) |
| `tipo` | `uint8_t` | 1 | `1` CO₂, `2` audio, `3` gas, `4` light, `5` thermal, `6` magnetic, `7` ambient |
| `nodo_id` | `uint8_t` | 1 | Unique node identifier |
| `seq` | `uint32_t` | 4 | Packet counter; the gateway uses it to count losses |
| `uptime_ms` | `uint32_t` | 4 | Node's `millis()` |

`paquetes.h` must be **identical** in every node and in the gateway. Each sketch keeps a copy in its own folder (the
Arduino IDE requires it); the reference version is in `firmware/common/`.

### JSON message

The gateway turns each packet into one JSON line. Real example from the CO₂ node:

```json
{"id":11001,"nodo":1,"seq":706,"ts":1795553454735,"gw_ms":3238958,"perdidos":0,"tipo":"co2",
 "co2_ppm":634,"delta_30s":-10,"temp_c":31,"calentando":0,"nivel":"NORMAL",
 "anomalias":"NINGUNA","anom_bits":0}
```

| Common field | Meaning |
|---|---|
| `id` | Sequential number assigned by the gateway |
| `nodo`, `tipo`, `seq` | Copied from the header (node, type, sequence) |
| `ts` | UTC reception time in Unix ms (`null` if the gateway has no time yet; the bridge estimates it from `gw_ms`) |
| `gw_ms` | Gateway's `millis()` at reception |
| `perdidos` | Accumulated lost packets for that node |
| `anomalias` / `anom_bits` | Active anomalies as text (`A\|B`) and as bit flags |

The gateway also includes a `mac` field with the sending node's address. The fields of each sensor are described in
[`docs/formato_mensajes.md`](docs/formato_mensajes.md) and there are examples in
[`docs/ejemplos_mensajes.json`](docs/ejemplos_mensajes.json) (both in Spanish).

## Gateway HTTP API

Available at `http://192.168.4.1` (or `http://gemelo-gateway.local`) for any device connected to the gateway's Wi-Fi
network. All routes are `GET` and have CORS enabled.

| Route | Response | Use |
|---|---|---|
| `/` | HTML | Live monitoring page: latest message per node, stored records, memory, last reset reason |
| `/api/ultimos` | JSON | Latest message per node and seconds since it arrived (`hace_s`) |
| `/api/datos?desde=N&max=M` | JSONL | Records with `id > N` (at most `M`); `&descargar=1` downloads them as a file |
| `/api/estado` | JSON | `id_ultimo`, flash usage, dropped records, whether it has the time, `gw_ms` |
| `/api/hora?epoch_ms=T` | JSON | Gives the time to the gateway (it has no internet) |

Details and examples: [`docs/api_gateway.md`](docs/api_gateway.md). To work without hardware,
[`tools/simulador_gateway.py`](tools/simulador_gateway.py) mimics this API at `http://localhost:8000`, and
[`tools/laptop_descarga.py`](tools/laptop_descarga.py) downloads the real gateway's data to CSV.

<p align="center">
  <img src="docs/img/gateway_monitor.png" alt="Gateway monitoring page" width="45%">
</p>

## Design decision: shared gateway and separate bridge

The gateway could have published directly to EMQX, but **this was avoided on purpose**.

- `gateway_ap` is **shared code for every team in the course**: each team reads the same data locally through its network
  and API, and adds whatever it needs. Putting the internet uplink there (university and EMQX credentials, TLS, retries)
  would have turned it into one team's code, broken that shared base and, if the university network failed, could have left
  the other teams without local access to the data.
- That is why the internet uplink lives in a **separate ESP32, the bridge**, which reads the gateway exactly as a laptop
  would: through its Wi-Fi network and its API. The gateway does not know the bridge exists.
- **The cloud is an optional layer.** If the bridge or the internet fails, the gateway keeps receiving and storing; when the
  bridge comes back, it resumes from the last published `id`.
- **Cost:** one more ESP32 and 30–60 s of latency, because an ESP32 can only be connected to one Wi-Fi network at a time
  and the bridge has to alternate between the gateway's network and the university's.

## How to replicate it

### 1. Hardware and wiring

| Node | ESP32 pins |
|---|---|
| CO₂ (MH-Z1911A) | UART2: RX = GPIO 16 (to the sensor's TX), TX = GPIO 17 (to the sensor's RX) |
| Noise (INMP441) | I2S: SCK = GPIO 26, WS = GPIO 25, SD = GPIO 33 |
| Light, occupancy, ambient | I2C: SDA = GPIO 21, SCL = GPIO 22 |
| Door (KY-024) | AO output to GPIO 34 (must be an ADC1 pin; ADC2 does not work while the radio is on) |

All ESP32 boards are powered over 5 V USB. If an I2C sensor does not respond, scan the bus before touching the code (see
[solved problems](#solved-problems)).

### 2. Software

- **Arduino IDE 2** (or `arduino-cli`) with the **Espressif esp32 core** (tested with 3.3.x). Board: *ESP32 Dev Module*.
- Libraries (Library Manager):

  | Sketch | Library |
  |---|---|
  | `nodo_luz` | **BH1750** (Christopher Laws) |
  | `nodo_termico` | **Adafruit MLX90640** |
  | `nodo_ambiente` | **Adafruit BME280** (+ Adafruit Unified Sensor, Adafruit BusIO) |
  | `puente_emqx` | **PubSubClient** (Nick O'Leary) |
  | others | ESP32 core libraries only (`esp_now`, `WiFi`, `WebServer`, `LittleFS`, `HTTPClient`, `Preferences`) |

### 3. Fill in `secrets.h`

Each firmware folder has a `secrets.example.h`. Copy it as `secrets.h` **in the same folder** and fill it in.
`secrets.h` is listed in `.gitignore`.

```cpp
// firmware/gateway_ap/secrets.h
#define SECRET_AP_SSID   "GEMELO-L419"
#define SECRET_AP_PASS   "a-password-of-8-or-more"

// firmware/nodos/<node>/secrets.h
#define SECRET_GATEWAY_MAC   {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x01}   // gateway's STA MAC
#define SECRET_GATEWAY_SSID  "GEMELO-L419"

// firmware/puente_emqx/secrets.h
#define SECRET_GW_SSID   "GEMELO-L419"
#define SECRET_GW_PASS   "a-password-of-8-or-more"
#define SECRET_GW_BSSID  {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x02}      // gateway MAC with the last byte + 1
#define SECRET_NET_SSID  "internet-network"
#define SECRET_NET_PASS  "password"
#define SECRET_MQTT_HOST "xxxxxxxx.ala.us-east-1.emqxsl.com"
#define SECRET_MQTT_USER "publish_only_user"
#define SECRET_MQTT_PASS "password"
static const char SECRET_CA_CERT[] = R"CA(-----BEGIN CERTIFICATE-----
...
-----END CERTIFICATE-----)CA";
```

### 4. Firmware upload order

1. **Gateway** (`firmware/gateway_ap`). In the serial monitor (115200) note the STA MAC and check
   `Red propia: SSID=... canal=1 IP=192.168.4.1`.
2. **Nodes** (`firmware/nodos/nodo_*`), with the gateway's MAC in their `secrets.h`. Check at `http://192.168.4.1` that
   each node shows up. The thermal node needs the doorway clear for about 3 s at power-up (background calibration) and the
   audio node needs silence for the first 5 s.
3. **Cloud** (optional): create the table in Supabase and the rule in EMQX following [`cloud/README.md`](cloud/README.md)
   (in Spanish; summary below).
4. **Bridge** (`firmware/puente_emqx`), with the gateway's BSSID and the EMQX settings. To test without an EMQX account,
   compile with `-DPRUEBA_BROKER_PUBLICO` (publishes to `test.mosquitto.org`).

### 5. Supabase and EMQX (summary)

- **Supabase:** run [`cloud/supabase_setup.sql`](cloud/supabase_setup.sql) in the SQL Editor. It creates the `mediciones`
  table, the `insertar_medicion` function, the `ultimos` view, public read-only access, the realtime publication and a
  daily job that deletes data older than 7 days.
- **EMQX Serverless** (free plan, spending limit $0): one user that can only publish (bridge) and another that can only
  subscribe (dashboard); an HTTP connector to `https://xxxx.supabase.co/rest/v1/rpc/insertar_medicion` and the rule

  ```sql
  SELECT payload, topic FROM "utec/gemelo/+/+/+" WHERE regex_match(topic, '/nodo[0-9]+/')
  ```

  with the body `{"m": ${payload}, "topico": "${topic}"}`.

## Tests and results

The six sensors were tested individually, then the full chain was tested link by link.

| Test | Result |
|---|---|
| Individual sensors (6) | All deliver consistent readings. The BME280 first reported `FALLO_SENSOR`; the I2C wiring was fixed |
| **TC-07**: BH1750 → ESP32 → MQTT broker → remote client | One message every 5 s, no losses. **Passed** |
| Gateway with several nodes (nodes → ESP-NOW → flash) | **2,849 records** stored, **0 dropped** |
| **TC-08**: bridge download every 30 s and publication to EMQX | Data reached EMQX; the failure with large batches was found (see limitations) |
| **TC-09**: EMQX rule → Supabase → remote dashboard | Data visible on the remote dashboard; persistence in Supabase under verification |

<p align="center">
  <img src="docs/img/montaje_bh1750_esp32.jpg" alt="Test setup: BH1750 + ESP32" width="32%">
  <img src="docs/img/interfaz_gateway_local.jpg" alt="Dashboard reading the gateway over HTTP" width="64%">
</p>

### Solved problems

| Symptom | Cause | Fix |
|---|---|---|
| The BH1750 read −2 lx | Faulty I2C wires (the scanner did not find the sensor) | Replace the wires; the sensor showed up at 0x23 |
| The BME280 sent `FALLO_SENSOR` (`null` values) | Bad SDA/SCL connection | Redo the wiring |
| The bridge connected to another team's gateway | Two gateways with the same network name | Connect by **BSSID** |
| EMQX rejected the connection (code 4) | Wrong username or password | Check the credentials of the publishing user |

## Limitations and next steps

**Open issue:** the bridge falls behind or stalls when it downloads batches of 150 records, because it runs out of the
memory the TLS connection needs. An improvement is under review: smaller batches, an adaptive cycle when behind, pauses
between publications and an automatic restart if nothing is published for 5 minutes.

Other limitations:

- It is a **bench prototype**: the nodes are not permanently installed in the classroom yet.
- **On-site calibration** against reference instruments (TC-01) and battery autonomy (TC-06) are still pending.
- The cloud adds 30–60 s of latency; if the bridge cannot publish for more than ~40 min, the gateway starts dropping the
  oldest data.
- Supabase keeps only 7 days (free plan).
- There is no analytics or prediction yet: it is not a complete digital twin.

Next steps: fix the bridge, verify the continuity of the history in Supabase, install and calibrate the six nodes together,
and develop a predictive model to anticipate abnormal conditions.

## Project evolution

**First architecture (EC3 deliverable).** The gateway published over MQTT to a server on a laptop inside the classroom,
running Mosquitto (port 1883, unencrypted), Telegraf, InfluxDB and Grafana. The code is kept in
[`legacy/servidor_local/`](legacy/). It was replaced because:

- it depended on a laptop being on in the classroom and on the same network as the gateway;
- the data could only be seen from that local network;
- the broker used no encryption and no separate users.

In the current version the gateway stores the data by itself, and the internet uplink goes through the bridge, EMQX (TLS,
separate users) and Supabase, reachable from anywhere.

**Gas node removed.** The original design had seven nodes, including node 3 with an MQ-2 gas and smoke sensor. It was left
out of the final scope together with its requirement (REQ-19). Its `id` is reserved so the other nodes keep their numbers,
which is why the nodes are 1, 2, 4, 5, 6 and 7.

## Systems engineering

The project follows the **NASA Systems Engineering Handbook** (NASA/SP-2016-6105 Rev. 2): stakeholder needs are turned
into technical requirements, these are decomposed into logical functions, and the functions are allocated to a physical
solution, with traceability in both directions.

**NASA life-cycle phases and project status:**

| Phase | Purpose | Evidence | Status |
|---|---|---|---|
| Pre-Phase A | Identify the need and explore alternatives | Interview with the Facilities department; decision to build a digital twin of the classroom | Completed |
| Phase A | Concept and high-level requirements | System requirements SR-01 to SR-11, scope and MVP | Completed |
| Phase B | Preliminary design | Subsystems, derived requirements, context and logical structure | Completed |
| Phase C | Detailed design and fabrication | Pin assignment, node, gateway and bridge firmware, enclosure design | Completed |
| Phase D | Integration, testing and commissioning | Tests of the six sensors, TC-07, gateway with several nodes, publication to EMQX and remote dashboard | **In progress** |
| Phase E | Operations and sustainment | Continuous operation in L419 | Pending |
| Phase F | Closeout | Final documentation and lessons learned | Pending |

### SysML model in Gaphor

The model [`docs/sysml/Gemelo_Digital_L419_v4.gaphor`](docs/sysml/Gemelo_Digital_L419_v4.gaphor) was built in
[Gaphor](https://gaphor.org) and is organized in three abstraction levels (concept, logical and technology) by three
pillars (requirements, behavior and structure). It contains **30 diagrams**, **31 technical requirements** (REQ) derived
from **11 system requirements** (SR) and **9 test cases** (TC-01 to TC-09), linked with *derive*, *satisfy*, *verify* and
*trace* relationships. Element names and descriptions are in Spanish.

| Level | Main diagrams |
|---|---|
| Concept | Stakeholder requirements, use cases (IoT operation and administration), domain and context |
| Logical | Logical requirements, SR → REQ traceability, functional structure and behavior, gateway states |
| Technology | Technical requirements, verification (test cases), IBD of each node, the gateway, the bridge and the internet services, light-node flow |

![SysML model navigation](docs/sysml/diagramas/0_navegacion/Model_Navigation.png)

<p align="center">
  <img src="docs/sysml/diagramas/3_tecnologia/IBD_Gateway_ESP32.png" alt="Gateway IBD" width="49%">
  <img src="docs/sysml/diagramas/3_tecnologia/IBD_Puente_ESP32.png" alt="Bridge IBD" width="49%">
</p>

All exported diagrams are in [`docs/sysml/diagramas/`](docs/sysml/diagramas/).

### Reasoning graphs

For each variable a directed **cause → event → effect** graph was built, with recommendations to mitigate each cause,
plus an integrated graph that shows common causes (for example, high occupancy with poor ventilation triggers high CO₂,
out-of-range temperature and high humidity at the same time). They are the basis of the nodes' anomaly rules and of a
future recommendation system. Images and the generator script are in [`docs/grafos/`](docs/grafos/) (G4, gas and smoke,
belongs to the removed node).

![Integrated graph](docs/grafos/G9_integrado.png)

### Project management with Asana

The work was organized in an **Asana** project with one section per stage (scope and requirements, architecture, Gaphor
modeling, simulation and data, integration, testing and validation, demonstration, deliverables and next steps), an owner
per task and due dates. The NASA life cycle gave the phase structure; day-to-day work was iterative, with coordination
meetings.

![Asana board (1/2)](docs/img/asana_tablero_1.jpg)
![Asana board (2/2)](docs/img/asana_tablero_2.jpg)

## Team and credits

**Group 4, section Theory 1 — Interdisciplinary Projects 3 (PI3), UTEC, 2026**

| Member | Program | Main responsibility |
|---|---|---|
| **José Carlos Carita Condorhuaman** | Electronics Engineering | Sensors, node, gateway and bridge firmware, communications and cloud integration (EMQX and Supabase); reasoning graphs and Gaphor model |
| **Alessandra Valeria Silva Ríos** | Computer Science | Digital twin web dashboard, cloud integration (EMQX and Supabase) and project management in Asana |
| **Fabricio Alberto Olaguibel Romero** | Mechatronics Engineering | Enclosure design and physical integration of the nodes, reasoning graphs and Gaphor model |
| **Raúl Alfredo Uribe Orbegoso** | Mechatronics Engineering | Enclosure fabrication and node integration, reasoning graphs and Gaphor model |

**Credits**

- The **sensor node firmware** and the **gateway** (`gateway_ap`) are based on code written by classmates in **another PI3
  team**. **José Carita** updated that code so that the sensors and the gateway work correctly and as intended, as a
  functional shared base for every team in the class: each team can access the data locally and add whatever it needs.
  The bridge, the cloud integration and the documentation are Group 4's own work.
- The **web dashboard** is by **Alessandra Silva**; its code is not in this repository (only screenshots).
- Each team in the course chose an approach for the digital twin; ours was **IoT**.

Contact: José Carita — [GitHub](https://github.com/josecarita) · [Website](https://josecarita.github.io/) ·
[LinkedIn](https://www.linkedin.com/in/jose-carita/)

License: [MIT](LICENSE).

## Repository structure

```
firmware/
  common/paquetes.h          shared binary format (reference)
  nodos/nodo_co2/ ...        one sketch per sensor (co2, audio, luz, termico, magnetico, ambiente)
  gateway_ap/                shared gateway: ESP-NOW -> flash -> Wi-Fi network + HTTP API
  puente_emqx/               bridge: gateway (HTTP) -> EMQX (MQTT/TLS)
cloud/                       Supabase SQL and EMQX setup (no credentials)
tools/                       gateway API simulator and CSV downloader
docs/
  img/                       diagrams, photos and screenshots
  sysml/                     Gaphor model and its 30 exported diagrams
  grafos/                    cause -> event -> effect graphs
  api_gateway.md, formato_mensajes.md, guia_puente_emqx_supabase.md, arquitectura_gateway_ap.md
legacy/servidor_local/       previous architecture (Mosquitto, Telegraf, InfluxDB, Grafana)
```
