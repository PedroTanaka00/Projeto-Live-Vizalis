// As lives da equipe ficam no servidor. A escolha de demonstração vale apenas nesta aba.
(() => {
  const chave = 'vizalis.lives.demonstracao';
  let exemplos = false;
  try {
    exemplos = sessionStorage.getItem(chave) === '1';
  } catch {
    // Sem armazenamento, a área da equipe continua disponível.
  }
  const selecionada = VZ.param('live');
  if (selecionada) {
    exemplos = selecionada.startsWith('demo-') ||
      (exemplos && VZ.db.lives.some((l) => l.id === selecionada));
  }
  function trocar(demo) {
    try {
      if (demo) sessionStorage.setItem(chave, '1');
      else sessionStorage.removeItem(chave);
      location.href = 'index.html';
    } catch {
      VZ.toast('Permita o armazenamento da sessão para trocar de ambiente.');
    }
  }
  if (!VZ.api.http || exemplos) {
    VZ.lives = { real: false, trocar };
    return;
  }

  const { requisicao } = VZ.api;
  let todas = [];
  let falha, painel, ultimaLeitura;
  const dashboard = document.body.dataset.pagina === 'dashboard';
  VZ.lista = () => todas.filter((l) => !l.arquivada);
  VZ.atual = () => selecionada ? todas.find((l) => l.id === selecionada) : VZ.lista()[0];
  VZ.resumo = (live) => ({ live, ...live.resumo });

  async function carregar() {
    try {
      const leitura = await requisicao(dashboard ? 'dashboard' : 'lives?arquivo=todas');
      if (dashboard) painel = leitura;
      const { itens } = leitura;
      ultimaLeitura = new Date();
      todas = itens.map((l) => ({ ...l, cor: parseInt(l.id.slice(0, 2), 16) % 5 }));
      falha = null;
      VZ.atualizarAvisos?.();
      return true;
    } catch (e) {
      falha = e;
      return false;
    }
  }
  // Acompanhe o trabalho da fila sem interromper a leitura de um diálogo.
  function acompanhar(render) {
    const botao = VZ.$('#atualizar');
    const info = VZ.$('#sincronizacao');
    const relogio = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });
    let temporizador;
    function programar() {
      clearTimeout(temporizador);
      info.textContent = falha ? 'Falha na atualização. Tente novamente.' :
        'Atualizado às ' + relogio.format(ultimaLeitura);
      if (document.hidden) return;
      const ativa = todas.some((l) => l.operacao);
      temporizador = setTimeout(atualizar, ativa && !falha ? 5000 : 60000);
    }
    async function atualizar() {
      if (botao.disabled) return;
      if (document.hidden || VZ.$('dialog[open]')) return programar();
      botao.disabled = true;
      info.textContent = 'Atualizando…';
      try {
        if (await carregar()) render();
      } finally {
        botao.disabled = false;
        programar();
      }
    }
    botao.onclick = atualizar;
    botao.hidden = false;
    document.addEventListener('visibilitychange', atualizar);
    window.addEventListener('pageshow', (e) => { if (e.persisted) atualizar(); });
    programar();
  }

  function mostrarErro(alvo, e) {
    alvo.innerHTML = VZ.vazio('Não foi possível abrir as lives', e.message,
      '<button type="button" class="botao" data-recarregar>Tentar novamente</button> ' +
      '<a class="botao" href="historico.html">Histórico</a>');
    VZ.$('[data-recarregar]', alvo).onclick = () => location.reload();
  }
  const pronta = carregar();
  async function aguardar(alvo) {
    alvo.setAttribute('aria-busy', 'true');
    await pronta;
    alvo.removeAttribute('aria-busy');
    if (falha) mostrarErro(alvo, falha);
    return !falha;
  }

  async function abrir(alvo) {
    if (!await aguardar(alvo)) return;
    const live = VZ.atual();
    if (!live) {
      alvo.innerHTML = selecionada
        ? VZ.vazio('Live não encontrada', 'Confira o endereço ou escolha uma live no histórico.',
            '<a class="botao" href="historico.html">Ver histórico</a>')
        : VZ.semLive();
      return;
    }
    try {
      const atual = await requisicao('lives/' + live.id);
      VZ.$('#acoes').innerHTML = VZ.seletor(atual) +
        '<a class="botao" href="historico.html">' + VZ.i('history') + ' Histórico</a>';
      if (!selecionada) {
        const url = new URL(location.href);
        url.searchParams.set('live', atual.id);
        history.replaceState(null, '', url);
        for (const a of document.querySelectorAll('#navegacao a')) {
          if (/\/(importar|conferencia|lista-espera)\.html$/.test(a.pathname))
            a.search = new URLSearchParams({ live: atual.id }).toString();
        }
      }
      return atual;
    } catch (e) {
      mostrarErro(alvo, e);
    }
  }

  function alterar(live, campos) {
    return requisicao('lives/' + live.id, {
      metodo: 'PATCH', dados: { ...campos, versao: live.versao },
    });
  }

  // Abre os registros já existentes em modo de consulta, sem recalcular o estoque.
  async function consultar(alvo, live, recurso, filtros, desenhar) {
    const { $, i, esc } = VZ;
    const pendente = Symbol();
    alvo.consulta = pendente;
    async function pagina(numero) {
      alvo.textContent = 'Consultando…';
      const params = new URLSearchParams({ ...filtros, pagina: numero });
      try {
        const caminho = live ? `lives/${live.id}/${recurso}` : recurso;
        const r = await requisicao(`${caminho}?${params}`);
        if (alvo.consulta !== pendente) return;
        alvo.innerHTML = desenhar(r.itens) + (r.paginas > 1 ? `<div class="paginacao">
          <span>Página ${r.pagina} de ${r.paginas}</span>
          <button class="icone" data-passo="-1" aria-label="Anterior" ${r.pagina === 1 ? 'disabled' : ''}>${i('chevron-left')}</button>
          <button class="icone" data-passo="1" aria-label="Próxima" ${r.pagina === r.paginas ? 'disabled' : ''}>${i('chevron-right')}</button>
        </div>` : '');
        alvo.querySelectorAll('[data-passo]').forEach((b) => {
          b.onclick = () => pagina(r.pagina + Number(b.dataset.passo));
        });
      } catch (e) {
        if (alvo.consulta !== pendente) return;
        alvo.innerHTML = `<p class="aviso alerta">${esc(e.message)}</p>
          <button class="botao" data-repetir>Tentar novamente</button>`;
        $('[data-repetir]', alvo).onclick = () => pagina(numero);
      }
    }
    await pagina(1);
  }

  VZ.lives = {
    real: true, pronta, trocar, carregar, aguardar, abrir, alterar, consultar,
    acompanhar, painel: () => painel,
    todas: () => todas, erro: () => falha,
  };
})();
