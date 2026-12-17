(async () => {
  const { $, i, grupo, vazio, esc } = VZ;
  if (VZ.lives.real && !await VZ.lives.aguardar($('#indicadores'))) {
    $('.graficos').hidden = true;
    $('.recentes').hidden = true;
    return;
  }
  let janela;
  const ns = (n) => n.toLocaleString('pt-BR');
  let periodo = [];

  // Curva suave que passa pelos pontos reais de cada live.
  function caminho(pontos) {
    return pontos
      .map(([x, y], j) => {
        if (!j) return `M${x},${y}`;
        const [anterior, alto] = pontos[j - 1],
          meio = (x + anterior) / 2;
        return `C${meio},${alto} ${meio},${y} ${x},${y}`;
      })
      .join(' ');
  }
  function curva(id, cor, pontos, mini = false) {
    if (pontos.length < 2) return '';
    const d = caminho(pontos);
    return `<svg class="${mini ? 'mini' : 'curva'}" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0%" stop-color="${cor}" stop-opacity="${mini ? 0.24 : 0.2}"/>
        <stop offset="100%" stop-color="${cor}" stop-opacity=".015"/>
      </linearGradient></defs>
      <path d="${d} L100,100 H0Z" fill="url(#${id})"/>
      <path d="${d}" fill="none" stroke="${cor}" stroke-linecap="round" stroke-width="${mini ? 2 : 2.8}" vector-effect="non-scaling-stroke"/>
    </svg>`;
  }
  const metricas = [
    ['lives', VZ.lives.real ? 'Lives cadastradas' : 'Lives realizadas', 'radio', '', 'var(--terracota)'],
    ['pedidos', 'Pedidos processados', 'shopping-bag', 'azul', 'var(--vinho)'],
    ['clientes', 'Clientes atendidas', 'users', 'verde', 'var(--cobre)'],
    ['pecas', 'Peças atendidas', 'gem', 'laranja', 'var(--ouro)'],
  ];
  function total(lista, k) {
    return k === 'lives' ? lista.length : lista.reduce((s, r) => s + r[k], 0);
  }
  function indicadores(anterior) {
    // Agrupe os dias iguais na mesma janela de sete dias.
    const datas = periodo.map((r) => Date.parse(r.live.data));
    let inicio = 0, fim = 0;
    const frequencia = datas.map((dia) => {
      while (datas[fim] <= dia) fim++;
      while (datas[inicio] <= dia - 7 * 86400000) inicio++;
      return fim - inicio;
    });
    $('#indicadores').innerHTML = metricas
      .map(([chave, titulo, icone, tom, cor]) => {
        const valor = janela?.totais[chave] ?? total(periodo, chave),
          antes = janela?.anterior?.[chave] ?? total(anterior, chave);
        const diferenca = antes ? Math.round((valor / antes - 1) * 1000) / 10 : 0;
        const serie = chave === 'lives' ? frequencia : periodo.map((r) => r[chave]);
        const max = Math.max(1, ...serie),
          min = Math.min(...serie);
        const pontos = serie.map((n, j) => [
          (j / Math.max(1, serie.length - 1)) * 100,
          88 - (76 * (n - min)) / Math.max(1, max - min),
        ]);
        return `<article class="indicador">
        <div class="linha">${grupo(icone, tom)}${titulo}</div>
        <strong>${ns(valor)}</strong>${curva('mini-' + chave, cor, pontos, true)}
        <footer>${antes ? `<span class="${diferenca < 0 ? 'caiu' : 'subiu'}">${i(diferenca < 0 ? 'arrow-down-right' : 'arrow-up-right')}${ns(Math.abs(diferenca))}%</span><span>vs. período anterior</span>` : 'No período selecionado'}</footer>
      </article>`;
      })
      .join('');
  }
  function desempenho() {
    const div = $('#grafico'),
      metrica = $('#metrica').value;
    if (!periodo.length) {
      div.innerHTML = vazio('Sem dados no período');
      return;
    }
    const valores = periodo.map((r) => r[metrica]);
    const teto = Math.max(
      4,
      Math.ceil((Math.max(...valores) * 1.08) / (Math.max(...valores) > 20 ? 20 : 4)) *
        (Math.max(...valores) > 20 ? 20 : 4),
    );
    const pontos = valores.map((v, j) => [
      periodo.length === 1 ? 50 : (j * 100) / (periodo.length - 1),
      100 - (v * 100) / teto,
    ]);
    const espaco = 100 / Math.max(valores.length, 2);
    const passo = Math.ceil(valores.length / Math.max(2, Math.floor(div.clientWidth / 56)));
    const grade = Array.from(
      { length: 5 },
      (_, j) =>
        `<div class="grade" style="top:${j * 25}%"><span>${ns((teto * (4 - j)) / 4)}</span></div>`,
    ).join('');
    const pico = valores.indexOf(Math.max(...valores));
    div.innerHTML = `<div class="plotagem">${grade}${curva('area', 'var(--terracota)', pontos)}
      ${pontos
        .map(([x, y], j) => {
          const l = periodo[j].live,
            dia = VZ.data(l.data).slice(0, 5);
          return `${j % passo === 0 ? `<span class="data-ponto" style="left:${x}%">${dia}</span>` : ''}
        <button class="ponto-grafico ${j === pico ? 'ativo' : ''}" style="left:${x}%;--y:${y}%;width:${Math.min(espaco, 15)}%"
          title="${esc(l.titulo)} · ${dia}" aria-label="${esc(l.titulo)}, ${dia}, ${valores[j]} ${metrica}" data-ponto="${j}">
          <span class="legenda-ponto">${valores[j]} ${metrica}</span>
        </button>`;
        })
        .join('')}</div>`;
    const marcar = (el) => {
      $('.ativo', div)?.classList.remove('ativo');
      el.classList.add('ativo');
    };
    div.querySelectorAll('button').forEach((el) => {
      el.onmouseenter = el.onfocus = () => marcar(el);
      el.onclick = () => {
        const l = periodo[el.dataset.ponto].live;
        location.href = VZ.link(['rascunho', 'erro', 'interpretando'].includes(l.estado) ? 'importar' : 'conferencia', l);
      };
    });
    div.onmouseleave = () => marcar($('[data-ponto="' + pico + '"]', div));
  }
  function distribuicao() {
    const geral = janela?.totais.quantidade ?? total(periodo, 'quantidade');
    const grupos = [
      ['enviado', 'Enviados', 'var(--pessego)'],
      ['valido', 'Válidos', 'var(--vinho)'],
      ['excecao', 'Exceções', 'var(--ouro)'],
      ['espera', 'Em espera', 'var(--cobre)'],
    ];
    if (periodo.some((r) => r.status.enviando))
      grupos.push(['enviando', 'Enviando', 'var(--terracota)']);
    let ini = 0;
    const arcos = [],
      legenda = [];
    for (const [chave, label, cor] of grupos) {
      const n = janela?.totais.status[chave] ?? periodo.reduce((s, r) => s + (r.status[chave] || 0), 0);
      const tam = geral ? (n / geral) * 100 : 0;
      const titulo = label + ' · ' + ns(Math.round(tam * 10) / 10) + '%';
      if (tam)
        arcos.push(
          `<circle cx="60" cy="60" r="52" pathLength="100" fill="none" stroke="${cor}" stroke-width="15" stroke-dasharray="${tam === 100 ? 100 : Math.max(tam * 0.65, tam - 0.75)} 100" stroke-dashoffset="${-ini}"><title>${titulo}</title></circle>`,
        );
      ini += tam;
      const conteudo = `<span class="ponto" style="color:${cor}"></span>${label}<b>${ns(n)}</b>`;
      legenda.push(janela && n
        ? `<button title="${titulo} · Ver pedidos" data-estado="${chave}" data-label="${label}">${conteudo}</button>`
        : `<div title="${titulo}">${conteudo}</div>`);
    }
    $('#distribuicao').innerHTML =
      `<div class="rosca"><svg viewBox="0 0 120 120" aria-hidden="true">${arcos.join('') || '<circle cx="60" cy="60" r="52" fill="none" stroke="var(--borda)" stroke-width="15"/>'}</svg>
      <div class="centro"><b>${ns(geral)}</b>Pedidos</div></div><div class="legenda">${legenda.join('')}</div>`;
  }
  function pedido(p) {
    const live = { id: p.live_id };
    const destino = ['rascunho', 'interpretando', 'erro'].includes(p.live__estado)
      ? VZ.link('importar', live) : VZ.link('conferencia', live) + '&pedido=' + p.id;
    const perfil = '@' + p.grupo.replace(/^h:/, '');
    const numero = p.numero_bling ? ' · Bling ' + p.numero_bling : '';
    const aviso = p.codigo_erro === 'SITUACAO_PENDENTE' ? ' · Situação pendente no Bling' : '';
    return `<a class="item-lista" href="${destino}">
      <div><b>${esc(p.cliente__nome || perfil)}</b>${p.cliente__nome ? ' ' + esc(perfil) : ''}
      <small>${VZ.data(p.live__data)} · ${esc(p.live__titulo + numero + aviso)}</small></div>
      ${VZ.status(p.estado)}${i('chevron-right')}</a>`;
  }
  function fila(it) {
    const destino = VZ.link('lista-espera', { id: it.pedido__live_id }) + '&item=' + it.id;
    const produto = [it.codigo, it.variacao, it.nome_produto].filter(Boolean).join(' · ');
    return `<a class="item-lista" href="${destino}">
      <div><b>${esc(produto)}</b><small>${VZ.data(it.pedido__live__data)} · ${esc(it.pedido__live__titulo)}</small>
      <small>${it.posicao_espera}º na fila · @${esc(it.perfil)}</small></div>
      <b>${it.quantidade - it.alocada} un.</b>${i('chevron-right')}</a>`;
  }
  function registros(titulo, estado) {
    const modal = VZ.modal(titulo, '<div class="registros" aria-live="polite"></div>', true);
    const filtros = estado ? { estado } : { espera: '1' };
    if (janela.inicio) Object.assign(filtros, { inicio: janela.inicio, fim: janela.fim });
    VZ.lives.consultar($('.registros', modal), null, estado ? 'orders' : 'order-items', filtros,
      (itens) => itens.length ? itens.map(estado ? pedido : fila).join('')
        : vazio('Nenhum registro', 'Atualize o painel para consultar os dados mais recentes.'));
  }
  function acompanhar(lista) {
    const t = janela.totais;
    const url = new URL('historico.html', location.href);
    if (janela.inicio) {
      url.searchParams.set('inicio', janela.inicio);
      url.searchParams.set('fim', janela.fim);
    }
    $('.recentes a.link').href = url.href;
    $('#descricao-painel').textContent = janela.inicio ?
      `Lives de ${VZ.data(janela.inicio)} a ${VZ.data(janela.fim)}` : 'Todas as lives não arquivadas';
    $('.acompanhamento').hidden = false;
    const area = $('#pendentes-periodo');
    area.replaceChildren();
    function acao(n, singular, plural, icone, abrir) {
      if (!n) return;
      const b = document.createElement('button');
      b.className = 'link';
      b.innerHTML = i(icone) + ns(n) + ' ' + (n === 1 ? singular : plural);
      b.onclick = abrir;
      area.append(b);
    }
    acao(t.pendencias, 'pendência', 'pendências', 'circle-alert', () =>
      VZ.modal('Pendências do período', VZ.linksPendencias(lista.filter((r) => r.pendencias))));
    acao(t.falhas_envio, 'falha de envio', 'falhas de envio', 'refresh-cw', () =>
      registros('Falhas de envio', 'erro'));
    acao(t.faltantes, 'unidade em espera', 'unidades em espera', 'clock-3', () =>
      registros('Unidades em espera'));
    if (!area.children.length) area.textContent = 'Sem pendências ou unidades em espera no período.';
  }
  $('#distribuicao').onclick = (e) => {
    const b = e.target.closest('[data-estado]');
    if (b) registros('Pedidos · ' + b.dataset.label, b.dataset.estado);
  };

  function atualizar() {
    const dias = Number($('#periodo').value);
    const resumos = VZ.lista().map(VZ.resumo);
    janela = VZ.lives.real ? VZ.lives.painel().periodos[dias] : null;
    const inicio = janela?.inicio ?? VZ.dia(dias - 1);
    const fim = janela?.fim ?? VZ.dia();
    const lista = resumos.filter((r) => !dias || (r.live.data >= inicio && r.live.data <= fim));
    periodo = [...lista].reverse();
    const anterior = dias && !janela
      ? resumos.filter((r) => r.live.data >= VZ.dia(dias * 2 - 1) && r.live.data <= VZ.dia(dias))
      : [];
    if (janela) acompanhar(lista);
    indicadores(anterior);
    desempenho();
    distribuicao();
    $('#recentes').innerHTML = VZ.linhasLives(lista.slice(0, 5));
  }
  $('#periodo').onchange = atualizar;
  $('#metrica').onchange = desempenho;
  $('#explicar').onclick = () =>
    VZ.modal(
      'Como ler os indicadores',
      `<div class="pilha texto">
    <p>O gráfico de status considera todos os pedidos, inclusive os que estão apenas em espera. O indicador de processados exclui esses pedidos.</p>
    <p>Clientes atendidas conta cada perfil com peça integralmente atendida uma vez por live. Peças atendidas soma as unidades desses itens.</p>
    <p>As variações comparam o período selecionado com o anterior de mesma duração. ${VZ.lives.real ? 'Os totais incluem rascunhos e excluem lives arquivadas. Pedidos com erro contam como exceções. As falhas de envio já estão nas pendências. A fila soma as unidades que faltam, inclusive nos itens atendidos parcialmente. Os períodos seguem o horário de Brasília.' : 'Os valores são da demonstração.'} Esses indicadores não representam faturamento.</p></div>`,
    );
  atualizar();
  if (VZ.lives.real) VZ.lives.acompanhar(atualizar);
  new ResizeObserver(desempenho).observe($('#grafico'));
})();
