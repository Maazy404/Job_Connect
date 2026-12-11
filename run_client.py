import flet as ft

from app.main import main


if __name__ == "__main__":
    ft.run(main, host="127.0.0.1", port=8550, view=ft.AppView.WEB_BROWSER,
           assets_dir="app/assets")
