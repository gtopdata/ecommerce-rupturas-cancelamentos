'''De-para de lojas: CDs da VIP, nomes do iFood e contatos (e-mail/WhatsApp) de cada unidade.'''
import re
import unicodedata

import pandas as pd

from app import config


def _limpar(serie: pd.Series) -> pd.Series:
    '''Remove espaços comuns e não separáveis (\\xa0) que vêm nas planilhas.'''
    return serie.astype("string").str.replace("\xa0", " ", regex=False).str.strip()


def normalizar(texto: str) -> str:
    '''minúsculas, sem acento e sem espaços extras (para comparar nomes).'''
    sem_acento = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def carregar_cds() -> pd.DataFrame:
    '''cds.xlsx -> uma linha por (loja, CD, nome do iFood).

    Colunas: cd (vazio nas lojas só-iFood), codigo (3 dígitos), nome_loja e chave_ifood.
    A loja do iFood é reconhecida por "<Nome> - <Unidade>" ou pelo próprio texto da coluna
    Unidade (quando ela já traz o nome completo, ex.: "Preceiro Atacadista - Indaial").
    '''
    bruto = pd.read_excel(config.ARQUIVO_CDS, dtype=str).apply(_limpar)
    base = pd.DataFrame({
        "cd": bruto["CD"],
        "codigo": bruto["Codigo Unidade"].str.zfill(3),
        # nome que aparece no relatório: "<Nome> - <Unidade Resumo>"
        "nome_loja": bruto["Nome"] + " - " + bruto["Unidade Resumo"],
        "chaves": [
            [normalizar(f"{nome} - {unidade}"), normalizar(unidade)]
            for nome, unidade in zip(bruto["Nome"], bruto["Unidade"])
        ],
    })
    return base.explode("chaves").rename(columns={"chaves": "chave_ifood"}).reset_index(drop=True)


def _ler_parquet_emails() -> pd.DataFrame:
    '''Lê a dimensão de e-mails da fonte (rede); se estiver fora do ar, usa a cópia local.'''
    try:
        return pd.read_parquet(config.ARQUIVO_EMAILS)
    except OSError as exc:
        print(f"[aviso] não li {config.ARQUIVO_EMAILS} ({exc}); usando cópia local.")
        return pd.read_parquet(config.ARQUIVO_EMAILS_LOCAL)


def carregar_gerentes() -> pd.DataFrame:
    '''dim_email_relatorio.parquet -> codigo (3 dígitos) e e-mail do gerente.'''
    emails = _ler_parquet_emails()
    filtro = (
        emails["EMAIL"].str.upper().str.contains("GERENTE", na=False)
        & (emails["RELATORIO"] == config.RELATORIO_EMAIL)
    )
    gerentes = emails[filtro]
    return pd.DataFrame({
        "codigo": gerentes["FILTRO"].str.upper().str.removeprefix("F").str.zfill(3),
        "email": gerentes["EMAIL"].str.strip().str.lower(),
    }).drop_duplicates()


def _normalizar_telefone(numero: str) -> str:
    '''Só dígitos, com DDI 55 (formato aceito pela Evolution API).'''
    digitos = re.sub(r"\D", "", str(numero))
    return digitos if digitos.startswith("55") and len(digitos) >= 12 else "55" + digitos


def carregar_whatsapp() -> dict[str, dict]:
    '''Relatorio_Dispositivos -> por loja: números do gerente (ou chefe de loja) e do e-commerce.

    A loja vem do código no início de "Localidade". Papel pelo "Nome do Dispositivo":
    "Gerente..." (sem pegar "Subgerente"); se a loja não tiver, "Chefe de Loja...";
    e-commerce = nome com "ecommerce", "e-commerce" ou "ifood".
    '''
    dispositivos = pd.read_excel(config.arquivo_dispositivos(), dtype=str)
    codigo = dispositivos["Localidade"].str.extract(r"^\s*(\d{3})\s*-")[0]
    papel = (dispositivos["Nome do Dispositivo"].fillna("")
             .str.replace(r"^\s*\d+\s*-\s*", "", regex=True).str.strip().str.lower())
    numero = dispositivos["Licença"].dropna().map(_normalizar_telefone)
    tabela = pd.DataFrame({"codigo": codigo, "papel": papel, "numero": numero}).dropna(
        subset=["codigo", "numero"])

    contatos = {}
    for cod, grupo in tabela.groupby("codigo"):
        gerentes = grupo[grupo["papel"].str.match(r"gerente\b")]["numero"].unique().tolist()
        chefes = grupo[grupo["papel"].str.match(r"chefe de loja\b")]["numero"].unique().tolist()
        ecommerce = grupo[grupo["papel"].str.contains(r"e-?commerce|ifood", regex=True)][
            "numero"].unique().tolist()
        contatos[cod] = {
            "gerente": gerentes or chefes,
            "gerente_e_chefe_de_loja": not gerentes and bool(chefes),
            "ecommerce": ecommerce,
        }
    return contatos
