'''Teste isolado: login + extração da VIP Commerce (sem iFood).

Modos:
  (padrão)       regra real de datas para hoje
  --paginacao    sem filtro de data (muitas páginas), limitado a --max-paginas
  --segunda      simula uma segunda-feira (sexta + sábado anteriores)
'''
import argparse
import time
from datetime import date, datetime, timedelta

from app import config
from app.login import criar_driver, login_vip_commerce
from app.vipcommerce import extrair_bloqueados


def _ultima_segunda() -> date:
    hoje = date.today()
    return hoje - timedelta(days=hoje.weekday())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paginacao", action="store_true")
    parser.add_argument("--segunda", action="store_true")
    parser.add_argument("--max-paginas", type=int, default=4)
    args = parser.parse_args()

    kwargs = {}
    if args.paginacao:
        kwargs = {"datas": [None], "max_paginas": args.max_paginas}
    elif args.segunda:
        kwargs = {"hoje": _ultima_segunda()}

    driver = criar_driver()
    try:
        login_vip_commerce(driver)
        print("Login OK. Extraindo bloqueados...")
        df = extrair_bloqueados(driver, **kwargs)
        print(df.head(5).to_string() if not df.empty else "Nenhuma linha retornada.")
        print(f"Total: {len(df)} linhas")
        if not df.empty:
            print("Datas distintas:", sorted(df["Data"].dt.date.unique()))
            destino = config.OUTPUT_DIR / f"teste_vip_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
            df.to_excel(destino, index=False)
            print(f"Salvo em {destino}")
        driver.save_screenshot(str(config.OUTPUT_DIR / "teste_vip_resultado.png"))
        time.sleep(10)  # tempo para conferir a tela
    except Exception as exc:  # noqa: BLE001
        print(f"[ERRO] {type(exc).__name__}: {exc}")
        print(f"URL atual: {driver.current_url}")
        base = config.OUTPUT_DIR / f"erro_vip_{datetime.now():%Y%m%d_%H%M%S}"
        driver.save_screenshot(f"{base}.png")
        base.with_suffix(".html").write_text(driver.page_source, encoding="utf-8")
        print(f"Screenshot e HTML salvos em {base}.png / .html")
        raise
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
