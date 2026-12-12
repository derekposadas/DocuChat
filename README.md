# DocuChat

Asistente que responde preguntas sobre tus PDFs con IA generativa (Google Gemini o Claude). Cada dato de la respuesta lleva una cita: al pulsarla se ve el fragmento del documento y su página.

**Stack:** Python · FastAPI · PostgreSQL + pgvector · FastEmbed · API de Gemini / Claude · React + TypeScript · Vite · Docker

![Pantalla principal](docs/capturas/inicio.png)

## Qué hace

- **Documentos de ejemplo:** la documentación de mis otros proyectos (Padel Booking, GestorPro y TaskFlow), para probarlo al momento.
- **Tus PDFs:** puedes subir los tuyos. Solo los ves tú (sesión anónima con cookie) y se borran a las 24 horas.
- **Respuestas en streaming con citas:** el texto aparece mientras se genera, y cada afirmación enlaza con el fragmento del que sale.
- **Preguntas de seguimiento:** la conversación se envía como contexto, y la búsqueda tiene en cuenta la pregunta anterior ("¿y cuánto cuesta?").
- **Eliges dónde buscar:** casillas para limitar la búsqueda a algunos documentos.

## Cómo funciona (RAG)

```
PDF ──► texto por página ──► fragmentos de ~1200 caracteres ──► embeddings ──► PostgreSQL
                                                                     (pgvector + texto completo)

Pregunta ──► búsqueda híbrida ──► 8 fragmentos ──► Gemini o Claude ──► respuesta con citas
```

1. **Lectura y fragmentos** (`app/pdf.py`): se extrae el texto de cada página con pypdf, se limpian los saltos de línea del maquetado y se divide en fragmentos que respetan las frases y se solapan un poco, para no partir una idea entre dos fragmentos.
2. **Embeddings** (`app/embeddings.py`): cada fragmento se convierte en un vector de 384 dimensiones con `paraphrase-multilingual-MiniLM-L12-v2`. El modelo se ejecuta en el propio servidor con FastEmbed (ONNX, sin GPU), así que no hace falta otra API de pago.
3. **Búsqueda híbrida** (`app/busqueda.py`): una sola consulta SQL combina dos búsquedas:
   - **Por significado:** distancia coseno con pgvector y un índice HNSW.
   - **Por palabras:** búsqueda de texto completo de PostgreSQL en español, que reconoce "precios" y "precio" como la misma palabra.

   Las dos listas se unen con *Reciprocal Rank Fusion*: cada resultado suma `1 / (60 + posición)` en cada lista. Así se encuentran tanto las preguntas formuladas con otras palabras como los términos exactos (nombres, siglas).
4. **Respuesta con citas:** el modelo se elige con la variable `IA`, y los dos dan el mismo resultado en la interfaz.
   - **Gemini** (`app/gemini.py`, la opción de la demo porque su API tiene plan gratuito): recibe los fragmentos numerados y marca cada dato con su número, por ejemplo `[2]`. El backend detecta esas marcas mientras llega el texto, aunque una marca venga partida entre dos trozos del streaming, y las convierte en citas.
   - **Claude** (`app/asistente.py`): los fragmentos se envían como bloques [`search_result`](https://platform.claude.com/docs/en/build-with-claude/search-results), divididos en frases y con las citas activadas. Claude indica exactamente qué frases respaldan cada parte de la respuesta, y la interfaz las resalta en el fragmento.
   - En los dos casos, el backend reenvía al navegador el texto y las citas como eventos SSE.

## Coste y límites de la demo

La demo usa el **plan gratuito de la API de Gemini** (modelo `gemini-flash-latest`), así que no cuesta nada. Para no agotar su cupo diario:

- **Por visitante:** 20 preguntas al día.
- **En total:** 150 preguntas al día.
- **PDFs:** 3 por sesión, de 10 MB y 80 páginas como máximo.
- **Errores:** si la API falla, la pregunta no se descuenta.

En el plan gratuito, Google puede usar los textos enviados para mejorar sus productos; la web lo avisa junto a la subida de PDFs.

Con `IA=claude` se usa Claude Opus 5.5, de pago por uso, con esfuerzo `low` para respuestas rápidas y baratas. Si sus filtros de seguridad rechazan una petición, la API la repite con otro modelo (`fallbacks`) en vez de cortar la respuesta.

Todo se cambia con variables de entorno (ver `backend/app/config.py`).

## Arrancar en local

### Con Docker

```bash
GEMINI_API_KEY=tu-clave docker compose up --build
```

Abre http://localhost:7860. Con Claude: `IA=claude ANTHROPIC_API_KEY=tu-clave docker compose up --build`. Sin clave de API, `IA=prueba docker compose up --build` arranca un modo de prueba que, en vez de generar una respuesta, muestra las frases encontradas con sus citas.

### Para desarrollar

```bash
docker run -d --name docuchat-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=docuchat -p 5432:5432 pgvector/pgvector:pg17

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,embeddings]"
GEMINI_API_KEY=tu-clave uvicorn app.main:crear_app --factory --reload

cd frontend
npm install
npm run dev          # http://localhost:5173 (las llamadas a /api van al backend)
```

## Tests

```bash
cd backend && pytest     # 32 tests: PDFs, fragmentos, búsqueda, límites, streaming y citas
cd frontend && npm test  # citas, eventos SSE y componente de respuesta
```

- **Backend:** los tests usan un PostgreSQL real (`TEST_DATABASE_URL`, por defecto el puerto 5433), embeddings sin modelo y un cliente de IA falso, así que no gastan llamadas a la API.
- **CI** (GitHub Actions) ejecuta los tests de backend y frontend y construye la imagen Docker con el modelo de embeddings real. Después hace una pregunta de punta a punta.

## Despliegue

- **Aplicación:** [Hugging Face Spaces](https://huggingface.co/spaces), con Docker (2 vCPU y 16 GB de RAM gratis, suficiente para el modelo de embeddings).
- **Base de datos:** [Neon](https://neon.tech) (PostgreSQL con pgvector, plan gratuito).

Cada cambio en `main` que pasa el CI se publica solo en el Space. Los pasos para configurarlo están en [docs/despliegue.md](docs/despliegue.md).

## Estructura

```
backend/
  app/
    main.py          API (FastAPI): documentos, preguntas en streaming (SSE), sesión, frontend
    pdf.py           Lectura de PDFs y división en fragmentos
    embeddings.py    Modelo local (FastEmbed) y versión sin modelo para tests
    busqueda.py      Búsqueda híbrida con pgvector + texto completo y RRF
    asistente.py     Petición a Claude con search_result y traducción del streaming
    gemini.py        Petición a Gemini y conversión de las marcas [n] en citas
    limites.py       Límites diarios de preguntas
    db.py            Esquema y conexión a PostgreSQL
  datos/             PDFs de ejemplo
  tests/
frontend/src/
  api.ts             Cliente de la API y lector de eventos SSE
  respuesta.ts       Construcción de la respuesta y numeración de citas
  componentes/       Documentos, Chat, MensajeAsistente, PanelFuente
```

<img src="docs/capturas/movil.png" alt="Versión móvil" width="300">

## Licencia

[MIT](LICENSE)

## Autor

**Derek Posadas Saucedo** · [Portfolio](https://derekposadas.github.io) · [GitHub](https://github.com/derekposadas)
