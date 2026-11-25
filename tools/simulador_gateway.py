"""Simulador del gateway ESP32 (opción B) para desarrollar la interfaz sin hardware.

Expone la MISMA API HTTP que gateway_ap.ino, con datos sintéticos de los 7 nodos:
    python simulador_gateway.py            -> http://localhost:8000
    python simulador_gateway.py --puerto 8080
En la interfaz basta cambiar la dirección base:
    simulador:  http://localhost:8000      gateway real:  http://192.168.4.1
Solo usa la biblioteca estándar de Python 3.
"""
import argparse
import json
import math
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

T0 = time.time()
LOCK = threading.Lock()
REGISTROS = []          # todos los JSON (como la flash del gateway)
ULTIMO = {}             # nodo -> (dict, t_recepcion)
MAX_REG = 20000
ESTADO = {"id": 0, "seq": {}, "abierta": False, "t_abierta": 0.0, "ocup": 0, "co2": 520.0, "co2_hist": []}

# nodo, tipo, periodo (s)
NODOS = [(1, "co2", 5), (2, "audio", 2), (3, "gas", 5), (4, "luz", 10),
         (5, "termico", 5), (6, "magnetico", 10), (7, "ambiente", 10)]
MAC = {n: f"AA:BB:CC:DD:EE:{n:02X}" for n, _, _ in NODOS}


def anom(bits, nombres):
    txt = "|".join(n for i, n in enumerate(nombres) if bits & (1 << i)) or "NINGUNA"
    return {"anomalias": txt, "anom_bits": bits}


def medir(tipo, t):
    """Devuelve los campos propios de cada sensor (mismos nombres que gateway_ap.ino)."""
    e = ESTADO
    clase = 0.5 - 0.5 * math.cos(2 * math.pi * (t % 600) / 600)  # ciclo de 10 min: aula vacía -> llena -> vacía
    if tipo == "co2":
        objetivo = 450 + 1300 * clase
        e["co2"] += (objetivo - e["co2"]) * 0.15 + random.gauss(0, 8)
        e["co2_hist"] = (e["co2_hist"] + [e["co2"]])[-6:]
        ppm = int(e["co2"])
        delta = int(ppm - e["co2_hist"][0])
        calentando = 1 if t < 30 else 0
        nivel = "CALENTANDO" if calentando else ("CRITICO" if ppm >= 1500 else "ALERTA" if ppm >= 1000 else "NORMAL")
        bits = (4 if nivel == "ALERTA" else 8 if nivel == "CRITICO" else 0) | (2 if delta > 300 else 0)
        return {"co2_ppm": ppm, "delta_30s": delta, "temp_c": 24, "calentando": calentando, "nivel": nivel,
                **anom(bits, ["FALLO_SENSOR", "CO2_PICO_RAPIDO", "CO2_ALERTA_VENTILACION", "CO2_CRITICO"])}
    if tipo == "audio":
        leq = 38 + 22 * clase + random.gauss(0, 2)
        impacto = random.random() < 0.03
        bits = (2 if impacto else 0) | (4 if leq > 58 else 0)
        return {"leq_db": round(leq, 1), "lmax_db": round(leq + 8 + random.random() * 4, 1),
                "pico_db": round(leq + (25 if impacto else 14), 1), "base_db": 37.5,
                "freq_dom_hz": round(random.choice([220, 440, 880, 1200])), "tonal": round(random.random() * 0.4, 2),
                "bloques_fuertes": random.randint(0, 6), "calibrando": 0,
                **anom(bits, ["FALLO_AUDIO", "RUIDO_IMPACTO", "RUIDO_FUERTE_SOSTENIDO", "RUIDO_MECANICO_CONSTANTE"])}
    if tipo == "gas":
        gas = random.random() < 0.01
        rs = 0.45 if gas else 1.0 + random.gauss(0, 0.03)
        return {"v_ao": round(0.8 / rs, 3), "rs_r0": round(rs, 3), "do_alarma": 1 if gas else 0,
                "calentando": 1 if t < 30 else 0, **anom(2 if gas else 0, ["FALLO_SENSOR", "GAS_DETECTADO"])}
    if tipo == "luz":
        lux = 820 * (0.6 + 0.4 * clase) + random.gauss(0, 6)
        mesa = lux * 0.482
        return {"lux": round(lux, 1), "lux_min": round(lux - 4, 1), "lux_max": round(lux + 4, 1),
                "lux_mesa_est": round(mesa, 1), "luces_cambio": 0,
                **anom(2 if mesa < 300 else 0, ["FALLO_SENSOR", "ILUMINACION_BAJA"])}
    if tipo == "termico":
        objetivo = int(30 * clase)
        ent = max(0, objetivo - e["ocup"]) if objetivo > e["ocup"] else 0
        sal = max(0, e["ocup"] - objetivo) if objetivo < e["ocup"] else 0
        e["ocup"] += ent - sal
        return {"entradas": ent, "salidas": sal, "ocupacion_est": e["ocup"], "personas_en_vista": min(ent + sal, 3),
                "cruces_dudosos": 0, "t_fondo": round(22.5 + random.gauss(0, 0.1), 2),
                "t_max": round(33.0 + random.random(), 2), "calibrando": 0,
                **anom(0, ["FALLO_SENSOR", "CONTEO_CORREGIDO", "OBJETO_ESTATICO"])}
    if tipo == "magnetico":
        aperturas = 0
        if random.random() < 0.3:
            e["abierta"] = not e["abierta"]
            if e["abierta"]:
                e["t_abierta"] = t
                aperturas = 1
        prolongada = e["abierta"] and t - e["t_abierta"] > 600
        return {"puerta_abierta": int(e["abierta"]), "aperturas": aperturas,
                "seg_abierta": 10.0 if e["abierta"] else 0.0, "campo_raw": 2600 if e["abierta"] else 700,
                **anom(2 if prolongada else 0, ["FALLO_SENSOR", "PUERTA_ABIERTA_PROLONGADA"])}
    if tipo == "ambiente":
        temp = 22 + 5 * clase + random.gauss(0, 0.1)
        hum = 60 + 12 * clase + random.gauss(0, 0.5)
        bits = (2 if temp < 20 or temp > 26 else 0) | (4 if hum > 70 else 0)
        return {"temp_c": round(temp, 2), "hum_pct": round(hum, 1), "pres_hpa": round(1008 + random.gauss(0, 0.2), 2),
                **anom(bits, ["FALLO_SENSOR", "TEMP_FUERA_CONFORT", "HUMEDAD_ALTA", "CAMBIO_RAPIDO_TEMP"])}
    return {}


def generador():
    proximo = {n: 0.0 for n, _, _ in NODOS}
    while True:
        t = time.time() - T0
        for nodo, tipo, periodo in NODOS:
            if t >= proximo[nodo]:
                proximo[nodo] = t + periodo
                with LOCK:
                    ESTADO["id"] += 1
                    seq = ESTADO["seq"].get(nodo, 0)
                    ESTADO["seq"][nodo] = seq + 1
                    r = {"id": ESTADO["id"], "nodo": nodo, "mac": MAC[nodo], "seq": seq,
                         "ts": int(time.time() * 1000), "gw_ms": int(t * 1000), "uptime_ms": int(t * 1000) + 3000,
                         "perdidos": 0, "tipo": tipo}
                    r.update(medir(tipo, t))
                    REGISTROS.append(r)
                    del REGISTROS[:-MAX_REG]
                    ULTIMO[nodo] = (r, time.time())
        time.sleep(0.2)


class API(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, codigo, cuerpo, tipo="application/json"):
        data = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        with LOCK:
            if u.path == "/api/estado":
                self.enviar(200, json.dumps({
                    "gw_ms": int((time.time() - T0) * 1000), "ts": int(time.time() * 1000), "hora_ok": True,
                    "id_ultimo": ESTADO["id"], "pendientes_ram": 0, "fs_usado": len(REGISTROS) * 260,
                    "fs_total": 1400000, "descartados": 0, "modo": "SIMULADOR"}))
            elif u.path == "/api/ultimos":
                out = [{"nodo": n, "tipo": r["tipo"], "hace_s": int(time.time() - tr), "anomalias": r["anomalias"],
                        "msg": r} for n, (r, tr) in sorted(ULTIMO.items())]
                self.enviar(200, json.dumps(out, ensure_ascii=False))
            elif u.path == "/api/datos":
                desde, maximo = int(q.get("desde", 0)), int(q.get("max", 2000))
                filas = [r for r in REGISTROS if r["id"] > desde][:maximo]
                self.enviar(200, "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in filas),
                            "application/x-ndjson")
            elif u.path == "/api/hora":
                self.enviar(200, json.dumps({"ts": int(time.time() * 1000)}))
            elif u.path == "/":
                self.enviar(200, "Simulador del gateway Gemelo L419. Rutas: /api/estado, /api/ultimos, "
                                 "/api/datos?desde=0&max=100, /api/hora", "text/plain; charset=utf-8")
            else:
                self.enviar(404, json.dumps({"error": "ruta no encontrada"}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8000)
    a = ap.parse_args()
    threading.Thread(target=generador, daemon=True).start()
    print(f"Simulador del gateway en http://localhost:{a.puerto}  (Ctrl+C para detener)")
    ThreadingHTTPServer(("0.0.0.0", a.puerto), API).serve_forever()
