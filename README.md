# Marketplace Vigía

App de Windows 11 que vigila búsquedas de Facebook Marketplace y avisa (Windows + Telegram) cuando salen anuncios nuevos.

- **Sin cuenta de Facebook.** Lee Marketplace como visitante sin sesión, así que ninguna cuenta corre riesgo.
- **Vigilancias con varias palabras.** Cada palabra es una búsqueda aparte. Los resultados se juntan y se quitan los repetidos.
- **Filtros propios sobre título y descripción.** Excluir si contiene…, debe contener…, precio mínimo y máximo.
- **Memoria interna.** Al encender el PC solo comprueba las vigilancias que llevan más de X horas sin mirarse.
- **Asistente de la primera vez** para configurar la ubicación, Telegram, la frecuencia y la primera vigilancia.
- **Progreso en directo.** Muestra qué palabra está buscando, cuánto falta de cada pausa de seguridad y qué vigilancias esperan turno.
- **Favoritos.** La estrella de cada ficha guarda el anuncio en una lista propia que no se pierde aunque borres la vigilancia.
- **Precio de nuevo.** El botón de Google de cada ficha busca el producto en Google Shopping. Si apuntas lo que cuesta nuevo, las fichas y los avisos muestran la diferencia.
- **Compartir vigilancias.** Exporta una o todas a un archivo JSON e impórtalas en otro PC.
- **Ventana adaptable.** Las fichas se reparten en tantas columnas como quepan. Por debajo de 860 px la barra lateral pasa a un desplegable, y la app recuerda el tamaño y la posición de la ventana.

## Instalar

1. Tener Python 3.11 o superior (marcando *Add to PATH* al instalarlo).
2. Doble clic en **`instalar.bat`**. Crea el entorno, instala las dependencias, descarga el navegador (unos 200 MB) y pone accesos directos en el Escritorio y el menú Inicio.

La app se queda en la bandeja del sistema, junto al reloj. Cerrar la ventana no la cierra: para salir, clic derecho en el icono → *Salir*.

## Cómo evita bloqueos

| Medida | Detalle |
|---|---|
| Sin sesión | Si algo sale mal, como mucho Facebook bloquea la IP un rato, nunca una cuenta. |
| Sin scroll | Pide los resultados ordenados por *más recientes* y lee solo la primera tanda, antes del aviso de iniciar sesión. |
| Frecuencia baja | Cada vigilancia, cada X horas (mínimo 1 h, recomendado 2–4 h), con ±10 % de azar. |
| Pausas al azar | 25–70 s entre palabras, 8–20 s entre anuncios y 30–90 s entre vigilancias. |
| Pocas páginas | Como mucho 8 anuncios abiertos por ronda (para leer la descripción), y solo si el título no los descarta antes. |
| Freno automático | Si Facebook redirige a login o verificación, pausa todo 6 h y avisa. |
| Navegador "habitual" | Perfil de navegador persistente, idioma y zona horaria de España. |

## Uso

- **La primera comprobación** de una vigilancia nueva no avisa: guarda lo que ya hay publicado como visto.
- **Ubicación:** vale `madrid`, `barcelona`… Si tu pueblo no funciona, abre Marketplace en el navegador, elige la ubicación y pega la URL. El botón *Comprobar* lo verifica.
- **Debe contener:** sirve para quitar ruido, porque la búsqueda de Facebook es aproximada (buscando "casa prefabricada" pueden salir parcelas).
- **Doble clic** (o Intro) en una ficha la abre en el navegador. Con clic derecho puedes copiar el enlace o marcarla como favorita.
- **Cuesta nuevo:** campo opcional de la vigilancia. Es un solo precio para todos sus anuncios, así que conviene una vigilancia por modelo. No se actualiza solo.
- **Compartir:** menú *⋯ → Exportar…* (la vigilancia abierta) o *Exportar todas…*. Tu amigo pulsa *Importar vigilancias* en la barra lateral (o en el menú *⋯*) y elige si busca en su zona o en la del archivo. No se incluyen Telegram ni los anuncios guardados.
- **Atajos:** `Ctrl+N` crea una vigilancia, `F5` busca ahora y `Ctrl+,` abre los ajustes.

## Telegram

1. En Telegram abre **@BotFather**, escribe `/newbot` y copia el token.
2. Escríbele cualquier cosa a tu bot nuevo.
3. En la app: *Ajustes → Telegram*, pega el token, pulsa *Detectar mi chat* y luego *Enviar prueba*.

## Datos

Todo se guarda en `%APPDATA%\MarketplaceVigia` (base de datos SQLite, miniaturas y perfil del navegador). Para empezar de cero, borra esa carpeta.

## Desarrollo

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe run.pyw
```

| Archivo | Qué hace |
|---|---|
| `app/scraper.py` | Navegador invisible (Playwright) y lectura del JSON de Marketplace |
| `app/checker.py` | Una comprobación: buscar, comparar con lo visto y filtrar |
| `app/scheduler.py` | Cuándo toca cada vigilancia; trabajo en segundo plano |
| `app/notifier.py`, `app/telegram.py` | Avisos |
| `app/reference.py` | Comparación con el precio nuevo y búsqueda en Google Shopping |
| `app/share.py` | Exportar e importar vigilancias (JSON) |
| `app/db.py` | Memoria interna (SQLite) |
| `app/ui/theme.py` | Colores, tipografías (Bahnschrift + Segoe UI Variable) y hoja de estilos |
| `app/ui/widgets.py` | Fichas de anuncio, rejilla adaptable, lista lateral |
| `app/ui/` | Ventana principal, asistente, ajustes |

## Pendiente

- Asistente con IA para sugerir palabras clave y exclusiones.
