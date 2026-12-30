'''Avisa o n8n (webhook) sobre eventos da automação; o n8n decide como notificar.'''
from datetime import datetime

import requests

from app import config


def notificar(evento: str, portal: str, mensagem: str) -> None:
    '''Envia o evento ao n8n. Nunca derruba a automação se o aviso falhar.

    Eventos usados: "validacao_necessaria", "erro", "concluido".
    '''
    if not config.N8N_WEBHOOK_URL:
        print(f"[aviso sem webhook configurado] {evento} - {portal}: {mensagem}")
        return
    try:
        requests.post(
            config.N8N_WEBHOOK_URL,
            json={
                "evento": evento,
                "portal": portal,
                "mensagem": mensagem,
                "quando": datetime.now().isoformat(timespec="seconds"),
            },
            timeout=10,
        ).raise_for_status()
    except requests.RequestException as exc:
        print(f"[aviso] não consegui avisar o n8n: {exc}")
