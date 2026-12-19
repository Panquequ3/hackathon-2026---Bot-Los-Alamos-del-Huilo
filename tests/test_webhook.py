"""Pruebas automatizadas end-to-end para el webhook y módulos de `backend/bot`.

Ejecución:
    .venv/bin/python tests/test_webhook.py
"""

import asyncio
import io
import json
from pathlib import Path
import sys
import tempfile

import httpx
from openpyxl import Workbook, load_workbook

# Permite ejecutar el script directamente desde la raíz del proyecto
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.bot import config, excel_store, state, whatsapp  # noqa: E402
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


async def ejecutar_pruebas_webhook() -> None:
    """Ejecuta pruebas integrales de GET/POST /webhook, Excel y /export/excel."""
    state.reset_state()

    sent: list[dict] = []
    original_enviar = whatsapp.enviar_a_meta
    original_excel = config.EXCEL_PATH
    original_flow_id = config.WHATSAPP_FLOW_ID
    original_flow_mode = config.WHATSAPP_FLOW_MODE
    original_cooldown = config.FLOW_COOLDOWN_SEGUNDOS

    async def fake_enviar_a_meta(payload: dict) -> bool:
        sent.append(payload)
        return True

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_xlsx = Path(tmpdir) / "test_solicitudes.xlsx"
        whatsapp.enviar_a_meta = fake_enviar_a_meta
        config.EXCEL_PATH = tmp_xlsx
        config.WHATSAPP_FLOW_ID = "1221925943827160"
        config.WHATSAPP_FLOW_MODE = "draft"
        config.FLOW_COOLDOWN_SEGUNDOS = 1800

        try:
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                # 1. Verificación GET /webhook (200 y 403)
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

                # 2. Notificaciones de estado (`statuses`) ignoradas rápido
                r = await c.post(
                    "/webhook",
                    json={"entry": [{"changes": [{"value": {"statuses": [{"id": "st1"}]}}]}]},
                )
                assert r.status_code == 200 and r.json() == {"status": "ok"}
                assert len(sent) == 0

                # 3. Tipo no soportado (`audio`) ignorado rápido
                r = await c.post(
                    "/webhook",
                    json=_make_webhook({"id": "m_audio", "from": "56911111111", "type": "audio"}),
                )
                assert r.status_code == 200 and r.json() == {"status": "ok"}
                assert len(sent) == 0

                # 4. Caso 1A: mensaje normal dispara WhatsApp Flow en modo draft
                r = await c.post(
                    "/webhook",
                    json=_make_webhook(
                        {"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "hola, cuanto sale?"}}
                    ),
                )
                assert r.status_code == 200 and len(sent) == 1
                params = sent[-1]["interactive"]["action"]["parameters"]
                assert params["flow_message_version"] == "3"
                assert params["flow_id"] == "1221925943827160"
                assert params["flow_cta"] == "Cotizar estadía" and len(params["flow_cta"]) <= 20
                assert params["flow_action"] == "navigate"
                assert params["flow_action_payload"] == {"screen": "COTIZACION"}
                assert params["mode"] == "draft"

                # 5. Idempotencia: reintento con mismo msg_id no reenvía
                r = await c.post(
                    "/webhook",
                    json=_make_webhook(
                        {"id": "m1", "from": "56911111111", "type": "text", "text": {"body": "hola, cuanto sale?"}}
                    ),
                )
                assert r.status_code == 200 and len(sent) == 1

                # 6. Anti-flooding cooldown bloquea segundo mensaje normal
                r = await c.post(
                    "/webhook",
                    json=_make_webhook(
                        {"id": "m2", "from": "56911111111", "type": "text", "text": {"body": "hay alguien?"}}
                    ),
                )
                assert r.status_code == 200 and len(sent) == 1

                # 7. Palabra explícita ("cotizar") salta cooldown y modo published omite "mode"
                config.WHATSAPP_FLOW_MODE = "published"
                r = await c.post(
                    "/webhook",
                    json=_make_webhook(
                        {"id": "m3", "from": "56911111111", "type": "text", "text": {"body": "quiero cotizar"}}
                    ),
                )
                assert r.status_code == 200 and len(sent) == 2
                assert "mode" not in sent[-1]["interactive"]["action"]["parameters"]

                # 8. Caso 1B: nfm_reply con YYYY-MM-DD + nombre + correo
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
                assert r.status_code == 200 and len(sent) == 3
                assert sent[-1]["type"] == "text"
                body1 = sent[-1]["text"]["body"]
                assert "Camila Rojas" in body1 and "camila@ejemplo.cl" in body1 and "3 noches" in body1

                # 9. Caso 1B: nfm_reply con timestamps en milisegundos y correo vacío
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
                assert r.status_code == 200 and len(sent) == 4
                s2 = state.solicitudes_recibidas[-1]
                assert s2["nombre"] == "Diego Silva" and s2["correo"] is None
                assert s2["check_in"] == "2027-02-10" and s2["check_out"] == "2027-02-12" and s2["noches"] == 2

                # 10. Caso 2: formulario en texto estructurado (detectado antes del Flow)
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
                assert r.status_code == 200 and len(sent) == 5
                assert sent[-1]["type"] == "text"
                s3 = state.solicitudes_recibidas[-1]
                assert s3["origen"] == "texto_estructurado" and s3["nombre"] == "Ana Torres"
                assert s3["correo"] == "ana@ejemplo.cl" and s3["personas"] == 4 and s3["noches"] == 3

                # 11. Descarga GET /export/excel y verificación de filas
                r_xlsx = await c.get("/export/excel")
                assert r_xlsx.status_code == 200
                assert "spreadsheetml" in r_xlsx.headers["content-type"]
                wb = load_workbook(io.BytesIO(r_xlsx.content))
                ws = wb["Solicitudes"]
                assert ws.max_row == 4  # encabezado + 3 solicitudes
                assert ws.cell(2, 5).value == "Camila Rojas"
                assert ws.cell(3, 5).value == "Diego Silva"
                assert ws.cell(4, 5).value == "Ana Torres"

            # 12. Migración automática de un Excel con esquema antiguo (sin Nombre ni Correo)
            legacy_xlsx = Path(tmpdir) / "legacy.xlsx"
            wb_old = Workbook()
            ws_old = wb_old.active
            ws_old.title = "Solicitudes"
            ws_old.append(["ID", "Teléfono", "Alojamiento"])
            ws_old.append([1, "56900000000", "Cabaña"])
            wb_old.save(legacy_xlsx)

            nuevo_id = excel_store.guardar_en_excel(
                {"origen": "texto_estructurado", "telefono": "56944444444", "nombre": "Luis", "alojamiento": "Camping"},
                ruta=legacy_xlsx,
            )
            assert nuevo_id == 2
            wb_mig = load_workbook(legacy_xlsx)
            ws_mig = wb_mig["Solicitudes"]
            assert [ws_mig.cell(1, i).value for i in range(1, 7)] == [
                "ID", "Fecha recepción", "Origen", "Teléfono", "Nombre", "Correo"
            ]
            assert ws_mig.cell(2, 7).value == "Cabaña"
            assert ws_mig.cell(3, 5).value == "Luis"
        finally:
            whatsapp.enviar_a_meta = original_enviar
            config.EXCEL_PATH = original_excel
            config.WHATSAPP_FLOW_ID = original_flow_id
            config.WHATSAPP_FLOW_MODE = original_flow_mode
            config.FLOW_COOLDOWN_SEGUNDOS = original_cooldown
            state.reset_state()


if __name__ == "__main__":
    validar_flow_json()
    asyncio.run(ejecutar_pruebas_webhook())
    print("ALL 12 AUTOMATED TESTS PASSED!")
