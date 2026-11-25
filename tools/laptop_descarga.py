"""Descarga a la laptop los datos que guarda el gateway ESP32 (opción B).

1. Conectar la laptop a la red Wi-Fi "GEMELO-L419" (clave en firmware/gateway_ap/secrets.h).
2. Ejecutar:   python laptop_descarga.py
   Opciones:   --host 192.168.4.1   --carpeta datos_gemelo   --intervalo 10   --una-vez

Qué hace:
- Envía la hora de la laptop al gateway (para fechar los registros si no hay internet).
- Cada <intervalo> segundos pide los registros nuevos (id > último descargado).
- Guarda todo en <carpeta>/todos.jsonl y un CSV por tipo de sensor (co2.csv, luz.csv, ...).
- Si un registro llegó sin hora (ts = null), la estima con el reloj del gateway (gw_ms).
- Recuerda lo descargado en <carpeta>/estado.json: se puede cerrar y volver a abrir sin duplicar.
Solo usa la biblioteca estándar de Python 3.
"""
import argparse
import csv
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def http_get(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="192.168.4.1", help="IP o nombre del gateway (gemelo-gateway.local)")
    ap.add_argument("--carpeta", default="datos_gemelo", help="carpeta donde se guardan los datos")
    ap.add_argument("--intervalo", type=float, default=10.0, help="segundos entre descargas")
    ap.add_argument("--una-vez", action="store_true", help="descargar lo pendiente y salir")
    a = ap.parse_args()

    base = f"http://{a.host}"
    out = Path(a.carpeta)
    out.mkdir(parents=True, exist_ok=True)
    f_estado = out / "estado.json"
    estado = json.loads(f_estado.read_text()) if f_estado.exists() else {"ultimo_id": 0}
    escritores = {}
    hora_enviada = False
    print(f"Guardando en {out.resolve()} — último id descargado: {estado['ultimo_id']}")

    while True:
        try:
            if not hora_enviada:
                http_get(f"{base}/api/hora?epoch_ms={int(time.time() * 1000)}", timeout=5)
                hora_enviada = True
                print("Hora enviada al gateway.")

            est = json.loads(http_get(f"{base}/api/estado", timeout=5))
            ahora_ms = int(time.time() * 1000)
            gw_ahora = est["gw_ms"]
            if est["id_ultimo"] < estado["ultimo_id"]:
                print("Aviso: el gateway reinició su almacenamiento; se descarga desde el inicio.")
                estado["ultimo_id"] = 0

            nuevos = 0
            while True:
                txt = http_get(f"{base}/api/datos?desde={estado['ultimo_id']}&max=2000")
                lineas = [l for l in txt.splitlines() if l.strip()]
                if not lineas:
                    break
                with open(out / "todos.jsonl", "a", encoding="utf-8") as fj:
                    for l in lineas:
                        try:
                            r = json.loads(l)
                        except json.JSONDecodeError:
                            continue
                        r["ts_estimado"] = 0
                        if not r.get("ts"):
                            r["ts"] = ahora_ms - (gw_ahora - r.get("gw_ms", gw_ahora))
                            r["ts_estimado"] = 1
                        r["fecha_utc"] = datetime.fromtimestamp(r["ts"] / 1000, tz=timezone.utc).isoformat()
                        fj.write(json.dumps(r, ensure_ascii=False) + "\n")
                        tipo = r.get("tipo", "otro")
                        if tipo not in escritores:
                            ruta = out / f"{tipo}.csv"
                            nuevo = not ruta.exists()
                            fh = open(ruta, "a", newline="", encoding="utf-8")
                            campos = list(r.keys())
                            if not nuevo:
                                with open(ruta, encoding="utf-8") as fr:
                                    campos = next(csv.reader(fr))
                            w = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
                            if nuevo:
                                w.writeheader()
                            escritores[tipo] = (fh, w)
                        escritores[tipo][1].writerow(r)
                        estado["ultimo_id"] = max(estado["ultimo_id"], int(r["id"]))
                        nuevos += 1
                for fh, _ in escritores.values():
                    fh.flush()
                f_estado.write_text(json.dumps(estado))
                if len(lineas) < 2000:
                    break

            uso = f"{est['fs_usado'] // 1024}/{est['fs_total'] // 1024} KB"
            print(f"{datetime.now():%H:%M:%S}  +{nuevos} registros  (último id {estado['ultimo_id']}, flash {uso})")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            hora_enviada = False
            print(f"{datetime.now():%H:%M:%S}  Sin conexión con {a.host} ({e}). ¿La laptop está en la red GEMELO-L419?")
        if a.una_vez:
            break
        time.sleep(a.intervalo)


if __name__ == "__main__":
    main()
