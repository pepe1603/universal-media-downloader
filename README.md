# Universal Media Downloader (UMD)

CLI multiplataforma para descargar contenido multimedia desde múltiples plataformas.

## Estado Actual

✅ **v0.4.0** - Completar portadas de tu música ya descargada

## Plataformas soportadas

- YouTube ✅
- Facebook ✅
- Instagram ✅
- TikTok ✅

## Características

### Implementadas (Fases 1 a 5 + v0.2.0 y v0.3.0)
- ✅ Descarga de video en máxima calidad disponible
- ✅ **Descarga de playlists de YouTube** (fallos aislados, reanudación, reintento de fallidos) — ver [Playlists de YouTube](#playlists-de-youtube)
- ✅ **Descarga por lotes** desde un archivo `.txt` con varias URLs — ver [Descarga por lotes](#descarga-por-lotes)
- ✅ Descarga en calidad recomendada (720p)
- ✅ Detección automática de plataforma desde URL
- ✅ Verificación de dependencias (FFmpeg, yt-dlp)
- ✅ Conversión de audio a múltiples formatos (MP3, M4A, FLAC, OGG, WAV)
- ✅ Incrustación de carátulas desde miniaturas
- ✅ Metadatos ID3 (título, artista, álbum, fecha)
- ✅ Historial de descargas con SQLite
- ✅ Búsqueda por plataforma, fecha y nombre
- ✅ Exportación de historial (TXT, Markdown, JSON)
- ✅ Resumen estadístico de descargas
- ✅ **Detección automática de entorno (Termux/Windows/Linux/macOS)**
- ✅ **Organización de archivos en Android (Descargas/Música/Videos)**
- ✅ **Verificación de permisos de almacenamiento en Termux**
- ✅ **Cookies para contenido privado (archivo cookies.txt o navegador local)**
- ✅ **Detección automática de navegadores instalados**
- ✅ **Validación y prueba de cookies**
- ✅ Interfaz CLI profesional con Rich
- ✅ Soporte multiplataforma completo

## Requisitos

- Python 3.12+
- FFmpeg (instalado en el sistema)
- Conexión a internet

## Instalación

Se instala **una sola vez** con [uv](https://docs.astral.sh/uv/). Después basta con escribir `umd` en cualquier carpeta.

### Android (Termux)

Instala Termux desde [F-Droid](https://f-droid.org/packages/com.termux/) y ejecuta:

```bash
pkg update && pkg install python ffmpeg git uv
termux-setup-storage          # acepta el permiso de almacenamiento
uv tool install git+https://github.com/pepe1603/universal-media-downloader
umd
```

### Linux / macOS

Instala uv ([instrucciones](https://docs.astral.sh/uv/getting-started/installation/)), FFmpeg y git (`sudo apt install ffmpeg git` o `brew install ffmpeg git`), y luego:

```bash
uv tool install git+https://github.com/pepe1603/universal-media-downloader
umd
```

### Windows

```powershell
winget install astral-sh.uv Gyan.FFmpeg Git.Git
# cierra y abre la terminal
uv tool install git+https://github.com/pepe1603/universal-media-downloader
umd
```

### Después de instalar

- **`umd` no se encuentra:** ejecuta `uv tool update-shell` y abre otra terminal.
- **Actualizar:** `uv tool upgrade universal-media-downloader`
- **Desinstalar:** `uv tool uninstall universal-media-downloader`
- **Sin uv:** `pip install git+https://github.com/pepe1603/universal-media-downloader` también deja disponible el comando `umd`.
- **Termux:** `termux-wake-lock` evita que el teléfono corte descargas largas.

## Uso

```bash
umd
```

Para diagnosticar errores: `UMD_DEBUG=1 umd` (activa logging detallado y muestra el traceback).

La aplicación detecta automáticamente si estás en Termux o computadora y ajusta las rutas y opciones disponibles.


## Cómo se usa

Cada pantalla muestra opciones numeradas con una breve explicación. Escribe el número y pulsa **Enter**:

- **Enter** sin escribir nada elige la opción por defecto (la que aparece entre paréntesis).
- **0** siempre es *Regresar* (o *Salir* en el menú principal, que pide confirmación).
- Las preguntas de sí/no se responden con **s** o **n**.
- Arriba de cada pantalla se ve dónde estás, p. ej. `Inicio › Mis descargas › Exportar`.

### Menú principal

    1. 📥 Descargar            Video, música, playlist o lista de enlaces (.txt)
    2. 📋 Mis descargas        Ver, buscar, resumen y exportar el historial
    3. 📁 Organizar archivos   Mover a Descargas, Música o Videos (solo móvil/Termux)
    4. ⚙️  Ajustes              Usuario, cookies y comprobar el programa
    0. 🚪 Salir

Los números son los mismos en computadora y móvil (en computadora no aparece el 3).

**Mis descargas:** últimas descargas · buscar por nombre, plataforma o fecha · resumen · exportar historial · borrar descargas fallidas · completar portadas.

**Completar portadas:** elige la carpeta con tu música. Busca cada carátula en iTunes (**se envían el artista y el título a Apple**), la incrusta y pone como álbum «<título> - Single» a las canciones que estaban en «Single». Apple limita las búsquedas, así que son unas 20 canciones por minuto; si se corta, repite y sigue con las que faltan. Si no encuentra una coincidencia clara, deja el archivo sin portada nueva. Después, re-escanea la biblioteca en tu reproductor.

**Ajustes:** cambiar usuario · cookies (contenido privado) · comprobar el programa (FFmpeg, yt-dlp, carpetas y base de datos).

### Ejemplo: descargar un video

1. En el menú principal, elige **1 Descargar**.
2. Pega el enlace (ejemplo: https://www.youtube.com/watch?v=dQw4w9WgXcQ).
3. Elige qué guardar:
    - 1: Video 720p (recomendado)
    - 2: Video en máxima calidad
    - 3: Solo audio

> Si el enlace es una playlist de YouTube, UMD muestra el resumen de la lista y pide confirmación antes de descargarla. Ver [Playlists de YouTube](#playlists-de-youtube).

### Ejemplo: descargar solo el audio

1. Elige **1 Descargar** y pega el enlace.
2. Elige **3 Solo audio**.
3. Elige el formato. El menú marca el recomendado para tu sistema (M4A en macOS; MP3 en Android, Windows y Linux) y Enter lo elige:
    - 1: MP3 (Compatible con todo)
    - 2: M4A (Apple/iOS)
    - 3: FLAC (Sin pérdida)
    - 4: OGG (Código abierto)
    - 5: WAV (Sin comprimir)

El sistema automáticamente:

- Descarga el audio en la mejor calidad
- Descarga la miniatura del video
- Convierte al formato seleccionado
- Incrusta la carátula y metadatos (título, artista, álbum, fecha)
- Registra la descarga en el historial SQLite
- Elimina archivos temporales

### Ejemplo: consultar y exportar el historial

1. Elige **2 Mis descargas**.
2. Elige una búsqueda (últimas, por nombre, por plataforma o por fecha) o **6 Exportar historial**.
3. Al exportar, elige el formato: TXT (texto plano), Markdown o JSON. El archivo se guarda en la carpeta `exports/`.


## Playlists de YouTube

Pega una URL de lista (`youtube.com/playlist?list=...` o un `watch?v=...&list=...`) en **Descargar contenido**.

- **Solo YouTube.** En Instagram, Facebook y TikTok no hay descarga de listas: cualquier URL se trata como un único video.
- **Mixes automáticos** (`list=RD...`) no se soportan (son personalizados e infinitos).
- Si el enlace trae video y lista, se pregunta si quieres la lista completa o solo ese video.
- Muestra título, total y cuántos videos no están disponibles, y pide confirmación. Máximo 200 videos por lista.
- Cada video se descarga por separado en `<carpeta base>/playlists/<nombre de la lista>/youtube/`.
- **Omitidos:** videos privados o eliminados y los ya descargados antes (según el historial, si el archivo sigue existiendo), así que volver a lanzar una lista la *reanuda*.
- **Si un video falla**, se registra en el historial, se continúa con el siguiente y al final se muestra una tabla con el motivo; puedes reintentar solo los fallidos.
- **5 fallos seguidos** detienen la lista (posible bloqueo/límite de peticiones o falta de cookies).
- **Ctrl+C** detiene la lista de forma ordenada y muestra el resumen parcial.
- Listas privadas o con restricción de edad: configura antes las cookies de YouTube.

## Descarga por lotes

En **Descargar contenido**, en lugar de una URL, escribe la ruta a un archivo `.txt` con una URL por línea:

```text
# Líneas vacías y las que empiezan por # se ignoran
https://www.youtube.com/watch?v=dQw4w9WgXcQ
https://www.tiktok.com/@usuario/video/123456
www.instagram.com/reel/ABC123/
```

- Admite mezclar plataformas (YouTube, Facebook, Instagram, TikTok). Se elige **una calidad para todo el lote**.
- Antes de descargar muestra cuántas URLs son válidas y una tabla con las líneas rechazadas (URL inválida, plataforma no soportada o playlist).
- Las URLs repetidas se descargan una sola vez. Máximo 500 URLs y 1 MiB por archivo.
- Las **playlists** no se expanden dentro de un lote: descárgalas pegando su URL directamente.
- Igual que las playlists: omite lo ya descargado, un fallo no detiene el resto, 5 fallos seguidos detienen el lote, Ctrl+C muestra el resumen parcial y puedes reintentar los fallidos.
- Los archivos se guardan en la carpeta base, en la subcarpeta de cada plataforma.

## Cookies para contenido privado

Para descargar videos privados, restringidos por edad o que requieren inicio de sesión, necesitas configurar cookies de tu navegador.

Las cookies se organizan por plataforma en la carpeta `cookies/`:
```
UniversalDownloader/
└── cookies/
    ├── youtube.txt
    ├── instagram.txt
    ├── facebook.txt
    └── tiktok.txt
```

### Desde computadora (Windows/Linux/macOS)

**Opción A: Archivo cookies.txt por plataforma**

1. Instala la extensión "Get cookies.txt LOCALLY" en tu navegador
2. Inicia sesión en la plataforma (YouTube, Instagram, etc.)
3. Exporta las cookies con la extensión
4. En UMD: Ajustes > Cookies > Cargar archivo de cookies
5. Selecciona la plataforma (YouTube, Instagram, etc.)
6. Ingresa la ruta al archivo exportado
7. El archivo se copiará automáticamente a `cookies/[plataforma].txt`

**Opción B: Extraer del navegador (automático)**

1. Ve a Ajustes > Cookies > Tomar cookies del navegador
2. Selecciona la plataforma
3. Elige el navegador detectado (Chrome, Firefox, Edge, etc.)
4. El sistema extraerá las cookies automáticamente

### Desde Android (Termux)

1. Exporta cookies desde tu navegador móvil con "Get cookies.txt LOCALLY"
2. Copia el archivo a tu dispositivo:
    ```bash
    cp /sdcard/Download/instagram_cookies.txt ~/instagram_cookies.txt
    ```
3. En UMD: Ajustes > Cookies > Cargar archivo de cookies
4. Selecciona la plataforma e ingresa la ruta al archivo

### Verificar cookies

Puedes probar si tus cookies siguen vigentes desde:
- Ajustes > Cookies > Probar cookies

> **Nota:** Las cookies expiran periódicamente. Si una descarga falla con error de autenticación, re-exporta tus cookies.

## Rutas de almacenamiento

Los archivos se guardan en:

#### Computadora
    - Windows: C:\Users\TU_USUARIO\UniversalDownloader\
    - Linux/macOS: ~/UniversalDownloader/

#### Android (Termux)
    - Descargas: /storage/emulated/0/Download/UniversalDownloader/
    - Música: /storage/emulated/0/Music/UniversalDownloader/
    - Videos: /storage/emulated/0/Movies/UniversalDownloader/

#### En General

- Windows: C:\Users\TU_USUARIO\UniversalDownloader\exports\
- Linux/macOS: ~/UniversalDownloader/exports\
- Termux: /storage/emulated/0/Download/UniversalDownloader/exports\

## Tecnologías

- Python 3.12+
- yt-dlp (descarga de videos)
- FFmpeg (procesamiento de audio/video)
- mutagen (metadatos ID3)
- SQLite (base de datos de historial)
- Rich (UI terminal profesional)

## Roadmap

### Fase 1 ✅ (Completada)

- CLI básica con menú principal
- Detección de plataforma
- Descarga de video (calidad máxima y recomendada)
- Verificación de dependencias

### Fase 2 ✅ (Completada)

- Conversión de audio (MP3, M4A, FLAC, OGG, WAV)
- Descarga de miniaturas
- Inserción de carátulas
- Metadatos ID3 (artista, título, álbum, fecha)

### Fase 3 ✅ (Completada)

- Historial de descargas con SQLite
- Exportación de resúmenes (TXT, MD, JSON)
- Búsqueda en historial (TXT, MD, JSON)
- Resumen estadístico

### Fase 4 ✅ (Completada)
- Detección automática de entorno (Termux/Windows/Linux/macOS)
- Rutas optimizadas para Android
- Verificación de permisos de almacenamiento
- Organización de archivos en móvil
- Instrucciones específicas para Termux

### Fase 5 ✅ (Completada)
- Soporte de cookies para contenido privado/restringido
- Carga de cookies desde archivo cookies.txt
- Extracción de cookies desde navegadores locales (Chrome, Firefox, Edge, etc.)
- Detección automática de navegadores instalados
- Validación y prueba de cookies
- Persistencia de configuración en SQLite
- Sugerencia automática al detectar errores de autenticación

### v0.2.0 ✅ (Completada)
- Descarga de playlists de YouTube (máx. 200 videos)
- Omisión de videos privados, eliminados o ya descargados (reanudación)
- Reintento de fallidos, corte tras 5 fallos seguidos, interrupción con Ctrl+C
- Enlaces `watch?v=...&list=...` descargan solo el video salvo que se elija la lista

### v0.3.0 ✅ (Completada)
- Descarga por lotes desde un archivo `.txt` con varias URLs
- Menús reagrupados, con descripciones, `0` para regresar y textos en español

### Fase 6 (Próxima)

- API REST con FastAPI
- Cliente Web o Android

### Estructura del proyecto

```markdown
universal-media-downloader/
├── src/
│   ├── main.py              # Punto de entrada y menú principal
│   ├── core/
│   │   ├── downloader.py    # Lógica de descarga con yt-dlp
│   │   ├── playlist.py      # Descarga de playlists de YouTube
│   │   ├── batch.py         # Descarga por lotes desde archivo .txt
│   │   ├── converter.py     # Conversión de audio con FFmpeg
│   │   ├── metadata.py      # Incrustación de metadatos y carátulas
│   │   ├── exporter.py      # Exportación de historial
│   │   ├── dependencies.py  # Verificación de dependencias
│   │   ├── environment.py   # Detección de entorno
│   │   ├── file_organizer.py # Organización de archivos
│   │   └── cookies.py       # Gestión de cookies para contenido privado
│   ├── platforms/
│   │   └── detector.py      # Detección de plataformas
│   ├── storage/
│   │   └── database.py      # Base de datos SQLite
│   └── ui/
│       └── validation.py    # Validación de URL, usuario y rutas
├── tests/                   # Suite pytest (cobertura core ≥ 60%)
├── docs/
├── .github/workflows/ci.yml # CI multi-OS (ruff + py_compile + pytest)
├── pyproject.toml           # Empaquetado, ruff, pytest, cobertura
├── CHANGELOG.md
├── requirements.txt
├── requirements.lock
└── README.md
```

## Desarrollo

Para modificar el código, clona el repositorio e instálalo en modo editable (`python src/main.py` también funciona sin instalar):

```bash
git clone https://github.com/pepe1603/universal-media-downloader.git
cd universal-media-downloader
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -e ".[dev]"
ruff check src tests
python -m pytest tests -q --cov
```

Flujo de ramas y convención de commits: ver [`docs/WORKFLOW.md`](docs/WORKFLOW.md).

## Licencia
MIT

## Autor
pepe1603

Desarrollado como proyecto personal de automatización multimedia.











