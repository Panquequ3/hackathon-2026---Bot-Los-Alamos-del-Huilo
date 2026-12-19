"""Persistencia de solicitudes en Google Sheets mediante Google Apps Script Web App.

Envía cada solicitud capturada (Caso 1 o Caso 2) vía `POST` JSON usando
`httpx.AsyncClient` con `follow_redirects=True` (necesario porque Google Apps
Script siempre responde una redirección `302` hacia `script.googleusercontent.com`).
"""

import httpx

from backend.bot import config


async def guardar_en_sheets(solicitud: dict) -> dict | None:
    """Envía una solicitud estructurada a la Web App de Google Apps Script.

    Args:
        solicitud: Diccionario normalizado (generado por `parsers.py`).

    Returns:
        Diccionario JSON de respuesta de Apps Script (ej. `{"ok": True, "id": 1}`)
        si tuvo éxito, o `None` si no hay URL configurada o ocurrió un error.
    """
    url = config.GOOGLE_SHEETS_WEBHOOK_URL
    if not url:
        print("[SHEETS SKIP] GOOGLE_SHEETS_WEBHOOK_URL no está configurada en el entorno.")
        return None

    payload: dict = {"solicitud": solicitud}
    if config.GOOGLE_SHEETS_SECRET:
        payload["secret"] = config.GOOGLE_SHEETS_SECRET

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            r = await client.post(url, json=payload)
            if r.is_error:
                print(f"[SHEETS ERROR] HTTP {r.status_code}\n{r.text[:300]}")
                return None

            try:
                data = r.json()
            except ValueError:
                print(f"[SHEETS ERROR] Respuesta no JSON ({r.status_code}): {r.text[:300]}")
                return None

            if not data.get("ok"):
                print(f"[SHEETS ERROR] Apps Script rechazó la solicitud: {data}")
                return None

            print(
                f"[SHEETS OK] Solicitud #{data.get('id')} guardada "
                f"(disponible={data.get('disponible')}, unidad={data.get('unidad_sugerida')!r})"
            )
            return data
    except Exception as exc:
        print(f"[SHEETS ERROR] Error de conexión con Google Sheets: {exc}")
        return None
