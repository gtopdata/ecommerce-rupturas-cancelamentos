'''Rotina diária: extrai a VIP, espera a base do iFood e envia os relatórios por loja.

Agendar para 07:30 (dias úteis). Fluxo:
  1. extrai os bloqueados da VIP Commerce (site);
  2. a cada 15 min, até 10:00, procura na pasta o arquivo do iFood mais recente de hoje;
  3. achou: gera e envia na hora. Não achou até 10:00: envia só com os dados do Site.
'''
import argparse
import time
from datetime import date, datetime, time as hora, timedelta
from pathlib import Path

import pandas as pd

from app import config
from app.envio import enviar_relatorios
from app.lojas import carregar_cds
from app.notificar import notificar
from app.relatorio import (
    gerar_relatorios, ifood_vazio, ler_base_ifood, montar_ifood, montar_site,
)


def _hora(texto: str) -> hora:
    return datetime.strptime(texto, "%H:%M").time()


def encontrar_base_ifood(pasta: Path, hoje: date) -> Path | None:
    '''Arquivo .xlsx mais recente da pasta, desde que modificado hoje e já estável.'''
    candidatos = [
        p for p in pasta.glob("*.xlsx")
        if p.is_file() and not p.name.startswith("~$")
        and datetime.fromtimestamp(p.stat().st_mtime).date() == hoje
    ]
    if not candidatos:
        return None
    mais_recente = max(candidatos, key=lambda p: p.stat().st_mtime)
    tamanho = mais_recente.stat().st_size
    time.sleep(3)  # ainda sendo copiado/salvo? então tenta no próximo ciclo
    return mais_recente if mais_recente.stat().st_size == tamanho else None


def extrair_site(hoje: date, arquivo_teste: Path | None) -> pd.DataFrame:
    '''Extração da VIP (navegador). `arquivo_teste` só serve para desenvolvimento.'''
    if arquivo_teste:
        return pd.read_excel(arquivo_teste, dtype={"Cod. ERP": str, "Cod. Barras": str, "CD": str})
    from app.login import criar_driver, login_vip_commerce  # noqa: PLC0415
    from app.vipcommerce import extrair_bloqueados  # noqa: PLC0415

    driver = criar_driver()
    try:
        login_vip_commerce(driver)
        return extrair_bloqueados(driver, hoje)
    finally:
        driver.quit()


def aguardar_base_ifood(pasta: Path, hoje: date, fim: hora, intervalo_min: float) -> Path | None:
    prazo = datetime.combine(hoje, fim)
    while True:
        try:
            arquivo = encontrar_base_ifood(pasta, hoje)
        except OSError as exc:  # pasta de rede indisponível: tenta de novo no próximo ciclo
            print(f"[aviso] não consegui acessar {pasta}: {exc}")
            arquivo = None
        if arquivo:
            return arquivo
        agora = datetime.now()
        if agora >= prazo:
            return None
        espera = min(intervalo_min * 60, (prazo - agora).total_seconds())
        print(f"{agora:%H:%M:%S} base do iFood ainda não chegou; nova tentativa em "
              f"{espera / 60:.1f} min (limite {fim:%H:%M}).")
        time.sleep(espera)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inicio", default="07:30", help="hora de começar (HH:MM)")
    parser.add_argument("--fim", default="10:00", help="limite para esperar o iFood (HH:MM)")
    parser.add_argument("--intervalo-min", type=float, default=15)
    parser.add_argument("--site-arquivo", type=Path, help="(testes) usa esta extração da VIP")
    parser.add_argument("--forcar", action="store_true", help="ignora o aviso de já executado hoje")
    args = parser.parse_args()

    hoje = date.today()
    if hoje.weekday() == 6:
        print("Domingo: sem rotina.")
        return
    destino = config.RELATORIOS_DIR / f"{hoje:%Y-%m-%d}"
    if (destino / "concluido").exists() and not args.forcar:
        print(f"Rotina de {hoje:%d/%m/%Y} já concluída. Use --forcar para repetir.")
        return

    inicio = datetime.combine(hoje, _hora(args.inicio))
    if datetime.now() < inicio:
        print(f"Aguardando até {inicio:%H:%M}...")
        time.sleep((inicio - datetime.now()).total_seconds())

    cds = carregar_cds()
    try:
        site = montar_site(extrair_site(hoje, args.site_arquivo), cds)
    except Exception as exc:  # noqa: BLE001
        notificar("erro", "VIP Commerce", f"Extração do Site falhou: {exc}")
        site = montar_site(pd.DataFrame(columns=[
            "Cod. ERP", "Cod. Barras", "Descrição", "CD", "Estoque", "Usuário", "Motivo", "Data"
        ]), cds)
    print(f"Site: {len(site)} linhas.")

    base = aguardar_base_ifood(config.PASTA_BASE_IFOOD, hoje, _hora(args.fim), args.intervalo_min)
    if base:
        print(f"Base do iFood: {base.name}")
        ifood = montar_ifood(ler_base_ifood(base), cds)
    else:
        notificar("erro", "iFood", f"Base do iFood não chegou até {args.fim}; enviando só o Site.")
        ifood = ifood_vazio()

    manifesto = gerar_relatorios(ifood, site, destino, hoje)
    resultado = enviar_relatorios(manifesto, destino, hoje, com_ifood=base is not None)
    pendencias = {k: v for k, v in manifesto["pendencias"].items() if v}
    notificar(
        "resumo", "Relatórios",
        f"{len(resultado['enviados'])} loja(s) enviada(s), {len(resultado['falhas'])} falha(s). "
        f"iFood: {base.name if base else 'não chegou (só Site)'}.",
        {"enviados": resultado["enviados"], "falhas": resultado["falhas"], "pendencias": pendencias},
    )
    if not resultado["falhas"]:
        (destino / "concluido").write_text(datetime.now().isoformat(), encoding="utf-8")


if __name__ == "__main__":
    main()
