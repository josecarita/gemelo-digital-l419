# Nube: EMQX Serverless y Supabase

La nube es una capa **opcional**: el gateway guarda los datos en el aula aunque esta parte no funcione.

```
puente ESP32 --MQTT/TLS 8883--> EMQX Serverless --regla + conector HTTP--> Supabase (PostgreSQL) --> interfaz web
```

Todos los valores de este documento son de ejemplo (`xxxx`). Las claves reales no se publican.

## 1. Supabase

1. Crear un proyecto en supabase.com (plan gratuito).
2. **SQL Editor → New query**: pegar [`supabase_setup.sql`](supabase_setup.sql) y ejecutar. Crea:
   - la tabla `mediciones` (una fila por mensaje: `grupo`, `nodo`, `tipo`, `ts`, `fecha`, `anomalias` y el JSON completo en `datos`);
   - la función `insertar_medicion(m jsonb, topico text)`, que solo puede ejecutar el rol `service_role`;
   - la vista `ultimos` (último mensaje de cada nodo);
   - una política de **solo lectura** para la clave `anon` (la que usa la interfaz);
   - la publicación en tiempo real (`supabase_realtime`);
   - un trabajo de `pg_cron` que borra cada día los datos con más de 7 días.
3. **Project Settings → API**: anotar la *Project URL*, la clave `anon` (interfaz, solo lectura) y la clave
   `service_role` (solo para el conector de EMQX; nunca en la interfaz ni en un repositorio).

## 2. EMQX Serverless

1. Crear un deployment Serverless en cloud.emqx.com y fijar el **límite de gasto en $0**.
2. **Access Control → Authentication**: crear dos usuarios:
   - uno para el puente, que **solo publica** en `utec/gemelo/<grupo>/#`;
   - uno para la interfaz u otros clientes, que **solo se suscribe**.
   Limitar los permisos de cada uno en **Access Control → Authorization**.
3. **Overview**: anotar la dirección (`xxxx.ala.us-east-1.emqxsl.com`), el puerto 8883 y descargar el
   *CA Certificate*. Estos valores van en `firmware/puente_emqx/secrets.h`.
4. **Data Integration → HTTP Server** (conector):

   | Campo | Valor de ejemplo |
   |---|---|
   | URL | `https://xxxx.supabase.co/rest/v1/rpc/insertar_medicion` |
   | Método | `POST` |
   | Headers | `apikey: <service_role>`, `Authorization: Bearer <service_role>`, `Content-Type: application/json` |

5. **Regla** (Data Integration → Rules):

   ```sql
   SELECT payload, topic
   FROM "utec/gemelo/+/+/+"
   WHERE regex_match(topic, '/nodo[0-9]+/')
   ```

   Acción: el conector HTTP anterior con el cuerpo

   ```json
   {"m": ${payload}, "topico": "${topic}"}
   ```

   El filtro deja fuera `utec/gemelo/<grupo>/puente/estado`, que no es una medición.
6. Probar publicando un mensaje de ejemplo desde la consola de EMQX (ver `docs/ejemplos_mensajes.json`) y revisar la
   fila en **Supabase → Table Editor → mediciones**.

## 3. Lectura desde la interfaz

```js
import { createClient } from "@supabase/supabase-js";
const supabase = createClient("https://xxxx.supabase.co", "<clave anon>");

const { data: ultimos } = await supabase.from("ultimos").select("nodo, tipo, fecha, anomalias, datos");

supabase.channel("mediciones")
  .on("postgres_changes", { event: "INSERT", schema: "public", table: "mediciones" }, (p) => console.log(p.new))
  .subscribe();
```

## Límites del plan gratuito

- Supabase: 500 MB. Con ~1 registro por segundo son ~85 000 filas al día (~40 MB); por eso se borran los datos con más
  de 7 días.
- Retraso de extremo a extremo: 30–60 s, por el ciclo del puente.
