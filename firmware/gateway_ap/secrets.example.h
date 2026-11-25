// Copiar este archivo como secrets.h (en esta misma carpeta) y completar los valores.
// secrets.h está en .gitignore: no se sube al repositorio.
#pragma once

// Red Wi-Fi propia que crea el gateway (MODO_AP = 1). Los nodos y el puente usan este nombre.
#define SECRET_AP_SSID   "GEMELO-L419"
#define SECRET_AP_PASS   "cambiar-esta-clave"   // mínimo 8 caracteres

// Solo si MODO_AP = 0: red existente (2,4 GHz) a la que se conecta el gateway.
#define SECRET_STA_SSID  "nombre-de-la-red"
#define SECRET_STA_PASS  "clave-de-la-red"
