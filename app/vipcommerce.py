'''Extração dos produtos bloqueados (sem estoque disponível) da VIP Commerce.'''
import time
from datetime import date, timedelta
from io import StringIO

import pandas as pd
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

TIMEOUT = 20
COLUNA_CHAVE = "Cod. ERP"  # identifica a tabela certa na página
MAX_PAGINAS = 200


def datas_alvo(hoje: date) -> list[date]:
    '''Dia anterior; segunda: sexta e sábado (um dia por consulta); domingo: nada.'''
    if hoje.weekday() == 6:  # domingo
        return []
    if hoje.weekday() == 0:  # segunda
        return [hoje - timedelta(days=3), hoje - timedelta(days=2)]
    return [hoje - timedelta(days=1)]


def tabela_da_pagina(html: str) -> pd.DataFrame:
    '''Devolve a tabela de bloqueados (a que tem a coluna "Cod. ERP") ou vazio.'''
    try:
        tabelas = pd.read_html(  # códigos como texto, para não perder zeros à esquerda
            StringIO(html), flavor="lxml",
            converters={"Cod. ERP": str, "Cod. Barras": str},
        )
    except ValueError:  # nenhuma <table> na página
        return pd.DataFrame()
    for tabela in tabelas:
        if COLUNA_CHAVE in tabela.columns:
            tabela = tabela.drop(columns=["Ações"], errors="ignore")
            return tabela.dropna(how="all")
    return pd.DataFrame()


# --- navegação -------------------------------------------------------------

def _clicar_texto(driver: WebDriver, texto: str) -> None:
    xpath = (
        f"(//a|//button|//li|//span|//div|//label)"
        f"[normalize-space(text())='{texto}']"
    )
    WebDriverWait(driver, TIMEOUT).until(
        EC.element_to_be_clickable((By.XPATH, xpath))
    ).click()


def _abrir_filtros(driver: WebDriver) -> None:
    '''Garante que o painel de filtros está aberto (clica em "Exibir Filtros" se preciso).'''
    campo = driver.find_elements(By.ID, "ProdutoBloqueadoDataBloqueio")
    if campo and campo[0].is_displayed():
        return
    _clicar_texto(driver, "Exibir Filtros")
    WebDriverWait(driver, TIMEOUT).until(
        EC.visibility_of_element_located((By.ID, "ProdutoBloqueadoDataBloqueio"))
    )


def _marcar_estoque_sim(driver: WebDriver) -> None:
    '''Campo "Com Estoque Disponível" = "Sim".

    O portal usa Select2: o <select> real fica escondido, então o valor é definido
    por JavaScript e o evento "change" avisa o Select2 e o AngularJS.
    '''
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.ID, "ProdutoBloqueadoEstoqueDisponivel"))
    )
    driver.execute_script(
        '''
        var el = document.getElementById("ProdutoBloqueadoEstoqueDisponivel");
        el.value = "1";  // 1 = Sim
        if (window.jQuery) { window.jQuery(el).trigger("change"); }
        else { el.dispatchEvent(new Event("change", {bubbles: true})); }
        ''')
    valor = driver.find_element(By.ID, "ProdutoBloqueadoEstoqueDisponivel").get_attribute("value")
    escolhido = (driver.find_element(
        By.CSS_SELECTOR, "#s2id_ProdutoBloqueadoEstoqueDisponivel .select2-choice span"
    ).get_attribute("textContent") or "").strip()
    if valor != "1" or escolhido != "Sim":
        raise RuntimeError(
            f"Filtro de estoque não ficou em 'Sim' (valor={valor!r}, tela={escolhido!r})"
        )


def _preencher_data_bloqueio(driver: WebDriver, dia: date | None) -> None:
    campo = WebDriverWait(driver, TIMEOUT).until(
        EC.visibility_of_element_located((By.ID, "ProdutoBloqueadoDataBloqueio"))
    )
    campo.clear()
    if dia is None:  # sem filtro de data (usado em testes)
        return
    campo.send_keys(dia.strftime("%d/%m/%Y"))  # campo com máscara de data
    valor = campo.get_attribute("value")
    if valor != dia.strftime("%d/%m/%Y"):
        raise RuntimeError(f"Data não foi aceita pelo campo (ficou {valor!r})")


def _filtrar(driver: WebDriver) -> None:
    '''Clica no botão Filtrar (ícone sem texto) e espera a lista ou "Nenhum registro".'''
    botao = WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "button.botao_filtrar"))
    )
    driver.execute_script("arguments[0].click();", botao)
    _aguardar_requisicoes(driver)


def _aguardar_requisicoes(driver: WebDriver) -> None:
    '''Espera o AngularJS terminar as requisições pendentes (a lista é carregada por AJAX).'''
    time.sleep(1)  # dá tempo da requisição disparar
    WebDriverWait(driver, TIMEOUT).until(
        lambda d: d.execute_script(
            '''
            var raiz = document.querySelector("[ng-app]");
            if (!raiz || !window.angular) { return true; }
            var http = window.angular.element(raiz).injector().get("$http");
            return http.pendingRequests.length === 0;
            '''
        )
    )
    time.sleep(0.5)  # renderização da tabela após a resposta


def _proxima_pagina(driver: WebDriver) -> bool:
    '''Clica em "próxima" se existir e estiver ativa; False quando acabaram as páginas.'''
    candidatos = driver.find_elements(
        By.XPATH,
        "//a[@rel='next'] | //*[@aria-label='Next' or @aria-label='Próxima' or "
        "@aria-label='Próximo'] | //li[contains(@class,'next')]/a | "
        "//*[normalize-space(text())='Próxima' or normalize-space(text())='›' "
        "or normalize-space(text())='»']",
    )
    for botao in candidatos:
        classes = (botao.get_attribute("class") or "") + (
            botao.find_element(By.XPATH, "..").get_attribute("class") or ""
        )
        if "disabled" not in classes.lower():
            # a barra fixa do rodapé cobre o link: rola e clica por JavaScript
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();",
                botao,
            )
            return True
    return False


def _chave_primeira_linha(driver: WebDriver):
    pagina = tabela_da_pagina(driver.page_source)
    return None if pagina.empty else tuple(pagina.iloc[0])


def _coletar_paginas(driver: WebDriver, max_paginas: int = MAX_PAGINAS) -> pd.DataFrame:
    partes, ultima_chave = [], None
    for numero in range(1, max_paginas + 1):
        pagina = tabela_da_pagina(driver.page_source)
        chave = None if pagina.empty else tuple(pagina.iloc[0])
        if pagina.empty or chave == ultima_chave:  # sem dados ou página não mudou
            break
        partes.append(pagina)
        print(f"  página {numero}: {len(pagina)} linhas")
        ultima_chave = chave
        if numero == max_paginas or not _proxima_pagina(driver):
            break
        _aguardar_requisicoes(driver)
        try:
            WebDriverWait(driver, 10).until(
                lambda d: _chave_primeira_linha(d) not in (None, chave)
            )
        except TimeoutException:
            break
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def extrair_bloqueados(
    driver: WebDriver,
    hoje: date | None = None,
    datas: list[date | None] | None = None,
    max_paginas: int = MAX_PAGINAS,
) -> pd.DataFrame:
    '''Navega até Produtos > Bloqueados, filtra e junta todas as páginas e dias.

    `datas` (só para testes) substitui a regra de dias; `None` na lista = sem filtro de data.
    '''
    hoje = hoje or date.today()
    if datas is None:
        datas = datas_alvo(hoje)
    if not datas:
        print("Domingo: sem extração na VIP Commerce.")
        return pd.DataFrame()
    _clicar_texto(driver, "Produtos")
    _clicar_texto(driver, "Bloqueados")

    resultados = []
    for dia in datas:
        # a cada consulta a página recarrega e o painel de filtros fecha
        _abrir_filtros(driver)
        _marcar_estoque_sim(driver)
        _preencher_data_bloqueio(driver, dia)
        _filtrar(driver)
        df = _coletar_paginas(driver, max_paginas)
        rotulo = f"{dia:%d/%m/%Y}" if dia else "sem filtro de data"
        print(f"VIP Commerce {rotulo}: {len(df)} linhas")
        resultados.append(df)

    resultado = pd.concat(resultados, ignore_index=True) if resultados else pd.DataFrame()
    if not resultado.empty:
        resultado["Data"] = pd.to_datetime(resultado["Data"], errors="coerce")
    return resultado
