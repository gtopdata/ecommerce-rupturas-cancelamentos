'''Login via Selenium nos portais VIP Commerce e iFood.'''
from datetime import datetime, timezone

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app import config
from app.email_codigo import buscar_codigo_ifood

TIMEOUT = 30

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


def criar_driver() -> WebDriver:
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    return webdriver.Chrome(options=options)  # Selenium Manager baixa o driver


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


def login_ifood(driver: WebDriver) -> None:
    if not config.LOGIN_IFOOD:
        raise ValueError("LOGIN_IFOOD ausente no .env")
    driver.get(config.PORTAL_IFOOD)

    # 1) e-mail + Continuar
    campo_email = _achar(driver, SELETORES_USUARIO)
    campo_email.clear()
    campo_email.send_keys(config.LOGIN_IFOOD)
    enviado_em = datetime.now(timezone.utc)
    _achar(driver, SELETORES_CONTINUAR, clicavel=True).click()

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

    WebDriverWait(driver, TIMEOUT).until(EC.url_contains("/chains"))


def main() -> None:
    drivers = {}
    for nome, fn in (("VIP Commerce", login_vip_commerce), ("iFood", login_ifood)):
        driver = criar_driver()
        try:
            fn(driver)
            print(f"[OK] Login em {nome}: {driver.current_url}")
            drivers[nome] = driver
        except Exception as exc:  # noqa: BLE001
            print(f"[ERRO] Login em {nome}: {exc}")
            driver.save_screenshot(str(config.OUTPUT_DIR / f"erro_login_{nome}.png"))
            driver.quit()

    input("Pressione ENTER para fechar os navegadores...")
    for driver in drivers.values():
        driver.quit()


if __name__ == "__main__":
    main()
