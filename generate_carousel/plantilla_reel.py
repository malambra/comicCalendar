from functools import lru_cache
from math import hypot

from PIL import Image, ImageDraw

from plantilla import (
    Descripcion,
    ajustar,
    horario,
    intervalo_portada,
    mostrar_cartel,
    titulo_evento,
)


ANCHO, ALTO = 1080, 1920
ROJO, PUNTOS = "#ff5355", "#ff8585"
PAPEL, TINTA = "#fff8ee", "#171213"
IZQUIERDA, DERECHA = 80, 910
ANCHO_TEXTO = DERECHA - IZQUIERDA


@lru_cache(maxsize=1)
def fondo():
    imagen = Image.new("RGB", (ANCHO, ALTO), ROJO)
    dibujo = ImageDraw.Draw(imagen)
    for fila, y in enumerate(range(24, ALTO, 43)):
        for x in range(10 + 21 * (fila % 2), ANCHO, 43):
            distancia = hypot((x - 520) / 760, (y - 970) / 1140)
            radio = max(2, round(21 - 19 * distancia))
            dibujo.ellipse((x - radio, y - radio, x + radio, y + radio), fill=PUNTOS)
    return imagen


def texto(
    dibujo,
    valor,
    y,
    tamano,
    *,
    x=IZQUIERDA,
    ancho=ANCHO_TEXTO,
    lineas=1,
    minimo=24,
    alto=None,
    centrado=False,
    borde=0,
    color=TINTA,
):
    valor, fuente, (izq, arriba, dcha, abajo) = ajustar(
        dibujo, valor, ancho, tamano, minimo, lineas, True, alto=alto
    )
    if centrado:
        x += (ancho - (dcha - izq)) // 2
    dibujo.multiline_text(
        (x - izq, y - arriba),
        valor,
        font=fuente,
        fill=color,
        spacing=8,
        align="center" if centrado else "left",
        stroke_width=borde,
        stroke_fill=PAPEL,
    )
    return abajo - arriba


def tarjeta(dibujo, arriba, abajo):
    dibujo.rounded_rectangle((90, arriba + 10, 920, abajo + 10), radius=25, fill=TINTA)
    dibujo.rounded_rectangle(
        (IZQUIERDA, arriba, DERECHA, abajo),
        radius=25,
        fill=PAPEL,
        outline=TINTA,
        width=4,
    )


def marca(dibujo):
    dibujo.rounded_rectangle((80, 320, 420, 384), radius=30, fill=TINTA)
    texto(
        dibujo,
        "COMICPLAN · AGENDA",
        338,
        31,
        x=99,
        ancho=302,
        color=PAPEL,
        centrado=True,
    )


def portada(inicio, fin, cantidad):
    imagen = fondo().copy()
    dibujo = ImageDraw.Draw(imagen)
    marca(dibujo)
    texto(dibujo, str(cantidad), 461, 500, minimo=85, centrado=True, borde=18)
    linea = "EVENTO DE" if cantidad == 1 else "EVENTOS DE"
    texto(dibujo, linea, 884, 115, minimo=64, centrado=True, borde=8)
    texto(dibujo, "CÓMIC", 1010, 171, minimo=95, centrado=True, borde=10)

    tarjeta(dibujo, 1241, 1421)
    fecha = intervalo_portada(inicio, fin)
    texto(dibujo, fecha, 1289, 58, x=112, ancho=766, lineas=2, alto=112, centrado=True)
    return imagen


def ficha(evento, cartel=None):
    imagen = fondo().copy()
    dibujo = ImageDraw.Draw(imagen)
    localidad = evento.get("city", "").strip() or evento.get("province", "").strip()
    if localidad:
        texto(
            dibujo,
            localidad.upper(),
            336,
            111,
            minimo=44,
            alto=86,
            centrado=True,
            borde=7,
        )
    tipo = evento.get("type", "").strip().upper()
    if tipo:
        dibujo.rounded_rectangle((80, 436, 447, 494), radius=28, fill=TINTA)
        texto(
            dibujo,
            tipo,
            450,
            32,
            x=101,
            ancho=322,
            minimo=23,
            centrado=True,
            color=PAPEL,
        )

    titulo = titulo_evento(evento, localidad)
    dia, fecha, anio, horas = horario(evento)
    fecha_secundaria = f"{dia} · {anio}" if anio else dia
    direccion = evento.get("address", "").strip()
    if cartel is not None:
        texto(dibujo, titulo, 520, 67, minimo=45, lineas=2, alto=108, borde=4)
        mostrar_cartel(imagen, dibujo, cartel, (80, 652, 830, 574))
        tarjeta(dibujo, 1254, 1473)
        texto(dibujo, fecha, 1281, 68, x=109, ancho=765, minimo=43)
        hora = f" · {horas}" if horas != "Todo el día" else ""
        texto(dibujo, f"{fecha_secundaria}{hora}", 1350, 38, x=110, ancho=765)
        if direccion:
            recinto = direccion.split(",", 1)[0].strip()
            texto(dibujo, recinto, 1410, 43, x=110, ancho=765)
        return imagen

    alto_titulo = texto(dibujo, titulo, 518, 88, minimo=49, lineas=3, alto=213, borde=6)
    arriba = max(766, 518 + alto_titulo + 45)
    tarjeta(dibujo, arriba, 1473)
    texto(dibujo, fecha_secundaria, arriba + 36, 38, x=111, ancho=765)
    texto(dibujo, fecha, arriba + 91, 124, x=108, ancho=765, minimo=49)
    texto(dibujo, horas, arriba + 213, 53, x=110, ancho=765)
    dibujo.line((111, arriba + 295, 879, arriba + 295), fill=TINTA, width=3)
    if direccion:
        texto(dibujo, "DÓNDE", arriba + 324, 33, x=111, ancho=765)
        texto(dibujo, direccion, arriba + 370, 45, x=111, ancho=765, lineas=3, alto=142)
    descripcion = Descripcion()
    descripcion.feed(evento.get("description", ""))
    descripcion.close()
    resumen = " ".join(" ".join(descripcion.fragmentos).split())
    if resumen:
        texto(
            dibujo,
            resumen,
            arriba + (540 if direccion else 335),
            36,
            x=111,
            ancho=765,
            lineas=2,
            alto=90,
        )
    return imagen


def cierre():
    imagen = fondo().copy()
    dibujo = ImageDraw.Draw(imagen)
    marca(dibujo)
    texto(dibujo, "CONSULTA LA", 510, 129, minimo=75, centrado=True, borde=8)
    texto(dibujo, "AGENDA COMPLETA", 661, 109, minimo=64, centrado=True, borde=7)

    tarjeta(dibujo, 863, 1104)
    texto(dibujo, "comicplan.com", 928, 131, x=106, ancho=778, minimo=70, centrado=True)
    dibujo.line(((149, 1054), (472, 1047), (822, 1054)), fill=ROJO, width=9)

    dibujo.rounded_rectangle((80, 1207, 910, 1424), radius=25, fill=TINTA)
    texto(
        dibujo,
        "Alertas de eventos en Telegram",
        1253,
        49,
        ancho=780,
        x=105,
        centrado=True,
        color=PAPEL,
    )
    texto(
        dibujo,
        "@eventoscomic_bot",
        1328,
        47,
        ancho=780,
        x=105,
        centrado=True,
        color=PUNTOS,
    )
    return imagen
