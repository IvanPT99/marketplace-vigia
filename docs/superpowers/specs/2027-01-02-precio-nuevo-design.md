# Precio de nuevo como referencia

**Para qué:** ver de un vistazo si un anuncio de segunda mano es un chollo frente al producto nuevo.

## Qué hace
- Cada ficha lleva un botón con el logo de Google. Abre Google Shopping en el navegador del usuario con el título del anuncio. También está en el menú del clic derecho.
- Cada vigilancia admite un «precio nuevo» opcional. Si está puesto, la ficha y los avisos muestran «Nuevo 399 € · −25 %».
- Sin precio nuevo, o si el anuncio no tiene precio o es gratis, no se calcula porcentaje.
- El precio nuevo viaja en el JSON. Los archivos antiguos siguen valiendo.

## Qué no hace
No consulta precios por su cuenta ni actualiza el precio nuevo.

## Alternativas descartadas
- **SerpApi:** automático, pero pide registro y clave.
- **Amazon, Google o Idealo leídos por la app:** bloquearon las pruebas.
- **eBay o una IA con búsqueda:** peor referencia, o posibles precios inventados y facturación.

## Plan
1. `app/reference.py`: `google_url(title)` y `compare(price, new_price)`.
2. `db.py`: columna `watches.new_price`, con migración de las bases existentes; los anuncios y favoritos la traen de su vigilancia.
3. `share.py` y `forms.py`: validar, exportar y editar el campo.
4. `widgets.py`, `main_window.py` y `notifier.py`: comparación, botón y avisos.

## Casos delicados con prueba
Base de datos antigua, JSON antiguo, anuncio gratis, anuncio más caro que nuevo, título con símbolos, doble clic en el botón.
