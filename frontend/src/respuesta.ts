// Estado de una respuesta que se va construyendo con los eventos del streaming
import type { EventoRespuesta, Fuente } from "./api";

export type Parte = { tipo: "texto"; texto: string } | { tipo: "cita"; numero: number };

export interface CitaNumerada {
  numero: number; // número que se muestra: [1], [2]...
  fuente: number; // posición en la lista de fuentes
  frases: string[]; // frases concretas que Claude ha usado de esa fuente
}

export interface Respuesta {
  partes: Parte[];
  fuentes: Fuente[];
  citas: CitaNumerada[];
  terminada: boolean;
  error?: string;
}

export const respuestaVacia = (): Respuesta => ({ partes: [], fuentes: [], citas: [], terminada: false });

export function aplicarEvento(respuesta: Respuesta, evento: EventoRespuesta): Respuesta {
  switch (evento.tipo) {
    case "fuentes":
      return { ...respuesta, fuentes: evento.fuentes };
    case "texto": {
      const partes = [...respuesta.partes];
      const ultima = partes.at(-1);
      if (ultima?.tipo === "texto") partes[partes.length - 1] = { tipo: "texto", texto: ultima.texto + evento.texto };
      else partes.push({ tipo: "texto", texto: evento.texto });
      return { ...respuesta, partes };
    }
    case "cita": {
      // Cada fuente recibe un número la primera vez que se cita y lo conserva
      let citas = respuesta.citas;
      let cita = citas.find((c) => c.fuente === evento.fuente);
      if (!cita) {
        cita = { numero: citas.length + 1, fuente: evento.fuente, frases: [] };
        citas = [...citas, cita];
      }
      if (evento.texto && !cita.frases.includes(evento.texto)) {
        const actualizada = { ...cita, frases: [...cita.frases, evento.texto] };
        citas = citas.map((c) => (c.numero === actualizada.numero ? actualizada : c));
      }
      const ultima = respuesta.partes.at(-1);
      const repetida = ultima?.tipo === "cita" && ultima.numero === cita.numero;
      const partes: Parte[] = repetida ? respuesta.partes : [...respuesta.partes, { tipo: "cita", numero: cita.numero }];
      return { ...respuesta, citas, partes };
    }
    case "fin":
      return { ...respuesta, terminada: true };
    case "error":
      return { ...respuesta, terminada: true, error: evento.mensaje };
  }
}

/** Texto de la respuesta en Markdown, con cada cita como un enlace especial "#cita-N". */
export function aMarkdown(partes: Parte[]): string {
  return partes
    .map((p) => (p.tipo === "texto" ? p.texto : `[${p.numero}](#cita-${p.numero})`))
    .join("");
}

/** Texto sin citas, para enviarlo como historial en las preguntas siguientes. */
export function textoPlano(partes: Parte[]): string {
  return partes
    .filter((p) => p.tipo === "texto")
    .map((p) => (p as { texto: string }).texto)
    .join("");
}
