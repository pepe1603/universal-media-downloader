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

```
Navegador ──▶ /api/music (tu Nuxt) ──▶ API de Python (/v1/download)
```

La clave se queda en el servidor de Nuxt y no hace falta configurar CORS. Sirve para Nuxt 3 o 4
corriendo como servidor Node (no serverless).

### 1. Variables: `.env` en la raíz del proyecto Nuxt

```bash
NUXT_UMD_API_URL=http://127.0.0.1:8000
NUXT_UMD_API_KEY=pega-aqui-tu-clave
```

No subas el `.env` a Git. Usa `127.0.0.1` y no `localhost`: Node puede resolver `localhost` a `::1`
y no encontrar la API.

### 2. `nuxt.config.ts`

```ts
export default defineNuxtConfig({
  runtimeConfig: {
    umdApiUrl: '',   // NUXT_UMD_API_URL
    umdApiKey: '',   // NUXT_UMD_API_KEY
  },
})
```

### 3. `server/api/music.post.ts`

En Nuxt 4, `server/` va en la raíz, no dentro de `app/`.

```ts
export default defineEventHandler(async (event) => {
  // Comprueba aquí la sesión de tu app: sin eso, cualquiera usa tu clave.
  const { umdApiUrl, umdApiKey } = useRuntimeConfig(event)
  const { url, format } = await readBody(event)

  const res = await fetch(`${umdApiUrl}/v1/download`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-API-Key': umdApiKey },
    body: JSON.stringify({ url, format }),
  }).catch(() => {
    throw createError({ statusCode: 502, message: 'No se pudo conectar con la API de música' })
  })

  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({ detail: 'La API de música falló' }))
    throw createError({ statusCode: res.status, message: detail })
  }

  for (const name of ['content-type', 'content-disposition', 'content-length']) {
    setResponseHeader(event, name, res.headers.get(name)!)
  }
  return res.body   // reenvía el audio sin guardarlo
})
```

### 4. Página: `app/pages/musica.vue` (en Nuxt 3, `pages/musica.vue`)

```vue
<script setup lang="ts">
const url = ref('')
const format = ref<'mp3' | 'm4a'>('mp3')
const loading = ref(false)
const error = ref('')

async function descargar() {
  loading.value = true
  error.value = ''
  try {
    const res = await $fetch.raw<Blob>('/api/music', {
      method: 'POST',
      body: { url: url.value, format: format.value },
      responseType: 'blob',
    })
    const nombre = res.headers.get('content-disposition')?.match(/filename="(.+)"/)?.[1]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(res._data!)
    link.download = nombre ?? `cancion.${format.value}`
    link.click()
    URL.revokeObjectURL(link.href)
  }
  catch (e: any) {
    // Con responseType 'blob', el error también llega como Blob.
    const texto = await e.data?.text?.()
    try { error.value = JSON.parse(texto).message }
    catch { error.value = 'No se pudo descargar la canción' }
  }
  finally {
    loading.value = false
  }
}
</script>

<template>
  <form @submit.prevent="descargar">
    <label for="url">Enlace de la canción</label>
    <input id="url" v-model="url" type="url" required>

    <label for="format">Formato</label>
    <select id="format" v-model="format">
      <option value="mp3">MP3</option>
      <option value="m4a">M4A</option>
    </select>

    <button :disabled="loading">{{ loading ? 'Descargando…' : 'Descargar música' }}</button>
    <p v-if="error" role="alert">{{ error }}</p>
  </form>
</template>
```

### 5. Arrancar

1. API, en la carpeta de UMD: `.venv/bin/uvicorn --factory api.main:create_app --port 8000`
2. Nuxt, en tu proyecto: `npm run dev`
3. Abre `http://localhost:3000/musica`.

En producción, `node .output/server/index.mjs` no lee el `.env`: define las dos variables en el
servidor.

## En un VPS

- El proxy debe esperar la descarga: en Nginx, `proxy_read_timeout 300s;`.
- Publica la API solo con HTTPS, o déjala accesible únicamente para Nuxt (`127.0.0.1`).
- YouTube suele bloquear las IP de VPS. Si ocurre, deja las cookies en
  `$UMD_DATA/cookies/youtube.txt` (nunca en el repositorio).
