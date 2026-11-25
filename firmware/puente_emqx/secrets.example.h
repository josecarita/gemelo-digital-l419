// Copiar este archivo como secrets.h (en esta misma carpeta) y completar los valores.
// secrets.h está en .gitignore: no se sube al repositorio.
#pragma once

// ---- Red del gateway (la que crea gateway_ap.ino: AP_SSID / AP_PASS) ----
#define SECRET_GW_SSID   "GEMELO-L419"
#define SECRET_GW_PASS   "cambiar-esta-clave"
// BSSID de esa red = MAC del ESP32 gateway con el último byte + 1.
// Necesario si hay otro gateway con el mismo nombre cerca (USAR_BSSID = true).
#define SECRET_GW_BSSID  {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x02}

// ---- Red con internet (2,4 GHz) ----
#define SECRET_NET_SSID  "nombre-de-la-red"
#define SECRET_NET_PASS  "clave-de-la-red"

// ---- EMQX Serverless (consola EMQX -> Overview y Access Control -> Authentication) ----
#define SECRET_MQTT_HOST "xxxxxxxx.ala.us-east-1.emqxsl.com"
#define SECRET_MQTT_USER "usuario_que_solo_publica"
#define SECRET_MQTT_PASS "clave_del_usuario"

// Certificado CA del deployment (consola EMQX -> Overview -> CA Certificate). Pegar el
// contenido completo entre R"CA( y )CA". Si se deja vacío, la conexión sigue cifrada pero
// no verifica el servidor (solo para pruebas).
static const char SECRET_CA_CERT[] = R"CA(
-----BEGIN CERTIFICATE-----
(pegar aquí el certificado)
-----END CERTIFICATE-----
)CA";
