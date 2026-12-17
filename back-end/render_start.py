"""Inicia a web e a fila no mesmo serviço gratuito do Render."""

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from threading import Event

PASTA = Path(__file__).resolve().parent


def ambiente(variaveis):
    host = variaveis.get("RENDER_EXTERNAL_HOSTNAME", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.onrender\.com", host):
        raise SystemExit("Endereço do serviço Render ausente ou inválido.")
    for nome in ("DJANGO_SECRET_KEY", "VIZALIS_FIELD_KEY", "DATABASE_URL"):
        if not variaveis.get(nome):
            raise SystemExit(f"Configure {nome} no Render.")
    return {
        **variaveis,
        "DJANGO_SETTINGS_MODULE": "config.settings.production",
        "DJANGO_ALLOWED_HOSTS": host,
        "VIZALIS_PUBLIC_URL": f"https://{host}",
        "DJANGO_CSRF_TRUSTED_ORIGINS": f"https://{host}",
        # No Render o tráfego público passa pelo proxy TLS da plataforma.
        # O Waitress aceita dele apenas o protocolo, sem confiar no IP encaminhado.
        "WEB_TRUSTED_PROXY": "*",
        "WEB_THREADS": "2",
        "DB_CONN_MAX_AGE": "60",
    }


def executar():
    env = ambiente(os.environ)
    parar = Event()
    signal.signal(signal.SIGTERM, lambda *_: parar.set())
    signal.signal(signal.SIGINT, lambda *_: parar.set())
    # As migrações são feitas antes da publicação com outra conta, fora do Render.
    # Não entregar a aplicação com esquemas incompatíveis.
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--check", "--noinput"],
        cwd=PASTA,
        env=env,
        check=True,
    )
    filhos = []
    try:
        for comando in (["manage.py", "worker", "--skip-checks"], ["servidor.py"]):
            if parar.is_set():
                return
            filhos.append(subprocess.Popen([sys.executable, *comando], cwd=PASTA, env=env))
        # Se o worker cair, o Render deve reiniciar a instância inteira.
        while not parar.wait(1):
            if any(p.poll() is not None for p in filhos):
                raise SystemExit("Um serviço do Vizalis encerrou inesperadamente.")
    finally:
        for p in filhos:
            if p.poll() is None:
                p.terminate()
        limite = time.monotonic() + 20
        for p in filhos:
            try:
                p.wait(timeout=max(0, limite - time.monotonic()))
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    executar()
