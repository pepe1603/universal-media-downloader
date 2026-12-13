# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Unreleased]

### Added
- API «Descargar música» 1.0.0 (`api/`, rama `api`, rutas bajo `/v1`): recibe un enlace y devuelve una canción en MP3 o M4A sin conservarla (`api/README.md`).

## [0.4.0] - 2026-12-13

### Added
- «Mis descargas › Completar portadas»: busca la carátula de cada audio en iTunes (envía artista y título a Apple), la incrusta y separa el álbum «Single» en «<título> - Single» (`src/core/covers.py`).
- El menú de formato de audio marca el recomendado según el sistema (M4A en macOS, MP3 en el resto) y Enter lo elige.

### Fixed
- Las canciones descargadas ya no quedan todas en un mismo álbum «Single» (BUG-21).

## [0.3.1] - 2026-11-29

### Changed
- Instalación con un solo comando: `uv tool install git+https://github.com/pepe1603/universal-media-downloader` y después `umd` (README).

### Removed
- Dependencias sin uso `pydantic`, `ffmpeg-python` y `platformdirs`: la instalación en Termux ya no necesita compilar `pydantic-core` (Rust).

### Added
- CI con Python 3.14 (la versión de Termux).

## [0.3.0] - 2026-11-29

### Added
- Descarga por lotes desde un archivo `.txt` (`src/core/batch.py`): una URL por línea de cualquier plataforma soportada, con validación, eliminación de duplicados, fallos aislados, omisión de ya descargados y reintento de fallidos.

### Changed
- Menús más fáciles de entender (`src/ui/menu.py`): el menú principal pasa a 4 opciones (Descargar, Mis descargas, Organizar archivos, Ajustes) con descripción y la misma numeración en móvil y computadora; `0` siempre es Regresar/Salir; Enter ya no cierra el programa y salir pide confirmación; la pantalla se limpia y muestra la ruta (`Inicio › …`); mensajes y preguntas sí/no (`s`/`n`) en español.

## [0.2.0] - 2026-11-22

### Added
- Descarga de playlists de YouTube (`src/core/playlist.py`): fallos aislados por video, omisión de privados/eliminados/ya descargados, reintento de fallidos, corte tras 5 fallos seguidos e interrupción con Ctrl+C.

### Fixed
- Un enlace `watch?v=...&list=...` ya no expande toda la lista en una descarga individual (`noplaylist`) (BUG-20).

## [0.1.0] - 2026-11-22

### Added
- Suite de tests (pytest) para detector, environment, file_organizer, database, cookies, converter, metadata, exporter, dependencies, downloader y validación (cobertura `src/core` ≈ 73%).
- `src/ui/validation.py`: validación de URL, nombre de usuario y rutas.
- Comando `umd` (entry point) e instalación con `pip install -e .`.
- CI en GitHub Actions (ruff, py_compile, pytest) en Linux, Windows y macOS.
- Logging por módulo en `core/`; `UMD_DEBUG=1` habilita logs y traceback.
- Confirmación antes de eliminar cookies de una plataforma.

### Changed
- Excepciones específicas en lugar de `except Exception` en `core/` (salvo fronteras de yt-dlp).
- Saltos de línea normalizados a LF (`.gitattributes`).

### Security
- Validación del nombre de plataforma de cookies (path traversal) y permisos `0600` en cookies copiadas (BUG-16).
- Detección de plataforma por hostname y no por subcadena (BUG-17).
- `subprocess` con `encoding="utf-8", errors="replace"` y rutas absolutas a FFmpeg (BUG-18).
