"""Pruebas automatizadas end-to-end para el webhook y módulos de `backend/bot`.

Ejecución:
    .venv/bin/python tests/test_webhook.py
"""

import asyncio
import json
from pathlib import Path
import sys

import httpx

# Permite ejecutar el script directamente desde la raíz del proyecto
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.bot import config, sheets_store, state, whatsapp  # noqa: E402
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
    assert "data_api_version" not in flow
    assert "routing_model" not in flow

    screen = flow["screens"][0]
    assert screen["id"] == "COTIZACION"
    assert screen["terminal"] is True
    assert screen["success"] is True

    children = screen["layout"]["children"]
    by_name = {c["name"]: c for c in children if "name" in c}
    assert by_name["nombre"]["type"] == "TextInput" and by_name["nombre"]["required"] is True
    assert by_name["correo"]["type"] == "TextInput" and by_name["correo"]["input-type"] == "email"
    assert by_name["correo"]["required"] is False
    assert by_name["alojamiento"]["type"] == "RadioButtonsGroup" and by_name["alojamiento"]["required"] is True
    assert [o["title"] for o in by_name["alojamiento"]["data-source"]] == ["Cabaña", "Hospedaje", "Camping"]
    assert by_name["check_in"]["type"] == "DatePicker" and by_name["check_in"]["required"] is True
    assert by_name["check_out"]["type"] == "DatePicker" and by_name["check_out"]["required"] is True
    assert by_name["adultos"]["type"] == "Dropdown" and by_name["adultos"]["required"] is True
    assert by_name["ninos"]["type"] == "Dropdown" and by_name["ninos"]["required"] is True
    assert by_name["notas"]["type"] == "TextInput" and by_name["notas"]["required"] is False

    footer = [c for c in children if c["type"] == "Footer"][0]
    assert footer["on-click-action"]["name"] == "complete"
    payload = footer["on-click-action"]["payload"]
    for campo in ("nombre", "correo", "alojamiento", "check_in", "check_out", "adultos", "ninos", "notas"):
        assert payload[campo] == f"${{form.{campo}}}"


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
            return httpx.Response(200, json={"ok": True, "id": 7})
        return httpx.Response(500, text="unexpected")

    transport = httpx.MockTransport(handler)

    class MockAsyncClient(original_client_cls):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    try:
        # 1. Sin URL configurada -> retorna None sin lanzar error
        config.GOOGLE_SHEETS_WEBHOOK_URL = ""
        res_empty = await sheets_store.guardar_en_sheets({"nombre": "Test"})
        assert res_empty is None

        # 2. Con URL + secreto -> sigue redirección 302 y devuelve {"ok": True, "id": 7}
        sheets_store.httpx.AsyncClient = MockAsyncClient
        config.GOOGLE_SHEETS_WEBHOOK_URL = "https://script.google.com/macros/s/TEST/exec"
        config.GOOGLE_SHEETS_SECRET = "mi_secreto_demo"

        res_ok = await sheets_store.guardar_en_sheets({"nombre": "Camila", "alojamiento": "Cabaña"})
        assert res_ok == {"ok": True, "id": 7}
        assert len(captured_requests) == 2
        first_method, first_url, first_body = captured_requests[0]
        assert first_method == "POST" and first_url.endswith("/exec")
        parsed_body = json.loads(first_body.decode("utf-8"))
        assert parsed_body["secret"] == "mi_secreto_demo"
        assert parsed_body["solicitud"]["nombre"] == "Camila"
    finally:
        sheets_store.httpx.AsyncClient = original_client_cls
        config.GOOGLE_SHEETS_WEBHOOK_URL = original_url
        config.GOOGLE_SHEETS_SECRET = original_secret


async def ejecutar_pruebas_webhook() -> None:
    """Ejecuta pruebas integrales de /health, GET/POST /webhook y BackgroundTasks a Sheets."""
    state.reset_state()

    sent_wa: list[dict] = []
    sent_sheets: list[dict] = []
    original_enviar = whatsapp.enviar_a_meta
    original_sheets = sheets_store.guardar_en_sheets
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
    config.WHATSAPP_FLOW_ID = "1221925943827160"
    config.WHATSAPP_FLOW_MODE = "draft"
    config.FLOW_COOLDOWN_SEGUNDOS = 1800

    try:
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            # 1. GET /health, GET /, GET /formulario, GET /docs y CORS
            r_health = await c.get("/health", headers={"Origin": "https://ejemplo.cl"})
            assert r_health.status_code == 200 and r_health.json()["status"] == "ok"
            assert r_health.headers.get("access-control-allow-origin") == "*"

            r_root = await c.get("/")
            assert r_root.status_code == 200 and "Los Álamos del Huilo" in r_root.text

            r_form = await c.get("/formulario")
            assert r_form.status_code == 200 and "Consultar por WhatsApp" in r_form.text

            r_docs = await c.get("/docs")
            assert r_docs.status_code == 200

            r_openapi = await c.get("/openapi.json")
            assert r_openapi.status_code == 200 and "/webhook" in r_openapi.json()["paths"]

            # 2. Verificación GET /webhook (200 y 403)
            r = await c.get(
                "/webhook",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": config.VERIFY_TOKEN,
                    "hub.challenge": "reto_123",
                },
            )
            assert r.status_code == 200 and r.text == "reto_123"

            r = await c.get(
                "/webhook",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "token_invalido",
                    "hub.challenge": "reto_123",
                },
            )
            assert r.status_code == 403

            # 3. Notificaciones de estado (`statuses`) ignoradas rápido
            r = await c.post(
                "/webhook",
                json={"entry": [{"changes": [{"value": {"statuses": [{"id": "st1"}]}}]}]},
            )
            assert r.status_code == 200 and r.json() == {"status": "ok"}
            assert len(sent_wa) == 0

            # 4. Tipo no soportado (`audio`) ignorado rápido
            r = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m_audio", "from": "56911111111", "type": "audio"}),
            )
            assert r.status_code == 200 and r.json() == {"status": "ok"}
            assert len(sent_wa) == 0

            # 5. Caso 1A: mensaje normal dispara WhatsApp Flow en modo draft
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "hola, cuanto sale?"}}
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 1
            params = sent_wa[-1]["interactive"]["action"]["parameters"]
            assert params["flow_message_version"] == "3"
            assert params["flow_id"] == "1221925943827160"
            assert params["flow_cta"] == "Cotizar estadía" and len(params["flow_cta"]) <= 20
            assert params["flow_action"] == "navigate"
            assert params["flow_action_payload"] == {"screen": "COTIZACION"}
            assert params["mode"] == "draft"

            # 6. Idempotencia: reintento con mismo msg_id no reenvía
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "hola, cuanto sale?"}}
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 1

            # 7. Anti-flooding cooldown bloquea segundo mensaje normal
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {"id": "m2", "from": "56911111111", "type": "text", "text": {"body": "hay alguien?"}}
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 1

            # 8. Palabra explícita ("cotizar") salta cooldown y modo published omite "mode"
            config.WHATSAPP_FLOW_MODE = "published"
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {"id": "m3", "from": "56911111111", "type": "text", "text": {"body": "quiero cotizar"}}
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 2
            assert "mode" not in sent_wa[-1]["interactive"]["action"]["parameters"]

            # 9. Caso 1B: nfm_reply con YYYY-MM-DD + nombre + correo -> guarda en Sheets
            nfm1 = {
                "nombre": "Camila Rojas",
                "correo": "camila@ejemplo.cl",
                "alojamiento": "cabana",
                "check_in": "2027-01-15",
                "check_out": "2027-01-18",
                "adultos": "2",
                "ninos": "1",
                "notas": "con tinaja",
            }
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {
                        "id": "m4",
                        "from": "56911111111",
                        "type": "interactive",
                        "interactive": {"type": "nfm_reply", "nfm_reply": {"response_json": json.dumps(nfm1)}},
                    }
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 3
            assert sent_wa[-1]["type"] == "text"
            body1 = sent_wa[-1]["text"]["body"]
            assert "Camila Rojas" in body1 and "camila@ejemplo.cl" in body1 and "3 noches" in body1
            assert "CAB-1 - Cabaña Los Álamos 1" in body1 and "$" not in body1
            assert len(sent_sheets) == 1 and sent_sheets[-1]["nombre"] == "Camila Rojas"

            # 10. Caso 1B: nfm_reply con timestamps en milisegundos y correo vacío
            nfm2 = {
                "nombre": "Diego Silva",
                "correo": "",
                "alojamiento": "camping",
                "check_in": "1802217600000",  # 2027-02-10 UTC
                "check_out": 1802390400000,   # 2027-02-12 UTC
                "adultos": "4",
                "ninos": "0",
                "notas": "",
            }
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {
                        "id": "m5",
                        "from": "56922222222",
                        "type": "interactive",
                        "interactive": {"type": "nfm_reply", "nfm_reply": {"response_json": json.dumps(nfm2)}},
                    }
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 4
            assert len(sent_sheets) == 2 and sent_sheets[-1]["check_in"] == "2027-02-10"
            assert sent_sheets[-1]["check_out"] == "2027-02-12" and sent_sheets[-1]["noches"] == 2

            # 11. Caso 2: formulario en texto estructurado (detectado antes del Flow) -> guarda en Sheets
            txt1 = (
                "📋 Formulario enviado\n"
                "• Nombre: Ana Torres\n"
                "• Correo: ana@ejemplo.cl\n"
                "• Alojamiento: Hospedaje\n"
                "• Fechas: 2027-03-01 al 2027-03-04 (3 noches)\n"
                "• Adultos: 2 / Niños: 2\n"
                "• Notas: con mascota"
            )
            r = await c.post(
                "/webhook",
                json=_make_webhook({"id": "m6", "from": "56933333333", "type": "text", "text": {"body": txt1}}),
            )
            assert r.status_code == 200 and len(sent_wa) == 5
            assert sent_wa[-1]["type"] == "text"
            assert len(sent_sheets) == 3
            s3 = sent_sheets[-1]
            assert s3["origen"] == "texto_estructurado" and s3["nombre"] == "Ana Torres"
            assert s3["correo"] == "ana@ejemplo.cl" and s3["personas"] == 4 and s3["noches"] == 3

            # 12. Caso 2 sin disponibilidad de cabañas -> avisa que no hay cupo + sugiere alternativas
            txt_no_disp = (
                "📋 Formulario enviado\n"
                "• Nombre: Pedro Soto\n"
                "• Alojamiento: Cabaña\n"
                "• Fechas: 2027-04-10 al 2027-04-12 (2 noches)\n"
                "• Personas: 4"
            )
            r = await c.post(
                "/webhook",
                json=_make_webhook(
                    {"id": "m7", "from": "56944444444", "type": "text", "text": {"body": txt_no_disp}}
                ),
            )
            assert r.status_code == 200 and len(sent_wa) == 6
            body_no_disp = sent_wa[-1]["text"]["body"]
            assert "Pedro Soto" in body_no_disp
            assert "No hay Cabaña disponible" in body_no_disp
            assert "Hospedaje (2 disponibles)" in body_no_disp
            assert "$" not in body_no_disp
    finally:
        whatsapp.enviar_a_meta = original_enviar
        sheets_store.guardar_en_sheets = original_sheets
        config.WHATSAPP_FLOW_ID = original_flow_id
        config.WHATSAPP_FLOW_MODE = original_flow_mode
        config.FLOW_COOLDOWN_SEGUNDOS = original_cooldown
        state.reset_state()


if __name__ == "__main__":
    validar_flow_json()
    asyncio.run(ejecutar_pruebas_sheets_store())
    asyncio.run(ejecutar_pruebas_webhook())
    print("ALL 15 AUTOMATED TESTS PASSED!")
