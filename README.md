# comicCalendar
## Qué es...
comicCalendar, es una **api** desarrollada con FastAPI, para gestionar eventos relacionados con el mundo del cómic.

El proyecto nace de la necesidad de un "friki", de tener un punto centralizado en el que poder consultar los eventos por distintos campos... fecha, provincia, etc. y estar informado de lo que me interesa visitar.

Si tienes esta misma necesidad, aparte de ser otro "friki", eres libre de usar el código o la **API** como consideres, dentro de los términos publicados en [términos](terms.md)

Si quieres disfrutar de tus eventos sin complicarte, te sigiero que uses la web de [https://comicplan.com](https://comicplan.com)

#### API
- URL de la **API** está disponible en: https://api.comicplan.com

- Documentación de la **API**: https://api.comicplan.com/docs

- Repositorio **Github**: https://github.com/malambra/comicCalendar

#### FRONT
- URL en producción:  https://comicplan.com

- Repositorio **Github**: https://github.com/Raixs/ComicCalendarWeb

## Características
La **API** se auto explica en su [documentación](https://api.comicplan.com/docs)

Las funcionalidades más destacadas son:
- Listado paginado ordenado por ID y búsqueda ordenada por fecha de inicio
- Obtención de evento por **Id**
- Consulta de eventos por cualquier combinación de los siguientes campos:
    - Provincia
    - Comunidad
    - Ciudad
    - Fecha ( YYYY-MM-DD )
    - Tipo ( Evento | Firma )
    - Titulo ( String contenido en el titulo )

### Endpoints de la API

| Método | Ruta | Qué devuelve | Autenticación |
| --- | --- | --- | --- |
| `GET` | `/v1/events/` | Una página del catálogo, ordenada por ID descendente. | Pública |
| `GET` | `/v1/events/search/` | Una página de resultados con los filtros aplicados, ordenada por fecha de inicio descendente. | Pública |
| `GET` | `/v1/events/{event_id}` | El detalle de un evento por ID. | Pública |
| `GET` | `/v1/events/export` | El catálogo completo como array JSON, con revalidación por `ETag`. | Pública |
| `POST` | `/v1/token` | Un token de acceso a partir de las credenciales del formulario. | Usuario y contraseña |
| `GET` | `/v1/token/validate` | El usuario y la caducidad de un token válido. | Token Bearer |
| `POST` | `/v1/events/` | El evento creado. | Token Bearer |
| `PUT` | `/v1/events/{event_id}/` | El evento después de aplicar una edición parcial. | Token Bearer |
| `DELETE` | `/v1/events/{event_id}` | `204 No Content` tras eliminar el evento. | Token Bearer |

En las operaciones protegidas, envía `Authorization: Bearer <token>`. `GET /static-events` sigue disponible como alias de compatibilidad para la descarga completa. Los parámetros, cuerpos de petición y respuestas se detallan en [Swagger](https://api.comicplan.com/docs).

## Generar imágenes para un carrusel de Instagram

Desde la raíz del proyecto, con Python 3.11 o posterior, instala Pillow y ejecuta el generador.

```bash
python3 -m pip install -r generate_carousel/requirements.txt
python3 generate_carousel/generar.py
```

El script pide la fecha de inicio y la de fin en formato `AAAA-MM-DD`. Consulta todas las páginas de la API pública y genera un carrusel de PNG de 1080 × 1200. La composición queda dentro de la zona cuadrada central para proteger el texto y los carteles si se recortan los bordes superior e inferior. La portada muestra las fechas consultadas, las fichas de eventos se ordenan cronológicamente y el cierre apunta a comicplan.com y a las alertas en Telegram. Los archivos se numeran en ese orden y cada carrusel se guarda en una carpeta nueva dentro de `build/carrusel-instagram/`.

Para incorporar carteles, guárdalos en una carpeta con el ID del evento como nombre de archivo, por ejemplo `11543.jpg`. El ID aparece al final del nombre de cada ficha de evento. Con `--carteles` el generador incluye los JPG, PNG o WebP que encuentre por ID y conserva sus proporciones. Si no encuentra uno, compone la ficha con la fecha, el horario y el lugar disponibles.

```bash
python3 generate_carousel/generar.py 2026-12-19 2026-12-21 --carteles ~/Downloads/carteles
```

Las fechas por argumentos son opcionales. Puedes elegir otro destino con `--salida` y editar la composición y los colores en [plantilla.py](generate_carousel/plantilla.py).

## Generar un reel de Instagram

Desde la raíz del proyecto, instala las dependencias del reel y ejecuta el generador.

```bash
python3 -m pip install -r generate_carousel/requirements-reel.txt
python3 generate_carousel/generar_reel.py
```

El script pide ambas fechas en formato `AAAA-MM-DD` y guarda un MP4 vertical de 1080 × 1920 en `build/reels-instagram/`. La portada indica cuántos eventos hay y el intervalo consultado. El vídeo muestra las fichas en orden cronológico y termina con comicplan.com y el bot de Telegram. Puedes ajustar los cuatro segundos por ficha con `--segundos-evento` o elegir otra carpeta con `--salida`.

Puedes usar el mismo directorio de carteles del carrusel, con archivos como `11543.jpg`.

```bash
python3 generate_carousel/generar_reel.py 2026-12-19 2026-12-21 --carteles ~/Downloads/carteles
```

También puedes añadir `--descargar-carteles carteles.json` y asociar cada ID con una URL HTTPS directa a una imagen, usando un JSON como `{"11543": "https://ejemplo.com/cartel.jpg"}`. El script da prioridad al cartel local, usa la URL cuando está indicada y compone una ficha de datos para los eventos sin imagen. Puedes editar el diseño rojo en [plantilla_reel.py](generate_carousel/plantilla_reel.py).

## QuickStart
Para ejecutar el proyecto basta con:

- Clona el proyecto

```bash
git clone git@github.com:malambra/comicCalendar.git
```

- Creación de usuario.

Las operaciones de creación, actualización o eliminación de eventos requieren autenticación. Para lo que deberás crear uno o varios usuarios en un fichero **.htpasswd** en la raíz del proyecto.

```bash
htpasswd -c .htpasswd admin
```

- Creación de fichero de variables .env

Creamos el fichero .env
```bash
vim .env
```

Creamos un valor random para el SECRET_JWT
```bash
openssl rand -hex 32
```

Con el siguiente contenido, adaptando nuestros valores.
```bash
#JWT
SECRET_KEY="xxxxxx"

#OPENAI
OPENAI_API_KEY="sk-xxx"

#Add events
USER_API="HTPASSWD_USER"
PASSWORD_API="HTPASSWD_PASSWORD"
SERVER_URL="http://localhost:8000/v1"

#Notify Telegram
TELEGRAM_TOKEN=xxxxxxx
TELEGRAM_TIMER_SECONDS=30
```

- Colocamos el fichero inicial en el directorio de datos y arrancamos los servicios.
```bash
mkdir -p comiccalendar-events
test -e comiccalendar-events/events.json || cp ./events.json comiccalendar-events/events.json
docker compose up -d --build
```

La API necesita permisos de escritura en `comiccalendar-events/`. Para actualizar un servidor existente, consulta el [despliegue del importador](auto_update/README.md#despliegue-en-un-servidor-existente).

## Entorno de desarrollo
Aquí dejo algunos tips para desplegar el proyecto de forma local, de cara ha realizar futuros desarrllos...

### Install requirements

Los requerimientos de la **API**, están definidos en el fichero requirements.

```bash
pip install -r requirements.txt
```

### Creation python Virtual env
Es recomendable crear un virtualEnv sobre el que trabajar.

#### Crea venv
```bash
python3.12 -m venv .venv
```

#### Carga venv
```bash
source .venv/bin/activate
```
### Docker Image
#### Bulid docker image

La imagen docker, con la **API** y el servidor **uvicorn**, se debe construir de la siguiente manera.

```bash
docker build -t comiccalendar .
```

#### Run docker image

El contenedor docker, con la API y el servidor uvicorn, se debe ejecutar de la siguiente manera.

```bash
docker run -d -p 8000:8000 comiccalendar
```

### Ejecute uvicorn server - Manualmente

Si durante la fase de desarrollo, te resulta más cómodo, levantar el servidor **uvicorn**, para que refresque los cambios sin construir la imagen, puedes lanzarlo de la siguiente manera.

```bash
# Desde raiz del proyecto
uvicorn app.main:app --reload
```

## Esquema

La **API**, tiene la siguiente estructura, con el fin de hacerla lo más *mantenible* y *escalable* posible
```
comicCalendar/
├── .env
├── .htpasswd
├── .gitignore
├── .github
│   ├── workflows
│   │   ├── lint_ruf.yml
├── CODE_OF_CONDUCT.md
├── CONTRIBUTING.md
├── Dockerfile
├── LICENSE
├── README.md
├── TERMS.md
├── app
│   ├── __init__.py
│   ├── auth
│   │   ├── __init__.py
│   │   └── auth.py
│   ├── main.py
│   ├── models
│   │   ├── __init__.py
│   │   ├── events.py
│   │   └── users.py
│   ├── routes
│   │   ├── __init__.py
│   │   └── v1
│   │       ├── __init__.py
│   │       ├── auth_routes.py
│   │       └── event_routes.py
│   ├── static
│   │   └── graphs
│   └── utils
│       ├── __init__.py
│       ├── file_operations.py
│       └── validate_data.py
│       └── cache.py
├── auto_update
│   ├── README.md
│   ├── add_events.py
│   ├── enrich_dates.py
│   ├── enrich_ia.py
│   ├── ics_to_json.py
│   └── new_events.py
├── docker-compose.yml
├── events.json
├── generate_graphs
│   ├── README.md
│   ├── generate_data.py
│   ├── generate_graf_totals_top.py
│   └── generate_graf_year.py
├── load_events
│   ├── basic.ics
│   ├── enrich_dates.py
│   ├── enrich_ia.py
│   ├── ics_to_json.py
│   └── reasig_id.py
└── requirements.txt
```
 
## Estructura del Proyecto

### comicCalendar/
Directorio raíz del proyecto.

### .env
Variables de entorno necesarias.

### .htpasswd
Credenciales de usuarios con permisos de moificación, creación y eliminación de eventos.

### .github/workflows
Directorio para las actions

- **`lint_ruff.yml`**: Action de linter con ruff, que es uno de los linters más rápidos actualmente.

### CODE_OF_CONDUCT.md
Codigo de conducta

### CONTRIBUTING.md
Normas para facilitar las contribuciones.

### Dockerfile
Definición de la imagen de la api.

### LICENSE
Definición de la licencia aplicada al proyecto.

### README.md
Información relevante del proyecto.

### TERMS.md
Terminos de uso de la API.

### app/
Directorio de la **API**

- **`__init__.py`**: Archivo para marcar el directorio como un paquete Python.
- **`main.py`**: Punto de entrada de la **API**, metadatos, includes de routers y definición de CORS.

#### app/auth/
Directorio para las funciones relacionadas con la autenticación.

- **`__init__.py`**: Archivo para marcar el directorio como un paquete Python.
- **`auth.py`**: Definición de la función de autenticación, de la ruta del fichero **.htpasswd** usado, de la creacion del token jwt y del algoritmo de cifrado usado.

#### app/models/
Directorio para los modelos de datos.

- **`__init__.py`**: Archivo para marcar el directorio como un paquete Python.
- **`events.py`**: Definición de los distintos modelos de datos para los eventos.
- **`users.py`**: Definición de los distintos modelos de datos para la autenticacion de usuarios.

#### app/routes/
Directorio para los **enrutadores** de la **API**

#### app/routes/v1
Directorio para la versión v1.

- **`__init__.py`**: Archivo para marcar el directorio como un paquete Python.
- **`auth_routes.py`**: Enrutador para las rutas relacionadas con gestión eventos.
- **`event_routes.py`**: Enrutador para las rutas relacionadas con queries sobre eventos.

#### app/utils/
Directorio para utilidades y funciones auxiliares.

- **`__init__.py`**: Archivo para marcar el directorio como un paquete Python.
- **`file_operations.py`**: Funciones para operaciones con archivos, como cargar y guardar eventos.
- **`cache.py`**: Funciones para carga de eventos en cache.

#### app/static/graphs
Directorio para los html con las gráficas generadas.

#### auto_update
Directorio con los scripts necesarios para insertar y enriquecer los nuevos eventos generados en el calendario.

- **`README.md`**: Documentación acerca de la funcionalidad.
- **`add_events.py`**: Script encargado de invocar a la API, para añadir los nuevos eventos.
- **`enrich_dates.py`**: Script encargado de normalizar fechas para añadir la hora en caso de no estar disponible.
- **`enrich_ia.py`**: Script encargado de enriquecer los eventos para definir el tipo, comunidad y provincia.
- **`ics_to_json.py`**: Script encargado de convertir a json los calendarios ics.
- **`new_events.py`**: Descarga el calendario, reanuda las altas pendientes y actualiza la referencia tras confirmarlas.

### docker-compose.yml
Fichero de orquestacion par docker-compose.

### events.json
Archivo JSON para almacenar los eventos.

### generate_graphs

- **`README.md`**: Documentación acerca de la funcionalidad.
- **`generate_data.py`**: Script para generar el json con los datos necesarios para la creacón de gráficas.
- **`generate_graf_totals_top.py`**: Script para generar gráficas totales.
- **`generate_graf_year.py`**: Script para generar gráficas de evoluciones anuales.

### load_events
Directorio para realizar la precarga inicial de datos.

### tests/

Pruebas unitarias, de componente y de integración. Consulta [cómo ejecutarlas y leer los resultados](#pruebas-con-pytest).

### requirements.txt
Definición de dependencias.



## Configuración de CORS
Para el control de CORS, se usa la librería
```python
from fastapi.middleware.cors import CORSMiddleware
```
Como muestra la configuración aplicada para desarrollo, podemos controlar los orígenes, métodos y headers.

```python
## Lista de dominios permitidos
#origins = [
#    "http://localhost:3000",  # Ejemplo de dominio permitido
#    "https://miapp.com",  # Añade aquí más dominios según sea necesario
#]

# Configuración de CORS 
app.add_middleware(
    CORSMiddleware,
    #allow_origins=origins,  
    allow_origins=["*"],  
    allow_credentials=True,
    #allow_methods=["*"],  
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],  
)
```
Para verificar las cabeceras podemos realizar la siguiente petición

```bash
curl -i -H "Origin: http://example.com" http://localhost:8000/docs  
```

En la respuesta debemos encontrar la cabecera:
```bash
access-control-allow-origin: *
```
## Pruebas con pytest

Las pruebas usan un catálogo, un `.htpasswd` y una clave JWT temporales. FastAPI se ejecuta dentro del proceso de pruebas, y las llamadas a Google Calendar y Telegram se simulan.

### Ejecutar la suite

Desde la raíz del repositorio, crea el entorno virtual con Python 3.12 si todavía no lo tienes.

```bash
python3.12 -m venv .venv
```

Activa el entorno, instala las dependencias y ejecuta la suite.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt -r notify/requirements.txt pytest httpx
python -m pytest -q -rx
```

En las siguientes ejecuciones basta con activar el entorno y repetir `python -m pytest -q -rx`. Usa `deactivate` para salir del entorno virtual.

El [workflow de pruebas](.github/workflows/tests.yml) ejecuta la suite completa en cada PR con Python 3.12.16, incluidos los casos de primera carga y recuperación del importador.

Para listar los casos o ejecutar un fichero o un test concreto, usa el comando correspondiente.

```bash
python -m pytest --collect-only -q
python -m pytest -v tests/test_ics_to_json.py
python -m pytest -v tests/test_event_writes.py::test_authenticated_crud_is_visible_in_export
```

### Cobertura actual

| Fichero | Casos | Qué comprueba |
| --- | ---: | --- |
| [`test_auth.py`](tests/test_auth.py) | 7 | Credenciales, contenido del JWT y caducidad del token. |
| [`test_event_routes.py`](tests/test_event_routes.py) | 15 | Listado, detalle, búsqueda por rango, exportación con y sin gzip, revalidación por `ETag`, consistencia al sustituir el catálogo y documentación OpenAPI. |
| [`test_ics_to_json.py`](tests/test_ics_to_json.py) | 6 | Eventos de día completo, fin exclusivo, duración, cambio de hora y conversión a la zona de Madrid. |
| [`test_event_writes.py`](tests/test_event_writes.py) | 8 | Altas concurrentes, deduplicación, creación, edición y borrado, permisos, fechas inválidas y conservación del catálogo ante un fallo de escritura. |
| [`test_calendar_sync.py`](tests/test_calendar_sync.py) | 18 | Identidad por `UID`, recurrencias, protección ante descargas vacías y referencias ausentes o inválidas, primera carga explícita y reanudación de lotes pendientes. |
| [`test_notify.py`](tests/test_notify.py) | 1 | Reintento de un aviso de Telegram que falló, sin repetir envíos completados. |

### Resultado esperado

Con todas las dependencias instaladas, la suite recoge **55 casos**. El resumen incluye `52 passed, 3 xfailed`.

- `passed` indica que el caso pasó.
- `xfailed` indica que el caso se ejecutó y reprodujo un fallo conocido. `-rx` muestra el motivo de cada uno.
- `failed` indica un fallo que requiere revisión. Como las marcas `xfail` son estrictas, pytest señala como `XPASS(strict)` un caso que empieza a pasar antes de retirar la marca.

Si falta la dependencia `python-telegram-bot`, pytest omite el caso de Telegram y el resumen pasa a ser `52 passed, 1 skipped, 2 xfailed`.

## Contribuciones
¡Toda ayuda será buen recibida!, así que si quieres contribuir, hazlo lo mas ordenado posible. [guía](CONTRIBUTING.md)

## Precarga de datos
Actualmente he encontrado este [calendario](https://calendar.google.com/calendar/ical/8crhqvvts7t9ll97v62adearug%40group.calendar.google.com/public/basic.ics) de google, que esta siendo mantenido, en su mayoría por [emea75](https://www.instagram.com/emea75), lo que me ha permitido hacer una precarga de datos, para usarlos desde la **API**

```bash
python ics_to_json.py > events.json
```

## ToDo
- [ &check; ] (app) Añadir los eventos totales devueltos.
- [ &check; ] (app) Añadir versionado a la api.
- [ &check; ] (app) Cambio del modelo de datos para incorporar comunidad, ciudad y tipo.
- [ &check; ] (app) Añadir capacidades de filtrado para nuevos campos.
- [ &check; ] (app) Normalizar fechas YYYY-MM-DD hh:mm:ss
- [ &check; ] (app) Add data update por evento
- [ &check; ] (app) Permitir busqueda por summary
- [ ] (app) Controlar duplicados
- [ &check; ] (app) sort por id de mayor a menos en events
- [ &check; ] (app) Notificar eventos insertados desde la web
- [ &check; ] (app) Normalizar Comunidades y Provincias segun INE
- [ &check; ] (app) Activar compresion en la respuesta de la api
- [ ] (app) Activar cache para las respuestas de la api
- [ &check; ] (app) Cambios formato notificaciones.
- [] (app) Cambios formato notificaciones - clean html.
- [ &check; ] (app) Activar cache para la carga de los eventos de events.json
- [ &check; ] (app) Definicion de tests unitarios con pytest
- [ &check; ] (app) Cambio autenticacion a OAuth2
- [ ] (app) Control de edicion por Usuario y Evento
- [ &check; ] (app) Control e entrada de provincias y comunidades con enums
- [ &check; ] (app) Incrementar duracion token a 120min
- [ &check; ] (app) Mostrar fecha ultimo update en endpoint /events
- [ &check; ] (app) Busqueda por rango de fechas
- [ &check; ] (app) Uso de usuario no ROOT en dockerfile
- [ &check; ] (app) Notificación de nuevos eventos via Telegram
- [ ] (app) Gestion con bbdd en lugar de json
- [ &check; ] (app) Graficado de información agregada de datos de eventos
- [ &check; ] (app) No regenerar _id
- [ &check; ] (infra) Automatizar mecanismos de obtencion y enriquecimiento de datos.
- [ &check; ] (infra) Gestion de backups.
- [ &check; ] (infra) Añadida action linter con ruff.
- [ &check; ] (infra) Uso de volumenes para events.json, etc...
- [ &check; ] (infra) Añadir autorestart a los contenedores


## Agradecimientos

A los creadores y mantenedores, del calendario de eventos, del que he obtenido los datos para la precarga.

En especial a **dos de sus mantenedores**, con los que he podido hablar:
- Eme A: [emea75](https://www.instagram.com/emea75)
- Guillermo Velasco: [@illustraworks](https://instagram.com/illustraworks)

## Desarrolladores
Proyecto desarrollado por:
- Frontend [@raixs](https://github.com/Raixs)
- Backend  [@malambra](https://github.com/malambra)
- UX/UI [@hdetinta](https://github.com/hdetinta)

## Contexto
Consulta los archivos [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [LICENSE](LICENSE) y [TERMS](TERMS.md) para obtener más informacion acerca del proyecto.
