import type { Fuente } from "../api";
import type { CitaNumerada } from "../respuesta";

interface Props {
  cita: CitaNumerada;
  fuente: Fuente;
  onCerrar: () => void;
}

/** Muestra el fragmento del documento con las frases citadas resaltadas. */
export default function PanelFuente({ cita, fuente, onCerrar }: Props) {
  return (
    <div className="panel-fuente" role="region" aria-label={`Fuente ${cita.numero}`}>
      <div className="panel-fuente-cabecera">
        <strong>
          <span className="cita">{cita.numero}</span> {fuente.titulo} · página {fuente.pagina}
        </strong>
        <button className="boton-icono" onClick={onCerrar} aria-label="Cerrar fuente">
          ✕
        </button>
      </div>
      <p className="fragmento">{resaltar(fuente.texto, cita.frases)}</p>
    </div>
  );
}

export function resaltar(texto: string, frases: string[]): React.ReactNode[] {
  // Posiciones de cada frase citada dentro del fragmento
  const tramos: [number, number][] = [];
  for (const frase of frases) {
    // Una cita puede abarcar varias frases seguidas: se busca cada una por separado
    const partes = texto.includes(frase.trim()) ? [frase] : frase.split(/(?<=[.!?:;])\s*/);
    for (const parte of partes.map((p) => p.trim()).filter((p) => p.length > 2)) {
      const inicio = texto.indexOf(parte);
      if (inicio >= 0) tramos.push([inicio, inicio + parte.length]);
    }
  }
  tramos.sort((a, b) => a[0] - b[0]);
  const nodos: React.ReactNode[] = [];
  let posicion = 0;
  for (const [inicio, fin] of tramos) {
    if (inicio < posicion) continue;
    nodos.push(texto.slice(posicion, inicio));
    nodos.push(<mark key={inicio}>{texto.slice(inicio, fin)}</mark>);
    posicion = fin;
  }
  nodos.push(texto.slice(posicion));
  return nodos;
}
