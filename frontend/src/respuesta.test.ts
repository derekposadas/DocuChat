import { leerEventoSse } from "./api";
import { aMarkdown, aplicarEvento, respuestaVacia, textoPlano, type Respuesta } from "./respuesta";
import type { EventoRespuesta } from "./api";

const aplicar = (eventos: EventoRespuesta[]): Respuesta => eventos.reduce(aplicarEvento, respuestaVacia());

const fuentes = [
  { documento_id: 1, titulo: "Reglamento", pagina: 1, texto: "Cada reserva dura noventa minutos." },
  { documento_id: 1, titulo: "Reglamento", pagina: 2, texto: "Se puede cancelar hasta 24 horas antes." },
];

describe("respuesta", () => {
  it("numera las fuentes en el orden en que se citan y reutiliza el número", () => {
    const r = aplicar([
      { tipo: "fuentes", fuentes },
      { tipo: "texto", texto: "Se puede cancelar 24 h antes" },
      { tipo: "cita", fuente: 1, texto: "Se puede cancelar hasta 24 horas antes." },
      { tipo: "texto", texto: " y cada reserva dura 90 minutos" },
      { tipo: "cita", fuente: 0, texto: "Cada reserva dura noventa minutos." },
      { tipo: "texto", texto: ". Repito: 24 h" },
      { tipo: "cita", fuente: 1, texto: "Se puede cancelar hasta 24 horas antes." },
      { tipo: "cita", fuente: 1, texto: "Otra frase." },
      { tipo: "fin", motivo: "end_turn" },
    ]);
    expect(aMarkdown(r.partes)).toBe(
      "Se puede cancelar 24 h antes[1](#cita-1) y cada reserva dura 90 minutos[2](#cita-2). Repito: 24 h[1](#cita-1)",
    );
    expect(r.citas).toEqual([
      { numero: 1, fuente: 1, frases: ["Se puede cancelar hasta 24 horas antes.", "Otra frase."] },
      { numero: 2, fuente: 0, frases: ["Cada reserva dura noventa minutos."] },
    ]);
    expect(r.terminada).toBe(true);
    expect(textoPlano(r.partes)).toBe("Se puede cancelar 24 h antes y cada reserva dura 90 minutos. Repito: 24 h");
  });

  it("guarda el mensaje de error", () => {
    const r = aplicar([{ tipo: "texto", texto: "Hola" }, { tipo: "error", mensaje: "Sin clave" }]);
    expect(r.error).toBe("Sin clave");
    expect(r.terminada).toBe(true);
  });

  it("lee los eventos SSE", () => {
    expect(leerEventoSse('event: texto\ndata: {"texto": "Hola"}')).toEqual({ tipo: "texto", texto: "Hola" });
    expect(leerEventoSse('event: cita\ndata: {"fuente": 2, "texto": "x"}')).toEqual({ tipo: "cita", fuente: 2, texto: "x" });
    expect(leerEventoSse("event: desconocido\ndata: {}")).toBeNull();
    expect(leerEventoSse(": comentario")).toBeNull();
  });
});

describe("citas sin frases concretas (Gemini)", () => {
  it("numera la fuente sin guardar frases vacías", () => {
    const r = aplicar([
      { tipo: "texto", texto: "Cuesta 20 €" },
      { tipo: "cita", fuente: 0, texto: "" },
    ]);
    expect(r.citas).toEqual([{ numero: 1, fuente: 0, frases: [] }]);
  });
});
