'''Entrega dos relatórios ao n8n (uma chamada por loja, com o arquivo anexo).

O n8n recebe o arquivo + a lista de destinatários e faz os envios (WhatsApp/e-mail),
com pausa entre as mensagens. Aqui só garantimos que cada loja é entregue uma vez.
'''
import json
from datetime import date
from pathlib import Path

import requests

from app import config

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _mensagem(loja: str, dia: date, com_ifood: bool) -> str:
    aviso = "" if com_ifood else "\n⚠️ A base do iFood não chegou a tempo; este relatório traz só o Site."
    return (f"Bom dia! Segue o relatório de rupturas da loja {loja} ({dia:%d/%m/%Y}), "
            f"com as abas iFood e Site.{aviso}")


def _ler_estado(destino: Path) -> set[str]:
    estado = destino / "enviados.json"
    return set(json.loads(estado.read_text(encoding="utf-8"))) if estado.exists() else set()


def enviar_relatorios(manifesto: dict, destino: Path, dia: date, com_ifood: bool) -> dict:
    '''Envia cada loja que ainda não foi entregue. Devolve {"enviados": [...], "falhas": [...]}.'''
    ja_enviados = _ler_estado(destino)
    enviados, falhas = [], []
    for envio in manifesto["envios"]:
        if envio["codigo"] in ja_enviados:
            continue
        if not config.N8N_WEBHOOK_RELATORIOS_URL:
            print(f"[sem webhook] {envio['loja']}: {Path(envio['arquivo']).name}")
            continue
        try:
            with open(envio["arquivo"], "rb") as arquivo:
                requests.post(
                    config.N8N_WEBHOOK_RELATORIOS_URL,
                    data={
                        "codigo": envio["codigo"],
                        "loja": envio["loja"],
                        "data": dia.isoformat(),
                        "mensagem": _mensagem(envio["loja"], dia, com_ifood),
                        "whatsapp": json.dumps(envio["whatsapp"]),
                        "emails": json.dumps(envio["emails"]),
                    },
                    files={"arquivo": (Path(envio["arquivo"]).name, arquivo, XLSX)},
                    timeout=60,
                ).raise_for_status()
            enviados.append(envio["codigo"])
            ja_enviados.add(envio["codigo"])
        except (requests.RequestException, OSError) as exc:
            falhas.append({"codigo": envio["codigo"], "loja": envio["loja"], "erro": str(exc)})
        (destino / "enviados.json").write_text(json.dumps(sorted(ja_enviados)), encoding="utf-8")
    return {"enviados": enviados, "falhas": falhas}
