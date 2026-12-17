// Componentes e navegação compartilhados. Os arquivos HTML também abrem via file://.
(() => {
  const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
  const esc = (valor) =>
    String(valor ?? '').replace(
      /[<>"'&]/g,
      (c) => ({ '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;', '&': '&amp;' })[c],
    );
  const i = (nome) =>
    `<svg class="lucide" viewBox="0 0 24 24" aria-hidden="true">${VZ.icones[nome] || ''}</svg>`;
  const link = (pagina, live) => pagina + '.html?live=' + encodeURIComponent(live.id);
  const data = (iso) => new Date(iso + 'T12:00:00').toLocaleDateString('pt-BR');
  const pagina = document.body.dataset.pagina;
  const nomes = {
    rascunho: ['Rascunho', ''],
    conferencia: ['Em conferência', 'roxo'],
    interpretando: ['Interpretando', 'azul'],
    erro: ['Erro', 'vermelho'],
    enviando: ['Enviando', 'azul'],
    concluida: ['Concluída', 'verde'],
    excecao: ['Exceção', 'laranja'],
    valido: ['Válido', 'roxo'],
    enviado: ['Enviado', 'verde'],
    espera: ['Em espera', 'azul'],
    pendente: ['Estoque pendente', 'laranja'],
    sem_bling: ['Sem consulta ao Bling', 'laranja'],
    erro_bling: ['Falha na consulta', 'vermelho'],
    parcial: ['Parcial', 'laranja'],
    nao_encontrado: ['Não encontrado', 'vermelho'],
    variacao: ['Variação', 'laranja'],
    atendido: ['Atendido', 'verde'],
    adicionar: ['Adição', 'verde'],
    alterar: ['Alteração', 'roxo'],
    cancelar: ['Cancelamento', 'vermelho'],
    repetido: ['Repetido', 'azul'],
    ignorar: ['Ignorado', ''],
    ambiguo: ['Ambíguo', 'laranja'],
    revisado: ['Revisado', 'verde'],
  };
  const rotulo = (nome, cor = '') => `<span class="rotulo ${cor}">${esc(nome)}</span>`;
  const status = (chave) => rotulo(...(nomes[chave] || [chave]));
  const grupo = (icone, cor = '') => `<span class="grupo-icone ${cor}">${i(icone)}</span>`;
  const cor = (live) => ['', 'laranja', 'azul', 'rosa', 'verde'][live.cor] || '';
  const avatar = (nome) =>
    `<span class="avatar">${esc(
      nome
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((n) => n[0])
        .join('')
        .toUpperCase(),
    )}</span>`;
  const vazio = (titulo, descricao = '', acao = '', icone = 'inbox') =>
    `<div class="vazio">${grupo(icone)}<h3>${esc(titulo)}</h3><p>${esc(descricao)}</p>${acao}</div>`;
  const semLive = () =>
    vazio(
      'Nenhuma live cadastrada',
      'Crie uma live para começar a importar comentários.',
      '<a class="botao principal" href="nova-live.html">Nova live</a>',
      'radio',
    );
  const pesquisar = (texto, id = 'buscar') =>
    `<label class="pesquisa">${i('search')}<input id="${id}" type="search" placeholder="${esc(texto)}" aria-label="${esc(texto)}"></label>`;
  const tabela = (cabecalho, linhas) =>
    `<table><thead><tr>${cabecalho.map((s) => `<th scope="col">${s}</th>`).join('')}</tr></thead><tbody>${linhas.join('')}</tbody></table>`;
  const seletor = (live) =>
    `<select class="selecao" id="live" aria-label="Selecionar live">${(live.arquivada ? [live, ...VZ.lista()] : VZ.lista())
      .map(
        (l) =>
          `<option value="${l.id}" ${l.id === live.id ? 'selected' : ''}>${esc(l.titulo)} · ${data(l.data)}</option>`,
      )
      .join('')}</select>`;
  document.addEventListener('change', (e) => {
    if (e.target.id === 'live') location.href = link(pagina, { id: e.target.value });
  });
  function paginar(alvo, lista, render, pag = 1, tamanho = 12) {
    const qtd = Math.ceil(lista.length / tamanho);
    pag = Math.max(1, Math.min(pag, qtd));
    const ini = (pag - 1) * tamanho;
    alvo.innerHTML =
      render(lista.slice(ini, ini + tamanho)) +
      (qtd > 1
        ? `<div class="paginacao">
      <span>${ini + 1}–${Math.min(ini + tamanho, lista.length)} de ${lista.length}</span>
      <button class="icone" data-pag="-1" aria-label="Anterior" ${pag === 1 ? 'disabled' : ''}>${i('chevron-left')}</button>
      <span>${pag} / ${qtd}</span><button class="icone" data-pag="1" aria-label="Próxima" ${pag === qtd ? 'disabled' : ''}>${i('chevron-right')}</button></div>`
        : '');
    alvo.querySelectorAll('[data-pag]').forEach(
      (btn) =>
        (btn.onclick = () => {
          paginar(alvo, lista, render, pag + Number(btn.dataset.pag), tamanho);
          alvo.scrollIntoView({ block: 'start' });
        }),
    );
  }
  const operacoes = {
    resolver_estoque: 'Consultando estoque',
    interpretar_live: 'Lendo comentários',
    enviar_pedidos: 'Enviando pedidos',
  };

  function linhasLives(resumos, historico = false) {
    if (!resumos.length)
      return vazio('Nenhuma live encontrada', 'Experimente outro período ou crie uma nova live.');
    const cabecalho = [
      'Live',
      'Data',
      ...(historico ? ['Comentários'] : []),
      'Pedidos',
      'Peças',
      'Status',
      '<span class="sr-only">Abrir</span>',
    ];
    return tabela(
      cabecalho,
      resumos.map((r) => {
        const l = r.live,
          destino = link(['rascunho', 'interpretando', 'erro'].includes(l.estado) ? 'importar' : 'conferencia', l);
        return `<tr><td><a class="linha" href="${destino}">${grupo('radio', cor(l))}<strong>${esc(l.titulo)}</strong></a></td>
        <td>${data(l.data)}</td>${historico ? `<td><a class="link" href="${link('importar', l)}">${l.resumo ? l.comentarios : l.comentarios.length}</a></td>` : ''}
        <td>${r.pedidos}</td><td>${historico ? r.solicitadas : r.pecas}</td><td>${status(l.estado)}
          ${l.operacao ? `<small>${operacoes[l.operacao] || 'Em andamento'}</small>` : ''}
          ${l.arquivada ? '<small>Arquivada</small>' : ''}</td>
        <td>${
          historico
            ? `<button class="icone" data-detalhe="${l.id}" aria-label="Resumo de ${esc(l.titulo)}">${i('ellipsis')}</button>`
            : `<a class="icone" href="${destino}" aria-label="Abrir ${esc(l.titulo)}">${i('chevron-right')}</a>`
        }</td></tr>`;
      }),
    );
  }

  let timer;
  function toast(texto) {
    let msg = $('#mensagem');
    if (!msg) {
      msg = document.createElement('div');
      msg.id = 'mensagem';
      msg.setAttribute('role', 'status');
      document.body.append(msg);
    }
    msg.hidden = false;
    msg.textContent = texto;
    clearTimeout(timer);
    timer = setTimeout(() => (msg.hidden = true), 4100);
  }
  function modal(titulo, html, amplo = false) {
    const el = document.createElement('dialog');
    const id = 'modal-' + VZ.id();
    el.setAttribute('aria-labelledby', id);
    if (amplo) el.className = 'amplo';
    el.innerHTML = `<header class="topo-painel"><h2 id="${id}">${esc(titulo)}</h2><button class="icone" data-fechar aria-label="Fechar">${i('x')}</button></header><div class="corpo">${html}</div>`;
    document.body.append(el);
    el.addEventListener('click', (e) => {
      if (e.target.closest('[data-fechar]') || e.target === el) el.close();
    });
    el.onclose = () => el.remove();
    el.showModal();
    return el;
  }
  function confirmar(titulo, descricao, botao, sim) {
    const el = modal(
      titulo,
      `<div class="pilha"><p class="texto">${esc(descricao)}</p><div class="botoes"><button class="botao" data-fechar>Cancelar</button><button class="botao principal" id="sim">${esc(botao)}</button></div></div>`,
    );
    $('#sim', el).onclick = () => {
      el.close();
      sim();
    };
  }
  function marca(lateral = false) {
    const logo = '<img src="assets/imagens/simbolo.svg" alt=""><strong>Vizalis<small>LIVE SHOP</small></strong>';
    if (!lateral) return `<a href="index.html" class="marca" aria-label="Vizalis Live Shop">${logo}</a>`;
    return `<button id="alternar-menu" aria-controls="navegacao" aria-expanded="false">
      <svg class="monograma" viewBox="0 0 48 48" aria-hidden="true">
        <circle cx="24" cy="24" r="24" fill="var(--pessego)"/>
        <path d="M8 15 16.6 33 25.2 15H39L25 33H39" fill="none" stroke="currentColor" stroke-width="1.4"/>
      </svg>
      <span class="marca">${logo}</span>
      <span class="sinal-menu">${i('chevron-right')}</span>
    </button>`;
  }
  function instalarLogo() {
    const nomes = ['logo-vizalis.png', 'logo-Vizalis.png', 'logo-Visales.png', 'logo-visales.png'];
    const img = new Image();
    img.alt = 'Vizalis Live Shop';
    img.className = 'personalizada';
    const tentar = () => {
      if (nomes.length) img.src = 'assets/imagens/' + nomes.shift();
    };
    img.onerror = tentar;
    img.onload = () => $('.marca')?.replaceChildren(img);
    tentar();
  }
  Object.assign(VZ, {
    $,
    esc,
    i,
    link,
    data,
    status,
    rotulo,
    avatar,
    grupo,
    vazio,
    semLive,
    pesquisar,
    tabela,
    seletor,
    paginar,
    linhasLives,
    toast,
    modal,
    confirmar,
    marca,
  });

  const itens = [
    ['dashboard', 'Dashboard', 'layout-dashboard'],
    ['importar', 'Importar comentários', 'upload'],
    ['conferencia', 'Conferência', 'clipboard-check'],
    ['lista-espera', 'Lista de espera', 'clock-3'],
    ['clientes', 'Clientes', 'users'],
    ['historico', 'Histórico', 'history'],
    ['configuracoes', 'Configurações', 'settings'],
  ];
  const url = (nome) => {
    const live = VZ.param('live');
    if (live && ['importar', 'conferencia', 'lista-espera'].includes(nome))
      return link(nome, { id: live });
    return nome === 'dashboard' ? 'index.html' : nome + '.html';
  };
  const pendencias = () =>
    VZ.lista()
      .map(VZ.resumo)
      .filter((r) => r.pendencias);
  function menu(ini, fim, titulo) {
    return `<nav class="menu" aria-label="${titulo}"><h2>${titulo}</h2>${itens
      .slice(ini, fim)
      .map(
        ([nome, texto, icone]) => `
      <a href="${url(nome)}" ${pagina === nome ? 'aria-current="page"' : ''}>${i(icone)}<span class="nome-link">${texto}</span>
        ${nome === 'conferencia' ? '<span id="pendencias" class="contador" hidden></span>' : ''}</a>`,
      )
      .join('')}</nav>`;
  }
  let lidas = VZ.lives?.real ? [] : VZ.db.lidas;
  function chaveAviso(r) {
    return VZ.lives?.real
      ? [r.live.id, r.live.versao, r.pendencias, r.sem_perfil, r.falhas_envio].join(':')
      : r.live.id + ':' + r.pendencias;
  }

  function linksPendencias(lista) {
    return lista.map((r) => {
      const semPerfil = r.sem_perfil || 0;
      const pedidos = r.pendencias - semPerfil;
      const importar = ['rascunho', 'interpretando', 'erro'].includes(r.live.estado);
      function aviso(filtro, texto) {
        const destino = importar ? link('importar', r.live) : link('conferencia', r.live) + '&status=' + filtro;
        return `<a class="item-lista" href="${destino}">${grupo('circle-alert', 'laranja')}
          <div><b>${esc(r.live.titulo)}</b><small>${texto}</small></div>${i('chevron-right')}</a>`;
      }
      return (pedidos ? aviso('excecao', pedidos + (pedidos === 1 ? ' pedido para revisar' : ' pedidos para revisar')) : '') +
        (semPerfil ? aviso('ambiguo', semPerfil + (semPerfil === 1 ? ' comentário sem perfil' : ' comentários sem perfil')) : '');
    }).join('');
  }
  VZ.linksPendencias = linksPendencias;

  function atualizarAvisos() {
    if (!$('#pendencias')) return;
    const lista = pendencias(),
      n = lista.reduce((s, r) => s + r.pendencias, 0);
    $('#pendencias').hidden = !n;
    $('#pendencias').textContent = n;
    $('.notificacoes').classList.toggle(
      'tem',
      lista.some((r) => !lidas.includes(chaveAviso(r))),
    );
  }
  VZ.atualizarAvisos = atualizarAvisos;
  // O hover é temporário. Um clique na marca mantém os links à vista até fechar o menu.
  function iniciarMenu() {
    const lateral = $('#lateral');
    const alternar = $('#alternar-menu');
    const abrir = $('#abrir-menu');
    const compacto = matchMedia('(max-width: 800px)');
    let fixado = false;
    let sobre = false;
    let teclado = false;

    function atualizar() {
      const aberto = fixado || sobre || teclado;
      document.body.classList.toggle('menu-aberto', aberto);
      lateral.classList.toggle('fixado', fixado);
      abrir.setAttribute('aria-expanded', aberto);
      alternar.setAttribute('aria-expanded', aberto);
      const acao = fixado ? 'Recolher menu' : aberto ? 'Manter menu aberto' : 'Expandir menu';
      alternar.title = acao;
      alternar.setAttribute('aria-label', 'Vizalis · ' + acao);
      // No celular, só o menu aberto pode receber o foco.
      const bloquear = compacto.matches && aberto;
      $('#conteudo').inert = bloquear;
      $('.barra').inert = bloquear;
      $('.pular').inert = bloquear;
    }
    function fechar(devolverFoco = false) {
      fixado = sobre = teclado = false;
      atualizar();
      if (devolverFoco) (compacto.matches ? abrir : alternar).focus({ preventScroll: true });
    }
    function fixar() {
      fixado = true;
      atualizar();
    }
    lateral.addEventListener('pointerenter', (e) => {
      if (compacto.matches || e.pointerType !== 'mouse') return;
      sobre = true;
      atualizar();
    });
    lateral.addEventListener('pointerleave', () => {
      sobre = false;
      atualizar();
    });
    lateral.addEventListener('focusin', (e) => {
      if (!compacto.matches && e.target !== alternar && e.target.matches(':focus-visible')) {
        teclado = true;
        atualizar();
      }
    });
    lateral.addEventListener('focusout', (e) => {
      if (!compacto.matches && !lateral.contains(e.relatedTarget)) {
        teclado = fixado = false;
        atualizar();
      }
    });
    alternar.onclick = () => (fixado ? fechar(true) : fixar());
    lateral.addEventListener('click', (e) => {
      // Âncoras como Configurações → Bling podem mudar a seção sem recarregar a tela.
      if (compacto.matches && e.target.closest('a, #ajuda')) fechar(true);
      else if (!compacto.matches && !e.target.closest('a, button')) fixar();
    });
    abrir.onclick = () => {
      fixar();
      alternar.focus();
    };
    $('#cortina').onclick = () => fechar(true);
    document.addEventListener('pointerdown', (e) => {
      if (!compacto.matches && !lateral.contains(e.target) && (fixado || teclado)) fechar();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('dialog[open]') && document.body.classList.contains('menu-aberto')) {
        fechar(compacto.matches || lateral.contains(document.activeElement));
      }
    });
    compacto.addEventListener('change', () => fechar());
    atualizar();
  }
  function estrutura() {
    document.body.insertAdjacentHTML(
      'afterbegin',
      `
      <a href="#conteudo" class="pular">Pular para o conteúdo</a>
      <button id="cortina" tabindex="-1" aria-label="Fechar navegação"></button>
      <aside class="lateral" id="lateral" aria-label="Menu lateral">
        ${marca(true)}
        <div id="navegacao">
        ${menu(0, 4, 'Principal')}${menu(4, 6, 'Gestão')}
        <div class="rodape-menu">
          <nav class="menu" aria-label="Sistema">
            <a href="configuracoes.html" ${pagina === 'configuracoes' ? 'aria-current="page"' : ''}>${i('settings')}<span class="nome-link">Configurações</span></a>
            <button id="ajuda">${i('circle-help')}<span class="nome-link">Central de ajuda</span></button>
          </nav>
          <a class="linha conexao" href="configuracoes.html#bling">
            <span class="simbolo" aria-hidden="true">b</span><span class="nome-link"><b>Integração Bling</b><small>${VZ.api.http ? 'Consultando…' : 'Prévia local'}</small></span>${i('chevron-right')}
          </a>
        </div>
        </div>
      </aside>
      <header class="barra">
        <button class="icone" id="abrir-menu" aria-label="Abrir navegação" aria-controls="lateral" aria-expanded="false">${i('menu')}</button>
        <button class="atalho" id="pesquisar" aria-label="Pesquisar lives, clientes ou telas">${i('search')}<span>Buscar lives, clientes...</span><kbd>Ctrl K</kbd></button>
        <button class="modo linha" title="Detalhes da demonstração">${i('flask-conical')}Demonstração</button>
        <button class="icone notificacoes" aria-label="Notificações">${i('bell')}</button>
        <button class="perfil" aria-label="Menu de usuário" disabled><span class="avatar">…</span></button>
      </header>`,
    );
    atualizarAvisos();
    if (VZ.lives?.real) {
      const modo = $('.modo');
      modo.innerHTML = i('radio') + 'Lives da equipe';
      modo.title = 'Lives salvas no servidor. Abrir opções da demonstração';
      $('.notificacoes').disabled = true;
      VZ.lives.pronta.then(() => { $('.notificacoes').disabled = false; });
    }
    iniciarMenu();
    $('#pesquisar').onclick = busca;
    $('.modo').onclick = demonstracao;
    $('#ajuda').onclick = ajuda;
    $('.notificacoes').onclick = () => {
      if (VZ.lives?.erro?.()) return toast('Não foi possível consultar as pendências da equipe.');
      const lista = pendencias();
      modal(
        'Notificações',
        lista.length
          ? linksPendencias(lista)
          : vazio('Tudo em dia', 'Sem pendências para revisar.', '', 'check'),
      );
      lidas = lista.map(chaveAviso);
      if (!VZ.lives?.real) {
        VZ.db.lidas = lidas;
        VZ.gravar();
      }
      atualizarAvisos();
    };
    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (!$('dialog[open]')) busca();
      }
    });
  }
  function busca() {
    const el = modal(
      'Busca rápida',
      pesquisar('Buscar live, cliente, perfil ou página', 'q') + '<div id="resultados"></div>',
    );
    const opcoes = () => [
      ...itens.map(([nome, texto, icone]) => [texto, url(nome), icone, 'Página']),
      ['Nova live', 'nova-live.html', 'plus', 'Página'],
      ...VZ.lista().map((l) => [
        l.titulo,
        link(['rascunho', 'interpretando', 'erro'].includes(l.estado) ? 'importar' : 'conferencia', l),
        'radio',
        data(l.data),
      ]),
      ...(VZ.api.http ? [] : VZ.db.clientes).map((c) => [
        c.nome,
        'clientes.html?cliente=' + c.id,
        'user',
        c.perfis.map((p) => '@' + p).join(' · '),
      ]),
    ];
    const q = $('#q', el);
    q.focus();
    let atraso, consulta;
    q.maxLength = 160;
    el.addEventListener('close', () => {
      clearTimeout(atraso);
      consulta?.abort();
    });
    q.oninput = () => {
      clearTimeout(atraso);
      consulta?.abort();
      const termo = q.value.trim();
      const achados = opcoes()
        .filter(([t, , , s]) => VZ.norm(t + ' ' + s).includes(VZ.norm(q.value)))
        .slice(0, 9);
      const alvo = $('#resultados', el);
      const mostrar = (lista) => {
        alvo.innerHTML = lista.slice(0, 9)
          .map(
            ([t, url, icone, s]) =>
              `<a class="item-lista" href="${url}">${i(icone)}<div>${esc(t)}<small>${esc(s)}</small></div>${i('arrow-up-right')}</a>`,
          )
          .join('') || vazio('Nenhum resultado');
      };
      mostrar(achados);
      if (!VZ.api.http || !termo) return;
      if (!achados.length) alvo.textContent = 'Buscando clientes…';
      atraso = setTimeout(async () => {
        consulta = new AbortController();
        const { signal } = consulta;
        try {
          const { itens } = await VZ.api.requisicao('customers/search', {
            metodo: 'POST', dados: { q: termo }, signal,
          });
          if (!signal.aborted) mostrar([
            ...itens.map((c) => [
              c.nome, 'clientes.html?cliente=' + encodeURIComponent(c.id),
              'user', c.perfis.map((p) => '@' + p).join(' · ') || 'Cliente',
            ]),
            ...achados,
          ]);
        } catch (erro) {
          if (!signal.aborted) {
            mostrar(achados);
            alvo.insertAdjacentHTML('afterbegin', '<p class="aviso alerta">' + esc(erro.message) + '</p>');
          }
        }
      }, 250);
    };
    q.onkeydown = (e) => {
      if (e.key === 'Enter') $('#resultados a', el)?.click();
    };
    q.oninput();
    VZ.lives?.pronta?.then(() => { if (el.open) q.oninput(); });
  }
  function demonstracao() {
    const el = modal(
      VZ.lives?.real ? 'Lives da equipe' : 'Modo demonstração',
      `<div class="pilha"><p class="texto">${VZ.lives?.real
        ? 'O painel e o histórico mostram as lives salvas no servidor. Você pode abrir a demonstração nesta aba para testar o processamento com dados fictícios.'
        : 'As lives de demonstração ficam neste navegador. Use somente dados fictícios. Pelo servidor, clientes, vínculos e contas continuam reais.'}</p>
      ${VZ.api.http ? '<button class="botao principal" id="trocar-lives">' +
        (VZ.lives?.real ? 'Abrir demonstração' : 'Voltar às lives da equipe') + '</button>' : ''}
      <p class="dica">As ações abaixo alteram apenas os exemplos locais.</p>
      <button class="botao" data-reset="0">Limpar exemplos locais</button>
      <button class="botao" data-reset="1">Restaurar exemplos</button></div>`,
    );
    VZ.api.mostrarStatus(el);
    if ($('#trocar-lives', el)) $('#trocar-lives', el).onclick = () => VZ.lives.trocar(VZ.lives.real);
    el.querySelectorAll('[data-reset]').forEach(
      (b) =>
        (b.onclick = () =>
          confirmar(
            'Substituir dados locais?',
            'As alterações feitas nesta demonstração serão apagadas do navegador.',
            'Continuar',
            () => VZ.reset(b.dataset.reset === '1'),
          )),
    );
  }
  function ajuda() {
    modal(
      'Central de ajuda',
      `<div class="pilha">
      <details open><summary>Como testar uma live?</summary><p>Abra a demonstração pela barra superior. Crie uma live de exemplo e selecione Processar comentários. Revise os itens na Conferência. Os resultados usam um catálogo fictício.</p></details>
      <details><summary>Como funciona a prioridade?</summary><p>A ordem do texto determina quem tem preferência por peça e variação. Uma alteração preserva a posição original.</p></details>
      <details><summary>O que significa uma exceção?</summary><p>Um perfil sem vínculo, item parcial, código desconhecido, duplicidade ou comentário ambíguo exige revisão. Adicionar um item e marcar a revisão são ações separadas.</p></details>
      <details><summary>Como funciona a lista de espera?</summary><p>Mostra o saldo distribuído por live. A negociação e o frete ficam com a equipe. Nenhuma reserva é feita no Bling.</p></details>
      <a class="botao principal" href="nova-live.html">${i('plus')} Nova live</a></div>`,
    );
  }
  if (!document.body.classList.contains('acesso')) estrutura();
  else $('#marca').innerHTML = marca();
  instalarLogo();
  document.querySelectorAll('[data-icone]').forEach((el) => (el.outerHTML = i(el.dataset.icone)));
  if (VZ.semArmazenamento)
    toast('O navegador não consegue salvar os exemplos locais.');
})();
