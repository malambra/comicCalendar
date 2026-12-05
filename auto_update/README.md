# Importación automática

Desde la raíz del repositorio, ejecuta el importador con sus dependencias instaladas. Para preparar un entorno nuevo con el `requirements.txt` de la API, usa Python 3.11 o superior. Si el cron ya ejecuta el importador con Python 3.9, conserva sus dependencias instaladas al actualizar el contenedor de la API.

```bash
python3 auto_update/new_events.py
```

El importador usa `OPENAI_API_KEY`, `USER_API`, `PASSWORD_API` y `SERVER_URL`. La URL del servidor incluye el prefijo `/v1`.

## Estado de la importación

| Fichero en `auto_update/` | Función |
| --- | --- |
| `basic.ics` | Último calendario con todas las altas confirmadas por la API. |
| `pending.ics` | Descarga validada del lote pendiente. |
| `pending.json` | Altas del lote, enriquecimiento guardado e ID confirmado por la API para cada evento. |
| `.import.lock` | Bloqueo para impedir ejecuciones simultáneas. |

Al iniciar un lote se comparan las claves de la descarga y de `basic.ics`. La clave identifica al evento por su `UID` y su `RECURRENCE-ID` cuando existe. Las claves nuevas generan altas. Una edición o retirada en el calendario de origen conserva el evento que ya estaba publicado.

El importador guarda el enriquecimiento antes de enviar cada alta. Si se agotan los créditos, llega una respuesta inválida o falla el envío, la ejecución sale con error y conserva los pendientes. Repite el mismo comando una vez resuelto el problema. El importador salta las altas confirmadas y reutiliza el enriquecimiento guardado. Si la API ya guardó un alta cuya respuesta se perdió, devuelve el mismo ID al recibir de nuevo su `source_key`.

Cuando todas las altas del lote quedan confirmadas, el importador sustituye `basic.ics` y retira los ficheros pendientes. El bot consulta el catálogo publicado y detecta las altas por sus IDs.

## Despliegue en un servidor existente

Pausa el proceso programado mientras actualizas los servicios. Haz copia de `comiccalendar-events/events.json` y conserva `auto_update/basic.ics` como referencia inicial, comprobando que corresponde al calendario que ya has conciliado con la API. Si falta `basic.ics`, el importador considera nuevas todas las claves del calendario en la primera ejecución.

Docker Compose monta ahora `comiccalendar-events/` como directorio para poder sustituir el JSON de forma atómica. La API se ejecuta con UID y GID `1000`. Ese usuario necesita poder escribir en el directorio y ser propietario del `events.json` existente. Si el directorio sigue perteneciendo a `root` en el VPS, ajusta su propietario antes de arrancar los servicios.

```bash
sudo chown 1000:1000 comiccalendar-events
docker compose up -d --build --force-recreate comiccalendar notify
```

Reactiva el proceso programado después de desplegar la API que acepta `source_key`. El campo se guarda en el catálogo y queda disponible en la exportación de los eventos importados. Los eventos antiguos conservan su ID y pueden carecer de esa clave.
