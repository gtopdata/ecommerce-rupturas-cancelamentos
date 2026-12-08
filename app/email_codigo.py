'''Lê o código de verificação do iFood na caixa do Outlook/Office 365 via Microsoft Graph.

Usa o fluxo "device code" (delegado, permissão Mail.Read). Na 1ª execução mostra um
código para você autorizar em https://microsoft.com/devicelogin; depois o token fica
em cache (data/.msal_cache.json) e é renovado sozinho, inclusive no servidor Linux.
'''
import re
import time
from datetime import datetime, timedelta, timezone

import msal
import requests

from app import config

ESCOPOS = ["Mail.Read"]
GRAPH_MENSAGENS = "https://graph.microsoft.com/v1.0/me/messages"
CACHE_PATH = config.PROJECT_ROOT / "data" / ".msal_cache.json"


def _token() -> str:
    cache = msal.SerializableTokenCache()
    if CACHE_PATH.exists():
        cache.deserialize(CACHE_PATH.read_text(encoding="utf-8"))

    app = msal.PublicClientApplication(
        config.MS_CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{config.MS_TENANT_ID}",
        token_cache=cache,
    )
    resultado = None
    contas = app.get_accounts()
    if contas:
        resultado = app.acquire_token_silent(ESCOPOS, account=contas[0])
    if not resultado:
        fluxo = app.initiate_device_flow(scopes=ESCOPOS)
        if "user_code" not in fluxo:
            raise RuntimeError(f"Falha no device flow: {fluxo}")
        print(fluxo["message"])
        resultado = app.acquire_token_by_device_flow(fluxo)

    if cache.has_state_changed:
        CACHE_PATH.write_text(cache.serialize(), encoding="utf-8")
    if "access_token" not in resultado:
        raise RuntimeError(f"Falha ao obter token: {resultado.get('error_description')}")
    return resultado["access_token"]


def buscar_codigo_ifood(desde: datetime, timeout: int = 120, intervalo: int = 5) -> str:
    '''Espera chegar um e-mail do iFood recebido depois de `desde` e devolve o código.'''
    headers = {"Authorization": f"Bearer {_token()}"}
    desde_utc = desde.astimezone(timezone.utc) - timedelta(seconds=10)
    filtro = f"receivedDateTime ge {desde_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    params = {
        "$filter": filtro,
        "$orderby": "receivedDateTime desc",
        "$top": 10,
        "$select": "subject,from,receivedDateTime,bodyPreview",
    }

    limite = time.time() + timeout
    while time.time() < limite:
        resp = requests.get(GRAPH_MENSAGENS, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        for msg in resp.json().get("value", []):
            remetente = msg["from"]["emailAddress"]["address"].lower()
            if "ifood" not in remetente:
                continue
            texto = f"{msg['subject']} {msg['bodyPreview']}"
            achado = re.search(r"\b(\d{4,6})\b", texto)
            if achado:
                return achado.group(1)
        time.sleep(intervalo)
    raise TimeoutError("E-mail com código do iFood não chegou a tempo.")
