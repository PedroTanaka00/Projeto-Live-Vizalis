(async () => {
  const { $, i, esc, link, lives } = VZ;
  const alvo = $('#historico');
  const arquivo = $('#arquivo');
  const buscar = $('#buscar');
  const situacao = $('#situacao');
  const inicio = $('#inicio'), fim = $('#fim'), foco = $('#foco');
  let pagina = 1;
  const campos = [situacao, arquivo, inicio, fim, foco];
  if (lives.real) {
    if (!await lives.aguardar(alvo)) return;
    arquivo.hidden = $('#filtros-historico').hidden = $('.resumo-historico').hidden = false;
    for (const campo of campos) {
      const filtro = VZ.param(campo.id);
      if (!filtro) continue;
      campo.value = filtro;
      if (!campo.value && campo.options) campo.selectedIndex = 0;
    }
  }
  function corresponde(l) {
    if (arquivo.value !== 'todas' && l.arquivada !== (arquivo.value === 'arquivadas')) return false;
    if ((inicio.value && l.data < inicio.value) || (fim.value && l.data > fim.value)) return false;
    if (foco.value === 'processando') return !!l.operacao;
    if (foco.value === 'enviados') return l.resumo.status.enviado > 0;
    return !foco.value || l.resumo[foco.value] > 0;
  }

  function filtrar() {
    const termo = VZ.norm(buscar.value.trim());
    const registros = lives.real ? lives.todas() : VZ.lista();
    const lista = registros.filter((l) =>
      VZ.norm(l.titulo).includes(termo) && (!situacao.value || l.estado === situacao.value) &&
      (!lives.real || corresponde(l)),
    ).map(VZ.resumo);
    if (lives.real) {
      const url = new URL(location.href);
      for (const campo of campos) {
        if (campo.value && campo.selectedIndex !== 0) url.searchParams.set(campo.id, campo.value);
        else url.searchParams.delete(campo.id);
      }
      if (url.href !== location.href) history.replaceState(null, '', url);
      if (inicio.value && fim.value && inicio.value > fim.value) {
        $('#total-historico').textContent = '';
        alvo.innerHTML = VZ.vazio('Confira o período', 'A data inicial deve ser anterior ou igual à data final.');
        return;
      }
      const total = (k) => lista.reduce((s, r) => s + r[k], 0);
      const contar = (n, nome) => n.toLocaleString('pt-BR') + ' ' + nome + (n === 1 ? '' : 's');
      $('#total-historico').textContent = [
        contar(lista.length, 'live'), contar(total('pedidos'), 'pedido'),
        contar(total('solicitadas'), 'peça'), contar(total('pendencias'), 'pendência'),
      ].join(' · ');
    }
    pagina = Math.min(pagina, Math.max(1, Math.ceil(lista.length / 12)));
    VZ.paginar(alvo, lista, (pag) => VZ.linhasLives(pag, true), pagina);
  }
  function reiniciar() {
    pagina = 1;
    filtrar();
  }
  buscar.oninput = reiniciar;
  for (const campo of campos) campo.onchange = reiniciar;
  $('#limpar').onclick = () => {
    buscar.value = inicio.value = fim.value = '';
    for (const campo of [situacao, arquivo, foco]) campo.selectedIndex = 0;
    reiniciar();
  };

  function situacoes(l, r) {
    const itens = [
      ['valido', 'Válidos', r.status.valido],
      ['enviando', 'Em envio', r.status.enviando],
      ['enviado', 'Enviados', r.status.enviado],
      ['excecao', 'Pedidos para revisar', r.status.excecao + r.situacoes_pendentes],
      ['erro', 'Falhas de envio', r.falhas_envio],
      ['ambiguo', 'Comentários ambíguos', r.ambiguos],
    ];
    return itens.filter(([, , n]) => n).map(([estado, nome, n]) =>
      `<a class="item-lista" href="${link('conferencia', l)}&status=${estado}"><div>${nome}</div>
        <b>${n}</b>${i('chevron-right')}</a>`,
    ).join('');
  }

  function atividades(itens) {
    if (!itens.length) return '<p class="dica">Sem atividades registradas.</p>';
    return itens.map((a) => {
      const data = new Date(a.hora).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
      return `<div class="item-lista">
        <div><b>${esc(a.acao)}</b><small>${esc(a.autor)}${a.codigo ? ' · ' + esc(a.codigo) : ''}</small></div>
        <time datetime="${esc(a.hora)}">${data}</time>
      </div>`;
    }).join('');
  }

  function detalhes(l) {
    const r = VZ.resumo(l);
    const el = VZ.modal(l.titulo, `<div class="pilha">
      <div class="entre"><div>${VZ.status(l.estado)} ${l.arquivada ? VZ.rotulo('Arquivada') : ''}</div>
        <span class="dica">${VZ.data(l.data)}</span></div>
      ${lives.real ? `<p class="dica">Criada por ${esc(l.criador)} em ${new Date(l.criado_em).toLocaleDateString('pt-BR')}</p>` : ''}
      <p class="secundario">${r.pecas} de ${r.solicitadas} peças integralmente atendidas</p>
      <div>${[
        ['importar', l.estado === 'rascunho' ? 'Rascunho de comentários' : 'Comentários',
          lives.real ? (l.estado === 'rascunho' && l.tem_texto ? 'Salvo' : l.comentarios) : l.comentarios.length, 'message-square'],
        ['conferencia', 'Pedidos', r.quantidade, 'shopping-bag'],
        ['lista-espera', lives.real ? 'Unidades em espera' : 'Itens na espera', lives.real ? r.faltantes : r.espera, 'clock-3'],
      ].map(([pag, n, num, icone]) =>
        `<a class="item-lista" href="${link(pag, l)}">${VZ.grupo(icone)}<div>${esc(n)}</div><b>${num}</b>${i('chevron-right')}</a>`,
      ).join('')}${lives.real ? situacoes(l, r) : ''}</div>
      ${lives.real ? `${r.situacoes_pendentes ? '<p class="dica">Há pedidos enviados com situação pendente no Bling. Abra os pedidos para revisar.</p>' : ''}
        <details class="movimentos"><summary>Atividades da live</summary>
          <div id="atividades-live" aria-live="polite"></div>
        </details>
        <div class="acoes">
        ${l.permissoes.editar ? '<button class="botao pequeno" id="editar-live">Editar live</button>' : ''}
        ${l.permissoes.arquivar ? `<button class="botao pequeno" id="arquivar-live">${l.arquivada ? 'Restaurar' : 'Arquivar'} live</button>` : ''}
        </div>
        <form id="alterar-live" class="pilha" hidden>
          <label class="campo">Nome da live<input name="titulo" value="${esc(l.titulo)}" maxlength="100" required pattern=".*\\S.*"></label>
          <label class="campo">Data da transmissão<input name="data" type="date" required value="${esc(l.data)}"></label>
          <button class="botao principal" type="submit">Salvar alterações</button>
        </form><p class="aviso alerta" id="erro-live" role="alert" hidden></p>` : ''}
    </div>`);
    if (!lives.real) return;
    const movimentos = $('.movimentos', el);
    movimentos.ontoggle = () => {
      if (!movimentos.open) return;
      movimentos.ontoggle = null;
      lives.consultar($('#atividades-live', el), l, 'activities', {}, atividades);
    };
    const form = $('#alterar-live', el);
    async function salvar(campos, mensagem) {
      const controles = el.querySelectorAll('.corpo button');
      controles.forEach((b) => { b.disabled = true; });
      try {
        await lives.alterar(l, campos);
        el.close();
        VZ.toast(mensagem);
        if (await lives.carregar()) filtrar();
        else await lives.aguardar(alvo);
      } catch (e) {
        $('#erro-live', el).textContent = e.message;
        $('#erro-live', el).hidden = false;
        controles.forEach((b) => { b.disabled = false; });
        if (e.codigo === 'LIVE_ALTERADA' && await lives.carregar()) filtrar();
      }
    }
    if (l.permissoes.editar) {
      $('#editar-live', el).onclick = () => {
        form.hidden = !form.hidden;
        if (!form.hidden) form.elements.titulo.select();
      };
      form.onsubmit = (e) => {
        e.preventDefault();
        salvar({ titulo: form.elements.titulo.value.trim(), data: form.elements.data.value }, 'Live atualizada.');
      };
    }
    if (l.permissoes.arquivar) {
      $('#arquivar-live', el).onclick = () => VZ.confirmar(
        l.arquivada ? 'Restaurar live?' : 'Arquivar live?',
        l.arquivada ? 'A live voltará a aparecer no painel da equipe.'
          : 'A live sairá do painel. Você poderá restaurá-la pelo filtro Arquivadas do histórico.',
        l.arquivada ? 'Restaurar' : 'Arquivar',
        () => salvar({ arquivada: !l.arquivada }, l.arquivada ? 'Live restaurada.' : 'Live arquivada.'),
      );
    }
  }
  alvo.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.pag) pagina += Number(b.dataset.pag);
    const id = b.dataset.detalhe;
    if (!id) return;
    b.disabled = true;
    try {
      detalhes(lives.real ? await VZ.api.requisicao('lives/' + id + '/summary') : VZ.lista().find((l) => l.id === id));
    } catch (e) {
      VZ.toast(e.message);
    } finally {
      b.disabled = false;
    }
  });
  filtrar();
  if (lives.real) lives.acompanhar(filtrar);
})();
