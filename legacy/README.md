# Arquitectura anterior (obsoleta)

Esta carpeta conserva la primera arquitectura del proyecto como referencia. **Ya no se usa.**

`servidor_local/` levantaba en una laptop, con Docker Compose:

- **Mosquitto** (broker MQTT, puerto 1883) al que publicaba el gateway;
- **Telegraf**, que se suscribía a los tópicos y escribía en
- **InfluxDB** (series de tiempo), mostrada en
- **Grafana** con los tableros `dashboard_gemelo_*.json`.

Las claves se leen de variables de entorno (`INFLUX_PASSWORD`, `INFLUX_TOKEN`, `GRAFANA_PASSWORD`), que no se incluyen.
Mosquitto aceptaba conexiones anónimas porque solo se usaba en pruebas dentro de una red local.

Por qué se reemplazó: ver la sección «Evolución del proyecto» del [README principal](../README.md#evolución-del-proyecto).
