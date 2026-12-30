'''imports'''
import os
from pathlib import Path

from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.parent

INPUT_DIR = PROJECT_ROOT / "data" / "input"

OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PORTAL_VIP_COMMERCE = "https://admin.redetoponline.com.br/"
PORTAL_IFOOD = "https://partners-auth.ifood.com.br/realms/partners/protocol/openid-connect/auth?client_id=partner-portal&redirect_uri=https%3A%2F%2Fportal.ifood.com.br%2Fpartners%2Fsso%2Fcallback&response_type=code&scope=openid+profile+email+merchants+profile_permissions&state=24049427218f4725935eaf6026e6492c&code_challenge=71Re4GicwXZjWM-p91tpiPK1Vj7g-Ywsilll2QIIXoo&code_challenge_method=S256"

load_dotenv(PROJECT_ROOT / ".env")

LOGIN_VIP_COMMERCE = os.getenv("LOGIN_VIP_COMMERCE")
SENHA_VIP_COMMERCE = os.getenv("SENHA_VIP_COMMERCE")
LOGIN_IFOOD = os.getenv("LOGIN_IFOOD")
SENHA_IFOOD = os.getenv("SENHA_IFOOD")

# Microsoft Graph (leitura do código de verificação do iFood)
MS_CLIENT_ID = os.getenv("MS_CLIENT_ID")
MS_TENANT_ID = os.getenv("MS_TENANT_ID", "organizations")

# n8n: webhook que recebe os avisos da automação e dispara os envios
N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL")  # avisos (validação, erro, resumo)
N8N_WEBHOOK_RELATORIOS_URL = os.getenv("N8N_WEBHOOK_RELATORIOS_URL")  # 1 chamada por loja, com o arquivo

# Navegador sem janela (servidor Linux): HEADLESS=1
HEADLESS = os.getenv("HEADLESS", "0") == "1"

# Arquivos de apoio e destino dos relatórios
ARQUIVO_CDS = INPUT_DIR / "cds.xlsx"
# Fonte oficial dos e-mails (no Linux: montar a pasta via CIFS e definir DIMENSAO_PUBLICA_DIR)
DIMENSAO_PUBLICA_DIR = Path(os.getenv("DIMENSAO_PUBLICA_DIR", r"\\bi\analytics\dimensao_publica"))
ARQUIVO_EMAILS = DIMENSAO_PUBLICA_DIR / "dim_email_relatorio.parquet"
ARQUIVO_EMAILS_LOCAL = INPUT_DIR / "dim_email_relatorio.parquet"  # cópia de contingência


def arquivo_dispositivos() -> Path:
    '''Relatório de dispositivos mais recente em data/input (o nome traz um número variável).'''
    achados = sorted(INPUT_DIR.glob("Relatorio_Dispositivos*.xlsx"), key=lambda p: p.stat().st_mtime)
    if not achados:
        raise FileNotFoundError(f"Relatorio_Dispositivos*.xlsx não encontrado em {INPUT_DIR}")
    return achados[-1]


RELATORIO_EMAIL = "ACOMPANHAMENTO MARGEM"  # filtra o parquet; só destinatários "GERENTE"
PASTA_BASE_IFOOD = Path(os.getenv("PASTA_BASE_IFOOD", r"X:\Central de Negocios\Marketing\ifood-script"))
RELATORIOS_DIR = OUTPUT_DIR / "relatorios"
