# Frontend — Los Álamos del Huilo

Esta carpeta es servida automáticamente por FastAPI (`main.py`) en Render sin configuración adicional.

## Cómo agregar la landing page nueva

1. Coloca tu página principal en `frontend/index.html`.
2. Coloca CSS, JS e imágenes en `frontend/assets/` (o subcarpetas dentro de `frontend/`) usando rutas relativas (ej. `assets/styles.css`, `assets/logo.png`).
3. Para integrar el formulario de reserva dentro de `index.html`, copia el bloque `<section class="alamos-booking-card">`, sus `<style>` y su `<script>` desde `formulario_reserva.html`.
4. Sube a `main` en GitHub (`git push`) y Render publicará automáticamente la web en `https://<tu-servicio>.onrender.com/`.

## Rutas disponibles automáticamente
- `/` → sirve `frontend/index.html` si existe; mientras tanto muestra `frontend/formulario_reserva.html`.
- `/formulario` → sirve siempre `frontend/formulario_reserva.html`.
- `/assets/...` (y cualquier archivo dentro de `frontend/`) → servido como archivo estático.
- `/webhook`, `/health`, `/docs` → reservados para el backend FastAPI.
