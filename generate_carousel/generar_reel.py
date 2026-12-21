import argparse
import json
import subprocess
import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageOps, UnidentifiedImageError

from generar import (
    abrir_cartel,
    argumentos_comunes,
    buscar_carteles,
    consultar_eventos,
    leer_intervalo,
)
from plantilla_reel import cierre, ficha, portada


SALIDA = Path(__file__).resolve().parents[1] / "build" / "reels-instagram"
SEGUNDOS_PORTADA = 3
SEGUNDOS_CIERRE = 3
MAX_CARTEL_BYTES = 16 * 1024 * 1024


def segundos_positivos(valor):
    segundos = int(valor)
    if segundos < 1:
        raise argparse.ArgumentTypeError("La duración debe ser de al menos un segundo.")
    return segundos


def leer_urls(ruta):
    if ruta is None:
        return {}
    contenido = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(contenido, dict) or any(
        not id_evento.isdecimal() or not isinstance(url, str)
        for id_evento, url in contenido.items()
    ):
        raise ValueError(
            f"El archivo {ruta} debe asociar cada ID de evento con una URL."
        )
    return contenido


def descargar_cartel(url):
    direccion = urlsplit(url)
    if direccion.scheme != "https" or not direccion.hostname:
        raise ValueError("El cartel debe tener una URL HTTPS directa.")
    with urlopen(url, timeout=15) as respuesta:
        datos = respuesta.read(MAX_CARTEL_BYTES + 1)
    if len(datos) > MAX_CARTEL_BYTES:
        raise ValueError("El cartel supera 16 MB.")
    try:
        with Image.open(BytesIO(datos), formats=["JPEG", "PNG", "WEBP"]) as original:
            return ImageOps.exif_transpose(original).convert("RGBA")
    except UnidentifiedImageError as error:
        raise ValueError("La URL no devolvió un JPG, PNG o WebP válido.") from error


def obtener_cartel(id_evento, locales, urls):
    clave = str(id_evento)
    if clave in locales:
        return abrir_cartel(locales[clave])
    if clave in urls:
        try:
            return descargar_cartel(urls[clave])
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            print(
                f"Evento {id_evento}: se usará la ficha de datos. {error}",
                file=sys.stderr,
            )
    return None


def exportar_video(directorio, escenas):
    archivo = directorio / "escenas.ffconcat"
    lista = "".join(
        f"file {nombre}\nduration {segundos}\n" for nombre, segundos in escenas
    )
    # La última escena se repite en el índice para que FFmpeg respete su duración.
    archivo.write_text(
        f"ffconcat version 1.0\n{lista}file {escenas[-1][0]}\n", encoding="utf-8"
    )
    duracion = sum(segundos for _, segundos in escenas)
    comando = [
        get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-i",
        archivo.name,
        "-t",
        str(duracion),
        "-vf",
        "fps=30,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-movflags",
        "+faststart",
        "reel.mp4",
    ]
    try:
        subprocess.run(
            comando, cwd=directorio, capture_output=True, text=True, check=True
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"Falló la exportación MP4. {error.stderr.strip()}"
        ) from error
    return directorio / "reel.mp4", duracion


def generar_reel(eventos, inicio, fin, salida, carteles, urls, segundos_evento):
    locales = buscar_carteles(carteles, eventos)
    salida.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destino = salida / f"reel_{inicio}_a_{fin}_{marca}.mp4"
    with TemporaryDirectory(dir=salida) as temporal:
        directorio = Path(temporal)
        portada(inicio, fin, len(eventos)).save(directorio / "0000.png")
        escenas = [("0000.png", SEGUNDOS_PORTADA)]
        for numero, evento in enumerate(eventos, start=1):
            cartel = obtener_cartel(evento["id"], locales, urls)
            nombre = f"{numero:04d}.png"
            ficha(evento, cartel).save(directorio / nombre)
            escenas.append((nombre, segundos_evento))
        cierre().save(directorio / "cierre.png")
        escenas.append(("cierre.png", SEGUNDOS_CIERRE))
        video, duracion = exportar_video(directorio, escenas)
        video.rename(destino)
    return destino, duracion


def main():
    parser = argparse.ArgumentParser(
        description="Genera un reel vertical con la agenda de ComicPlan."
    )
    argumentos_comunes(parser, SALIDA)
    parser.add_argument(
        "--descargar-carteles",
        type=Path,
        metavar="ARCHIVO_JSON",
        help="archivo JSON que asocia los IDs con URLs directas de carteles",
    )
    parser.add_argument(
        "--segundos-evento",
        type=segundos_positivos,
        default=4,
        help="duración de cada evento en segundos (por defecto 4)",
    )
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
        urls = leer_urls(args.descargar_carteles)
        destino, duracion = generar_reel(
            eventos, inicio, fin, args.salida, args.carteles, urls, args.segundos_evento
        )
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f"No se pudo generar el reel: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nGeneración cancelada.", file=sys.stderr)
        return 1

    print(f"Reel de {duracion} segundos con {len(eventos)} eventos.")
    print(destino.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
