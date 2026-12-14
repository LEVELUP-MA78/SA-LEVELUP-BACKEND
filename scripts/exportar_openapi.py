"""Gera docs/openapi.json a partir da aplicação (app.openapi()). Sem dependência nova.

Uso (na raiz do repositório):
    python scripts/exportar_openapi.py              # (re)gera o arquivo
    python scripts/exportar_openapi.py --verificar  # só confere; sai com 1 se estiver desatualizado

Não conecta ao banco nem precisa do .env: a especificação sai só do código."""

import json
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "docs" / "openapi.json"


def gerar() -> str:
    sys.path.insert(0, str(RAIZ))
    from app.main import app

    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str]) -> int:
    conteudo = gerar()
    if "--verificar" in argv:
        atual = DESTINO.read_text(encoding="utf-8") if DESTINO.exists() else ""
        if json.loads(atual or "null") != json.loads(conteudo):
            print(f"{DESTINO.relative_to(RAIZ)} está desatualizado: rode python scripts/exportar_openapi.py")
            return 1
        print(f"{DESTINO.relative_to(RAIZ)} está em dia.")
        return 0
    DESTINO.write_text(conteudo, encoding="utf-8", newline="\n")
    print(f"Gerado {DESTINO.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
