# 08 · Ambiente local, testes e produção

[Índice](README.md) · [Próximo · Cuidados e validação](09-divergencias-cuidados.md)

## Como iniciar no computador

O projeto foi desenvolvido e testado localmente no Windows com Python 3.12 e PostgreSQL 18. O módulo [dev.py](../dev.py) procura os executáveis do PostgreSQL. Se necessário, indique a pasta `bin` da instalação na variável `PG_BIN`. A primeira execução precisa de internet para instalar os pacotes Python.

Abra o PowerShell na raiz do repositório. O comando abaixo inicia o ambiente local.

```powershell
python dev.py
```

1. O inicializador prepara `.venv`, instala as [dependências](../back-end/requirements.txt) e configura o PostgreSQL em `.local/pgdata`. A instância escuta em `127.0.0.1` e prefere a porta `55438` quando disponível na criação.
2. O programa aplica migrações locais e ajusta permissões. A conta `vizalis_owner` prepara o esquema e os testes. A conta `vizalis_app` atende a aplicação.
3. O programa inicia o Django e o worker. Abra [o painel local](http://127.0.0.1:8012/) e deixe o terminal aberto. Para encerrar, use **Ctrl+C** ou `python dev.py parar` em outro terminal.
4. Para conferir a fila, abra **Lives da equipe → Testar processamento**. Verifique o resultado e use `python dev.py django atividades --limite 3` para acompanhar o mesmo rastreio.

O servidor local usa `--noreload`. Reinicie após editar Python ou variáveis de ambiente. Para alterar HTML, CSS ou JavaScript, recarregue a página.

| Comando na raiz | Finalidade |
| --- | --- |
| `python dev.py iniciar --porta 8013` | Usar outra porta do site local. Atualize a origem usada no navegador. |
| `python dev.py banco` e `python dev.py parar-banco` | Iniciar apenas o PostgreSQL ou pará-lo com o servidor desligado |
| `python dev.py preparar` | Preparar o banco local, aplicar migrações e revisar permissões |
| `python dev.py django check` | Validar a configuração Django |
| `python dev.py django makemigrations --check --dry-run` | Detectar mudanças de modelo sem migração, sem gerar arquivos |
| `python dev.py testar` | Rodar a suíte em um banco de testes separado |
| `python dev.py testar loja.test_vendas` | Rodar uma área específica |
| `python dev.py django atividades --limite 30` | Consultar as operações recentes no ambiente local |

## Configuração privada

Em desenvolvimento, `.local/desenvolvimento.env` guarda a configuração gerada e `.local/integracoes.env` recebe as integrações. Em produção, o processo usa variáveis do ambiente. O [modelo de configuração](../back-end/.env.example) serve de referência para os nomes. Não publique valores reais.

| Variáveis | Uso |
| --- | --- |
| `DATABASE_URL` | Conexão PostgreSQL do processo. Produção exige TLS. A aplicação usa conta restrita. |
| `DJANGO_SECRET_KEY` | Assinaturas e proteção de sessão. O servidor exige chave forte com pelo menos 50 caracteres. |
| `VIZALIS_FIELD_KEY` | Chave Fernet para campos protegidos, índices de busca e derivação da chave de tokens do Bling |
| `DJANGO_SETTINGS_MODULE`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `VIZALIS_PUBLIC_URL` | Ambiente, host e origem HTTPS na publicação |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Chave do Google e modelo de interpretação |
| `BLING_CLIENT_ID`, `BLING_CLIENT_SECRET`, `BLING_REDIRECT_URI` | Aplicativo e retorno OAuth. O retorno padrão é derivado da origem. |
| `BLING_ORDER_WRITES_ENABLED` | Habilitação de escrita no servidor. O padrão é `false`. Veja [regras de envio](06-integracao-bling.md). |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `EMAIL_USE_SSL` | Recuperação por SMTP. O padrão usa STARTTLS na porta 587. SSL implícito exige configuração compatível com o provedor. |

Preserve as chaves entre reinícios e use os mesmos valores na web e no worker. Faça cópias protegidas do banco e das chaves, com acesso separado. Antes de rotacionar a chave de campos, planeje a leitura e a recifragem dos dados e a reconstrução dos índices. Excluir `.local` pode apagar o banco local e os meios de recuperar seus campos cifrados.

## Como o site foi publicado

| Componente | Configuração de referência em 17/12/2026 |
| --- | --- |
| Código | [GitHub · master](https://github.com/PedroTanaka00/Projeto-Live-Vizalis/tree/master) |
| Aplicação | [vizalis-live no Render](https://vizalis-live.onrender.com/), serviço web Docker com publicação automática a partir da `master` |
| Banco | PostgreSQL no Neon, separado do banco local. Os dados operacionais persistem no banco remoto. |
| Imagem | [back-end/Dockerfile](../back-end/Dockerfile) com contexto na raiz. A [.dockerignore](../.dockerignore) limita os arquivos copiados. O build executa `collectstatic` com as configurações de build. |
| Inicialização no Render | `python render_start.py` executado em `/app/back-end`. Esse comando substitui o comando padrão da imagem, que iniciaria somente a web. |
| Saúde | [GET /api/v1/health](https://vizalis-live.onrender.com/api/v1/health) |

[render_start.py](../back-end/render_start.py) valida `RENDER_EXTERNAL_HOSTNAME`, deriva host, origem pública e origem CSRF, seleciona `config.settings.production` e exige as chaves e a conexão. Antes de iniciar os processos, executa `python manage.py migrate --check --noinput`. **A inicialização verifica migrações pendentes e interrompe a subida se houver alguma.**

O mesmo serviço inicia `python manage.py worker --skip-checks` e [servidor.py](../back-end/servidor.py). O Waitress recebe a porta da plataforma. Se um filho terminar inesperadamente, o supervisor encerra o conjunto. Durante uma interrupção do serviço, a fila permanece no banco e aguarda um worker ativo.

### Como publicar uma alteração

1. Confira a diferença local e as migrações. Rode os testes afetados. Uma alteração apenas em `Contextos/` não exige alteração de esquema.
2. Em mudanças de banco, faça backup e planeje compatibilidade com a versão em uso. Aplique as migrações com a conta proprietária em ambiente privado e revise as permissões do usuário da aplicação. A conta proprietária fica fora do serviço web. O [guia técnico](../back-end/README.md) traz as permissões de referência. A seção de preparação desse guia descreve uma instalação genérica. Para o serviço já hospedado, o supervisor do Render inicia os dois processos.
3. Publique o commit revisado na `master`. No Render, compare o commit da publicação com o GitHub e aguarde o estado `Live` quando houver implantação.
4. Confira o login por HTTPS, o carregamento dos recursos e o resultado de `health`. Consulte o que mudou na tela correspondente. Confira as integrações separadamente, sem disparar uma venda para testar disponibilidade.

## Fila e diagnóstico

[fila.py](../back-end/infra/fila.py) usa `select_for_update(skip_locked=True)` para reservar tarefas. A reserva dura 90 segundos e pode ser renovada entre lotes. Uma reserva vencida pode ser assumida de novo. Cada tarefa admite até três tentativas. Somente quem possui a reserva atual pode concluir o trabalho.

| Tipo | Função |
| --- | --- |
| `diagnostico` | Confere a comunicação entre navegador, API, PostgreSQL e worker em desenvolvimento |
| `recuperar_senha` | Prepara e envia o link válido |
| `interpretar_live` | Processa os lotes e publica a interpretação |
| `resolver_estoque` | Consulta produtos e saldos e atualiza os pedidos abertos |
| `enviar_pedidos` | Processa a seleção confirmada com progresso por pedido |

O worker sinaliza atividade em intervalos de cinco segundos e durante renovações. O sinal vale por 30 segundos. Leia o corpo de `health` mesmo com HTTP 200.

- `status=ok`, `banco=ok` e `worker=ativo` indicam configuração acessível no banco e sinal recente.
- `status=degradado` com `worker=sem_sinal` pede verificação do processo de tarefas. Um trabalho longo pode exigir nova leitura do sinal.
- HTTP 503 indica falha de acesso ao banco ou ausência da configuração inicial. Confira conexão e migrações.
- `diagnostico_local=false` é esperado na publicação. Os testes locais de diagnóstico ficam desabilitados em produção.

Para investigar falhas, correlacione `X-Request-ID`, tarefa e registros de `Atividade`. Evite copiar mensagens de clientes, URLs de recuperação, conteúdo do retorno OAuth e credenciais para os registros de suporte.
