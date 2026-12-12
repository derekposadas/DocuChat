# Desplegar la demo

La demo usa tres servicios, todos con plan gratuito y sin tarjeta:

- **API de Gemini:** genera las respuestas y los embeddings.
- **Neon:** base de datos PostgreSQL con pgvector.
- **Render:** ejecuta la aplicación.

Las claves se escriben solo en los formularios de cada servicio, nunca en el código.

## 1. Clave de la API de Gemini

En [aistudio.google.com/apikey](https://aistudio.google.com/apikey), entra con tu cuenta de Google y pulsa **Create API key**.

Si algún día prefieres usar Claude (de pago) para las respuestas, pon en Render la variable `IA=claude` y la clave `ANTHROPIC_API_KEY`. Los embeddings seguirían usando la clave de Gemini.

## 2. Base de datos en Neon

1. En [neon.tech](https://neon.tech), crea un proyecto con PostgreSQL 17 y región en Europa.
2. En **Connect**, copia la *connection string*. Empieza por `postgresql://` y termina en `sslmode=require`.

La aplicación crea las tablas, activa la extensión `vector` y carga los documentos de ejemplo al arrancar.

## 3. Aplicación en Render

1. En [dashboard.render.com](https://dashboard.render.com), entra en **New → Blueprint** y elige este repositorio. Render lee `render.yaml`.
2. Rellena las variables que pide:
   - `DATABASE_URL`: la connection string de Neon.
   - `GEMINI_API_KEY`: la clave de Gemini.
3. Pulsa **Deploy Blueprint**. La primera construcción tarda unos minutos.

Render publica la demo en `https://docuchat-xxxx.onrender.com` y la vuelve a desplegar cada vez que cambia `main`.

## Funcionamiento en los planes gratuitos

- **Render:** duerme el servicio tras 15 minutos sin visitas. La siguiente visita lo despierta en 30–60 segundos.
- **Neon:** suspende la base de datos tras 5 minutos sin uso. La primera consulta después tarda un segundo más.
- **Gemini:** el plan gratuito tiene límites por minuto y por día. Si se agotan, la web muestra un aviso, y al subir un PDF la aplicación espera y reintenta.
- **Documentos de ejemplo:** si añades PDF a `backend/datos`, se cargan en el siguiente arranque (los que ya estaban no se duplican).
