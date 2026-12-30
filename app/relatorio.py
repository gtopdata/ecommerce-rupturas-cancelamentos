'''Monta os relatórios por loja (iFood + Site) a partir das bases brutas.'''
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from app.lojas import carregar_cds, carregar_gerentes, carregar_whatsapp, normalizar

COLUNAS = ["Data", "Loja", "Produto", "EAN", "Qtd Ruptura", "Canal", "Qtd Pedido", "Estoque Atual"]


def ler_base_ifood(caminho) -> pd.DataFrame:
    '''Lê a base bruta do iFood mantendo códigos como texto (não perder zeros).'''
    return pd.read_excel(
        caminho,
        dtype={"ean": str, "sku_original": str, "codigo_do_pedido_sm": str},
    )


def montar_ifood(base: pd.DataFrame, cds: pd.DataFrame) -> pd.DataFrame:
    '''Base bruta do iFood -> layout do relatório, com `codigo` da loja (None se sem de-para).

    A coluna EAN vem de `sku_original`: nos itens de balança/padaria o `ean` do iFood traz
    um código interno (SM...), enquanto o relatório usa o SKU.
    '''
    chave = base["loja"].map(normalizar)
    por_chave = cds.drop_duplicates("chave_ifood").set_index("chave_ifood")
    nome = chave.map(por_chave["nome_loja"])
    codigo = chave.map(por_chave["codigo"])
    saida = pd.DataFrame({
        "Data": pd.to_datetime(base["dt_pedido"]),
        "Loja": nome.fillna(base["loja"]),  # sem de-para: mantém o nome do iFood
        "Produto": base["produto"],
        "EAN": base["sku_original"].astype(str),
        "Qtd Ruptura": base["qtd_indisponivel"],
        "Canal": base["canal_de_vendas"],
        "Qtd Pedido": base["qtd"],
        "Estoque Atual": base["qtd_estoque_atual"],
    })
    saida["codigo"] = codigo
    saida["origem_loja"] = base["loja"]
    return saida


def ifood_vazio() -> pd.DataFrame:
    '''Tabela do iFood sem linhas (quando a base não chegou a tempo).'''
    return pd.DataFrame(columns=[*COLUNAS, "codigo", "origem_loja"])


def montar_site(vip: pd.DataFrame, cds: pd.DataFrame) -> pd.DataFrame:
    '''Extração da VIP Commerce -> layout do relatório. A loja vem do CD.

    Cada linha é um produto bloqueado, então Qtd Ruptura = 1. Não há Qtd Pedido no site.
    '''
    cd = vip["CD"].astype(str).str.replace("\xa0", " ").str.strip()
    por_cd = cds.dropna(subset=["cd"]).drop_duplicates("cd").set_index("cd")  # só lojas com site
    saida = pd.DataFrame({
        "Data": pd.to_datetime(vip["Data"]),
        "Loja": cd.map(por_cd["nome_loja"]),
        "Produto": vip["Descrição"],
        "EAN": vip["Cod. Barras"].astype(str),
        "Qtd Ruptura": 1,
        "Canal": "SITE",
        "Qtd Pedido": pd.NA,
        "Estoque Atual": vip["Estoque"],
    })
    saida["codigo"] = cd.map(por_cd["codigo"])
    saida["origem_loja"] = "CD " + cd
    saida["Loja"] = saida["Loja"].fillna(saida["origem_loja"])
    return saida


def _nome_arquivo(loja: str, dia: date) -> str:
    seguro = re.sub(r'[\\/:*?"<>|]', "-", loja)
    return f"{dia:%d.%m} - {seguro} - Ruptura iFood e Site.xlsx"


def _gravar_xlsx(caminho: Path, ifood: pd.DataFrame, site: pd.DataFrame) -> None:
    with pd.ExcelWriter(caminho, engine="openpyxl", datetime_format="DD/MM/YYYY HH:MM") as xl:
        for aba, df in (("iFood", ifood), ("Site", site)):
            df = df[COLUNAS].sort_values("Data").reset_index(drop=True)
            df.to_excel(xl, sheet_name=aba, index=False)
            planilha = xl.sheets[aba]
            planilha.freeze_panes = "A2"
            for coluna in planilha.columns:
                largura = max(len(str(c.value)) if c.value is not None else 0 for c in coluna)
                planilha.column_dimensions[coluna[0].column_letter].width = min(largura + 2, 60)
            for celula in planilha["A"][1:]:  # datas do iFood não têm hora
                if aba == "iFood":
                    celula.number_format = "DD/MM/YYYY"


def gerar_relatorios(
    ifood: pd.DataFrame, site: pd.DataFrame, destino: Path, dia: date
) -> dict:
    '''Gera um .xlsx (abas iFood e Site) por loja com alguma ruptura e devolve o manifesto.

    Loja sem nenhuma linha nos dois canais não gera arquivo. O manifesto lista os envios
    e as pendências (linhas sem de-para, loja sem e-mail de gerente).
    '''
    destino.mkdir(parents=True, exist_ok=True)
    emails_por_loja = carregar_gerentes().groupby("codigo")["email"].apply(list).to_dict()
    whatsapp_por_loja = carregar_whatsapp()
    nomes = carregar_cds().drop_duplicates("codigo").set_index("codigo")["nome_loja"].to_dict()

    envios, sem_destinatario, sem_email, sem_whatsapp = [], [], [], []
    codigos = sorted(set(ifood["codigo"].dropna()) | set(site["codigo"].dropna()))
    for codigo in codigos:
        do_ifood = ifood[ifood["codigo"] == codigo]
        do_site = site[site["codigo"] == codigo]
        loja = nomes[codigo]
        linhas = {"codigo": codigo, "loja": loja,
                  "linhas_ifood": len(do_ifood), "linhas_site": len(do_site)}
        emails = emails_por_loja.get(codigo, [])
        zap = whatsapp_por_loja.get(codigo, {"gerente": [], "ecommerce": [],
                                             "gerente_e_chefe_de_loja": False})
        # Sem nenhum contato não há para quem enviar: nem gera o arquivo.
        if not emails and not zap["gerente"] and not zap["ecommerce"]:
            sem_destinatario.append(linhas)
            continue
        if not emails:
            sem_email.append(linhas)
        if not zap["gerente"] and not zap["ecommerce"]:
            sem_whatsapp.append(linhas)
        papel_gerente = "chefe_de_loja" if zap["gerente_e_chefe_de_loja"] else "gerente"
        destinatarios = (
            [{"numero": n, "papel": papel_gerente} for n in zap["gerente"]]
            + [{"numero": n, "papel": "ecommerce"} for n in zap["ecommerce"]]
        )
        arquivo = destino / _nome_arquivo(loja, dia)
        _gravar_xlsx(arquivo, do_ifood, do_site)
        envios.append({**linhas, "arquivo": str(arquivo), "emails": emails,
                       "whatsapp": destinatarios})

    def _sem_loja(df: pd.DataFrame) -> list[dict]:
        sobra = df[df["codigo"].isna()]
        return (sobra.groupby("origem_loja").size().rename("linhas").reset_index()
                .rename(columns={"origem_loja": "origem"}).to_dict("records"))

    manifesto = {
        "data": dia.isoformat(),
        "envios": envios,
        "pendencias": {
            "ifood_sem_de_para": _sem_loja(ifood),
            "site_sem_de_para": _sem_loja(site),
            "loja_sem_email_gerente": sem_email,
            "loja_sem_whatsapp": sem_whatsapp,
            "loja_sem_nenhum_contato_arquivo_nao_gerado": sem_destinatario,
        },
    }
    (destino / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifesto
