// API de mesma origem. A demonstração não sincroniza a base local com o servidor.
(() => {
  const http = ['http:', 'https:'].includes(location.protocol);
  const base = '/api/v1/';
  let csrf, preparando;

  async function requisicao(caminho, { metodo = 'GET', dados, signal } = {}) {
    if (!http) throw new Error('Abra o sistema pelo servidor Django para consultar a API.');
    const url = new URL(base + caminho, location.origin);
    if (url.origin !== location.origin || !url.pathname.startsWith(base))
      throw new Error('Endereço da API inválido.');
    const headers = { Accept: 'application/json' };
    if (metodo !== 'GET') {
      if (!csrf) {
        preparando ??= requisicao('bootstrap').finally(() => { preparando = null; });
        csrf = (await preparando).csrf;
      }
      headers['X-CSRFToken'] = csrf;
      headers['Content-Type'] = 'application/json';
    }
    const controller = new AbortController();
    const cancelar = () => controller.abort();
    // O cálculo do hash de senha pode levar alguns segundos em máquinas mais lentas.
    const prazo = metodo === 'POST' || metodo === 'PATCH' ? 60000 : 12000;
    const limite = setTimeout(cancelar, prazo);
    signal?.addEventListener('abort', cancelar, { once: true });
    try {
      if (signal?.aborted) cancelar();
      const resposta = await fetch(url, {
        method: metodo,
        headers,
        credentials: 'same-origin',
        redirect: 'error',
        body: dados === undefined ? undefined : JSON.stringify(dados),
        signal: controller.signal,
      });
      if (!resposta.headers.get('content-type')?.includes('application/json'))
        throw new Error('A API do Vizalis não está disponível neste endereço.');
      const corpo = await resposta.json();
      if (!resposta.ok) {
        if (resposta.status === 403) csrf = null;
        const erro = new Error(corpo.error?.message || 'O servidor não concluiu a solicitação.');
        erro.codigo = corpo.error?.code;
        erro.vinculo = corpo.error?.vinculo;
        erro.rastreio = corpo.error?.request_id;
        if (erro.codigo === 'SESSAO_NECESSARIA') location.replace('login.html');
        if (erro.codigo === 'ACESSO_PENDENTE') location.replace('aguardando-aprovacao.html');
        throw erro;
      }
      return corpo.data;
    } catch (erro) {
      if (erro.name === 'AbortError') throw new Error('Tempo de resposta esgotado.');
      if (erro instanceof TypeError || erro instanceof SyntaxError)
        throw new Error('Não foi possível conectar ao servidor do Vizalis.');
      throw erro;
    } finally {
      clearTimeout(limite);
      signal?.removeEventListener('abort', cancelar);
    }
  }

  // Diagnóstico real da infraestrutura, independente da base de demonstração.
  async function mostrarStatus(el) {
    if (!http) return;
    const secao = document.createElement('section');
    secao.className = 'pilha';
    secao.innerHTML = `<h3>Conexão com o servidor</h3>
      <p class="secundario" role="status">Consultando Django e PostgreSQL…</p>
      <button class="botao pequeno" type="button" hidden>Testar processamento</button>`;
    el.querySelector('.corpo .pilha').prepend(secao);
    const aviso = secao.querySelector('p');
    const botao = secao.querySelector('button');
    const controller = new AbortController();
    const signal = controller.signal;
    el.addEventListener('close', () => controller.abort(), { once: true });
    try {
      const status = await requisicao('health', { signal });
      aviso.textContent = status.worker === 'ativo'
        ? 'Django, PostgreSQL e processamento em segundo plano ativos.'
        : 'Django e PostgreSQL conectados. Aguardando sinal do processador.';
      botao.hidden = !status.diagnostico_local;
    } catch (erro) {
      aviso.textContent = erro.message;
      return;
    }
    botao.onclick = async () => {
      botao.disabled = true;
      aviso.textContent = 'Enviando teste para a fila…';
      try {
        let tarefa = await requisicao('diagnostics', { metodo: 'POST', signal });
        for (let i = 0; i < 20 && !signal.aborted; i++) {
          if (tarefa.estado === 'concluida' || tarefa.estado === 'falhou') break;
          await new Promise((resolve) => setTimeout(resolve, 600));
          tarefa = await requisicao('diagnostics/' + tarefa.id, { signal });
        }
        if (tarefa.estado === 'concluida')
          aviso.textContent = 'Teste concluído. O servidor processou a tarefa e salvou o resultado no PostgreSQL.';
        else if (tarefa.estado === 'falhou')
          aviso.textContent = 'O teste falhou. Consulte o registro de atividades do servidor.';
        else aviso.textContent = 'O teste continua na fila. Verifique se o processador está ativo.';
      } catch (erro) {
        aviso.textContent = erro.message;
      } finally {
        botao.disabled = false;
      }
    };
  }

  async function sair() {
    csrf = null;
    await requisicao('auth/logout', { metodo: 'POST', dados: {} });
    location.replace('login.html');
  }

  VZ.api = { requisicao, mostrarStatus, sair, http };
  window.addEventListener('pageshow', (e) => {
    if (http && e.persisted) location.reload();
  });
})();
