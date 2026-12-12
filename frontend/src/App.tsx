import { useCallback, useEffect, useState } from "react";
import { listarDocumentos, obtenerEstado, type Documento, type Estado } from "./api";
import Chat from "./componentes/Chat";
import Documentos from "./componentes/Documentos";

export default function App() {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [documentos, setDocumentos] = useState<Documento[]>([]);
  const [excluidos, setExcluidos] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  const recargar = useCallback(async () => {
    try {
      setDocumentos(await listarDocumentos());
      setError(null);
    } catch {
      setError("No se puede conectar con el servidor. Si la demo llevaba tiempo sin uso, espera un minuto y recarga.");
    }
  }, []);

  useEffect(() => {
    obtenerEstado().then(setEstado).catch(() => undefined);
    recargar();
  }, [recargar]);

  // Mientras se cargan los documentos de ejemplo (primer arranque), se consulta cada pocos segundos
  useEffect(() => {
    if (!estado || estado.ejemplos_listos) return;
    const temporizador = setTimeout(async () => {
      const nuevo = await obtenerEstado().catch(() => estado);
      setEstado(nuevo);
      if (nuevo.ejemplos_listos) recargar();
    }, 3000);
    return () => clearTimeout(temporizador);
  }, [estado, recargar]);

  const seleccionados = documentos.filter((d) => !excluidos.has(d.id)).map((d) => d.id);

  return (
    <div className="app">
      <header className="cabecera">
        <h1>
          <span aria-hidden="true">📄</span> DocuChat
        </h1>
        <p>Pregunta a tus PDFs. La IA responde citando la página de donde sale cada dato.</p>
      </header>
      {error && (
        <p className="aviso aviso-error" role="alert">
          {error}
        </p>
      )}
      <main className="contenido">
        <Documentos
          documentos={documentos}
          estado={estado}
          excluidos={excluidos}
          onCambiarExcluidos={setExcluidos}
          onCambio={recargar}
        />
        <Chat
          documentos={documentos}
          seleccionados={seleccionados.length === documentos.length ? null : seleccionados}
          sinSeleccion={documentos.length > 0 && seleccionados.length === 0}
        />
      </main>
      <footer className="pie">
        Hecho por{" "}
        <a href="https://derekposadas.github.io" target="_blank" rel="noopener">
          Derek Posadas
        </a>{" "}
        · Python, FastAPI, PostgreSQL + pgvector y React
        {estado && estado.proveedor !== "prueba" && <> · Respuestas generadas con {estado.modelo}</>} ·{" "}
        <a href="https://github.com/derekposadas/DocuChat" target="_blank" rel="noopener">
          Código
        </a>
      </footer>
    </div>
  );
}
