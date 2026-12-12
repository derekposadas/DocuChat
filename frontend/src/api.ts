// Cliente de la API de DocuChat

export interface Documento {
  id: number;
  titulo: string;
  archivo: string;
  paginas: number;
  ejemplo: boolean;
}

export interface Fuente {
  documento_id: number;
  titulo: string;
  pagina: number;
  texto: string;
}

export interface Estado {
  ejemplos_listos: boolean;
  proveedor: "gemini" | "claude" | "prueba";
  modelo: string;
  limites: { preguntas_por_dia: number; documentos: number; mb_por_pdf: number; paginas_por_pdf: number; horas: number };
}

export interface MensajeHistorial {
  rol: "usuario" | "asistente";
  texto: string;
}

export type EventoRespuesta =
  | { tipo: "fuentes"; fuentes: Fuente[] }
  | { tipo: "texto"; texto: string }
  | { tipo: "cita"; fuente: number; texto: string }
  | { tipo: "fin"; motivo: string }
  | { tipo: "error"; mensaje: string };

export class ErrorApi extends Error {}

async function comprobar(respuesta: Response): Promise<Response> {
  if (respuesta.ok) return respuesta;
  let mensaje = `Error ${respuesta.status}`;
  try {
    const cuerpo = await respuesta.json();
    if (typeof cuerpo.detail === "string") mensaje = cuerpo.detail;
    else if (Array.isArray(cuerpo.detail)) mensaje = "Datos no válidos";
  } catch {
    /* respuesta sin JSON */
  }
  throw new ErrorApi(mensaje);
}

export async function obtenerEstado(): Promise<Estado> {
  return (await comprobar(await fetch("/api/estado"))).json();
}

export async function listarDocumentos(): Promise<Documento[]> {
  return (await comprobar(await fetch("/api/documentos"))).json();
}

export async function subirDocumento(archivo: File): Promise<Documento> {
  const datos = new FormData();
  datos.append("archivo", archivo);
  return (await comprobar(await fetch("/api/documentos", { method: "POST", body: datos }))).json();
}

export async function borrarDocumento(id: number): Promise<void> {
  await comprobar(await fetch(`/api/documentos/${id}`, { method: "DELETE" }));
}

/** Envía la pregunta y va devolviendo los eventos de la respuesta a medida que llegan (SSE). */
export async function* preguntar(
  pregunta: string,
  historial: MensajeHistorial[],
  documentos: number[] | null,
  signal?: AbortSignal,
): AsyncGenerator<EventoRespuesta> {
  const respuesta = await comprobar(
    await fetch("/api/preguntar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta, historial, documentos }),
      signal,
    }),
  );
  const lector = respuesta.body!.pipeThrough(new TextDecoderStream()).getReader();
  let pendiente = "";
  while (true) {
    const { value, done } = await lector.read();
    if (done) break;
    pendiente += value;
    const bloques = pendiente.split("\n\n");
    pendiente = bloques.pop() ?? "";
    for (const bloque of bloques) {
      const evento = leerEventoSse(bloque);
      if (evento) yield evento;
    }
  }
}

export function leerEventoSse(bloque: string): EventoRespuesta | null {
  let tipo = "";
  let datos = "";
  for (const linea of bloque.split("\n")) {
    if (linea.startsWith("event: ")) tipo = linea.slice(7);
    else if (linea.startsWith("data: ")) datos += linea.slice(6);
  }
  if (!tipo || !datos) return null;
  const json = JSON.parse(datos);
  switch (tipo) {
    case "fuentes":
      return { tipo, fuentes: json };
    case "texto":
      return { tipo, texto: json.texto };
    case "cita":
      return { tipo, fuente: json.fuente, texto: json.texto };
    case "fin":
      return { tipo, motivo: json.motivo };
    case "error":
      return { tipo, mensaje: json.mensaje };
    default:
      return null;
  }
}
