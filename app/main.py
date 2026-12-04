from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from app.routes.v1 import event_routes as event_routes_v1
from app.routes.v1 import auth_routes as auth_routes_v1
from app.utils.cache import (
    logger,
    refresh_events_periodically,
    reload_cached_events,
)
from starlette.responses import FileResponse
from contextlib import asynccontextmanager, suppress
import asyncio
import textwrap


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Precarga de eventos antes de aceptar peticiones
    try:
        await reload_cached_events()
    except Exception:
        # No impedimos el arranque: get_cached_events() reintentará la carga
        logger.exception("No se pudo precargar la caché de eventos")
    refresh_task = asyncio.create_task(refresh_events_periodically())
    yield
    refresh_task.cancel()
    with suppress(asyncio.CancelledError):
        await refresh_task


app = FastAPI(
    lifespan=lifespan,
    title="Comic Calendar API",
    description="API para gestionar eventos de cómics. Permite listar, buscar y actualizar eventos.",
    version="1.0.0",
    terms_of_service="https://github.com/malambra/comicCalendar/blob/main/terms.md",
    contact={
        "name": "developer",
        "url": "https://github.com/malambra/comicCalendar",
        "email": "alambra.manolo@gmail.com",
    },
    license_info={"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
)


## Lista de dominios permitidos
# origins = [
#    "http://localhost:3000",  # Ejemplo de dominio permitido
#    "https://miapp.com",  # Añade aquí más dominios según sea necesario
# ]

# Añadir GZipMiddleware con un nivel de compresión de 4
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Configuración de CORS
app.add_middleware(
    CORSMiddleware,
    # allow_origins=origins,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


# Ruta para servir el favicon
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse("app/static/FAVICON.png")


# Implementación original de /static-events antes de usar el endpoint de exportación.
# @app.get("/static-events", include_in_schema=False)
# async def static_file():
#     return FileResponse("events.json")

# Alias para los clientes que usan la URL anterior.
app.add_api_route(
    "/static-events",
    event_routes_v1.export_events,
    methods=["GET"],
    include_in_schema=False,
)


@app.get("/", include_in_schema=False, response_class=HTMLResponse)
async def root():
    message = """
    <html>
    <head>
        <link rel="icon" type="image/png" href="/favicon.ico">
    </head>
    <body>
        <div style="text-align: center; font-family: Arial, sans-serif; color: #f5f5f5; background-color: #1a1a2e; padding: 20px; border-radius: 10px;">
            <h2 style="color: #ffcc00;">Welcome to Comic Calendar API</h2>
            <p>The default version is <strong>v1</strong></p>
            <p>To read the documentation 
                <a href="/docs" style="text-decoration: none; color: #ffcc00;">/docs</a>
            </p>
            <p>To access web 
                <a href="https://comicplan.com" style="text-decoration: none; color: #ffcc00;">https://comicplan.com</a>
            </p>
            <br>
            <a href="https://github.com/malambra/comicCalendar" target="_blank">
            <img src="https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png" alt="GitHub" width="30" height="30" style="border-radius: 50%;"> 
            </a>
        </div>
    </body>
    </html>
    """
    formatted_message = textwrap.dedent(message).replace("\n", "<br>")
    return formatted_message


app.include_router(event_routes_v1.router, tags=["events"])
app.include_router(auth_routes_v1.router, tags=["auth"])
