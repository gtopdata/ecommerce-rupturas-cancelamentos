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
# n8n: webhook que recebe os avisos da automação (e dispara o WhatsApp)
N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL")

MS_CLIENT_ID = os.getenv("MS_CLIENT_ID")
MS_TENANT_ID = os.getenv("MS_TENANT_ID", "organizations")
