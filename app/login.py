'''Login via Selenium nos portais VIP Commerce e iFood.'''
import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app import config
from app.email_codigo import buscar_codigo_ifood
from app.notificar import notificar

TIMEOUT = 30
ESPERA_HUMANO_MIN = 5
PERFIL_IFOOD =config.PROJECT_ROOT / "data" / "chrome_ifood"

# Seletores genéricos: ajuste conforme o HTML real de cada portal.
SELETORES_USUARIO = [
    (By.CSS_SELECTOR, "input[type='email']"),
    (By.CSS_SELECTOR, "input[name*='login' i], input[name*='user' i], input[name*='email' i]"),
    (By.CSS_SELECTOR, "input[id*='login' i], input[id*='user' i], input[id*='email' i]"),
    (By.CSS_SELECTOR, "input[type='text']"),
]
SELETORES_SENHA = [(By.CSS_SELECTOR, "input[type='password']")]
SELETORES_BOTAO = [
    (By.CSS_SELECTOR, "button[type='submit']"),
    (By.CSS_SELECTOR, "input[type='submit']"),
    (By.XPATH, "//button[contains(translate(., 'ENTRAR', 'entrar'), 'entrar')]"),
]
SELETORES_CONTINUAR = [
    (By.XPATH, "//button[contains(translate(., 'CONTINUAR', 'continuar'), 'continuar')]"),
    (By.CSS_SELECTOR, "button[type='submit']"),
]


class DesafioAntiRoboError(RuntimeError):
    '''O portal exibiu uma verificação anti-robô que exige uma pessoa.'''


def criar_driver(perfil: Path | None = None) -> WebDriver:
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    if config.HEADLESS:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")
        if sys.platform.startswith("linux"):  # necessário em container/root
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
    if perfil is not None:
        # Perfil fixo: guarda cookies/sessão entre execuções
        perfil.mkdir(parents=True, exist_ok=True)
        options.add_argument(f"--user-data-dir={perfil}")
    return webdriver.Chrome(options=options)  # Selenium Manager baixa o driver


def _tem_desafio(driver: WebDriver) -> bool:
    return "pressione e segure" in driver.page_source.lower()


def _aguardar_humano_se_desafio(driver: WebDriver, esperar_humano: bool) -> None:
    '''Se houver verificação anti-robô: falha (modo sem supervisão) ou espera uma pessoa.'''
    if not _tem_desafio(driver):
        return
    if not esperar_humano:
        raise DesafioAntiRoboError(
            "iFood pediu verificação anti-robô. Renove a sessão manualmente: "
            "rode `python -m app.login` com o navegador visível e resolva o desafio."
        )
    print(f">>> Resolva a verificação 'pressione e segure' no navegador "
          f"(espero até {ESPERA_HUMANO_MIN} min)...")
    _alertar()
    notificar(
        "validacao_necessaria", "iFood",
        f"O iFood pediu a verificação 'pressione e segure'. Valide no navegador do "
        f"PC onde o script está rodando. Aguardo até {ESPERA_HUMANO_MIN} min.",
    )
    try:
        WebDriverWait(driver, ESPERA_HUMANO_MIN * 60, poll_frequency=2).until(
            lambda d: not _tem_desafio(d)
        )
    except TimeoutException as exc:
        raise DesafioAntiRoboError(
            f"Ninguém validou o anti-robô do iFood em {ESPERA_HUMANO_MIN} min."
        ) from exc


def _alertar() -> None:
    '''Chama a atenção de quem está na máquina (beep no Windows, sino no terminal).'''
    try:
        import winsound  # só existe no Windows
        for _ in range(3):
            winsound.Beep(1000, 400)
    except ImportError:
        print("\a", end="")


def _achar(driver: WebDriver, seletores, clicavel=False):
    cond = EC.element_to_be_clickable if clicavel else EC.visibility_of_element_located
    for by, valor in seletores:
        try:
            return WebDriverWait(driver, 5).until(cond((by, valor)))
        except TimeoutException:
            continue
    raise TimeoutException(f"Nenhum seletor encontrado: {seletores}")


def _preencher_login(driver: WebDriver, url: str, usuario: str, senha: str) -> None:
    if not usuario or not senha:
        raise ValueError(f"Credenciais ausentes no .env para {url}")
    driver.get(url)
    WebDriverWait(driver, TIMEOUT).until(
        lambda d: d.find_elements(By.CSS_SELECTOR, "input")
    )
    campo_user = _achar(driver, SELETORES_USUARIO)
    campo_user.clear()
    campo_user.send_keys(usuario)

    campo_senha = _achar(driver, SELETORES_SENHA)
    campo_senha.clear()
    campo_senha.send_keys(senha)

    _achar(driver, SELETORES_BOTAO, clicavel=True).click()


def login_vip_commerce(driver: WebDriver) -> None:
    _preencher_login(
        driver,
        config.PORTAL_VIP_COMMERCE,
        config.LOGIN_VIP_COMMERCE,
        config.SENHA_VIP_COMMERCE,
    )
    # Sucesso = campo de senha sumiu da tela
    WebDriverWait(driver, TIMEOUT).until(
        EC.invisibility_of_element_located((By.CSS_SELECTOR, "input[type='password']"))
    )


def login_ifood(driver: WebDriver, esperar_humano: bool = False) -> None:
    if not config.LOGIN_IFOOD:
        raise ValueError("LOGIN_IFOOD ausente no .env")
    driver.get(config.PORTAL_IFOOD)
    _aguardar_humano_se_desafio(driver, esperar_humano)

    # Sessão do perfil ainda válida? Então não há campo de e-mail: já está logado.
    try:
        campo_email = _achar(driver, SELETORES_USUARIO)
    except TimeoutException:
        if "/chains" in driver.current_url and not _tem_desafio(driver):
            print("Sessão do iFood ainda válida, login pulado.")
            return
        raise

    # 1) e-mail + Continuar
    campo_email.clear()
    campo_email.send_keys(config.LOGIN_IFOOD)
    enviado_em = datetime.now(timezone.utc)
    _achar(driver, SELETORES_CONTINUAR, clicavel=True).click()
    _aguardar_humano_se_desafio(driver, esperar_humano)

    # 2) código enviado por e-mail (lido via Microsoft Graph)
    codigo = buscar_codigo_ifood(enviado_em)
    print(f"Código iFood recebido: {codigo}")

    # 3) digita o código (um campo único ou um campo por dígito)
    WebDriverWait(driver, TIMEOUT).until(
        lambda d: d.find_elements(By.CSS_SELECTOR, "input")
    )
    campos = [
        c for c in driver.find_elements(By.CSS_SELECTOR, "input")
        if c.is_displayed() and c.get_attribute("type") not in ("hidden", "checkbox")
    ]
    if len(campos) >= len(codigo):
        for campo, digito in zip(campos, codigo):
            campo.send_keys(digito)
    else:
        campos[0].send_keys(codigo)

    # Alguns formulários enviam sozinhos ao completar o código
    try:
        _achar(driver, SELETORES_CONTINUAR, clicavel=True).click()
    except TimeoutException:
        pass

    _aguardar_humano_se_desafio(driver, esperar_humano)
    WebDriverWait(driver, TIMEOUT).until(EC.url_contains("/chains"))


def main() -> None:
    global ESPERA_HUMANO_MIN  # noqa: PLW0603
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sem-humano", action="store_true",
        help="falha em vez de esperar alguém resolver o anti-robô",
    )
    parser.add_argument(
        "--espera-min", type=int, default=ESPERA_HUMANO_MIN,
        help="minutos que espera o analista validar o anti-robô (padrão: %(default)s)",
    )
    args = parser.parse_args()
    ESPERA_HUMANO_MIN = args.espera_min

    portais = (
        ("VIP Commerce", login_vip_commerce, None),
        ("iFood", lambda d: login_ifood(d, esperar_humano=not args.sem_humano), PERFIL_IFOOD),
    )
    drivers = {}
    for nome, fn, perfil in portais:
        driver = criar_driver(perfil)
        try:
            fn(driver)
            print(f"[OK] Login em {nome}: {driver.current_url}")
            drivers[nome] = driver
        except Exception as exc:  # noqa: BLE001
            print(f"[ERRO] Login em {nome}: {exc}")
            notificar("erro", nome, f"Falha no login: {exc}")
            driver.save_screenshot(str(config.OUTPUT_DIR / f"erro_login_{nome}.png"))
            driver.quit()

    if not args.sem_humano:
        try:
            input("Pressione ENTER para fechar os navegadores...")
        except EOFError:  # sem terminal interativo: mantém aberto 60 s para conferir
            time.sleep(60)
    for driver in drivers.values():
        driver.quit()


if __name__ == "__main__":
    main()
