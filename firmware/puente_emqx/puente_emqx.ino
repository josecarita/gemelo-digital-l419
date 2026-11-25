// Puente ESP32: lee el gateway_ap (por su red Wi-Fi y su API HTTP) y sube los datos a internet
//   gateway_ap  --Wi-Fi GEMELO-L419 (HTTP)-->  este ESP32  --Wi-Fi UTEC (MQTT/TLS)-->  EMQX Serverless --> Supabase
//
// No requiere ningún cambio en gateway_ap.ino. Como un ESP32 solo puede estar conectado a una red a la vez,
// el puente ALTERNA en cada ciclo:
//   1) se conecta a la red del gateway y descarga los registros nuevos (/api/datos?desde=<último id>)
//   2) se conecta a la red de UTEC y los publica en EMQX
// Los datos quedan guardados en el gateway mientras tanto, así que no se pierden entre ciclos.
// Librería: "PubSubClient" (Nick O'Leary). HTTPClient, WiFiClientSecure y Preferences vienen con el núcleo ESP32.
#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <Preferences.h>
#include <vector>
#include <time.h>
#include <sys/time.h>
#include "secrets.h"   // copiar secrets.example.h como secrets.h y completar

// ================= CONFIGURACIÓN (EDITAR) =================
// Red del gateway (la que crea gateway_ap.ino)
const char*   GW_SSID  = SECRET_GW_SSID;
const char*   GW_PASS  = SECRET_GW_PASS;
const char*   GW_IP    = "192.168.4.1";
// MAC de la red del gateway (BSSID). Hace falta si hay otro gateway con el mismo nombre cerca.
// Es la MAC del ESP32 gateway + 1 en el último byte (MAC AA:BB:CC:DD:EE:01 -> red AA:BB:CC:DD:EE:02).
const bool    USAR_BSSID = true;
const uint8_t GW_BSSID[6] = SECRET_GW_BSSID;

// Red con internet (2.4 GHz)
const char* NET_SSID = SECRET_NET_SSID;
const char* NET_PASS = SECRET_NET_PASS;   // la clave real va solo en secrets.h

// EMQX Serverless (consola EMQX -> Overview): dirección, puerto MQTT over TLS y usuario
const char*    MQTT_HOST = SECRET_MQTT_HOST;
const uint16_t MQTT_PORT = 8883;
const char*    MQTT_USER = SECRET_MQTT_USER;
const char*    MQTT_PASS = SECRET_MQTT_PASS;
const char*    GRUPO     = "grupo4";       // tópicos: utec/gemelo/<GRUPO>/nodo<id>/<tipo>

// Certificado CA de EMQX (consola EMQX -> Overview -> "CA Certificate"). Pegar el contenido completo.
// Vacío: la conexión sigue cifrada pero no verifica el servidor (solo para pruebas).
const char* CA_CERT = SECRET_CA_CERT;

const uint32_t CICLO_MS      = 30000;   // un ciclo (leer + publicar) cada 30 s
const int      MAX_POR_CICLO = 150;     // registros que se traen del gateway por ciclo
const bool     SUBIR_HISTORIAL = false; // primera vez: false = solo datos nuevos; true = todo lo guardado

// Para no llenar la base de datos: intervalo mínimo entre registros de un mismo nodo (ms, según la hora
// de la medición). Si el registro trae alguna anomalía, se sube siempre.
struct Limite { const char* tipo; uint32_t minMs; };
const Limite LIMITES[] = {
  {"audio", 10000},
};

// Prueba sin cuenta de EMQX: compilar con -DPRUEBA_BROKER_PUBLICO para publicar en test.mosquitto.org
#ifdef PRUEBA_BROKER_PUBLICO
  #undef  MQTT_HOST_REAL
  #define MQTT_HOST_USO "test.mosquitto.org"
  #define MQTT_USER_USO nullptr
  #define MQTT_PASS_USO nullptr
#else
  #define MQTT_HOST_USO MQTT_HOST
  #define MQTT_USER_USO MQTT_USER
  #define MQTT_PASS_USO MQTT_PASS
#endif

// ================= ESTADO =================
WiFiClientSecure tls;
PubSubClient mqtt(tls);
Preferences prefs;

std::vector<String> lote;      // registros leídos del gateway, pendientes de publicar
uint32_t ultimoId = 0;         // último id ya publicado (se guarda en memoria no volátil)
uint32_t leidoHasta = 0;       // último id leído del gateway (incluye los filtrados)
bool     idIniciado = false;
int64_t  ultimoTsNodo[256];
uint32_t nLeidos = 0, nPublicados = 0, nFiltrados = 0, nCiclos = 0;
bool     ntpIniciado = false;

// ================= UTILIDADES =================
int64_t ahoraMs() {
  struct timeval tv;
  gettimeofday(&tv, nullptr);
  if (tv.tv_sec < 1700000000) return 0;
  return (int64_t)tv.tv_sec * 1000 + tv.tv_usec / 1000;
}

// Valor de "clave":<número> o "clave":"<texto>" en una línea JSON simple
String campo(const String& j, const char* clave) {
  String k = String("\"") + clave + "\":";
  int p = j.indexOf(k);
  if (p < 0) return "";
  p += k.length();
  if (j[p] == '"') {
    int f = j.indexOf('"', p + 1);
    return f > p ? j.substring(p + 1, f) : "";
  }
  int f = p;
  while (f < (int)j.length() && j[f] != ',' && j[f] != '}') f++;
  return j.substring(p, f);
}

bool conectarWiFi(const char* ssid, const char* pass, const uint8_t* bssid, uint32_t timeoutMs) {
  WiFi.disconnect();
  delay(200);
  if (bssid) WiFi.begin(ssid, pass, 0, bssid);
  else       WiFi.begin(ssid, pass);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < timeoutMs) delay(100);
  bool ok = WiFi.status() == WL_CONNECTED;
  Serial.printf("# Wi-Fi %s: %s (%lu ms)\n", ssid, ok ? "conectado" : "SIN CONEXION", (unsigned long)(millis() - t0));
  return ok;
}

bool httpGet(const String& ruta, String& cuerpo) {
  HTTPClient http;
  http.setTimeout(8000);
  if (!http.begin(String("http://") + GW_IP + ruta)) return false;
  int code = http.GET();
  if (code == 200) cuerpo = http.getString();
  http.end();
  return code == 200;
}

bool filtrar(const String& j) {
  String tipo = campo(j, "tipo");
  int nodo = campo(j, "nodo").toInt() & 0xFF;
  int64_t ts = atoll(campo(j, "ts").c_str());
  for (const Limite& l : LIMITES) {
    if (tipo == l.tipo && campo(j, "anomalias") == "NINGUNA" && ts && ts - ultimoTsNodo[nodo] < (int64_t)l.minMs)
      return true;
  }
  if (ts) ultimoTsNodo[nodo] = ts;
  return false;
}

// ================= FASE 1: LEER DEL GATEWAY =================
void leerGateway() {
  if (!lote.empty()) return;   // primero publicar lo pendiente
  if (!conectarWiFi(GW_SSID, GW_PASS, USAR_BSSID ? GW_BSSID : nullptr, 15000)) return;

  String r;
  int64_t t = ahoraMs();
  if (t) httpGet("/api/hora?epoch_ms=" + String((long long)t), r);   // da la hora de internet al gateway

  if (!httpGet("/api/estado", r)) { Serial.println("# ERROR: el gateway no responde /api/estado"); return; }
  uint32_t idGw = strtoul(campo(r, "id_ultimo").c_str(), nullptr, 10);
  int64_t  gwNow = atoll(campo(r, "gw_ms").c_str());
  int64_t  tNow = ahoraMs();

  if (!idIniciado) {
    ultimoId = SUBIR_HISTORIAL ? 0 : idGw;
    prefs.putUInt("ultimo_id", ultimoId);
    idIniciado = true;
    Serial.printf("# Primer arranque: se empieza desde el id %u\n", (unsigned)ultimoId);
  }
  if (idGw < ultimoId) {   // el gateway se borró o se reformateó
    Serial.println("# El gateway reinició su almacenamiento; se vuelve a empezar desde 0");
    ultimoId = 0;
  }
  leidoHasta = ultimoId;
  if (idGw == ultimoId) { Serial.println("# Sin registros nuevos en el gateway"); return; }

  if (!httpGet("/api/datos?desde=" + String(ultimoId) + "&max=" + String(MAX_POR_CICLO), r)) {
    Serial.println("# ERROR: no se pudo leer /api/datos");
    return;
  }
  int ini = 0;
  while (ini < (int)r.length()) {
    int fin = r.indexOf('\n', ini);
    if (fin < 0) fin = r.length();
    String j = r.substring(ini, fin);
    ini = fin + 1;
    j.trim();
    if (!j.startsWith("{\"id\":")) continue;
    uint32_t id = strtoul(j.c_str() + 6, nullptr, 10);
    if (id <= ultimoId) continue;
    leidoHasta = max(leidoHasta, id);
    nLeidos++;
    // Hora faltante: se estima con el reloj del gateway (gw_ms) y la hora de internet del puente
    if (tNow && j.indexOf("\"ts\":null") >= 0) {
      int64_t est = tNow - (gwNow - atoll(campo(j, "gw_ms").c_str()));
      j.replace("\"ts\":null", "\"ts\":" + String((long long)est));
    }
    if (filtrar(j)) { nFiltrados++; continue; }
    lote.push_back(j);
  }
  Serial.printf("# Leidos del gateway hasta id %u: %u para publicar\n", (unsigned)leidoHasta, (unsigned)lote.size());
  if (lote.empty() && leidoHasta > ultimoId) {   // todo fue filtrado
    ultimoId = leidoHasta;
    prefs.putUInt("ultimo_id", ultimoId);
  }
}

// ================= FASE 2: PUBLICAR EN EMQX =================
void publicar() {
  bool tocaEstado = nCiclos % 10 == 0;
  if (lote.empty() && ntpIniciado && !tocaEstado) return;   // nada que hacer: no cambiar de red
  if (!conectarWiFi(NET_SSID, NET_PASS, nullptr, 20000)) return;

  if (!ntpIniciado) {
    configTime(0, 0, "pool.ntp.org", "time.google.com");
    ntpIniciado = true;
  }
  uint32_t t0 = millis();
  while (!ahoraMs() && millis() - t0 < 8000) delay(100);

  char id[40];
  snprintf(id, sizeof(id), "puente-%s", WiFi.macAddress().c_str());
  Serial.printf("# MQTT conectando a %s:%u ... ", MQTT_HOST_USO, MQTT_PORT);
  if (!mqtt.connect(id, MQTT_USER_USO, MQTT_PASS_USO)) {
    // -2: no hay conexión TLS (puerto 8883 bloqueado, dirección o certificado)   4/5: usuario o clave
    Serial.printf("fallo, estado=%d\n", mqtt.state());
    return;
  }
  Serial.println("OK");

  size_t enviados = 0;
  for (; enviados < lote.size(); enviados++) {
    const String& j = lote[enviados];
    char topic[96];
    snprintf(topic, sizeof(topic), "utec/gemelo/%s/nodo%ld/%s", GRUPO, campo(j, "nodo").toInt(), campo(j, "tipo").c_str());
    if (!mqtt.publish(topic, j.c_str())) break;
    mqtt.loop();
    nPublicados++;
  }
  lote.erase(lote.begin(), lote.begin() + enviados);
  Serial.printf("# Publicados %u (pendientes %u)\n", (unsigned)enviados, (unsigned)lote.size());
  if (lote.empty() && leidoHasta > ultimoId) {
    ultimoId = leidoHasta;
    prefs.putUInt("ultimo_id", ultimoId);   // solo se avanza cuando todo quedó publicado
  }

  char topicEstado[80], estado[200];
  snprintf(topicEstado, sizeof(topicEstado), "utec/gemelo/%s/puente/estado", GRUPO);
  snprintf(estado, sizeof(estado), "{\"ultimo_id\":%u,\"leidos\":%u,\"publicados\":%u,\"filtrados\":%u,\"ts\":%lld}",
           (unsigned)ultimoId, (unsigned)nLeidos, (unsigned)nPublicados, (unsigned)nFiltrados, (long long)ahoraMs());
  mqtt.publish(topicEstado, estado, true);
  mqtt.loop();
  mqtt.disconnect();
}

// ================= SETUP / LOOP =================
void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("# Puente ESP32: gateway_ap (Wi-Fi/HTTP) -> Wi-Fi UTEC -> EMQX");

  prefs.begin("puente", false);
  idIniciado = prefs.isKey("ultimo_id");
  ultimoId = prefs.getUInt("ultimo_id", 0);
  Serial.printf("# Ultimo id publicado guardado: %u\n", (unsigned)ultimoId);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.persistent(false);

#ifdef PRUEBA_BROKER_PUBLICO
  tls.setInsecure();
  Serial.println("# MODO PRUEBA: publicando en test.mosquitto.org");
#else
  if (strlen(CA_CERT) > 100) tls.setCACert(CA_CERT);
  else { tls.setInsecure(); Serial.println("# AVISO: sin certificado CA (conexión cifrada sin verificar el servidor)"); }
#endif
  mqtt.setServer(MQTT_HOST_USO, MQTT_PORT);
  mqtt.setBufferSize(1024);
  mqtt.setKeepAlive(30);
  mqtt.setSocketTimeout(10);

  // Primera hora de internet antes de empezar
  publicar();
}

void loop() {
  uint32_t t0 = millis();
  nCiclos++;
  leerGateway();
  publicar();
  Serial.printf("# ciclo %u: leidos=%u publicados=%u filtrados=%u ultimo_id=%u hora=%s (%lu ms)\n",
                (unsigned)nCiclos, (unsigned)nLeidos, (unsigned)nPublicados, (unsigned)nFiltrados,
                (unsigned)ultimoId, ahoraMs() ? "OK" : "NO", (unsigned long)(millis() - t0));
  while (millis() - t0 < CICLO_MS) delay(100);
}
