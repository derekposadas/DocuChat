# Desplegar la demo

La demo usa tres servicios:

- **API de Gemini:** genera las respuestas, gratis.
- **Neon:** base de datos, gratis.
- **Hugging Face Spaces:** aplicación, gratis.

Las claves se escriben solo en los formularios de cada servicio, nunca en el código.

## 1. Clave de la API de Gemini

1. En [aistudio.google.com/apikey](https://aistudio.google.com/apikey), entra con tu cuenta de Google y pulsa **Create API key**. El plan gratuito no pide tarjeta.
2. Guarda la clave para el paso 3.

Si algún día prefieres usar Claude (de pago), pon en el Space la variable `IA=claude` y el secreto `ANTHROPIC_API_KEY` en lugar de la clave de Gemini.

## 2. Base de datos en Neon

1. En [neon.tech](https://neon.tech), crea un proyecto con PostgreSQL 17 y región en Europa.
2. En **Connect**, copia la *connection string*. Empieza por `postgresql://` y termina en `sslmode=require`.

La aplicación crea las tablas y activa la extensión `vector` al arrancar.

## 3. Space en Hugging Face

1. En [huggingface.co](https://huggingface.co), crea una cuenta y entra en **New Space**:
   - **Nombre:** `docuchat`
   - **SDK:** Docker → *Blank*
   - **Hardware:** CPU basic (gratis)
   - **Visibilidad:** Public
2. En **Settings → Variables and secrets** del Space, añade:
   - Secreto `GEMINI_API_KEY`: la clave del paso 1.
   - Secreto `DATABASE_URL`: la connection string del paso 2.
   - Variable `COOKIE_SEGURA` con el valor `true`.
3. En tu perfil, entra en **Settings → Access Tokens** y crea un token de tipo *Write*. Si lo creas *Fine-grained*, dale permiso de escritura solo sobre el Space.

## 4. Publicación automática desde GitHub

En el repositorio de GitHub, entra en **Settings → Secrets and variables → Actions** y añade:

- En la pestaña **Secrets**, `HF_TOKEN`: el token del paso 3.
- En la pestaña **Variables**, `HF_SPACE`: `tu-usuario/docuchat`.

A partir de ahí, cada cambio en `main` que pase el CI se sube al Space. Para la primera vez, vuelve a lanzar el workflow **CI** desde la pestaña **Actions**.

Hugging Face construye la imagen en unos 5–10 minutos. La demo queda en `https://tu-usuario-docuchat.hf.space`.

## Funcionamiento en el plan gratuito

- **Hugging Face:** el Space se duerme tras 48 horas sin visitas. La siguiente visita lo despierta en uno o dos minutos.
- **Neon:** suspende la base de datos tras 5 minutos sin uso. La primera consulta después tarda un segundo más.
- **Documentos de ejemplo:** se cargan solos en el primer arranque. Si añades PDF a `backend/datos`, se cargan en el siguiente arranque (los que ya estaban no se duplican).
