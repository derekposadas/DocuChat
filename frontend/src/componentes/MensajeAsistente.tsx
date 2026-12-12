import { useState } from "react";
import Markdown from "react-markdown";
import { aMarkdown, type CitaNumerada, type Respuesta } from "../respuesta";
import PanelFuente from "./PanelFuente";

export default function MensajeAsistente({ respuesta }: { respuesta: Respuesta }) {
  const [abierta, setAbierta] = useState<CitaNumerada | null>(null);
  const texto = aMarkdown(respuesta.partes);
  const pensando = !respuesta.terminada && respuesta.partes.length === 0;

  return (
    <div className="mensaje mensaje-asistente">
      {pensando && (
        <p className="pensando" aria-label="Pensando">
          <span />
          <span />
          <span />
          {respuesta.fuentes.length > 0 && (
            <small>
              {respuesta.fuentes.length} fragmentos encontrados en {new Set(respuesta.fuentes.map((f) => f.titulo)).size}{" "}
              documento(s)
            </small>
          )}
        </p>
      )}
      {texto && (
        <div className="markdown">
          <Markdown
            components={{
              a: ({ href, children }) => {
                const numero = href?.startsWith("#cita-") ? Number(href.slice(6)) : null;
                const cita = numero ? respuesta.citas.find((c) => c.numero === numero) : undefined;
                if (!cita) return <a href={href}>{children}</a>;
                const fuente = respuesta.fuentes[cita.fuente];
                return (
                  <button
                    className={`cita${abierta?.numero === cita.numero ? " activa" : ""}`}
                    onClick={() => setAbierta(abierta?.numero === cita.numero ? null : cita)}
                    title={fuente ? `${fuente.titulo}, pág. ${fuente.pagina}` : undefined}
                    aria-label={`Fuente ${cita.numero}`}
                  >
                    {cita.numero}
                  </button>
                );
              },
            }}
          >
            {texto}
          </Markdown>
        </div>
      )}
      {respuesta.error && (
        <p className="aviso aviso-error" role="alert">
          {respuesta.error}
        </p>
      )}
      {abierta && respuesta.fuentes[abierta.fuente] && (
        <PanelFuente cita={abierta} fuente={respuesta.fuentes[abierta.fuente]} onCerrar={() => setAbierta(null)} />
      )}
      {respuesta.terminada && respuesta.citas.length > 0 && (
        <ol className="lista-fuentes">
          {respuesta.citas.map((c) => {
            const f = respuesta.fuentes[c.fuente];
            return (
              f && (
                <li key={c.numero}>
                  <button className="enlace" onClick={() => setAbierta(c)}>
                    <span className="cita">{c.numero}</span> {f.titulo}, pág. {f.pagina}
                  </button>
                </li>
              )
            );
          })}
        </ol>
      )}
    </div>
  );
}
