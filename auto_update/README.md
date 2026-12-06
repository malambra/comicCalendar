# Importación automática

Desde la raíz del repositorio, ejecuta el importador con sus dependencias instaladas. Para preparar un entorno nuevo con el `requirements.txt` de la API, usa Python 3.11 o superior. Si el cron ya ejecuta el importador con Python 3.9, conserva sus dependencias instaladas al actualizar el contenedor de la API.

```bash
python3 auto_update/new_events.py
```

Este es también el comando habitual del cron. El importador usa `OPENAI_API_KEY`, `USER_API`, `PASSWORD_API` y `SERVER_URL`. La URL del servidor incluye el prefijo `/v1`.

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

## Primera carga de un catálogo vacío

Comprueba que el `events.json` que usa la API contiene `[]` y que todavía falta `auto_update/basic.ics`. Desde la raíz del repositorio, autoriza la primera carga con este comando.

```bash
python3 auto_update/new_events.py --initial-import
```

Esta opción trata todos los eventos de origen como altas. Usa el comando habitual una vez que termine la carga y se haya creado `basic.ics`.

- Si la carga falla y todavía faltan `basic.ics` y `pending.json`, corrige el error y repite el comando con `--initial-import`. Si ya quedó guardada una descarga válida en `pending.ics`, el importador la reutilizará.
- Si ya existen `pending.ics` y `pending.json` del lote, corrige el error y ejecuta `python3 auto_update/new_events.py` para reanudarlo. Al confirmar las altas restantes, la descarga pendiente se convertirá en `basic.ics`.

## Recuperación ante errores

### La descarga falla o contiene cero eventos

Un `.ics` puede ser válido y contener cero eventos. Si se publicara como `basic.ics`, los UID del calendario anterior desaparecerían de la referencia y podrían volver a enviarse como altas. El importador ahora termina con un error y conserva la última referencia. Cuando el calendario de origen vuelva a estar disponible y tenga eventos, ejecuta el comando habitual o espera a la siguiente ejecución del cron.

### Falta `basic.ics` o la referencia es inválida

Si ya hay un lote válido con `pending.ics` y `pending.json`, el comando habitual puede reanudar las altas preparadas y publicar esa descarga como referencia. Para preparar un lote nuevo, el importador necesita un `basic.ics` válido que contenga eventos.

1. Pausa el cron mientras recuperas la referencia. Busca una copia de `basic.ics` que corresponda a las últimas altas confirmadas en la API. Si tu servidor conserva `basicOLD.ics`, comprueba que representa ese estado antes de usarlo.
2. Desde la raíz del repositorio, restaura esa copia. Sustituye `/ruta/a/la/copia/basic.ics` por la ruta real.

   ```bash
   cp -- /ruta/a/la/copia/basic.ics auto_update/basic.ics.restaurado &&
     mv -- auto_update/basic.ics.restaurado auto_update/basic.ics
   ```

3. Ejecuta `python3 auto_update/new_events.py`. Cuando termine correctamente, reactiva el cron.

Si careces de una copia fiable, concilia primero el calendario de origen con el catálogo publicado para reconstruir la referencia. Usar `--initial-import` sobre un catálogo existente puede duplicar registros históricos sin `source_key`. Copiar la descarga actual directamente como `basic.ics` también puede dejar altas sin importar.

### `pending.ics` está vacío, es inválido o falta

Conserva una copia de los archivos pendientes para revisar el lote antes de intervenir. Si `pending.json` falta o contiene `{}`, pausa el cron y mueve los ficheros pendientes que existan fuera de `auto_update/`. Después de comprobar la referencia, ejecuta de nuevo el comando que corresponda a tu caso.

Si `pending.json` contiene altas, recupera `pending.ics` del mismo lote para reanudarlo. Si careces de esa copia, concilia las altas y sus confirmaciones con la API antes de preparar otro lote.

## Despliegue en un servidor existente

Pausa el proceso programado mientras actualizas los servicios. Haz copia de `comiccalendar-events/events.json` y de `auto_update/basic.ics`, comprobando que la referencia corresponde al calendario que ya has conciliado con la API. Si falta `basic.ics`, sigue los pasos de recuperación antes de preparar otro lote.

Docker Compose monta ahora `comiccalendar-events/` como directorio para poder sustituir el JSON de forma atómica. La API se ejecuta con UID y GID `1000`. Ese usuario necesita poder escribir en el directorio y ser propietario del `events.json` existente. Si el directorio sigue perteneciendo a `root` en el VPS, ajusta su propietario antes de arrancar los servicios.

```bash
sudo chown 1000:1000 comiccalendar-events
docker compose up -d --build --force-recreate comiccalendar notify
```

Reactiva el proceso programado después de desplegar la API que acepta `source_key`. El campo se guarda en el catálogo y queda disponible en la exportación de los eventos importados. Los eventos antiguos conservan su ID y pueden carecer de esa clave.
