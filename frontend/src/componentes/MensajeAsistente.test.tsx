import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { aplicarEvento, respuestaVacia } from "../respuesta";
import type { EventoRespuesta } from "../api";
import MensajeAsistente from "./MensajeAsistente";

const eventos: EventoRespuesta[] = [
  {
    tipo: "fuentes",
    fuentes: [
      { documento_id: 1, titulo: "Reglamento", pagina: 2, texto: "Horario de verano. Se puede cancelar hasta 24 horas antes. Fin." },
    ],
  },
  { tipo: "texto", texto: "Puedes cancelar **sin coste** hasta 24 h antes." },
  { tipo: "cita", fuente: 0, texto: "Se puede cancelar hasta 24 horas antes." },
  { tipo: "fin", motivo: "end_turn" },
];

describe("MensajeAsistente", () => {
  it("muestra la respuesta en Markdown con citas que abren el fragmento resaltado", async () => {
    render(<MensajeAsistente respuesta={eventos.reduce(aplicarEvento, respuestaVacia())} />);
    expect(screen.getByText("sin coste").tagName).toBe("STRONG");
    expect(screen.getByText("Reglamento, pág. 2", { exact: false })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Fuente 1" }));
    const panel = screen.getByRole("region", { name: "Fuente 1" });
    expect(panel).toHaveTextContent("Reglamento · página 2");
    expect(panel.querySelector("mark")).toHaveTextContent("Se puede cancelar hasta 24 horas antes.");
  });

  it("muestra que está pensando hasta que llega el texto", () => {
    render(<MensajeAsistente respuesta={aplicarEvento(respuestaVacia(), eventos[0])} />);
    expect(screen.getByLabelText("Pensando")).toHaveTextContent("1 fragmentos encontrados en 1 documento(s)");
  });

  it("resalta citas que abarcan varias frases", async () => {
    const r = [
      eventos[0],
      { tipo: "texto", texto: "Info" } as const,
      { tipo: "cita", fuente: 0, texto: "Horario de verano.Se puede cancelar hasta 24 horas antes." } as const,
      { tipo: "fin", motivo: "end_turn" } as const,
    ].reduce(aplicarEvento, respuestaVacia());
    render(<MensajeAsistente respuesta={r} />);
    await userEvent.click(screen.getByRole("button", { name: "Fuente 1" }));
    expect(screen.getByRole("region").querySelectorAll("mark")).toHaveLength(2);
  });
});
