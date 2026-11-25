// Copiar este archivo como secrets.h (en esta misma carpeta) y completar los valores.
// secrets.h está en .gitignore: no se sube al repositorio.
#pragma once

// MAC de la interfaz STA del ESP32 que corre gateway_ap.ino.
// Se lee en el monitor serie del gateway al arrancar ("MAC STA: ...") o con WiFi.macAddress().
#define SECRET_GATEWAY_MAC   {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0x01}

// Nombre de la red Wi-Fi que crea el gateway (AP_SSID en gateway_ap). El nodo solo la usa
// para averiguar el canal; si no la encuentra usa CANAL_DEFECTO.
#define SECRET_GATEWAY_SSID  "GEMELO-L419"
