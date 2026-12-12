"""Límite de preguntas al día, por visitante y en total, para acotar el gasto de la demo."""

import hashlib

from .db import BaseDeDatos

TOTAL = "*"


def clave_ip(ip: str) -> str:
    # No se guarda la IP, solo un resumen que no permite recuperarla fácilmente
    return hashlib.sha256(f"docuchat:{ip}".encode()).hexdigest()[:16]


def consumir_pregunta(db: BaseDeDatos, ip: str, por_ip: int, totales: int) -> str | None:
    """Apunta una pregunta. Devuelve un mensaje de error si se ha superado algún límite."""
    clave = clave_ip(ip)
    with db.conexion() as conexion:
        # Bloquea la fila del total para que dos peticiones a la vez no se salten el límite
        conexion.execute("INSERT INTO uso_diario (clave) VALUES (%s), (%s) ON CONFLICT DO NOTHING", (TOTAL, clave))
        usos = {
            f["clave"]: f["preguntas"]
            for f in conexion.execute(
                """SELECT clave, preguntas FROM uso_diario
                   WHERE dia = current_date AND clave IN (%s, %s) ORDER BY clave FOR UPDATE""",
                (TOTAL, clave),
            )
        }
        if usos.get(TOTAL, 0) >= totales:
            return "La demo ha llegado al máximo de preguntas de hoy. Vuelve a probar mañana."
        if usos.get(clave, 0) >= por_ip:
            return f"Has hecho las {por_ip} preguntas de hoy permitidas en la demo. Vuelve a probar mañana."
        conexion.execute(
            "UPDATE uso_diario SET preguntas = preguntas + 1 WHERE dia = current_date AND clave IN (%s, %s)",
            (TOTAL, clave),
        )
    return None


def devolver_pregunta(db: BaseDeDatos, ip: str) -> None:
    """Descuenta una pregunta que no se ha podido responder por un error de la aplicación."""
    with db.conexion() as conexion:
        conexion.execute(
            """UPDATE uso_diario SET preguntas = greatest(preguntas - 1, 0)
               WHERE dia = current_date AND clave IN (%s, %s)""",
            (TOTAL, clave_ip(ip)),
        )
