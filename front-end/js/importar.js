(() => {
  const { $, esc, link, i, gravar } = VZ;
  if (VZ.lives.real) return VZ.abrirImportacao();
  $('#processar').disabled = false;
  const live = VZ.atual();
  if (!live) {
    $('#importacao').innerHTML = '<div class="painel">' + VZ.semLive() + '</div>';
    return;
  }
  $('#acoes').innerHTML =
    VZ.seletor(live) + '<a class="botao" href="nova-live.html">' + i('plus') + ' Nova live</a>';
  const texto = $('#texto'),
    bloqueada = live.enviados.length > 0;
  texto.value = live.texto;
  const contagem = () =>
    ($('#contagem').textContent =
      texto.value.split(/\r?\n/).filter((l) => l.trim()).length + ' linha(s) com texto');
  texto.oninput = contagem;
  contagem();
  $('#conferir').href = link('conferencia', live);
  if (bloqueada) {
    texto.readOnly = true;
    for (const el of document.querySelectorAll('#form-importar button')) el.hidden = true;
    $('#aviso').innerHTML =
      i('lock') +
      'Esta live possui pedidos enviados na demonstração. A reimportação está bloqueada.';
  }
  $('#exemplo').onclick = () => {
    const usar = () => {
      texto.value = VZ.exemplo;
      contagem();
      texto.focus();
    };
    if (texto.value.trim())
      VZ.confirmar(
        'Substituir texto?',
        'A área de edição será preenchida com o exemplo. A live só muda ao processar.',
        'Usar exemplo',
        usar,
      );
    else usar();
  };
  $('#limpar').onclick = () => {
    texto.value = '';
    contagem();
    texto.focus();
  };
  $('#catalogo').innerHTML = VZ.catalogo
    .map(
      (p) =>
        `<div class="entre produto"><div><b>${p.codigo}</b> · ${p.nome}<small>${p.opcoes.join(' / ') || 'Sem variação'}</small></div><span>${p.saldo} un.</span></div>`,
    )
    .join('');
  function resultado() {
    const r = VZ.resumo(live);
    $('#resultado').hidden = !live.comentarios.length;
    $('#resumo').textContent =
      `${live.comentarios.length} comentários · ${r.quantidade} pedidos · ${r.pendencias} pendências`;
    const lista = live.comentarios.filter(
      (c) => !$('#classificacao').value || c.tipo === $('#classificacao').value,
    );
    VZ.paginar($('#comentarios'), lista, (pagina) =>
      pagina.length
        ? VZ.tabela(
            ['Ordem', 'Perfil', 'Comentário', 'Classificação'],
            pagina.map(
              (c) =>
                `<tr><td>#${c.seq}</td><td>${c.perfil ? '@' + esc(c.perfil) : 'Sem perfil'}</td><td class="quebrar">${esc(c.texto)}</td><td>${VZ.status(c.revisado ? 'revisado' : c.tipo)}</td></tr>`,
            ),
          )
        : VZ.vazio('Nenhum comentário nesta categoria'),
    );
  }
  $('#classificacao').onchange = resultado;
  resultado();
  async function processar() {
    const progresso = $('#progresso');
    const btn = $('#processar');
    const aguardar = () => new Promise((r) => setTimeout(r, 130));
    const original = btn.innerHTML;
    const bruto = texto.value;
    const anterior = structuredClone(live);
    const controles = document.querySelectorAll('#form-importar button,#live,#texto');
    controles.forEach((el) => (el.disabled = true));
    try {
      progresso.hidden = false;
      progresso.value = 15;
      btn.textContent = 'Lendo comentários…';
      await aguardar();
      const res = VZ.interpretar(bruto);
      if (!res.comentarios.length) {
        VZ.toast('Inclua pelo menos uma mensagem após o perfil.');
        return;
      }
      progresso.value = 68;
      btn.textContent = 'Conferindo itens…';
      await aguardar();
      Object.assign(live, res, { texto: bruto, estado: 'conferencia', estoque: {} });
      if (!gravar('Comentários processados', live)) {
        Object.assign(live, anterior);
        return;
      }
      progresso.value = 100;
      $('#classificacao').value = '';
      resultado();
      VZ.atualizarAvisos();
      await aguardar();
      VZ.toast('Importação simulada concluída.');
      $('#resultado').scrollIntoView({ block: 'nearest' });
    } finally {
      controles.forEach((el) => (el.disabled = false));
      progresso.hidden = true;
      btn.innerHTML = original;
    }
  }
  $('#form-importar').onsubmit = (e) => {
    e.preventDefault();
    if (bloqueada) return;
    if (!texto.value.trim()) {
      VZ.toast('Cole os comentários da live.');
      return;
    }
    if (live.comentarios.length || live.itens.length) {
      VZ.confirmar(
        'Reimportar comentários?',
        'A nova importação substituirá os itens e as correções manuais desta live. Para preservar os ajustes, use Reprocessar na Conferência.',
        'Reimportar',
        processar,
      );
    } else processar();
  };
})();
