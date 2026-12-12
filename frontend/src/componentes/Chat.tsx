import { useEffect, useRef, useState, type FormEvent } from "react";
import { preguntar, type Documento, type MensajeHistorial } from "../api";
import { aplicarEvento, respuestaVacia, textoPlano, type Respuesta } from "../respuesta";
import MensajeAsistente from "./MensajeAsistente";

const SUGERENCIAS = [
  "¿Qué tecnologías usa Padel Booking?",
  "¿Cómo se protege GestorPro contra ventas sin stock?",
  "¿Cómo se instala TaskFlow en Windows?",
];

type Turno = { id: number; rol: "usuario"; texto: string } | { id: number; rol: "asistente"; respuesta: Respuesta };

interface Props {
  documentos: Documento[];
  seleccionados: number[] | null; // null = todos
  sinSeleccion: boolean;
}

export default function Chat({ documentos, seleccionados, sinSeleccion }: Props) {
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [pregunta, setPregunta] = useState("");
  const [respondiendo, setRespondiendo] = useState(false);
  const final = useRef<HTMLDivElement>(null);
  const cancelar = useRef<AbortController | null>(null);

  useEffect(() => {
    final.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [turnos]);

  async function enviar(texto: string) {
    texto = texto.trim();
    if (!texto || respondiendo) return;
    // Se envían las últimas preguntas y respuestas para entender preguntas de seguimiento
    const historial: MensajeHistorial[] = turnos.slice(-6).map((t) =>
      t.rol === "usuario"
        ? { rol: "usuario", texto: t.texto }
        : { rol: "asistente", texto: textoPlano(t.respuesta.partes) || "(sin respuesta)" },
    );
    const id = Date.now();
    setTurnos((ts) => [...ts, { id, rol: "usuario", texto }, { id: id + 1, rol: "asistente", respuesta: respuestaVacia() }]);
    setPregunta("");
    setRespondiendo(true);
    const actualizar = (cambio: (r: Respuesta) => Respuesta) =>
      setTurnos((ts) => ts.map((t) => (t.id === id + 1 && t.rol === "asistente" ? { ...t, respuesta: cambio(t.respuesta) } : t)));

    cancelar.current = new AbortController();
    try {
      for await (const evento of preguntar(texto, historial, seleccionados, cancelar.current.signal)) {
        actualizar((r) => aplicarEvento(r, evento));
      }
      actualizar((r) => ({ ...r, terminada: true }));
    } catch (e) {
      const mensaje =
        e instanceof DOMException && e.name === "AbortError"
          ? "Respuesta detenida."
          : e instanceof Error && e.message !== "Failed to fetch"
            ? e.message
            : "No se ha podido conectar con el servidor.";
      actualizar((r) => ({ ...r, terminada: true, error: mensaje }));
    } finally {
      setRespondiendo(false);
    }
  }

  function alEnviar(e: FormEvent) {
    e.preventDefault();
    enviar(pregunta);
  }

  const hayEjemplos = documentos.some((d) => d.ejemplo);

  return (
    <section className="panel chat" aria-label="Conversación">
      <div className="mensajes" aria-live="polite">
        {turnos.length === 0 && (
          <div className="bienvenida">
            <h2>¿Qué quieres saber?</h2>
            <p>
              Los documentos de ejemplo son la documentación de mis proyectos. También puedes subir tus propios PDFs.
            </p>
            {hayEjemplos && (
              <div className="sugerencias">
                {SUGERENCIAS.map((s) => (
                  <button key={s} className="sugerencia" onClick={() => enviar(s)}>
                    {s}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {turnos.map((t) =>
          t.rol === "usuario" ? (
            <div key={t.id} className="mensaje mensaje-usuario">
              {t.texto}
            </div>
          ) : (
            <MensajeAsistente key={t.id} respuesta={t.respuesta} />
          ),
        )}
        <div ref={final} />
      </div>
      <form className="formulario" onSubmit={alEnviar}>
        <textarea
          value={pregunta}
          onChange={(e) => setPregunta(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              enviar(pregunta);
            }
          }}
          placeholder={sinSeleccion ? "Marca al menos un documento" : "Escribe tu pregunta…"}
          aria-label="Pregunta"
          maxLength={1000}
          rows={2}
          disabled={sinSeleccion}
        />
        {respondiendo ? (
          <button type="button" className="boton" onClick={() => cancelar.current?.abort()}>
            Detener
          </button>
        ) : (
          <button type="submit" className="boton boton-principal" disabled={!pregunta.trim() || sinSeleccion}>
            Preguntar
          </button>
        )}
      </form>
    </section>
  );
}
