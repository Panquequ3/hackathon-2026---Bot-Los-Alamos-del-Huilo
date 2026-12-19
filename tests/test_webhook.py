"""Pruebas automatizadas end-to-end para el webhook, Camino B (`cta_url` + `/api/reserva`) y `backend/bot`.

Ejecución:
    .venv/bin/python tests/test_webhook.py
"""

import asyncio
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.bot import config, parsers, sheets_store, state, whatsapp  # noqa: E402
import main  # noqa: E402


def _make_webhook(msg: dict) -> dict:
    return {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}


def validar_flow_json() -> None:
    """Valida que `flow_los_alamos.json` cumpla Meta Flow JSON v7.0 sin strings vacíos."""
    flow_path = ROOT_DIR / "flow_los_alamos.json"
    flow = json.loads(flow_path.read_text(encoding="utf-8"))

    def _check_no_empty(obj: object, path: str = "root") -> None:
        if isinstance(obj, str):
            assert obj != "", f"String vacío en {path}"
        elif isinstance(obj, dict):
            for k, v in obj.items():
                assert k != "", f"Clave vacía en {path}"
                _check_no_empty(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _check_no_empty(item, f"{path}[{idx}]")

    _check_no_empty(flow)
    assert flow["version"] == "7.0"
    assert flow["screens"][0]["id"] == "COTIZACION"


def validar_js_formulario_standalone() -> None:
    """Valida sintaxis JS del formulario standalone `frontend/formulario_reserva.html`."""
    html = (ROOT_DIR / "frontend" / "formulario_reserva.html").read_text(encoding="utf-8")
    js = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=True) as f:
        f.write(js)
        f.flush()
        subprocess.run(["node", "--check", f.name], check=True)


async def ejecutar_pruebas_sheets_store() -> None:
    """Verifica `sheets_store.guardar_en_sheets` con redirección 302, secreto y fallos."""
    original_url = config.GOOGLE_SHEETS_WEBHOOK_URL
    original_secret = config.GOOGLE_SHEETS_SECRET
    original_client_cls = sheets_store.httpx.AsyncClient

    captured_requests: list[tuple[str, str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append((request.method, str(request.url), request.content))
        if str(request.url) == "https://script.google.com/macros/s/TEST/exec":
            return httpx.Response(302, headers={"Location": "https://script.googleusercontent.com/macros/echo?id=1"})
        if str(request.url).startswith("https://script.googleusercontent.com/"):
            return httpx.Response(200, json={"ok": True, "id": 7, "disponible": True})
        return httpx.Response(500, text="unexpected")

    transport = httpx.MockTransport(handler)

    class MockAsyncClient(original_client_cls):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    try:
        config.GOOGLE_SHEETS_WEBHOOK_URL = ""
        assert await sheets_store.guardar_en_sheets({"nombre": "Test"}) is None

        sheets_store.httpx.AsyncClient = MockAsyncClient
        config.GOOGLE_SHEETS_WEBHOOK_URL = "https://script.google.com/macros/s/TEST/exec"
        config.GOOGLE_SHEETS_SECRET = "mi_secreto_demo"

        res_ok = await sheets_store.guardar_en_sheets({"nombre": "Camila", "alojamiento": "Cabaña"})
        assert res_ok == {"ok": True, "id": 7, "disponible": True}
        assert len(captured_requests) == 2
        parsed_body = json.loads(captured_requests[0][2].decode("utf-8"))
        assert parsed_body["secret"] == "mi_secreto_demo"
        assert parsed_body["solicitud"]["nombre"] == "Camila"
    finally:
        sheets_store.httpx.AsyncClient = original_client_cls
        config.GOOGLE_SHEETS_WEBHOOK_URL = original_url
        config.GOOGLE_SHEETS_SECRET = original_secret


async def ejecutar_pruebas_webhook_y_camino_b() -> None:
    """Prueba integralmente Camino B (`cta_url` + `/api/reserva`), Caso 2, Flow y frontend."""
    state.reset_state()

    sent_wa: list[dict] = []
    sent_sheets: list[dict] = []
    original_enviar = whatsapp.enviar_a_meta
    original_sheets = sheets_store.guardar_en_sheets
    original_mode = config.BOT_TRIGGER_MODE
    original_public_url = config.PUBLIC_FORM_URL
    original_flow_id = config.WHATSAPP_FLOW_ID
    original_flow_mode = config.WHATSAPP_FLOW_MODE
    original_cooldown = config.FLOW_COOLDOWN_SEGUNDOS

    async def fake_enviar_a_meta(payload: dict) -> bool:
        sent_wa.append(payload)
        return True

    async def fake_guardar_en_sheets(solicitud: dict) -> dict:
        sent_sheets.append(solicitud)
        idx = len(sent_sheets)
        if solicitud.get("alojamiento") == "Cabaña" and solicitud.get("check_in") == "2027-04-10":
            return {
                "ok": True,
                "id": idx,
                "disponible": False,
                "unidades_disponibles": 0,
                "unidad_sugerida": "",
                "motivo": "No hay Cabaña disponible del 2027-04-10 al 2027-04-12.",
                "alternativas": ["Hospedaje (2 disponibles)", "Camping (2 disponibles)"],
            }
        return {
            "ok": True,
            "id": idx,
            "disponible": True,
            "unidades_disponibles": 2,
            "unidad_sugerida": "CAB-1 - Cabaña Los Álamos 1",
            "motivo": "",
            "alternativas": [],
        }

    whatsapp.enviar_a_meta = fake_enviar_a_meta
    sheets_store.guardar_en_sheets = fake_guardar_en_sheets
    config.BOT_TRIGGER_MODE = "cta_url"
    config.PUBLIC_FORM_URL = "https://web-los-alamos.onrender.com/#contacto"
    config.WHATSAPP_FLOW_ID = "1221925943827160"
    config.WHATSAPP_FLOW_MODE = "draft"
    config.FLOW_COOLDOWN_SEGUNDOS = 1800

    try:
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            # 1. GET /health, OPTIONS CORS /api/reserva, GET /, GET /formulario, GET /docs
            r_health = await c.get("/health", headers={"Origin": "https://web-los-alamos.onrender.com"})
            assert r_health.status_code == 200 and r_health.json()["trigger_mode"] == "cta_url"
            assert r_health.headers.get("access-control-allow-origin") == "*"

            r_preflight = await c.options(
                "/api/reserva",
                headers={
                    "Origin": "https://web-los-alamos.onrender.com",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert r_preflight.status_code == 200
            assert r_preflight.headers.get("access-control-allow-origin") == "*"

            r_root = await c.get("/")
            assert r_root.status_code == 200 and "Los Álamos del Huilo" in r_root.text

            r_form = await c.get("/formulario")
            assert r_form.status_code == 200 and "Consultar por WhatsApp" in r_form.text

            r_docs = await c.get("/docs")
            assert r_docs.status_code == 200

            r_openapi = await c.get("/openapi.json")
            assert "/api/reserva" in r_openapi.json()["paths"]

            # 2. Verificación GET /webhook (200 y 403)
            r = await c.get(
                "/webhook",
                params={"hub.mode": "subscribe", "hub.verify_token": config.VERIFY_TOKEN, "hub.challenge": "reto_123"},
            )
            assert r.status_code == 200 and r.text == "reto_123"
            r = await c.get(
                "/webhook",
                params={"hub.mode": "subscribe", "hub.verify_token": "malo", "hub.challenge": "reto_123"},
            )
            assert r.status_code == 403

            # 3. `statuses` y `audio` ignorados rápido
            r = await c.post("/webhook", json={"entry": [{"changes": [{"value": {"statuses": [{"id": "s1"}]}}]}]})
            assert r.status_code == 200 and len(sent_wa) == 0
            r = await c.post("/webhook", json=_make_webhook({"id": "m_aud", "from": "56911111111", "type": "audio"}))
            assert r.status_code == 200 and len(sent_wa) == 0

            # 4. CAMINO B Paso 1: saludo normal -> botón cta_url a web-los-alamos.onrender.com/?t=tk_... SIN #fragment
            r = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "Hola, tienen cabañas?"}}),
            )
            assert r.status_code == 200 and len(sent_wa) == 1
            cta_msg = sent_wa[-1]
            assert cta_msg["type"] == "interactive" and cta_msg["interactive"]["type"] == "cta_url"
            cta_params = cta_msg["interactive"]["action"]["parameters"]
            assert cta_params["display_text"] == "Abrir formulario"
            parsed_cta_url = urlsplit(cta_params["url"])
            assert parsed_cta_url.scheme == "https"
            assert parsed_cta_url.netloc == "web-los-alamos.onrender.com"
            assert parsed_cta_url.path == "/"
            assert parsed_cta_url.fragment == ""
            token = parse_qs(parsed_cta_url.query)["t"][0]
            assert token.startswith("tk_")

            # 5. Idempotencia y Cooldown
            r = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "Hola"}}),
            )
            assert len(sent_wa) == 1
            r = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m2", "from": "56911111111", "type": "text", "text": {"body": "hay alguien?"}}),
            )
            assert len(sent_wa) == 1

            # 6. CAMINO B Paso 2: POST /api/reserva con token válido -> Sheets + confirmación por WhatsApp
            r_res = await c.post(
                "/api/reserva",
                json={
                    "session_token": token,
                    "nombre": "Camila Rojas",
                    "correo": "camila@ejemplo.cl",
                    "alojamiento": "Cabaña",
                    "check_in": "2027-01-15",
                    "check_out": "2027-01-18",
                    "adultos": 2,
                    "ninos": 1,
                    "notas": "con tinaja",
                },
            )
            assert r_res.status_code == 200
            data_res = r_res.json()
            assert data_res["ok"] is True and data_res["disponible"] is True and data_res["whatsapp_enviado"] is True
            assert len(sent_sheets) == 1 and sent_sheets[-1]["origen"] == "cta_url_web"
            assert sent_sheets[-1]["telefono"] == "56911111111"
            assert len(sent_wa) == 2 and sent_wa[-1]["type"] == "text"
            assert "Camila Rojas" in sent_wa[-1]["text"]["body"] and "CAB-1" in sent_wa[-1]["text"]["body"]

            # 7. Token ya usado -> 409 Conflict; token inexistente -> 404; fechas inválidas -> 422
            r_dup = await c.post(
                "/api/reserva",
                json={
                    "session_token": token,
                    "nombre": "Camila Rojas",
                    "alojamiento": "Cabaña",
                    "check_in": "2027-01-15",
                    "check_out": "2027-01-18",
                    "adultos": 2,
                    "ninos": 0,
                },
            )
            assert r_dup.status_code == 409

            r_404 = await c.post(
                "/api/reserva",
                json={
                    "session_token": "tk_noexiste",
                    "nombre": "Test",
                    "alojamiento": "Camping",
                    "check_in": "2027-01-15",
                    "check_out": "2027-01-18",
                    "adultos": 2,
                    "ninos": 0,
                },
            )
            assert r_404.status_code == 404

            r_422 = await c.post(
                "/api/reserva",
                json={
                    "session_token": "tk_cualquiera",
                    "nombre": "Test",
                    "alojamiento": "Camping",
                    "check_in": "2027-01-18",
                    "check_out": "2027-01-15",
                    "adultos": 2,
                    "ninos": 0,
                },
            )
            assert r_422.status_code == 422

            # 8. Bypass cooldown con "cotizar" -> genera nuevo token y prueba caso sin disponibilidad en /api/reserva
            r_bypass = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m3", "from": "56911111111", "type": "text", "text": {"body": "quiero cotizar"}}),
            )
            assert r_bypass.status_code == 200 and len(sent_wa) == 3
            token2 = parse_qs(urlsplit(sent_wa[-1]["interactive"]["action"]["parameters"]["url"]).query)["t"][0]

            r_nodisp = await c.post(
                "/api/reserva",
                json={
                    "session_token": token2,
                    "nombre": "Pedro Soto",
                    "alojamiento": "Cabaña",
                    "check_in": "2027-04-10",
                    "check_out": "2027-04-12",
                    "adultos": 4,
                    "ninos": 0,
                },
            )
            assert r_nodisp.status_code == 200 and r_nodisp.json()["disponible"] is False
            assert "No hay Cabaña disponible" in sent_wa[-1]["text"]["body"]
            assert "Hospedaje (2 disponibles)" in sent_wa[-1]["text"]["body"]

            # 9. Camino A / Caso 2 con el formato exacto de frontend/src/reserva.js (Notas con "|")
            txt_react = (
                "📋 Formulario enviado\n"
                "    • Alojamiento: Cabaña\n"
                "    • Fechas: 2027-05-10 al 2027-05-13 (3 noches)\n"
                "    • Personas: 6\n"
                "    • Notas: con mascota & tinaja | Nombre: José Pérez | Correo: jp@example.org | Adultos: 4 | Niños: 2"
            )
            r_react = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m4", "from": "56933333333", "type": "text", "text": {"body": txt_react}}),
            )
            assert r_react.status_code == 200
            s_react = sent_sheets[-1]
            assert s_react["nombre"] == "José Pérez" and s_react["correo"] == "jp@example.org"
            assert s_react["adultos"] == "4" and s_react["ninos"] == "2" and s_react["personas"] == 6
            assert s_react["notas"] == "con mascota & tinaja"

            # 10. Compatibilidad modo Flow explícito (BOT_TRIGGER_MODE=flow)
            config.BOT_TRIGGER_MODE = "flow"
            r_flow = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m5", "from": "56999999999", "type": "text", "text": {"body": "hola"}}),
            )
            assert r_flow.status_code == 200
            assert sent_wa[-1]["interactive"]["type"] == "flow"
    finally:
        whatsapp.enviar_a_meta = original_enviar
        sheets_store.guardar_en_sheets = original_sheets
        config.BOT_TRIGGER_MODE = original_mode
        config.PUBLIC_FORM_URL = original_public_url
        config.WHATSAPP_FLOW_ID = original_flow_id
        config.WHATSAPP_FLOW_MODE = original_flow_mode
        config.FLOW_COOLDOWN_SEGUNDOS = original_cooldown
        state.reset_state()


if __name__ == "__main__":
    validar_flow_json()
    validar_js_formulario_standalone()
    asyncio.run(ejecutar_pruebas_sheets_store())
    asyncio.run(ejecutar_pruebas_webhook_y_camino_b())
    print("ALL CAMINO B + WEBHOOK AUTOMATED TESTS PASSED!")
