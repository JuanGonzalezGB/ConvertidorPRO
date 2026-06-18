# Guía para implementar nuevos frontends

Este documento explica cómo conectar cualquier interfaz nueva al núcleo de Converter sin tocar el código existente.

---

## Principio fundamental

El núcleo (`core/`) no sabe nada de pantallas, terminales ni frameworks. Se comunica hacia afuera a través de tres mecanismos:

- **Valores de retorno:** devuelve `ConversionResult` cuando termina con éxito.
- **Excepciones:** lanza subclases de `ConverterError` cuando algo falla.
- **Callbacks:** llama a `on_progress(ProgressEvent)` durante la conversión de video para reportar avance.

Un frontend solo necesita: construir un job, pasárselo a un servicio, y reaccionar a esos tres mecanismos.

---

## Tipos de datos que todo frontend maneja

Todos están en `converter/core/models.py`.

### `VideoJob`

Representa una tarea de conversión de video o audio.

```python
from pathlib import Path
from converter.core.models import VideoJob

job = VideoJob(
    input_path=Path("/ruta/entrada.mp4"),
    output_path=Path("/ruta/salida.mkv"),
)
```

Los campos `encoder` y `hw_accel` se rellenan automáticamente por el servicio antes de llamar al core. No es necesario asignarlos manualmente.

### `ImageJob`

```python
from converter.core.models import ImageJob

job = ImageJob(
    input_path=Path("/ruta/foto.png"),
    output_path=Path("/ruta/foto.webp"),
    max_size_kb=500,  # opcional — comprime hasta ese tamaño
)
```

### `ProgressEvent`

El callback de progreso recibe este objeto en cada actualización de ffmpeg.

```python
@dataclass
class ProgressEvent:
    current_seconds: float
    total_seconds: float

    # Propiedades derivadas — listas para mostrar
    percent: float       # 0.0 a 100.0
    elapsed_str: str     # "1:23"
    total_str: str       # "2:55"
```

### `ConversionResult`

Lo que devuelve el servicio al terminar con éxito.

```python
@dataclass
class ConversionResult:
    output_path: Path
    final_size_kb: float
    encoder_used: str    # ejemplo: "h264_nvenc (NVIDIA)"
```

### `JobStatus`

Estado de un job a lo largo de su ciclo de vida.

```python
class JobStatus(Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    DONE      = "done"
    ERROR     = "error"
    CANCELLED = "cancelled"
```

El servicio actualiza `job.status` automáticamente. El frontend puede leerlo en cualquier momento.

---

## Excepciones

Todas en `converter/core/exceptions.py`. Todas heredan de `ConverterError`.

| Excepción              | Cuándo se lanza                                   |
|------------------------|---------------------------------------------------|
| `InputFileNotFound`    | El archivo de entrada no existe en disco          |
| `ConversionFailed`     | ffmpeg terminó con código de error distinto de 0  |
| `UnsupportedFormat`    | La extensión de salida no está en la lista        |
| `EncoderNotAvailable`  | Se solicita un encoder que ffmpeg no tiene        |

El patrón recomendado en cualquier frontend:

```python
from converter.core.exceptions import ConverterError

try:
    result = await service.convert(job, on_progress=mi_callback)
    # mostrar resultado
except ConverterError as exc:
    # mostrar str(exc) al usuario — ya es legible
```

---

## Servicios

Los servicios son la única API que el frontend toca. Viven en `converter/services/`.

### `VideoService`

```python
from converter.services.video_service import VideoService

svc = VideoService()

# Información del encoder disponible (útil para mostrar en la UI)
svc.default_encoder   # "h264_nvenc"
svc.default_hw        # "NVIDIA"

# Construir un job (atajo sobre el constructor del dataclass)
job = svc.make_job("/entrada.mp4", "/salida.mkv")

# Convertir — es async, debe ejecutarse dentro de un event loop
result = await svc.convert(job, on_progress=mi_callback)
```

### `ImageService`

```python
from converter.services.image_service import ImageService

svc = ImageService()
job = svc.make_job("/foto.png", "/foto.webp", max_size_kb=500)
result = await svc.convert(job)
# Las imágenes no tienen on_progress — la operación es instantánea
```

---

## Ejecutar la conversión según el modelo de concurrencia del frontend

El servicio internamente usa `asyncio.run_in_executor` para mover el trabajo bloqueante (ffmpeg, Pillow) a un hilo separado. El resultado es que `service.convert()` es siempre una corrutina que se puede `await`. Lo que varía es cómo el frontend gestiona ese `await`.

### Frontend asíncrono (asyncio nativo — Textual, FastAPI, aiohttp)

La forma más natural. El evento loop del framework ya existe; simplemente se hace `await`.

```python
async def procesar(job):
    try:
        result = await video_svc.convert(job, on_progress=actualizar_ui)
        print(f"Listo: {result.output_path}")
    except ConverterError as exc:
        print(f"Error: {exc}")
```

El callback `on_progress` se llama desde el hilo executor, no desde el event loop. Si el framework requiere que las actualizaciones de UI ocurran en el hilo principal, hay que usar el mecanismo apropiado:

```python
# Textual
def mi_callback(event: ProgressEvent) -> None:
    self.call_from_thread(self._actualizar_barra, event.percent)

# asyncio puro
loop = asyncio.get_running_loop()
def mi_callback(event: ProgressEvent) -> None:
    loop.call_soon_threadsafe(actualizar_progreso, event.percent)
```

### Frontend síncrono (CLI tradicional, scripts)

Cuando no hay event loop activo, se usa `asyncio.run()` para ejecutar la corrutina una vez.

```python
import asyncio
from converter.services.video_service import VideoService
from converter.core.exceptions import ConverterError

def on_progress(event):
    print(f"\r{event.percent:.1f}%", end="", flush=True)

svc = VideoService()
job = svc.make_job("entrada.mp4", "salida.mkv")

try:
    result = asyncio.run(svc.convert(job, on_progress=on_progress))
    print(f"\nListo: {result.output_path} ({result.final_size_kb:.1f} KB)")
except ConverterError as exc:
    print(f"\nError: {exc}")
```

### Frontend con hilos (Qt con QThread, Tkinter)

Qt y Tkinter tienen su propio loop de eventos que no es compatible con asyncio. La solución es correr la conversión en un `QThread` o `threading.Thread` aparte, y comunicar los resultados de vuelta al hilo principal con señales o `after()`.

```python
# Ejemplo con Qt (PyQt5 / PySide6)
import asyncio
import threading
from PyQt5.QtCore import QObject, pyqtSignal

class ConversionWorker(QObject):
    progress = pyqtSignal(float)
    finished = pyqtSignal(str)
    error    = pyqtSignal(str)

    def __init__(self, job):
        super().__init__()
        self.job = job

    def run(self):
        def on_progress(event):
            self.progress.emit(event.percent)

        from converter.services.video_service import VideoService
        from converter.core.exceptions import ConverterError
        svc = VideoService()
        try:
            result = asyncio.run(svc.convert(self.job, on_progress=on_progress))
            self.finished.emit(str(result.output_path))
        except ConverterError as exc:
            self.error.emit(str(exc))
```

```python
# Ejemplo con Tkinter
import asyncio
import threading

def convertir_en_hilo(job, ventana, barra_progreso, label_estado):
    def on_progress(event):
        # after() es thread-safe en Tkinter
        ventana.after(0, lambda: barra_progreso.set(event.percent / 100))

    from converter.services.video_service import VideoService
    from converter.core.exceptions import ConverterError
    svc = VideoService()
    try:
        result = asyncio.run(svc.convert(job, on_progress=on_progress))
        ventana.after(0, lambda: label_estado.config(
            text=f"Listo: {result.output_path.name}"
        ))
    except ConverterError as exc:
        ventana.after(0, lambda: label_estado.config(text=f"Error: {exc}"))

# Lanzar desde el hilo principal de Tkinter:
hilo = threading.Thread(target=convertir_en_hilo, args=(job, ventana, barra, label))
hilo.daemon = True
hilo.start()
```

### Frontend HTTP (FastAPI, Flask)

```python
# FastAPI con Server-Sent Events para el progreso
import asyncio
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from converter.services.video_service import VideoService
from converter.services.image_service import ImageService
from converter.core.exceptions import ConverterError

app = FastAPI()
video_svc = VideoService()
image_svc = ImageService()

@app.post("/convert/video")
async def convert_video(body: dict):
    job = video_svc.make_job(body["input"], body["output"])
    try:
        result = await video_svc.convert(job)
        return {"output": str(result.output_path), "size_kb": result.final_size_kb}
    except ConverterError as exc:
        return {"error": str(exc)}, 400

@app.get("/convert/video/stream")
async def convert_video_stream(input: str, output: str):
    """Progreso en tiempo real via Server-Sent Events."""
    job = video_svc.make_job(input, output)
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def on_progress(event):
        loop.call_soon_threadsafe(queue.put_nowait, event.percent)

    async def event_generator():
        task = asyncio.create_task(video_svc.convert(job, on_progress=on_progress))
        while not task.done():
            try:
                pct = await asyncio.wait_for(queue.get(), timeout=0.5)
                yield f"data: {pct:.1f}\n\n"
            except asyncio.TimeoutError:
                continue
        try:
            result = await task
            yield f"data: done:{result.output_path}\n\n"
        except ConverterError as exc:
            yield f"data: error:{exc}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
```

---

## Cancelar una conversión en curso

El servicio devuelve una corrutina que puede ser envuelta en una `Task` de asyncio. Para cancelar:

```python
task = asyncio.create_task(svc.convert(job, on_progress=callback))

# Desde otro lugar (otro botón, otro evento):
task.cancel()
# La Task lanzará CancelledError — el servicio pone job.status = CANCELLED
```

En Qt o Tkinter, donde la conversión corre en un hilo separado, la cancelación requiere un flag compartido:

```python
class CancellableConversion:
    def __init__(self):
        self._cancelled = False
        self._task = None

    def start(self, job):
        async def _run():
            self._task = asyncio.current_task()
            await svc.convert(job, on_progress=self._on_progress)

        threading.Thread(target=lambda: asyncio.run(_run()), daemon=True).start()

    def cancel(self):
        if self._task:
            # Llamar desde el hilo del event loop
            self._task.cancel()
```

---

## Detectar el encoder disponible sin ejecutar una conversión

Útil para mostrarlo en la UI al arrancar.

```python
from converter.core.video_core import detect_best_encoder

encoder, hw_label = detect_best_encoder()
# encoder   → "h264_nvenc"
# hw_label  → "NVIDIA"
```

También está disponible como atributos del servicio ya instanciado:

```python
svc = VideoService()
print(svc.default_encoder)  # "h264_nvenc"
print(svc.default_hw)       # "NVIDIA"
```

---

## Obtener la duración de un archivo antes de convertir

```python
from converter.core.video_core import get_duration
from pathlib import Path

duracion = get_duration(Path("video.mp4"))
# Devuelve float (segundos) o None si ffprobe no puede leerlo
```

---

## Introspección de formatos soportados

```python
from converter.core.image_core import SUPPORTED_FORMATS
# Conjunto de extensiones con punto: {".jpg", ".jpeg", ".png", ...}

from converter.core.video_core import choose_codecs
from pathlib import Path
# Saber qué codecs usaría para un formato:
v_codec, a_codec = choose_codecs(Path("archivo.webm"), "h264_nvenc")
# v_codec → "libvpx-vp9"
# a_codec → "libopus"
```

---

## Estructura de archivos recomendada al agregar un nuevo frontend

Los frontends van en su propio subdirectorio dentro de `converter/`. No modifican nada fuera de él.

```
converter/
├── core/           ← no tocar
├── services/       ← no tocar
├── tui/            ← frontend existente
├── cli/            ← ejemplo: nuevo frontend CLI
│   ├── __init__.py
│   └── main.py
├── gui_qt/         ← ejemplo: nuevo frontend Qt
│   ├── __init__.py
│   ├── main_window.py
│   └── workers.py
└── api/            ← ejemplo: nuevo frontend REST
    ├── __init__.py
    └── server.py
```

El punto de entrada en `main.py` (raíz) puede elegir qué frontend lanzar:

```python
# main.py
import sys

def main():
    frontend = sys.argv[1] if len(sys.argv) > 1 else "tui"
    if frontend == "tui":
        from converter.tui.app import ConverterApp
        ConverterApp().run()
    elif frontend == "cli":
        from converter.cli.main import run_cli
        run_cli()
    elif frontend == "api":
        from converter.api.server import run_server
        run_server()
    else:
        print(f"Frontend desconocido: {frontend}")
        sys.exit(1)
```

---

## Checklist para un nuevo frontend

Antes de dar por terminado un frontend nuevo, verificar:

- [ ] No importa nada de `converter.tui` ni de otros frontends.
- [ ] Solo importa de `converter.core` y `converter.services`.
- [ ] Maneja `ConverterError` y sus subclases — nunca deja que suban sin capturar.
- [ ] Actualiza la UI de progreso desde el hilo correcto (ver sección de concurrencia).
- [ ] Refleja `job.status` en la interfaz: PENDING, RUNNING, DONE, ERROR, CANCELLED.
- [ ] No llama directamente a `video_core.run_conversion()` ni a `image_core.run_conversion()` — siempre pasa por el servicio.
- [ ] Acepta rutas absolutas y relativas (Path resuelve ambas).
- [ ] Muestra el encoder seleccionado al usuario (`result.encoder_used` o `svc.default_encoder`).
