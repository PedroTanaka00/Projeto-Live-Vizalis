"""Ambiente local isolado. Execute 'python dev.py' para iniciar banco, web e worker."""

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
BACK = ROOT / "back-end"
LOCAL = ROOT / ".local"
DATA = LOCAL / "pgdata"
ENV_FILE = LOCAL / "desenvolvimento.env"
INTEGRACOES = LOCAL / "integracoes.env"
LOCK = LOCAL / "servidor.lock"
STOP = LOCAL / "parar"
ADMIN = LOCAL / "postgres.pw"
PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MANAGE = [str(PY), str(BACK / "manage.py")]
HOST = "127.0.0.1"


def postgres_bin():
    if os.environ.get("PG_BIN"):
        return Path(os.environ["PG_BIN"])
    if pg_ctl := shutil.which("pg_ctl"):
        return Path(pg_ctl).parent
    if os.name == "nt":
        root = Path(os.environ["ProgramFiles"]) / "PostgreSQL"
        candidates = root.glob("*/bin/pg_ctl.exe")
        latest = max(candidates, key=lambda p: int(p.parents[1].name), default=None)
        if latest:
            return latest.parent
    if pg_config := shutil.which("pg_config"):
        return Path(subprocess.check_output([pg_config, "--bindir"], text=True).strip())
    raise SystemExit("Instale o PostgreSQL ou indique a pasta bin em PG_BIN.")


def pg(program, *args, check=True, **kwargs):
    binary = postgres_bin() / (program + (".exe" if os.name == "nt" else ""))
    return subprocess.run([str(binary), *args], check=check, **kwargs).returncode


def pg_running():
    return (DATA / "PG_VERSION").exists() and pg(
        "pg_ctl", "-D", DATA, "status", check=False, stdout=subprocess.DEVNULL
    ) == 0


def pg_stop():
    if pg_running():
        pg("pg_ctl", "-D", DATA, "-m", "fast", "-w", "stop")


def create_private(path, text):
    # Não sobrescrever chaves previamente geradas.
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as out:
        out.write(text + "\n")


def choose_port():
    with socket.socket() as sock:
        try:
            sock.bind((HOST, 55438))
        except OSError:
            sock.bind((HOST, 0))
        return sock.getsockname()[1]


def local_env():
    from cryptography.fernet import Fernet

    LOCAL.mkdir(exist_ok=True, mode=0o700)
    if not INTEGRACOES.exists():
        create_private(
            INTEGRACOES,
            "# Apenas no servidor. Reinicie o Vizalis depois de editar.\n"
            "GEMINI_API_KEY=\nGEMINI_MODEL=gemini-3.1-flash-lite\n"
            "BLING_CLIENT_ID=\nBLING_CLIENT_SECRET=\nBLING_REDIRECT_URI=\nBLING_ORDER_WRITES_ENABLED=false",
        )
    if DATA.exists() and not (ENV_FILE.exists() and ADMIN.exists()):
        raise SystemExit("O banco já existe. Restaure os arquivos originais de .local.")
    if not ADMIN.exists():
        create_private(ADMIN, secrets.token_urlsafe(42))
    if not ENV_FILE.exists():
        port = choose_port()

        def url(role):
            return (
                f"postgresql://{role}:{secrets.token_urlsafe(36)}@{HOST}:{port}/vizalis"
            )

        create_private(
            ENV_FILE,
            "\n".join(
                [
                    "DJANGO_SETTINGS_MODULE=config.settings.development",
                    "DJANGO_SECRET_KEY=" + secrets.token_urlsafe(64),
                    "VIZALIS_FIELD_KEY=" + Fernet.generate_key().decode(),
                    "DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,[::1]",
                    "DATABASE_URL=" + url("vizalis_app"),
                    "MIGRATION_DATABASE_URL=" + url("vizalis_owner"),
                ]
            ),
        )
    values = dict(
        line.split("=", 1)
        for line in ENV_FILE.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )
    app = urlsplit(values["DATABASE_URL"])
    owner = urlsplit(values["MIGRATION_DATABASE_URL"])
    if (
        app.hostname != HOST
        or owner.hostname != HOST
        or app.port != owner.port
        or app.username != "vizalis_app"
        or owner.username != "vizalis_owner"
        or app.path != "/vizalis"
        or owner.path != app.path
        or not app.port
        or app.query
        or owner.query
    ):
        raise SystemExit(
            "O inicializador local só gerencia o PostgreSQL isolado do Vizalis."
        )
    return values


def start_db(values):
    import psycopg
    from psycopg import sql

    app = urlsplit(values["DATABASE_URL"])
    owner = urlsplit(values["MIGRATION_DATABASE_URL"])
    if not (DATA / "PG_VERSION").exists():
        pg(
            "initdb",
            "-D",
            DATA,
            "-U",
            "vizalis_bootstrap",
            "--auth=scram-sha-256",
            "--pwfile",
            ADMIN,
            "--encoding=UTF8",
            "--locale=C",
        )
    if not pg_running():
        with socket.socket() as probe:
            if probe.connect_ex((HOST, app.port)) == 0:
                raise SystemExit(
                    f"A porta local {app.port} já está em uso. Nenhum banco foi alterado."
                )
        pg(
            "pg_ctl",
            "-D",
            DATA,
            "-l",
            LOCAL / "postgres.log",
            "-w",
            "-o",
            f"-p {app.port} -h {HOST}",
            "start",
            stdin=subprocess.DEVNULL,
        )
    with psycopg.connect(
        host=HOST,
        port=app.port,
        dbname="postgres",
        user="vizalis_bootstrap",
        password=ADMIN.read_text().strip(),
        autocommit=True,
    ) as con:
        folder = con.execute("SHOW data_directory").fetchone()[0]
        if not Path(folder).samefile(DATA):
            raise SystemExit("Esta instância não pertence ao projeto.")
        for role, privileges in ((owner, "CREATEDB"), (app, "NOCREATEDB")):
            if not con.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (role.username,)
            ).fetchone():
                con.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEROLE {} PASSWORD {}"
                    ).format(
                        sql.Identifier(role.username),
                        sql.SQL(privileges),
                        sql.Literal(role.password),
                    )
                )
        if not con.execute(
            "SELECT 1 FROM pg_database WHERE datname = 'vizalis'"
        ).fetchone():
            con.execute("CREATE DATABASE vizalis OWNER vizalis_owner")
            con.execute("REVOKE ALL ON DATABASE vizalis FROM PUBLIC")
            con.execute("GRANT CONNECT ON DATABASE vizalis TO vizalis_app")
    print(f"PostgreSQL local ativo em {HOST}:{app.port}/vizalis", flush=True)


def prepare(values, env):
    import psycopg

    owner_url = values["MIGRATION_DATABASE_URL"]
    subprocess.run(
        [*MANAGE, "migrate", "--noinput"],
        env={**env, "DATABASE_URL": owner_url},
        check=True,
    )
    with psycopg.connect(owner_url) as con:
        con.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        con.execute("GRANT USAGE ON SCHEMA public TO vizalis_app")
        con.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO vizalis_app"
        )
        con.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vizalis_app"
        )
        con.execute(
            "REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM vizalis_app"
        )
        con.execute("REVOKE UPDATE, DELETE ON infra_atividade FROM vizalis_app")
    subprocess.run([*MANAGE, "check"], env=env, check=True)


def ocupado(arquivo):
    """O sistema libera a trava mesmo se o inicializador for interrompido."""
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    return False


def parar():
    if LOCK.exists():
        with LOCK.open("a+b") as arquivo:
            if ocupado(arquivo):
                STOP.touch()
                for _ in range(120):
                    time.sleep(0.5)
                    if not ocupado(arquivo):
                        print("Servidor, worker e banco local encerrados.")
                        return
                raise SystemExit(
                    "O encerramento está demorando. Confira o terminal do servidor."
                )
    pg_stop()


def serve(env, port):
    with socket.socket() as probe:
        try:
            probe.bind((HOST, port))
        except OSError:
            raise SystemExit(
                f"Porta {port} ocupada. Use python dev.py iniciar --porta OUTRA_PORTA."
            ) from None
    children = []
    try:
        for args in (
            ["worker"],
            ["runserver", f"{HOST}:{port}", "--noreload", "--nostatic"],
        ):
            children.append(subprocess.Popen([*MANAGE, *args], env=env))
        print(f"Vizalis em http://{HOST}:{port}/ | Ctrl+C para encerrar", flush=True)
        while all(p.poll() is None for p in children):
            if STOP.exists():
                return
            time.sleep(0.5)
        raise SystemExit("O servidor ou o worker parou. Confira as mensagens acima.")
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            child.wait(timeout=15)
        pg_stop()
        STOP.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "acao",
        nargs="?",
        default="iniciar",
        choices=[
            "iniciar",
            "preparar",
            "banco",
            "parar",
            "parar-banco",
            "testar",
            "django",
        ],
    )
    parser.add_argument("--porta", type=int, default=8012)
    args, extra = parser.parse_known_args()
    if args.acao == "parar":
        parar()
        return
    if args.acao == "parar-banco":
        if LOCK.exists():
            with LOCK.open("a+b") as arquivo:
                if ocupado(arquivo):
                    raise SystemExit("O servidor está ativo. Use python dev.py parar.")
        pg_stop()
        return
    if not PY.exists():
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")], check=True)
    if Path(sys.prefix).resolve() != PY.parent.parent.resolve():
        instalado = PY.parent.parent / ".instalado"
        requisitos = BACK / "requirements.txt"
        if not instalado.exists() or instalado.read_bytes() != requisitos.read_bytes():
            subprocess.run(
                [
                    str(PY),
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "-r",
                    str(requisitos),
                ],
                check=True,
            )
            instalado.write_bytes(requisitos.read_bytes())
        try:
            with subprocess.Popen(
                [str(PY), str(ROOT / "dev.py"), *sys.argv[1:]]
            ) as processo:
                raise SystemExit(processo.wait())
        except KeyboardInterrupt:
            return
    LOCAL.mkdir(exist_ok=True, mode=0o700)
    if args.acao == "iniciar":
        with LOCK.open("a+b") as arquivo:
            if ocupado(arquivo):
                raise SystemExit(
                    "O Vizalis já está em execução. Use python dev.py parar para encerrar."
                )
            STOP.unlink(missing_ok=True)
            executar(args, extra)
    else:
        executar(args, extra)


def executar(args, extra):
    values = local_env()
    env = {
        **os.environ,
        **values,
        "DJANGO_SETTINGS_MODULE": "config.settings.development",
        "VIZALIS_PUBLIC_URL": f"http://{HOST}:{args.porta}",
        "PYTHONUTF8": "1",
    }
    env.pop("MIGRATION_DATABASE_URL", None)
    start_db(values)
    if args.acao == "banco":
        return
    if args.acao == "django":
        raise SystemExit(subprocess.call([*MANAGE, *extra], env=env))
    if args.acao == "testar":
        env["DATABASE_URL"] = values["MIGRATION_DATABASE_URL"]
        raise SystemExit(subprocess.call([*MANAGE, "test", *extra], cwd=BACK, env=env))
    prepare(values, env)
    if args.acao == "iniciar":
        serve(env, args.porta)


if __name__ == "__main__":
    main()
