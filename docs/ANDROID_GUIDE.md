# Guía Android - Universal Media Downloader

Guía completa para instalar, configurar y usar UMD en Android (Termux).
Una vez instalado, basta con abrir Termux y escribir `umd`, desde cualquier carpeta.

## Índice

1. [Requisitos](#1-requisitos)
2. [Instalación desde cero](#2-instalación-desde-cero)
3. [Migrar desde la versión clonada (git clone + venv)](#3-migrar-desde-la-versión-clonada-git-clone--venv)
4. [Uso diario](#4-uso-diario)
5. [Configuración de cookies](#5-configuración-de-cookies)
6. [Dónde se guarda cada cosa](#6-dónde-se-guarda-cada-cosa)
7. [Solución de problemas](#7-solución-de-problemas)
8. [Actualizar y desinstalar](#8-actualizar-y-desinstalar)

---

## 1. Requisitos

- Android 7.0+
- **Termux** desde F-Droid (⚠️ NO usar la versión de Play Store, está desactualizada y `pkg` falla)
- ~300 MB de espacio libre
- Conexión a internet

### Paquetes necesarios

| Paquete | Propósito |
|---------|-----------|
| python  | Intérprete de UMD |
| ffmpeg  | Conversión y unión de audio/video |
| git     | Necesario para que `uv` descargue UMD desde GitHub |
| uv      | Instala UMD en un entorno aislado y crea el comando `umd` |

---

## 2. Instalación desde cero

Para un teléfono que solo tiene Termux.

### 2.1 Instalar Termux

Descárgalo desde **F-Droid**: https://f-droid.org/packages/com.termux/
(o desde las *releases* de GitHub de Termux).

### 2.2 Actualizar e instalar las herramientas

```bash
pkg update && pkg upgrade -y
pkg install -y python ffmpeg git uv
```

- Si pregunta algo durante la actualización, pulsa **Enter** (opción por defecto).
- Si hay errores de descarga ("mirror", "404"), ejecuta `termux-change-repo`, elige otro servidor y repite.

### 2.3 Dar permiso de almacenamiento

```bash
termux-setup-storage
```

Android mostrará un aviso: pulsa **Permitir**. Sin este permiso los archivos quedan
dentro de Termux, donde la galería y el reproductor de música no los ven.

### 2.4 Instalar UMD

```bash
uv tool install git+https://github.com/pepe1603/universal-media-downloader
uv tool update-shell
exit
```

`exit` cierra Termux. **Vuelve a abrirlo** para que reconozca el comando nuevo.

### 2.5 Abrirlo

```bash
umd
```

Debe aparecer el cuadro **"Universal Media Downloader v0.3.1"** (o superior) con el menú.

---

## 3. Migrar desde la versión clonada (git clone + venv)

Si instalaste UMD con la guía antigua (`git clone` en `~/universal-media-downloader`,
un `venv` y `python src/main.py`).

> **Tus datos no se pierden.** El historial (`~/UniversalDownloader/umd.db`) y las cookies
> (`/sdcard/Download/UniversalDownloader/cookies/`) nunca estuvieron dentro de la carpeta
> clonada, así que la versión nueva los encuentra solos.

### 3.1 Salir del venv

Si la línea de comandos empieza con `(venv)`:

```bash
deactivate
```

### 3.2 Actualizar Termux e instalar uv

```bash
pkg update && pkg upgrade -y
pkg install -y uv ffmpeg git
```

Esto puede actualizar Python (por ejemplo, de 3.12 a 3.14) y dejar inservible el `venv`
viejo. No importa: ya no se usa.

### 3.3 Instalar la versión nueva

```bash
uv tool install git+https://github.com/pepe1603/universal-media-downloader
uv tool update-shell
exit
```

Vuelve a abrir Termux.

### 3.4 Comprobar que se usa el `umd` nuevo

```bash
command -v umd
```

Debe mostrar `/data/data/com.termux/files/home/.local/bin/umd`. Si muestra una ruta con
`venv`, ejecuta `deactivate` y vuelve a probar.

### 3.5 Revisar tus datos

```bash
umd
```

- El cuadro de arriba dice **v0.3.1** (o superior).
- **2 Mis descargas → 1 Últimas descargas** muestra tu historial anterior.
- **4 Ajustes → 2 Cookies** muestra tus cookies.

### 3.6 Descargas de las primeras versiones

Las primeras versiones guardaban en `/sdcard/UniversalDownloader/`; las actuales guardan en
`/sdcard/Download/UniversalDownloader/`. Los archivos viejos siguen donde estaban y se ven
con el gestor de archivos. Lo más simple es dejarlos ahí: si los mueves, el historial sigue
apuntando a la ruta vieja y una playlist podría volver a descargar esos videos.

### 3.7 Qué hacer con la carpeta clonada

**Opción A: borrarla** (recomendado si solo usas el programa). Revisa antes que no
guardaste nada tuyo dentro (un `cookies.txt`, una lista `.txt`):

```bash
ls ~/universal-media-downloader
rm -rf ~/universal-media-downloader
```

**Opción B: conservarla para programar.**

```bash
cd ~/universal-media-downloader
git checkout develop && git pull
rm -rf venv && python -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
```

El `umd` de uv y el clon comparten el mismo historial y las mismas cookies.

---

## 4. Uso diario

### Menú principal

| Opción | Qué hace |
|--------|----------|
| 1 📥 Descargar | Video, música, playlist o lista de enlaces (`.txt`) |
| 2 📋 Mis descargas | Ver, buscar, resumen, exportar y limpiar el historial |
| 3 📁 Organizar archivos | Mover a Descargas, Música o Videos (solo con permiso de almacenamiento) |
| 4 ⚙️ Ajustes | Usuario, cookies y comprobar el programa |
| 0 Salir | |

En cualquier submenú, **0** regresa al menú anterior.

### Descargar un video o canción

1. En YouTube, TikTok, Instagram o Facebook: **Compartir → Copiar enlace**.
2. En Termux escribe `umd` y elige **1 Descargar**.
3. **Mantén pulsada** la pantalla y toca **Pegar**; luego Enter.
4. Elige la calidad:
   - **1 Video 720p** (recomendado): buena calidad, ocupa poco.
   - **2 Video en máxima calidad**: archivo más grande.
   - **3 Solo audio**: MP3, para música o podcasts.

Si pegas el enlace de una playlist de YouTube, UMD descarga todos sus videos y salta los
que ya tenías.

### Descargar varios enlaces a la vez (lote)

1. Crea un archivo `lista.txt` en la carpeta **Descargas** del teléfono, con un enlace
   por línea (las líneas que empiezan con `#` se ignoran).
2. En **1 Descargar**, en lugar de un enlace escribe:

   ```
   ~/storage/downloads/lista.txt
   ```

   Esa ruta funciona desde cualquier carpeta porque `termux-setup-storage` crea el acceso
   directo `~/storage/downloads`.

### Organizar archivos

**3 Organizar archivos → 2 Ordenar todo automáticamente** mueve:
- audio (`.mp3`, `.m4a`, `.flac`…) → `/sdcard/Music/UniversalDownloader/`
- video (`.mp4`, `.mkv`, `.webm`…) → `/sdcard/Movies/UniversalDownloader/`

Ahí los encuentran el reproductor de música y la galería.

### Descargas largas

Antes de empezar:

```bash
termux-wake-lock
```

Evita que Android pause Termux con la pantalla apagada. Para mayor seguridad, desactiva la
optimización de batería de Termux: **Android > Apps > Termux > Batería > Sin restricciones**.

---

## 5. Configuración de cookies

Las cookies permiten descargar contenido **privado** o con **restricción de edad** usando
tu sesión.

### Conseguir un `cookies.txt`

- **Desde el celular:** en Firefox para Android instala la extensión **"cookies.txt"**,
  inicia sesión en la plataforma y exporta el archivo a **Descargas**.
- **Desde la computadora:** exporta con **"Get cookies.txt LOCALLY"** (Chrome) o
  **"cookies.txt"** (Firefox) y pasa el archivo al celular (USB, Bluetooth…).

### Cargarlo en UMD

**4 Ajustes → 2 Cookies → 1 Cargar archivo de cookies**, elige la plataforma y escribe:

```
~/storage/downloads/cookies.txt
```

UMD copia el archivo a su carpeta de cookies. Después puedes borrar el original.

### Probarlas

**4 Ajustes → 2 Cookies → 3 Probar cookies**:
- ✅ "válidas" → todo funciona.
- ❌ "inválidas o expiradas" → vuelve a exportarlas (suelen durar ~30 días).

> No compartas tu `cookies.txt`: da acceso a tu cuenta.

---

## 6. Dónde se guarda cada cosa

```
/storage/emulated/0/              (= /sdcard)
├── Download/
│   ├── lista.txt                 (tus listas de enlaces, si creas alguna)
│   └── UniversalDownloader/
│       ├── youtube/, tiktok/...  (descargas nuevas)
│       ├── cookies/              (cookies cargadas en UMD)
│       └── exports/              (historial exportado)
├── Music/UniversalDownloader/    (audio organizado)
└── Movies/UniversalDownloader/   (video organizado)

~ (home de Termux)
├── UniversalDownloader/umd.db    (historial de descargas)
└── .local/bin/umd                (el comando, creado por uv)
```

Sin permiso de almacenamiento, las descargas se guardan en `~/UniversalDownloader/`,
dentro de Termux.

---

## 7. Solución de problemas

| Síntoma | Solución |
|---------|----------|
| `umd: command not found` | `uv tool update-shell`, luego `exit` y vuelve a abrir Termux |
| `uv tool install` intenta descargar Python y falla | `uv tool install --python python3 git+https://github.com/pepe1603/universal-media-downloader` |
| `uv` no funciona de ninguna forma | `pip install git+https://github.com/pepe1603/universal-media-downloader` (también crea `umd`) |
| Error de `git` al instalar | `pkg install git` |
| "FFmpeg no está instalado" | `pkg install ffmpeg` y comprueba con `ffmpeg -version` |
| Aviso de permisos de almacenamiento | `termux-setup-storage`; si no aparece el diálogo: **Android > Apps > Termux > Permisos > Archivos → Permitir**; reinicia Termux |
| No aparece **3 Organizar archivos** | Falta el permiso de almacenamiento (fila anterior) |
| "No se encontró el archivo" al dar una lista `.txt` | Usa la ruta completa: `~/storage/downloads/lista.txt` |
| La descarga se pausa al apagar la pantalla | `termux-wake-lock` y batería "Sin restricciones" |
| YouTube falla de repente con videos que antes funcionaban | Actualiza UMD (sección 8): trae un yt-dlp nuevo |
| Contenido privado o con restricción de edad | Configura cookies (sección 5) |
| Errores de conexión / timeout | Revisa la conexión; el contenido puede estar restringido por región |

Para un diagnóstico completo: **4 Ajustes → 3 Comprobar el programa**.

---

## 8. Actualizar y desinstalar

### Actualizar UMD (y su yt-dlp)

```bash
uv tool upgrade universal-media-downloader
```

> YouTube cambia a menudo; si las descargas empiezan a fallar, actualizar suele resolverlo.

### Actualizar FFmpeg y Termux

```bash
pkg upgrade
```

### Desinstalar

```bash
uv tool uninstall universal-media-downloader
```

No borra tus descargas, cookies ni historial. Para borrarlos también:

```bash
rm -rf ~/UniversalDownloader /sdcard/Download/UniversalDownloader
```

---

## Notas importantes

- **No cierres Termux** mientras descarga; usa `termux-wake-lock`.
- **Cookies**: exporta nuevas cuando expiren (~30 días).
- **Espacio**: un video de 10 min ocupa ~200 MB en 1080p y ~100 MB en 720p.
- **Batería**: las descargas largas consumen batería; mejor con el celular cargando.
