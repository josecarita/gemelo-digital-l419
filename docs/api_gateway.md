# Contrato de datos para la interfaz — Opción B (gateway con API HTTP)

En esta arquitectura **no hay MQTT**. La interfaz pide los datos al gateway ESP32 por **HTTP** y el gateway responde en **JSON**.
Los campos de cada sensor son **los mismos** del contrato MQTT ([`formato_mensajes.md`](formato_mensajes.md)), más dos campos nuevos: `id` y `gw_ms`.

```
7 nodos ──ESP-NOW──► Gateway ESP32 ──Wi-Fi "GEMELO-L419"──► Laptop
           (binario)   guarda JSON      HTTP  http://192.168.4.1   interfaz: fetch() a la API
```

## 1. Dirección base

| Entorno | URL base | Cómo conectarse |
|---|---|---|
| **Desarrollo (sin hardware)** | `http://localhost:8000` | Ejecutar `python tools/simulador_gateway.py` (incluido). Genera datos realistas de los 7 nodos. |
| **Gateway real** | `http://192.168.4.1` | Conectar la laptop a la red Wi-Fi `GEMELO-L419` (clave: la de `SECRET_AP_PASS` en `secrets.h`). |

La interfaz solo debe cambiar la URL base; las rutas y los JSON son idénticos.

## 2. Rutas de la API (todas `GET`, con CORS habilitado)

| Ruta | Para qué sirve en la interfaz | Respuesta |
|---|---|---|
| `/api/ultimos` | **Estado actual del aula**: último mensaje de cada nodo. Consultar cada 2 s. | JSON (lista) |
| `/api/datos?desde=N&max=M` | **Historial**: registros con `id > N` (máx. `M`, por defecto 2000). Para gráficas y exportar. | JSONL: un JSON por línea |
| `/api/estado` | Salud del gateway: registros guardados, memoria, hora. | JSON |
| `/api/hora?epoch_ms=T` | Enviar la hora de la laptop al gateway (no tiene internet). **Llamar al iniciar la interfaz.** | JSON |

### `/api/ultimos`
```json
[
  {"nodo":1,"tipo":"co2","hace_s":2,"anomalias":"NINGUNA",
   "msg":{"id":15,"nodo":1,"mac":"AA:BB:CC:DD:EE:01","seq":2,"ts":1794950267527,"gw_ms":10024,"uptime_ms":13024,
          "perdidos":0,"tipo":"co2","co2_ppm":498,"delta_30s":-16,"temp_c":24,"calentando":1,"nivel":"CALENTANDO",
          "anomalias":"NINGUNA","anom_bits":0}},
  {"nodo":4,"tipo":"luz","hace_s":2,"anomalias":"ILUMINACION_BAJA",
   "msg":{"id":18,"nodo":4,"mac":"AA:BB:CC:DD:EE:04","seq":1,"ts":1794950267527,"gw_ms":10024,"uptime_ms":13024,
          "perdidos":0,"tipo":"luz","lux":486.3,"lux_min":482.3,"lux_max":490.3,"lux_mesa_est":234.4,"luces_cambio":0,
          "anomalias":"ILUMINACION_BAJA","anom_bits":2}}
]
```
- `hace_s`: segundos desde el último mensaje de ese nodo. **Si supera ~60 s, el nodo está desconectado.**
- `msg`: el mensaje completo del sensor (formato de la sección 3).

### `/api/datos?desde=0&max=3` (una línea por registro)
```
{"id":1,"nodo":1,"mac":"AA:BB:CC:DD:EE:01","seq":0,"ts":1794950257507,"gw_ms":3,"uptime_ms":3003,"perdidos":0,"tipo":"co2","co2_ppm":514,"delta_30s":0,"temp_c":24,"calentando":1,"nivel":"CALENTANDO","anomalias":"NINGUNA","anom_bits":0}
{"id":2,"nodo":2,"mac":"AA:BB:CC:DD:EE:02","seq":0,"ts":1794950257507,"gw_ms":3,"uptime_ms":3003,"perdidos":0,"tipo":"audio","leq_db":36.8,"lmax_db":48.3,"pico_db":50.8,"base_db":37.5,"freq_dom_hz":220,"tonal":0.19,"bloques_fuertes":5,"calibrando":0,"anomalias":"NINGUNA","anom_bits":0}
{"id":3,"nodo":3,"mac":"AA:BB:CC:DD:EE:03","seq":0,"ts":1794950257507,"gw_ms":3,"uptime_ms":3003,"perdidos":0,"tipo":"gas","v_ao":0.853,"rs_r0":0.938,"do_alarma":0,"calentando":1,"anomalias":"NINGUNA","anom_bits":0}
```
Para traer solo lo nuevo, guardar el mayor `id` recibido y pedir `?desde=<ese id>`.

### `/api/estado`
```json
{"gw_ms":12388,"ts":1794950269892,"hora_ok":true,"id_ultimo":22,"pendientes_ram":0,
 "fs_usado":5720,"fs_total":1400000,"descartados":0,"modo":"AP"}
```

## 3. Formato del mensaje de cada sensor

### Campos comunes
| Campo | Tipo | Significado |
|---|---|---|
| `id` | entero | **Nuevo.** Número correlativo del registro en el gateway (para paginar el historial). |
| `nodo` | entero | 1 CO₂ · 2 audio · 3 gas · 4 luz · 5 conteo · 6 puerta · 7 ambiente |
| `mac` | texto | MAC del ESP32 del nodo |
| `seq` | entero | Contador de paquetes del nodo (vuelve a 0 si el nodo se reinicia) |
| `ts` | entero o `null` | Hora UTC en ms (como `Date.now()`). `null` si el gateway aún no recibió la hora. |
| `gw_ms` | entero | **Nuevo.** Reloj interno del gateway al recibir (ms). Sirve para estimar la hora si `ts` es `null`. |
| `uptime_ms` | entero | Tiempo encendido del nodo |
| `perdidos` | entero | Paquetes perdidos acumulados de ese nodo |
| `tipo` | texto | `co2`, `audio`, `gas`, `luz`, `termico`, `magnetico`, `ambiente` |
| `anomalias` | texto | Anomalías separadas por `\|`, o `"NINGUNA"` |
| `anom_bits` | entero | Las mismas anomalías en bits |

### Campos por sensor
| `tipo` | Campos y unidades | Posibles `anomalias` |
|---|---|---|
| `co2` | `co2_ppm` (ppm; −1 sin respuesta, −2 error), `delta_30s` (ppm), `temp_c` (°C o `null`), `calentando` (0/1), `nivel` (`NORMAL`, `ALERTA`, `CRITICO`, `CALENTANDO`, `SIN_DATO`) | `FALLO_SENSOR`, `CO2_PICO_RAPIDO`, `CO2_ALERTA_VENTILACION`, `CO2_CRITICO` |
| `audio` | `leq_db`, `lmax_db`, `pico_db`, `base_db` (dB SPL), `freq_dom_hz` (Hz), `tonal` (0–1), `bloques_fuertes`, `calibrando` (0/1) | `FALLO_AUDIO`, `RUIDO_IMPACTO`, `RUIDO_FUERTE_SOSTENIDO`, `RUIDO_MECANICO_CONSTANTE` |
| `gas` | `v_ao` (V), `rs_r0` (1 = aire limpio; menor = gas), `do_alarma` (0/1), `calentando` (0/1) | `FALLO_SENSOR`, `GAS_DETECTADO` |
| `luz` | `lux`, `lux_min`, `lux_max`, `lux_mesa_est` (lux), `luces_cambio` (+1 encendió, −1 apagó, 0) | `FALLO_SENSOR`, `ILUMINACION_BAJA` |
| `termico` | `entradas`, `salidas` (desde el mensaje anterior), `ocupacion_est` (total actual), `personas_en_vista`, `cruces_dudosos`, `t_fondo`, `t_max` (°C), `calibrando` | `FALLO_SENSOR`, `CONTEO_CORREGIDO`, `OBJETO_ESTATICO` |
| `magnetico` | `puerta_abierta` (0/1), `aperturas`, `seg_abierta` (s), `campo_raw` (0–4095) | `FALLO_SENSOR`, `PUERTA_ABIERTA_PROLONGADA` |
| `ambiente` | `temp_c` (°C), `hum_pct` (% HR), `pres_hpa` (hPa) | `FALLO_SENSOR`, `TEMP_FUERA_CONFORT`, `HUMEDAD_ALTA`, `CAMBIO_RAPIDO_TEMP` |

Cualquier valor decimal puede venir `null` si el sensor falla. Los 0/1 llegan como números, no como `true`/`false`.

## 4. Ejemplo mínimo en JavaScript

```js
const BASE = "http://localhost:8000";   // gateway real: "http://192.168.4.1"

// 1) Al iniciar: enviar la hora de la laptop al gateway
fetch(`${BASE}/api/hora?epoch_ms=${Date.now()}`);

// 2) Estado actual del aula, cada 2 s
async function actualizar() {
  const nodos = await (await fetch(`${BASE}/api/ultimos`)).json();
  for (const n of nodos) {
    const m = n.msg;
    if (m.tipo === "co2") console.log("CO₂:", m.co2_ppm, "ppm", m.nivel, m.anomalias);
    if (m.tipo === "luz") console.log("Luz en la mesa:", m.lux_mesa_est, "lx");
    if (n.hace_s > 60) console.warn(`Nodo ${n.nodo} sin datos hace ${n.hace_s} s`);
  }
}
setInterval(actualizar, 2000);

// 3) Historial incremental (para gráficas)
let ultimoId = 0;
async function historial() {
  const txt = await (await fetch(`${BASE}/api/datos?desde=${ultimoId}&max=2000`)).text();
  const regs = txt.split("\n").filter(Boolean).map(JSON.parse);
  for (const r of regs) ultimoId = Math.max(ultimoId, r.id);
  return regs;   // agregar a las series de cada tipo
}
```

## 5. Reglas importantes

- **La red del gateway no tiene internet.** Mientras la laptop esté en `GEMELO-L419`, la interfaz no puede cargar librerías desde CDN: deben estar **incluidas localmente** (descargadas en el proyecto).
- **Usar `http://`, no `https://`.** Si la interfaz se publica en un sitio `https`, el navegador bloquea las peticiones al gateway. Ejecutarla en la misma laptop (archivo local o `localhost`).
- **CORS está habilitado** (`Access-Control-Allow-Origin: *`): la interfaz puede estar en otro puerto u origen.
- **No consultar más de una vez por segundo.** El ESP32 atiende peticiones de a una.
- **Hora:** si `ts` es `null`, estimarla así: `ts ≈ estado.ts − (estado.gw_ms − registro.gw_ms)`.
- **Estado actual del aula** = último mensaje de cada nodo (`/api/ultimos`). **Historial** = `/api/datos`.
- Alternativa sin programar la API: `python laptop_descarga.py` guarda todo en CSV por sensor (`datos_gemelo/co2.csv`, etc.).
