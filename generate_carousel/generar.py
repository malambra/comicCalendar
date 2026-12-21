import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from PIL import Image, ImageOps

from plantilla import renderizar, renderizar_cierre, renderizar_portada


API = "https://api.comicplan.com/v1/events/search/"
LIMITE = 20
SALIDA = Path(__file__).resolve().parents[1] / "build" / "carrusel-instagram"
EXTENSIONES_CARTEL = {".jpg", ".jpeg", ".png", ".webp"}


def fecha(texto):
    texto = texto.strip()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", texto):
        raise ValueError("Introduce la fecha en formato AAAA-MM-DD.")
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ValueError(f"La fecha {texto} no es válida.") from None


def pedir_fecha(etiqueta, minima=None):
    while True:
        try:
            valor = fecha(input(f"{etiqueta} (AAAA-MM-DD): "))
            if minima and valor < minima:
                raise ValueError(
                    "La fecha de fin debe ser igual o posterior a la de inicio."
                )
            return valor
        except ValueError as error:
            print(error, file=sys.stderr)


def consultar_eventos(inicio, fin):
    eventos = {}
    offset = 0
    while True:
        query = urlencode(
            {"start_date": inicio, "end_date": fin, "limit": LIMITE, "offset": offset}
        )
        try:
            with urlopen(f"{API}?{query}", timeout=20) as respuesta:
                pagina = json.load(respuesta)
        except HTTPError as error:
            if error.code == 404 and offset == 0:
                with error:
                    try:
                        detalle = json.load(error).get("detail")
                    except (ValueError, AttributeError):
                        detalle = None
                if detalle == "No events found for the given criteria":
                    return []
            raise RuntimeError(
                f"ComicPlan respondió con un error HTTP {error.code}."
            ) from error

        lote = pagina["events"]
        for evento in lote:
            eventos[evento["id"]] = evento
        offset += len(lote)
        if offset >= pagina["total"]:
            break
        if not lote:
            raise RuntimeError(
                "ComicPlan devolvió una página vacía antes de completar la búsqueda."
            )

    return sorted(
        eventos.values(),
        key=lambda evento: (
            datetime.fromisoformat(evento["start_date"]).replace(tzinfo=None),
            evento["id"],
        ),
    )


def nombre_imagen(evento, numero, digitos):
    titulo = unicodedata.normalize("NFKD", evento["summary"])
    titulo = titulo.encode("ascii", errors="ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", titulo)[:70].strip("-")
    return f"{numero:0{digitos}d}-{slug or 'evento'}-{evento['id']}.png"


def buscar_carteles(directorio, eventos):
    carteles = {}
    if directorio is None:
        return carteles
    if not directorio.is_dir():
        raise ValueError(
            f"La carpeta de carteles no existe o no es un directorio: {directorio}"
        )
    ids = {str(evento["id"]) for evento in eventos}
    for ruta in directorio.iterdir():
        if (
            ruta.stem not in ids
            or ruta.suffix.lower() not in EXTENSIONES_CARTEL
            or not ruta.is_file()
        ):
            continue
        if ruta.stem in carteles:
            raise ValueError(
                f"Hay más de un cartel para el evento {ruta.stem} en {directorio}."
            )
        carteles[ruta.stem] = ruta
    return carteles


def abrir_cartel(ruta):
    try:
        with Image.open(ruta) as original:
            return ImageOps.exif_transpose(original).convert("RGBA")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError(f"No se puede abrir el cartel {ruta}: {error}") from error


def generar(eventos, inicio, fin, salida, directorio_carteles=None):
    carteles = buscar_carteles(directorio_carteles, eventos)
    salida.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destino = salida / f"{inicio}_a_{fin}_{marca}"
    ultimo = len(eventos) + 1
    digitos = max(2, len(str(ultimo)))
    with TemporaryDirectory(dir=salida) as temporal:
        imagenes = Path(temporal) / "imagenes"
        imagenes.mkdir()
        renderizar_portada(inicio, fin).save(imagenes / f"{0:0{digitos}d}-portada.png")
        for numero, evento in enumerate(eventos, start=1):
            ruta = carteles.get(str(evento["id"]))
            cartel = abrir_cartel(ruta) if ruta is not None else None
            imagen = renderizar(evento, cartel)
            imagen.save(imagenes / nombre_imagen(evento, numero, digitos))
        renderizar_cierre().save(imagenes / f"{ultimo:0{digitos}d}-cierre.png")
        imagenes.rename(destino)
    return destino


def argumentos_comunes(parser, salida):
    parser.add_argument(
        "inicio", nargs="?", help="fecha de inicio en formato AAAA-MM-DD"
    )
    parser.add_argument("fin", nargs="?", help="fecha de fin en formato AAAA-MM-DD")
    parser.add_argument(
        "--salida",
        type=Path,
        default=salida,
        help="directorio donde guardar el resultado",
    )
    parser.add_argument(
        "--carteles",
        type=Path,
        help="carpeta con carteles nombrados por ID, por ejemplo 11543.jpg",
    )


def leer_intervalo(args):
    inicio = (
        fecha(args.inicio)
        if args.inicio is not None
        else pedir_fecha("Fecha de inicio")
    )
    fin = (
        fecha(args.fin)
        if args.fin is not None
        else pedir_fecha("Fecha de fin", minima=inicio)
    )
    if fin < inicio:
        raise ValueError("La fecha de fin debe ser igual o posterior a la de inicio.")
    return inicio, fin


def main():
    parser = argparse.ArgumentParser(
        description="Genera un carrusel de Instagram con portada, fichas de ComicPlan y cierre."
    )
    argumentos_comunes(parser, SALIDA)
    args = parser.parse_args()

    try:
        inicio, fin = leer_intervalo(args)
    except ValueError as error:
        parser.error(str(error))
    except (EOFError, KeyboardInterrupt):
        print("\nConsulta cancelada.", file=sys.stderr)
        return 1

    try:
        eventos = consultar_eventos(inicio, fin)
        if not eventos:
            print(f"No hay eventos entre el {inicio} y el {fin}.")
            return 0
        destino = generar(eventos, inicio, fin, args.salida, args.carteles)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f"No se pudo generar el carrusel: {error}", file=sys.stderr)
        return 1

    print(
        f"{len(eventos) + 2} imágenes generadas ({len(eventos)} fichas, portada y cierre)."
    )
    print(destino.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
