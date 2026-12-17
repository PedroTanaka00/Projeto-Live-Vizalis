(async () => {
  const real = VZ.lives.real;
  const { $, i, esc, link } = VZ;
  const live = real ? await VZ.conferencia.abrir() : VZ.atual();
  if (!live) {
    if (real) return;
    $('#area').innerHTML = '<div class="painel">' + VZ.semLive() + '</div>';
    return;
  }
  if (!real) await VZ.carregarVinculos(live);
  $('#acoes').innerHTML =
    VZ.seletor(live) +
    `<a class="botao" href="${link('conferencia', live)}">${i('clipboard-check')} Conferência</a>`;
  // O mesmo cálculo alimenta as telas de conferência, espera e resumo.
  const grupos = new Map();
  for (const item of (real ? live.itens : VZ.resolver(live).itens)) {
    if (!item.chave) continue;
    if (!grupos.has(item.chave))
      grupos.set(item.chave, {
        codigo: item.codigo,
        nome: item.nome,
        variacao: item.variacao,
        itens: [],
        alocadas: 0,
        faltam: 0,
      });
    const grupo = grupos.get(item.chave);
    grupo.itens.push(item);
    grupo.alocadas += item.alocada;
    grupo.faltam += item.qtd - item.alocada;
  }
  const lista = [...grupos.values()].sort((a, b) => b.faltam - a.faltam);
  $('#titulo-live').textContent = live.titulo;
  const comEspera = lista.filter((g) => g.faltam).length;
  const unidades = lista.reduce((s, g) => s + g.faltam, 0);
  const semConsulta = real ? live.itens.filter((it) => !it.chave).length : 0;
  $('#espera-resumo').textContent =
    comEspera + (comEspera === 1 ? ' produto' : ' produtos') + ' com espera · ' +
    unidades + (unidades === 1 ? ' unidade pendente' : ' unidades pendentes') +
    (semConsulta ? ' · ' + semConsulta + (semConsulta === 1 ? ' item' : ' itens') + ' sem saldo confirmado' : '');
  function filtrar() {
    const termo = VZ.norm($('#buscar').value).replace(/^@/, '');
    const exibir = $('#filtro').value;
    const resultados = lista.filter(
      (g) =>
        (exibir === 'todos' || (exibir === 'espera' ? g.faltam : !g.faltam)) &&
        VZ.norm(
          [g.codigo, g.nome, g.variacao, ...g.itens.flatMap((it) => [it.perfil, it.codigo, it.variacao, it.cliente?.nome])].join(' '),
        ).includes(termo),
    );
    VZ.paginar($('#lista'), resultados, (pag) =>
      pag.length
        ? VZ.tabela(
            ['Peça', 'Variação', 'Alocadas', 'Em espera', 'Fila'],
            pag.map(
              (g) => `<tr>
      <td><div class="linha">${VZ.grupo('gem')}<div><b>${esc(g.nome)}</b><small>${esc(g.codigo)}</small></div></div></td>
      <td>${esc(g.variacao || '—')}</td><td>${g.alocadas}</td>
      <td>${VZ.rotulo(g.faltam + ' un.', g.faltam ? 'laranja' : 'verde')}</td>
      <td><button class="botao pequeno" data-fila="${lista.indexOf(g)}">Ver fila ${i('chevron-right')}</button></td>
    </tr>`,
            ),
          )
        : VZ.vazio(
            'Nenhum produto encontrado',
            'Somente itens identificados e com saldo consultado entram nesta lista.',
          ),
    );
  }
  $('#lista').onclick = (e) => {
    const btn = e.target.closest('[data-fila]');
    if (btn) abrirFila(lista[btn.dataset.fila]);
  };
  function abrirFila(g) {
    VZ.modal(
      g.nome,
      `<p class="secundario">${esc(g.codigo)} · ${esc(g.variacao || 'Sem variação')}</p>
      <div class="tabela espacar">${VZ.tabela(
        ['Ordem', 'Cliente', 'Alocadas', 'Situação', 'Posição'],
        g.itens.map(
          (it) => `<tr>
        <td>#${it.seq}</td><td><b>${esc((real ? it.cliente : VZ.cliente(it.perfil))?.nome || 'Sem vínculo')}</b><small>@${esc(it.perfil)}</small></td>
        <td>${it.alocada} de ${it.qtd}</td><td>${VZ.status(it.status)}</td><td>${it.posicao ? it.posicao + 'º' : '—'}</td></tr>`,
        ),
      )}</div>`,
      true,
    );
  }
  $('#buscar').oninput = filtrar;
  $('#filtro').onchange = filtrar;
  filtrar();
  const item = VZ.param('item');
  if (real && item) {
    const produto = lista.find((g) => g.itens.some((it) => it.id === item));
    if (produto) abrirFila(produto);
    else VZ.toast('A fila mudou. Confira a lista atual da live.');
  }
})();
