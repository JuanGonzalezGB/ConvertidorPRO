# Converter

Herramienta de conversión de video, audio e imágenes con arquitectura desacoplada. La lógica de negocio es completamente independiente de la interfaz: el mismo núcleo puede alimentar una TUI, una GUI, una API REST o cualquier otro frontend sin duplicar código.

## Requisitos previos

Converter depende de tres componentes externos que deben instalarse antes de ejecutar el programa.

### Python 3.10 o superior

Verifica tu versión con `python --version`. Si no lo tienes:

- **Linux (Debian/Ubuntu):** `sudo apt install python3 python3-pip`
- **Linux (Fedora/RHEL):** `sudo dnf install python3 python3-pip`
- **macOS:** `brew install python` (requiere [Homebrew](https://brew.sh))
- **Windows:** descarga el instalador desde [python.org](https://www.python.org/downloads/). Marca la opción **Add Python to PATH** durante la instalación.

### ffmpeg

Necesario para convertir video y audio. Pillow maneja las imágenes de forma independiente, pero ffmpeg debe estar disponible en el PATH del sistema.

- **Linux (Debian/Ubuntu):** `sudo apt install ffmpeg`
- **Linux (Fedora/RHEL):** `sudo dnf install ffmpeg`
- **macOS:** `brew install ffmpeg`
- **Windows:** descarga el build estático desde [ffmpeg.org](https://ffmpeg.org/download.html), extrae el contenido y agrega la carpeta `bin/` al PATH del sistema. Guía paso a paso: [Agregar ffmpeg al PATH en Windows](https://www.wikihow.com/Install-FFmpeg-on-Windows).

Verifica que quedó instalado correctamente:

```bash
ffmpeg -version
```

### Dependencias de Python

```bash
pip install textual Pillow
```

## Instalación y ejecución

```bash
# Clona o descarga el repositorio
git clone https://github.com/tu-usuario/converter.git
cd converter

# Instala las dependencias de Python
pip install textual Pillow

# Lanza la TUI
python main.py
```

## Interfaz incluida: TUI

```
┌─────────────────────────────────────────────────────────────┐
│  CONVERTER 1.0  —  Conversor de video, audio e imágenes     │
├───────────────────────────────┬─────────────────────────────┤
│  Cola de trabajos             │  Trabajo activo             │
│  # │ Entrada      │ Salida │T │  video.mp4 → resultado.mkv  │
│  1 │ video.mp4    │ out.mkv│V │  Encoder: h264_nvenc (NVIDIA)│
│  2 │ foto.png     │ out.jpg│I │  ████████████░░  78.3%      │
│                               │  0:43 / 0:55                │
├───────────────────────────────┴─────────────────────────────┤
│  Registro                                                   │
├─────────────────────────────────────────────────────────────┤
│  a Agregar  e Editar  del/d Eliminar  s Iniciar  ? Ayuda ... │  ← ancho ≥ 100
│  a  e  d  s  c  ?  q  — ? para ayuda                       │  ← ancho 60–99
│  ? ayuda                                                    │  ← ancho < 60
└─────────────────────────────────────────────────────────────┘
```

### Atajos de teclado

| Tecla       | Acción                                       |
|-------------|----------------------------------------------|
| `a`         | Agregar trabajo a la cola                    |
| `e`         | Editar el trabajo seleccionado               |
| `del` / `d` | Eliminar el trabajo seleccionado             |
| `s`         | Iniciar la cola (reintenta cancelados/error) |
| `c`         | Cancelar el trabajo en curso                 |
| `ctrl+l`    | Limpiar trabajos completados de la tabla     |
| `?`         | Mostrar todos los atajos                     |
| `↑` / `↓`  | Navegar por la cola                          |
| `q`         | Salir                                        |

La barra de ayuda en el pie se adapta al ancho del terminal: muestra tecla y descripción completa cuando hay espacio suficiente (≥ 100 columnas), solo las teclas en terminales medianos (≥ 60 columnas), y únicamente `?` en terminales muy angostos. En cualquier caso, `?` abre un modal con la lista completa.

Al agregar o editar un trabajo se abre un diálogo donde se indica la ruta de entrada, la ruta de salida, el tipo (video/audio o imagen) y, opcionalmente para imágenes, el tamaño máximo en KB. Los trabajos cancelados o con error se pueden editar y volver a ejecutar con `s`.

## Formatos soportados

**Video y audio:** `.mp4` `.mov` `.mkv` `.webm` `.avi` `.mpg` `.mpeg` `.mp3` `.aac` `.ogg` `.flac`

**Imágenes:** `.jpg` `.jpeg` `.png` `.webp` `.bmp` `.tiff` `.gif`

## Detección automática de hardware

El programa detecta el mejor encoder disponible en el sistema en orden de preferencia: NVIDIA (h264_nvenc) → Intel (h264_qsv) → AMD (h264_amf) → CPU (libx264). El encoder seleccionado aparece en el panel de detalle durante la conversión. Si ninguna aceleración por hardware está disponible, se usa el encoder de software `libx264` sin configuración adicional.

## Estructura del proyecto

```
converter/
├── core/               # Lógica de negocio — sin dependencias de UI
│   ├── models.py       # Tipos de datos compartidos (incluye CancellationToken)
│   ├── exceptions.py   # Jerarquía de errores del dominio
│   ├── video_core.py   # Detección de encoders, elección de codecs, conversión
│   └── image_core.py   # Conversión y compresión de imágenes
├── services/           # Orquestación async
│   ├── video_service.py
│   └── image_service.py
└── tui/                # Frontend: Terminal User Interface
    ├── app.py
    ├── app.tcss
    ├── screens/
    │   ├── add_job_dialog.py   # Diálogo de agregar/editar trabajo
    │   └── help_dialog.py      # Modal con lista completa de atajos
    └── widgets/
        └── help_bar.py         # Barra de ayuda adaptativa al ancho del terminal
main.py                 # Punto de entrada
```

Para implementar nuevos frontends consulta `FRONTEND_GUIDE.md`.
