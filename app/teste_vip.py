'''Teste isolado: login + extração da VIP Commerce (sem iFood).'''
import time
from datetime import datetime

from app import config
from app.login import criar_driver, login_vip_commerce
from app.vipcommerce import extrair_bloqueados


def main() -> None:
    driver = criar_driver()
    try:
        login_vip_commerce(driver)
        print("Login OK. Extraindo bloqueados...")
        df = extrair_bloqueados(driver)
        print(df.head(10).to_string() if not df.empty else "Nenhuma linha retornada.")
        print(f"Total: {len(df)} linhas")
        driver.save_screenshot(str(config.OUTPUT_DIR / "teste_vip_resultado.png"))
        if not df.empty:
            destino = config.OUTPUT_DIR / f"teste_vip_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
            df.to_excel(destino, index=False)
            print(f"Salvo em {destino}")
        time.sleep(15)  # tempo para conferir a tela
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
