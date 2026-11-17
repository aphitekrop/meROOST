"""Проверка локальной копии без изменения файлов, базы и процессов."""
import json
from pathlib import Path
from urllib.request import urlopen

BUILD = "roost-2026-11-17.2"
ROOT = Path(__file__).resolve().parent


def main():
    print(f"Папка проверки: {ROOT}\nОжидаемая сборка: {BUILD}\n")
    for name in ("frontend/src/components/RegistrationRules.jsx", "frontend/src/pages/TermsPage.jsx",
                 "frontend/src/pages/LegalContactPage.jsx", "backend/app/routers/files.py"):
        print(f"{'OK' if (ROOT / name).is_file() else 'НЕТ ФАЙЛА'}: {name}")
    for base in ("http://127.0.0.1:8000", "http://127.0.0.1:5173/api"):
        try:
            with urlopen(base + "/health", timeout=4) as response:
                health = json.load(response)
            print(f"\n{base}/health: {json.dumps(health, ensure_ascii=False)}")
            if health.get("build") != BUILD:
                print("ДРУГОЙ BACKEND: остановите старое окно и запустите backend из папки выше.")
        except Exception as exc:
            print(f"\nНет ответа от {base}/health: {exc}")
    try:
        with urlopen("http://127.0.0.1:5173/src/build.js", timeout=4) as response:
            source = response.read().decode()
        print("\nFRONTEND: " + ("новая сборка" if BUILD in source else "другая сборка или не Vite"))
    except Exception as exc:
        print(f"\nНе удалось проверить frontend: {exc}")
    print("\nОткройте http://127.0.0.1:5173/diagnostics в приватном окне браузера.")
    print("Эта проверка не удаляет файлы, не меняет базу и не останавливает процессы.")


if __name__ == "__main__":
    main()
