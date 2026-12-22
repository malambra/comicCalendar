import re
from datetime import datetime
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ANCHO, ALTO = 1080, 1200
ALTO_DISENO = 1350
MARGEN_VERTICAL = 30
AMARILLO, TINTA, CREMA, AZUL = "#ffdb4f", "#14110e", "#fff3ca", "#7ecde7"
PAPEL = "#fff9e9"
RECURSOS = Path(__file__).with_name("assets")
DIAS = ("LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO")
MESES = (
    "ENE",
    "FEB",
    "MAR",
    "ABR",
    "MAY",
    "JUN",
    "JUL",
    "AGO",
    "SEP",
    "OCT",
    "NOV",
    "DIC",
)
MESES_LARGOS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


class Descripcion(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fragmentos = []
        self.enlace = False

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.enlace = True

    def handle_endtag(self, tag):
        if tag == "a":
            self.enlace = False

    def handle_data(self, data):
        if not self.enlace:
            self.fragmentos.append(data)


def horario(evento):
    inicio = datetime.fromisoformat(evento["start_date"])
    fin = datetime.fromisoformat(evento["end_date"])
    dia = DIAS[inicio.weekday()]
    fecha = f"{inicio.day} {MESES[inicio.month - 1]}"
    anio = str(inicio.year)
    if inicio.date() != fin.date():
        dia = f"{dia[:3]} – {DIAS[fin.weekday()][:3]}"
        if inicio.year != fin.year:
            fecha = (
                f"{fecha} {inicio.year} – {fin.day} {MESES[fin.month - 1]} {fin.year}"
            )
            anio = ""
        elif inicio.month == fin.month:
            fecha = f"{inicio.day}–{fin.day} {MESES[inicio.month - 1]}"
        else:
            fecha = f"{fecha} – {fin.day} {MESES[fin.month - 1]}"
    hora_inicio, hora_fin = inicio.strftime("%H:%M"), fin.strftime("%H:%M")
    if (hora_inicio, hora_fin) == ("00:00", "23:59") or all(
        len(evento[campo]) == 10 for campo in ("start_date", "end_date")
    ):
        horas = "Todo el día"
    elif hora_inicio == hora_fin:
        horas = hora_inicio
    else:
        horas = f"{hora_inicio}–{hora_fin}"
    return dia, fecha, anio, horas


@lru_cache(maxsize=128)
def fuente(tamano, negrita):
    peso = "ExtraBold" if negrita else "Bold"
    return ImageFont.truetype(RECURSOS / f"Archivo-Condensed-{peso}.ttf", tamano)


def ajustar(dibujo, texto, ancho, tamano, minimo, max_lineas, negrita, alto=None):
    palabras = texto.split()
    for medida in range(tamano, minimo - 1, -2):
        font = fuente(medida, negrita)
        lineas = [""]
        for palabra in palabras:
            linea = f"{lineas[-1]} {palabra}" if lineas[-1] else palabra
            if lineas[-1] and font.getlength(linea) > ancho:
                lineas.append(palabra)
            else:
                lineas[-1] = linea
        if len(lineas) <= max_lineas and all(
            font.getlength(linea) <= ancho for linea in lineas
        ):
            texto = "\n".join(lineas)
            borde = dibujo.multiline_textbbox((0, 0), texto, font=font, spacing=8)
            if alto is None or borde[3] - borde[1] <= alto:
                return texto, font, borde
    lineas = lineas[:max_lineas]
    for i, linea in enumerate(lineas):
        if i == len(lineas) - 1 or font.getlength(linea) > ancho:
            while linea and font.getlength(linea + "…") > ancho:
                linea = linea[:-1]
            lineas[i] = linea.rstrip() + "…"

    texto = "\n".join(lineas)
    borde = dibujo.multiline_textbbox((0, 0), texto, font=font, spacing=8)
    return texto, font, borde


def escribir(dibujo, bloque, x, y, color, alineacion="left"):
    texto, font, (izq, arriba, _, _) = bloque
    dibujo.multiline_text(
        (x - izq, y - arriba), texto, font=font, fill=color, spacing=8, align=alineacion
    )


def texto_centrado(
    dibujo, texto, y, ancho, tamano, minimo, centro=ANCHO // 2, lineas=1
):
    bloque = ajustar(dibujo, texto, ancho, tamano, minimo, lineas, True)
    izq, _, dcha, _ = bloque[2]
    escribir(dibujo, bloque, centro - (dcha - izq) // 2, y, TINTA, "center")


def marco(dibujo, caja):
    dibujo.rectangle(tuple(coordenada + 13 for coordenada in caja), fill=TINTA)
    dibujo.rectangle(caja, fill=PAPEL, outline=TINTA, width=4)


def flecha(dibujo, x, y, largo, color):
    punta = x + largo
    dibujo.line((x, y, punta, y), fill=color, width=5)
    dibujo.line(
        ((punta - 16, y - 12), (punta, y), (punta - 16, y + 12)), fill=color, width=5
    )


def intervalo_portada(inicio, fin):
    primero = f"{inicio.day} de {MESES_LARGOS[inicio.month - 1]}"
    ultimo = f"{fin.day} de {MESES_LARGOS[fin.month - 1]} de {fin.year}"
    if inicio == fin:
        return ultimo
    if inicio.year != fin.year:
        return f"Del {primero} de {inicio.year} al {ultimo}"
    if inicio.month == fin.month:
        return f"Del {inicio.day} al {ultimo}"
    return f"Del {primero} al {ultimo}"


def ajustar_lienzo(imagen):
    composicion = ImageOps.contain(
        imagen, (ANCHO, ALTO - 2 * MARGEN_VERTICAL), Image.Resampling.LANCZOS
    )
    lienzo = Image.new("RGB", (ANCHO, ALTO), AMARILLO)
    x = (ANCHO - composicion.width) // 2
    y = (ALTO - composicion.height) // 2
    lienzo.paste(composicion, (x, y))
    return lienzo


def renderizar_portada(inicio, fin):
    imagen = Image.new("RGB", (ANCHO, ALTO_DISENO), AMARILLO)
    dibujo = ImageDraw.Draw(imagen)

    marca = ajustar(dibujo, "COMICPLAN · AGENDA", 900, 35, 29, 1, True)
    escribir(dibujo, marca, 62, 58, TINTA)
    dibujo.line((62, 116, 1018, 116), fill=TINTA, width=4)
    marco(dibujo, (66, 165, 1002, 1241))
    dibujo.polygon(
        (
            (422, 140),
            (657, 143),
            (651, 157),
            (659, 168),
            (652, 182),
            (658, 195),
            (424, 192),
            (431, 179),
            (423, 167),
            (430, 154),
        ),
        fill=AZUL,
    )

    texto_centrado(dibujo, "EVENTOS DE", 274, 827, 153, 113)
    texto_centrado(dibujo, "CÓMIC", 456, 827, 219, 169)
    dibujo.line(((611, 659), (710, 666), (802, 661)), fill=AZUL, width=10)
    dibujo.line((143, 757, 937, 757), fill=TINTA, width=5)
    texto_centrado(dibujo, intervalo_portada(inicio, fin), 804, 798, 52, 34, lineas=2)
    texto_centrado(dibujo, "En España", 937, 760, 36, 30)

    marco(dibujo, (136, 1086, 944, 1172))
    texto_centrado(
        dibujo, "Desliza para ver los de tu ciudad", 1111, 660, 43, 33, centro=505
    )
    flecha(dibujo, 852, 1128, 58, TINTA)
    return ajustar_lienzo(imagen)


def renderizar_cierre():
    imagen = Image.new("RGB", (ANCHO, ALTO_DISENO), AMARILLO)
    dibujo = ImageDraw.Draw(imagen)

    for texto, y in (("¿MÁS PLANES DE", 111), ("CÓMIC CERCA DE TI?", 259)):
        titular = ajustar(dibujo, texto, 968, 127, 90, 1, True)
        escribir(dibujo, titular, 56, y, TINTA)

    marco(dibujo, (57, 451, 1010, 742))
    texto_centrado(dibujo, "Consulta la agenda en", 495, 851, 46, 34)
    texto_centrado(dibujo, "comicplan.com", 567, 851, 143, 105)
    dibujo.line(((156, 699), (398, 694), (673, 694), (915, 699)), fill=AZUL, width=10)

    dibujo.rectangle((93, 809, 987, 992), fill=TINTA)
    flecha(dibujo, 136, 900, 73, PAPEL)
    telegram = ajustar(dibujo, "Activa las alertas en Telegram", 705, 50, 36, 1, True)
    escribir(dibujo, telegram, 246, 855, PAPEL)
    usuario = ajustar(dibujo, "@eventoscomic_bot", 705, 38, 32, 1, False)
    escribir(dibujo, usuario, 246, 913, AZUL)

    marco(dibujo, (107, 1053, 960, 1247))
    texto_centrado(dibujo, "Guarda esta agenda y compártela", 1092, 760, 48, 36)
    texto_centrado(dibujo, "con quien se apunta a todo", 1151, 760, 45, 34)
    dibujo.line(
        ((379, 1214), (481, 1218), (597, 1215), (707, 1207)), fill=AZUL, width=8
    )
    return ajustar_lienzo(imagen)


def mostrar_cartel(imagen, dibujo, cartel, caja):
    x, y, ancho, alto = caja
    cartel = ImageOps.contain(cartel, (ancho - 12, alto - 12), Image.Resampling.LANCZOS)
    izq = x + (ancho - cartel.width) // 2
    arriba = y + (alto - cartel.height) // 2
    dibujo.rectangle(
        (izq - 6, arriba - 6, izq + cartel.width + 5, arriba + cartel.height + 5),
        fill=CREMA,
        outline=TINTA,
        width=3,
    )
    imagen.paste(cartel, (izq, arriba), cartel)


def titulo_evento(evento, localidad):
    titulo = evento["summary"].strip()
    if localidad:
        return re.sub(
            rf"\s+en\s+{re.escape(localidad)}$", "", titulo, flags=re.IGNORECASE
        )
    return titulo


def renderizar(evento, cartel=None):
    imagen = Image.new("RGB", (ANCHO, ALTO_DISENO), AMARILLO)
    dibujo = ImageDraw.Draw(imagen)

    def texto(valor, x, y, ancho, tamano, minimo, lineas=1, negrita=True):
        bloque = ajustar(dibujo, valor, ancho, tamano, minimo, lineas, negrita)
        escribir(dibujo, bloque, x, y, TINTA)

    ciudad = evento.get("city", "").strip()
    provincia = evento.get("province", "").strip()
    localidad = ciudad or provincia
    if localidad:
        bloque = ajustar(dibujo, localidad.upper(), 470, 48, 28, 1, True)
        izq, arriba, dcha, abajo = bloque[2]
        ancho = max(255, dcha - izq + 72)
        dibujo.rectangle((56, 57, 56 + ancho, 137), fill=TINTA)
        escribir(
            dibujo,
            bloque,
            56 + (ancho - (dcha - izq)) // 2,
            97 - (abajo - arriba) // 2,
            CREMA,
        )
    tipo = evento.get("type", "").strip()
    if tipo:
        bloque = ajustar(dibujo, tipo.upper(), 318, 34, 24, 1, True)
        izq, arriba, dcha, abajo = bloque[2]
        x = 1024 - (dcha - izq) - 48
        dibujo.rounded_rectangle((x, 70, 1024, 124), radius=27, outline=TINTA, width=2)
        escribir(dibujo, bloque, x + 24, 97 - (abajo - arriba) // 2, TINTA)

    dibujo.line(((58, 168), (117, 173), (170, 170), (209, 162)), fill=AZUL, width=8)
    nombre = titulo_evento(evento, localidad)
    titulo = ajustar(dibujo, nombre.upper(), 968, 100, 42, 2, True, alto=148)
    escribir(dibujo, titulo, 56, 198, TINTA)
    y = max(335, 198 + titulo[2][3] - titulo[2][1] + 37)
    pie = ALTO_DISENO - 84
    fin_cuerpo = pie - 60

    dia, fecha, anio, horas = horario(evento)
    dia_y_anio = f"{dia} · {anio}" if anio else dia
    direccion = evento.get("address", "").strip()
    if (
        not direccion
        and ciudad
        and provincia
        and ciudad.casefold() != provincia.casefold()
    ):
        direccion = provincia

    if cartel is None:
        descripcion = Descripcion()
        descripcion.feed(evento.get("description", ""))
        descripcion.close()
        resumen = " ".join(" ".join(descripcion.fragmentos).split())
        if not (direccion or resumen):
            y += 137
            fin_cuerpo = y + 310
        dibujo.rounded_rectangle(
            (56, y, 1024, fin_cuerpo), radius=21, fill=CREMA, outline=TINTA, width=3
        )
        texto(dia_y_anio, 92, y + 49, 590, 37, 27)
        texto(fecha, 92, y + 122, 590, 132, 42)
        dibujo.line((718, y + 54, 718, y + 217), fill=TINTA, width=2)
        texto("HORARIO", 752, y + 80, 235, 32, 24)
        texto(horas, 752, y + 140, 235, 49, 29)
        if direccion or resumen:
            dibujo.line((92, y + 275, 988, y + 275), fill=TINTA, width=2)
        if direccion:
            texto("DÓNDE", 92, y + 335, 896, 33, 25)
            texto(direccion, 92, y + 396, 896, 51, 35, 3, negrita=False)
        if resumen:
            texto(
                resumen,
                92,
                y + (616 if direccion else 337),
                896,
                39,
                29,
                3,
                negrita=False,
            )
    elif cartel.width / cartel.height > 1.3:
        mostrar_cartel(imagen, dibujo, cartel, (56, y, 968, fin_cuerpo - 200 - y))
        ficha = fin_cuerpo - 155
        texto(dia_y_anio, 56, ficha, 320, 30, 22)
        texto(fecha, 56, ficha + 45, 340, 58, 28)
        if horas != "Todo el día":
            texto(horas, 56, ficha + 112, 340, 34, 26)
        if direccion:
            dibujo.line((425, ficha, 425, fin_cuerpo), fill=TINTA, width=2)
            texto("DÓNDE", 453, ficha, 571, 30, 24)
            texto(direccion, 453, ficha + 49, 571, 35, 25, 3, negrita=False)
    else:
        mostrar_cartel(imagen, dibujo, cartel, (370, y, 654, fin_cuerpo - y))
        ficha = y + (fin_cuerpo - y - 477) // 2
        texto(dia_y_anio, 56, ficha, 278, 31, 23)
        texto(fecha, 56, ficha + 60, 278, 68, 24)
        if horas != "Todo el día":
            texto(horas, 56, ficha + 152, 278, 39, 27)
        if direccion:
            dibujo.line((56, ficha + 221, 334, ficha + 221), fill=TINTA, width=2)
            texto("DÓNDE", 56, ficha + 253, 278, 30, 24)
            texto(direccion, 56, ficha + 307, 278, 35, 25, 5, negrita=False)

    dibujo.line((56, pie + 17, 112, pie + 17), fill=TINTA, width=5)
    dibujo.line(((96, pie + 5), (112, pie + 17), (96, pie + 29)), fill=TINTA, width=5)
    texto("comicplan.com", 131, pie, 700, 40, 32)
    return ajustar_lienzo(imagen)
