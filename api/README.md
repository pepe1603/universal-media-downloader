# API «Descargar música»

Recibe un enlace (YouTube, Facebook, Instagram o TikTok) y devuelve **una canción** en `mp3` o
`m4a` con etiquetas y portada. No devuelve video, no admite playlists y **no conserva el audio**:
se procesa en una carpeta temporal que se borra antes de responder.

## Instalar y arrancar

Necesita Python 3.12+ y FFmpeg.

```bash
git clone -b api https://github.com/pepe1603/universal-media-downloader.git
cd universal-media-downloader
python -m venv .venv && . .venv/bin/activate
pip install -r api/requirements.txt
UMD_API_KEY="$(openssl rand -hex 32)"; export UMD_API_KEY; echo "$UMD_API_KEY"
uvicorn --factory api.main:create_app --port 8000   # desde la raíz del proyecto
```

| Variable      | Para qué                                                              |
|---------------|-----------------------------------------------------------------------|
| `UMD_API_KEY` | Obligatoria. Clave que se envía en la cabecera `X-API-Key`.           |
| `UMD_DATA`    | Opcional. Carpeta de cookies; por defecto `~/UniversalDownloader`.    |

## Uso

- `GET /v1/health` → `{"status": "ok", "ffmpeg": true}` (sin clave)
- `POST /v1/download` → el archivo
- `GET /docs` → documentación interactiva

```bash
curl -OJ http://localhost:8000/v1/download \
  -H "X-API-Key: $UMD_API_KEY" -H "Content-Type: application/json" \
  -d '{"url": "https://youtu.be/XXXXXXXXXXX", "format": "mp3"}'
```

Los errores llegan como `{"detail": "..."}`:

| Código | Motivo |
|--------|--------|
| 401 | Falta la clave o no es válida |
| 422 | Enlace o formato no válido, o es una playlist |
| 429 | Ya hay 2 descargas en curso |
| 500 | Falló la conversión |
| 502 | Falló la descarga, dura más de 30 minutos o es un directo |
| 503 | Falta FFmpeg |

## Consumirla desde Nuxt

La clave vive en el servidor de Nuxt, nunca en el navegador. Nuxt debe correr como servidor Node
(no serverless).

```ts
// nuxt.config.ts — se rellenan con NUXT_UMD_API_URL y NUXT_UMD_API_KEY
export default defineNuxtConfig({
  runtimeConfig: { umdApiUrl: 'http://localhost:8000', umdApiKey: '' },
})
```

```ts
// server/api/music.post.ts — reenvía el audio sin guardarlo
export default defineEventHandler(async (event) => {
  // Protege esta ruta con la sesión de tu app: sin eso, cualquiera que la alcance usa tu clave.
  const { umdApiUrl, umdApiKey } = useRuntimeConfig(event)
  const res = await fetch(`${umdApiUrl}/v1/download`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-API-Key': umdApiKey },
    body: JSON.stringify(await readBody(event)),
  })
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({ detail: 'La API no respondió' }))
    throw createError({ statusCode: res.status, message: detail })
  }
  for (const name of ['content-type', 'content-disposition']) {
    setResponseHeader(event, name, res.headers.get(name)!)
  }
  return res.body
})
```

```ts
// En el componente: la canción se guarda en el dispositivo del usuario
async function descargar(url: string) {
  const res = await $fetch.raw<Blob>('/api/music', {
    method: 'POST', body: { url }, responseType: 'blob',
  })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(res._data!)
  link.download = res.headers.get('content-disposition')?.match(/filename="(.+)"/)?.[1] ?? 'cancion.mp3'
  link.click()
  URL.revokeObjectURL(link.href)
}
```

## En un VPS

- El proxy debe esperar la descarga: en Nginx, `proxy_read_timeout 300s;`.
- Publica la API solo con HTTPS, o déjala accesible únicamente para Nuxt (`127.0.0.1`).
- YouTube suele bloquear las IP de VPS. Si ocurre, deja las cookies en
  `$UMD_DATA/cookies/youtube.txt` (nunca en el repositorio).
