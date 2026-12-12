import { useRef, useState } from "react";
import { borrarDocumento, subirDocumento, type Documento, type Estado } from "../api";

interface Props {
  documentos: Documento[];
  estado: Estado | null;
  excluidos: Set<number>;
  onCambiarExcluidos: (excluidos: Set<number>) => void;
  onCambio: () => Promise<void>;
}

export default function Documentos({ documentos, estado, excluidos, onCambiarExcluidos, onCambio }: Props) {
  const [subiendo, setSubiendo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [arrastrando, setArrastrando] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);

  const ejemplos = documentos.filter((d) => d.ejemplo);
  const propios = documentos.filter((d) => !d.ejemplo);
  const limites = estado?.limites;

  async function subir(archivo: File | undefined) {
    if (!archivo) return;
    setError(null);
    setSubiendo(archivo.name);
    try {
      const nuevo = await subirDocumento(archivo);
      // Al subir un documento propio, se pregunta solo sobre él
      onCambiarExcluidos(new Set(documentos.map((d) => d.id).filter((id) => id !== nuevo.id)));
      await onCambio();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se ha podido subir el PDF");
    } finally {
      setSubiendo(null);
      if (entrada.current) entrada.current.value = "";
    }
  }

  async function borrar(documento: Documento) {
    try {
      await borrarDocumento(documento.id);
      await onCambio();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se ha podido borrar el documento");
    }
  }

  function alternar(id: number) {
    const nuevos = new Set(excluidos);
    if (nuevos.has(id)) nuevos.delete(id);
    else nuevos.add(id);
    onCambiarExcluidos(nuevos);
  }

  const casilla = (d: Documento) => (
    <label className="documento-nombre">
      <input type="checkbox" checked={!excluidos.has(d.id)} onChange={() => alternar(d.id)} />
      <span>
        {d.titulo}
        <small>
          {d.paginas} {d.paginas === 1 ? "página" : "páginas"}
        </small>
      </span>
    </label>
  );

  return (
    <aside className="panel documentos" aria-label="Documentos">
      <h2>Documentos</h2>
      <p className="ayuda">Marca en qué documentos quieres buscar.</p>

      <h3>De ejemplo</h3>
      {ejemplos.length === 0 && (
        <p className="ayuda">{estado && !estado.ejemplos_listos ? "Cargando documentos de ejemplo…" : "Ninguno"}</p>
      )}
      <ul className="lista-documentos">
        {ejemplos.map((d) => (
          <li key={d.id}>{casilla(d)}</li>
        ))}
      </ul>

      <h3>Tus PDFs</h3>
      <ul className="lista-documentos">
        {propios.map((d) => (
          <li key={d.id}>
            {casilla(d)}
            <button className="boton-icono" onClick={() => borrar(d)} aria-label={`Borrar ${d.titulo}`} title="Borrar">
              ✕
            </button>
          </li>
        ))}
      </ul>

      <div
        className={`zona-subida${arrastrando ? " arrastrando" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setArrastrando(true);
        }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={(e) => {
          e.preventDefault();
          setArrastrando(false);
          subir(e.dataTransfer.files[0]);
        }}
      >
        {subiendo ? (
          <p aria-live="polite">
            <span className="girando" aria-hidden="true" /> Procesando {subiendo}…
          </p>
        ) : (
          <>
            <button className="boton" onClick={() => entrada.current?.click()}>
              Subir un PDF
            </button>
            <p className="ayuda">o arrástralo aquí</p>
          </>
        )}
        <input
          ref={entrada}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          data-testid="entrada-pdf"
          onChange={(e) => subir(e.target.files?.[0])}
        />
      </div>
      {error && (
        <p className="aviso aviso-error" role="alert">
          {error}
        </p>
      )}
      {limites && (
        <p className="ayuda">
          Hasta {limites.documentos} PDFs de {limites.mb_por_pdf} MB y {limites.paginas_por_pdf} páginas. Solo tú los
          ves y se borran a las {limites.horas} horas.
        </p>
      )}
      {estado?.proveedor === "gemini" && (
        <p className="ayuda">
          Las respuestas las genera la API gratuita de Google Gemini, que puede usar los textos enviados para mejorar
          sus productos: no subas documentos confidenciales.
        </p>
      )}
    </aside>
  );
}
