(async () => {
  const real = VZ.lives.real;
  const { $, esc, i, link, status, modal, confirmar } = VZ;
  const live = real ? await VZ.conferencia.abrir() : VZ.atual(),
    area = $('#area');
  if (!live) {
    if (real) return;
    area.innerHTML = '<div class="painel">' + VZ.semLive() + '</div>';
    return;
  }
  if (!real) await VZ.carregarVinculos(live);
  $('#acoes').innerHTML =
    VZ.seletor(live) +
    `<a class="botao" href="${link('importar', live)}">${i('upload')} Importar</a>`;
  if (live.estado === 'rascunho') {
    area.innerHTML =
      '<div class="painel">' +
      VZ.vazio(
        'Esta live está em rascunho',
        'Importe os comentários para conferir os pedidos.',
        `<a class="botao principal" href="${link('importar', live)}">Importar comentários</a>`,
      ) +
      '</div>';
    return;
  }
  const abas = {
    todos: 'Todos',
    excecao: 'Exceções',
    valido: 'Válidos',
    espera: 'Em espera',
    enviado: 'Enviados',
    ambiguo: 'Ambíguos',
  };
  if (real) {
    abas.erro = 'Falhas de envio';
    abas.enviando = 'Enviando';
  }
  let aba = Object.keys(abas).includes(VZ.param('status')) ? VZ.param('status') : 'todos';
  let pedidos, ambiguos;
  const somenteLeitura = () => real ? !live.dados.editavel : live.estado === 'concluida';
  $('#titulo-live').textContent = live.titulo;
  $('#abrir-espera').href = link('lista-espera', live);

  const pertence = (p, chave) => p.status === chave ||
    (chave === 'excecao' && (p.status === 'erro' || p.envio?.erro === 'SITUACAO_PENDENTE'));

  function render() {
    ({ pedidos, ambiguos } = real ? live.dados : VZ.resolver(live));
    const n = (chave) => pedidos.filter((p) => pertence(p, chave)).length;
    $('#resumo').textContent =
      VZ.data(live.data) +
      ' · ' +
      pedidos.length +
      (pedidos.length === 1 ? ' pedido' : ' pedidos') +
      ' · ' +
      ambiguos.length +
      (ambiguos.length === 1 ? ' comentário' : ' comentários') +
      ' para revisar';
    $('#abas').innerHTML = Object.entries(abas)
      .map(
        ([k, s]) => `<button class="aba ${k === aba ? 'ativa' : ''}" data-aba="${k}">${s}
      <span>${k === 'todos' ? pedidos.length : k === 'ambiguo' ? ambiguos.length : n(k)}</span></button>`,
      )
      .join('');
    $('#novo').hidden = somenteLeitura();
    $('#resolver').hidden = somenteLeitura();
    if (real) {
      VZ.envio.montar(live, render);
      filtrar();
      return;
    }
    const simular =
      !VZ.api.http &&
      VZ.db.simulacao &&
      VZ.db.modo === 'automatico' &&
      VZ.db.testes.length === 5 &&
      n('valido') > 0;
    $('#texto-envio').textContent =
      `${n('valido')} ${n('valido') === 1 ? 'pedido válido' : 'pedidos válidos'}. ` +
      (simular
        ? 'A simulação altera apenas a cópia local.'
        : 'Envio real indisponível na demonstração.');
    $('#enviar').disabled = !simular;
    $('#enviar').innerHTML = i('send') + (simular ? ' Simular envio' : ' Enviar ao Bling');
    filtrar();
  }
  function filtrar() {
    const termo = VZ.norm($('#buscar').value).replace(/^@/, '');
    if (aba === 'ambiguo') {
      const resultado = ambiguos.filter((c) => VZ.norm(c.perfil + ' ' + c.texto).includes(termo));
      VZ.paginar($('#lista'), resultado, (lista) =>
        lista.length
          ? VZ.tabela(
              ['Ordem', 'Perfil', 'Comentário', 'Revisão'],
              lista.map(
                (c) => `<tr>
        <td>#${c.seq}</td><td>${c.perfil ? '@' + esc(c.perfil) : 'Sem perfil'}</td><td class="quebrar">${esc(c.texto)}</td>
        <td>${real && (somenteLeitura() || c.protegido) ? 'Somente leitura' : `<button class="botao pequeno" data-revisar="${c.seq}">Revisar</button>`}</td></tr>`,
              ),
            )
          : VZ.vazio('Nenhum comentário pendente'),
      );
      return;
    }
    const resultado = pedidos.filter(
      (p) =>
        (aba === 'todos' || pertence(p, aba)) &&
        VZ.norm([p.perfil, p.cliente?.nome, p.envio?.numero, ...p.itens.map((it) => it.codigo)].join(' ')).includes(
          termo,
        ),
    );
    VZ.paginar($('#lista'), resultado, (lista) =>
      lista.length
        ? VZ.tabela(
            ['Cliente', 'Itens', 'Total', 'Status', 'Ação'],
            lista.map(
              (p) => `<tr>
      <td><button class="linha" data-ver="${esc(p.perfil)}">${VZ.avatar(p.cliente?.nome || p.perfil)}<div><b>${esc(p.cliente?.nome || 'Não identificada')}</b><small>@${esc(p.perfil)}</small></div></button></td>
      <td><b>${esc(p.itens[0]?.codigo || '—')}</b>${p.itens.length > 1 ? ' + ' + (p.itens.length - 1) : ''}<small>${p.itens.reduce((s, it) => s + it.qtd, 0)} un.</small></td>
      <td>${real && p.itens.length && !p.itens.some((it) => it.chave) ? '—' : VZ.preco(p.total)}</td><td>${status(p.status)}<small>${esc(p.problemas[0] || (p.envio?.id_bling ? 'Bling ' + (p.envio.numero || p.envio.id_bling) : ''))}</small></td>
      <td><button class="botao pequeno" data-ver="${esc(p.perfil)}">${p.enviado ? 'Detalhes' : 'Conferir'} ${i('chevron-right')}</button></td>
      </tr>`,
            ),
          )
        : VZ.vazio(
            'Nenhum pedido encontrado',
            ambiguos.length ? 'Confira também a aba Ambíguos.' : 'Tente outro filtro.',
          ),
    );
  }
  function salvar(acao) {
    if (!real) VZ.gravar(acao, live);
    render();
    VZ.atualizarAvisos();
    VZ.toast(acao + '.');
  }
  function revisar(seq) {
    const c = ambiguos.find((c) => c.seq === seq);
    if (!c || (real && (somenteLeitura() || c.protegido))) return;
    const el = modal(
      'Revisar comentário',
      `<div class="pilha">
      <p><b>#${seq} · ${c.perfil ? '@' + esc(c.perfil) : 'Sem perfil'}</b></p>
      <p class="aviso">${esc(c.texto)}</p>
      <p class="dica">Adicione os itens necessários e, ao terminar, marque a revisão. Marcar como revisado não cria itens.</p>
      <div>${live.itens
        .filter((it) => real ? it.origens.includes(c.id) : it.seq === seq)
        .map((it) => `<p>${it.qtd} × ${esc(it.codigo)} · @${esc(it.perfil)}</p>`)
        .join('')}</div>
      <div class="botoes"><button class="botao" id="incluir">${i('plus')} Adicionar item</button>
        <button class="botao principal" id="revisado">${i('check')} Marcar como revisado</button></div></div>`,
    );
    $('#incluir', el).onclick = () =>
      VZ.editarItem(live, { perfil: c.perfil, comentario: c }, (acao) => {
        salvar(acao);
        el.close();
        revisar(seq);
      });
    $('#revisado', el).onclick = async () => {
      if (real && !await VZ.conferencia.executar(live, 'comments/' + c.id + '/resolve')) return;
      c.revisado = true;
      el.close();
      salvar('Comentário revisado');
    };
  }
  function detalhes(perfil) {
    const p = pedidos.find((p) => p.perfil === perfil);
    if (!p) return;
    const origens = real && new Set([...p.itens.flatMap((it) => it.origens), ...p.comentarios.map((c) => c.id)]);
    const el = modal(
      'Pedido de @' + perfil,
      `<div class="pilha">
      <div class="entre"><div class="linha">${VZ.avatar(p.cliente?.nome || perfil)}<div>
        <b>${esc(p.cliente?.nome || 'Cliente não identificada')}</b>
        <small class="secundario bloco">${esc(p.cliente?.contato || (p.enviado && !real ? 'Envio simulado' : 'Sem contato Bling'))}</small></div></div>${status(p.status)}</div>
      ${p.problemas.length ? `<p class="aviso alerta">${i('circle-alert')}${esc(p.problemas.join(' · '))}</p>` : ''}
      ${
        p.enviado
          ? ''
          : `<div class="acoes"><button class="botao pequeno" id="vincular">${i('link-2')} Vincular cliente</button>
        <button class="botao pequeno" id="incluir">${i('plus')} Adicionar item</button></div>`
      }
      <section><h3>Itens do pedido</h3>
        ${
          p.itens
            .map(
              (it, j) => `<div class="item-lista">
          <div><b>${esc(it.codigo)}${it.nome ? ' · ' + esc(it.nome) : ''}</b><small>${esc(it.variacao || 'Sem variação')} · ${it.alocada} de ${it.qtd} un. · ${it.preco == null ? 'Preço pendente' : VZ.preco(it.preco) + ' cada'}${real && it.saldo !== null ? ' · Saldo consultado de ' + it.saldo + ' un.' : ''}</small>
            <small>Ordem #${it.seq}${it.manual ? ' · Manual' : ''}${it.posicao ? ' · ' + it.posicao + 'º na espera' : ''}</small>
            ${it.duplicado && !p.enviado ? `<button class="link" data-duplicado="${j}">Confirmar item</button>` : ''}</div>
          ${status(it.status)}${
            p.enviado
              ? ''
              : `<span class="linha">
            <button class="icone" aria-label="Editar item" data-editar="${j}">${i('pencil')}</button>
            <button class="icone perigo" aria-label="Excluir item" data-remover="${j}">${i('trash-2')}</button></span>`
          }
        </div>`,
            )
            .join('') || '<p class="dica">Nenhum item cadastrado.</p>'
        }
      </section>
      <div class="entre"><b>Total atendido</b><h2>${VZ.preco(p.total)}</h2></div>
      <p class="dica">Inclui somente os itens integralmente atendidos. Frete negociado pela equipe.</p>
      ${real ? VZ.envio.detalhe(live, p) : ''}
      <details><summary>Comentários de origem</summary>
        ${
          live.comentarios
            .filter((c) => real ? origens.has(c.id) : c.perfil === perfil)
            .map((c) => `<p>#${c.seq} · ${esc(c.texto)}</p>`)
            .join('') || '<p>Inclusão manual.</p>'
        }</details>
      ${(p.enviado ? [] : p.comentarios).map((c) => `<button class="botao" data-revisar="${c.seq}">Revisar comentário #${c.seq}</button>`).join('')}
    </div>`,
      true,
    );
    const enviar = $('#enviar-pedido', el);
    if (enviar) enviar.onclick = () => VZ.envio.confirmar(live, [p], render, el);
    if (p.enviado) return;
    const atualizar = (acao) => {
      el.close();
      if (acao) salvar(acao);
      else render();
      detalhes(perfil);
    };
    $('#vincular', el).onclick = () => VZ.vincular(perfil, real ? async () => {
      if (await VZ.conferencia.executar(live, 'resolve')) atualizar();
    } : atualizar);
    $('#incluir', el).onclick = () => VZ.editarItem(live, { perfil }, atualizar);
    el.addEventListener('click', async (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      const d = b.dataset;
      if (d.editar) VZ.editarItem(live, { perfil, item: p.itens[d.editar] }, atualizar);
      if (d.duplicado) {
        const item = p.itens[d.duplicado];
        if (real) {
          if (!await VZ.conferencia.executar(live, 'order-items/' + item.id + '/resolve-duplicate')) return;
        } else live.itens.find((it) => it.id === item.id).duplicado = false;
        atualizar('Item confirmado');
      }
      if (d.remover)
        confirmar(
          'Remover item?',
          'A fila e o saldo local desta live serão recalculados.',
          'Remover',
          async () => {
            const id = p.itens[d.remover].id;
            if (real) {
              if (!await VZ.conferencia.executar(live, 'order-items/' + id, 'DELETE')) return;
            } else live.itens = live.itens.filter((it) => it.id !== id);
            atualizar('Item removido');
          },
        );
      if (d.revisar) {
        el.close();
        revisar(Number(d.revisar));
      }
    });
  }
  $('#abas').onclick = (e) => {
    const b = e.target.closest('[data-aba]');
    if (!b) return;
    aba = b.dataset.aba;
    $('#buscar').value = '';
    render();
  };
  $('#lista').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.ver) detalhes(b.dataset.ver);
    if (b.dataset.revisar) revisar(Number(b.dataset.revisar));
  };
  $('#buscar').oninput = filtrar;
  $('#novo').onclick = () => VZ.editarItem(live, {}, salvar);
  $('#resolver').onclick = async () => {
    if (!real) return salvar('Estoque e vínculos recalculados sem substituir ajustes manuais');
    if (await VZ.conferencia.executar(live, 'resolve')) salvar('Conferência atualizada');
  };
  $('#enviar').onclick = () => {
    if (real) return;
    const validos = pedidos.filter((p) => p.status === 'valido');
    if ($('#enviar').disabled || !validos.length) return;
    confirmar(
      'Simular envio?',
      `${validos.length} pedido(s) ficarão bloqueados na demonstração. Nenhum pedido será criado no Bling.`,
      'Simular envio',
      () => {
        for (const p of validos)
          live.enviados.push({
            perfil: p.perfil,
            cliente: { nome: p.cliente.real ? 'Cliente vinculada' : p.cliente.nome },
            quantidades: Object.fromEntries(p.itens.map((item) => [item.id, item.alocada])),
            total: p.total,
          });
        if (
          validos.length + pedidos.filter((p) => p.enviado).length === pedidos.length &&
          !ambiguos.length
        )
          live.estado = 'concluida';
        aba = 'enviado';
        $('#buscar').value = '';
        salvar('Envio simulado');
      },
    );
  };
  render();
  const pedido = VZ.param('pedido');
  if (real && pedido) {
    const encontrado = pedidos.find((p) => p.id === pedido);
    if (encontrado) detalhes(encontrado.perfil);
    else VZ.toast('O pedido mudou. Confira a lista atual da live.');
  }
})();
