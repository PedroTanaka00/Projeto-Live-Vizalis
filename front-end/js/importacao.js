// Área da equipe. O processamento pertence ao servidor e pode ser retomado em outra aba.
VZ.abrirImportacao = async function () {
  const { $, esc, i, link, lives, confirmar } = VZ;
  const form = $('#form-importar');
  const texto = $('#texto');
  const salvar = $('#salvar-rascunho');
  const processar = $('#processar');
  const limpar = $('#limpar');
  const aviso = $('#aviso');
  const progresso = $('#progresso');
  const conferir = $('#conferir');
  const classificacao = $('#classificacao');
  const painel = $('#catalogo').parentElement;
  const area = $('#importacao');
  const ativa = (p) => ['aguardando', 'executando'].includes(p?.estado);
  $('#exemplo').hidden = limpar.hidden = conferir.hidden = painel.hidden = true;
  texto.required = false;
  texto.readOnly = true;
  aviso.textContent = 'Consultando a live…';
  form.onsubmit = (e) => e.preventDefault();
  const live = await lives.abrir(area);
  if (!live) return;
  const rota = 'lives/' + live.id;
  let ocupada = false;
  let acompanhando = false;
  let reimportar = false;
  let original;
  const mudou = () => texto.value !== original;
  const alerta = (mensagem, erro = false) => {
    aviso.textContent = mensagem;
    aviso.classList.toggle('alerta', erro);
  };
  function controles() {
    const preenchido = Boolean(texto.value.trim());
    const n = texto.value.split(/\r?\n/).filter((s) => s.trim()).length;
    $('#contagem').textContent = n + (n === 1 ? ' linha' : ' linhas') +
      (acompanhando ? '' : mudou() ? ' · Alterações não salvas' : original ? ' · Salvo' : '');
    salvar.hidden = !live.permissoes.rascunho || acompanhando;
    salvar.disabled = ocupada || !mudou();
    processar.hidden = !live.permissoes.editar || acompanhando;
    processar.disabled = ocupada || !preenchido;
    limpar.hidden = !live.permissoes.editar || acompanhando;
    limpar.disabled = ocupada || !texto.value;
    texto.readOnly = ocupada || acompanhando || !live.permissoes.editar;
    $('#live').disabled = ocupada;
    conferir.hidden = acompanhando || !['conferencia', 'concluida'].includes(live.estado);
    progresso.hidden = !acompanhando;
  }

  function resultados() {
    $('#resultado').hidden = !live.comentarios || acompanhando;
    if ($('#resultado').hidden) return;
    $('#resumo').textContent = `${live.comentarios} comentários · ${live.resumo.quantidade} pedidos · ${live.resumo.pendencias} pendências`;
    classificacao.onchange = () => lives.consultar($('#comentarios'), live, 'comments',
      { tipo: classificacao.value }, (itens) => itens.length
        ? VZ.tabela(['Ordem', 'Perfil', 'Comentário', 'Classificação'], itens.map((c) =>
            `<tr><td>#${c.sequencia}</td><td>${c.perfil ? '@' + esc(c.perfil) : 'Sem perfil'}</td>
            <td class="quebrar">${esc(c.texto)}</td>
            <td>${VZ.status(c.revisado ? 'revisado' : c.classificacao || 'Pendente')}
              ${c.observacao ? `<small>${esc(c.observacao)}</small>` : ''}</td></tr>`))
        : VZ.vazio('Nenhum comentário nesta categoria'));
    classificacao.onchange();
  }

  function exibir(preservar = false) {
    const p = live.processamento;
    acompanhando = ativa(p);
    reimportar = Boolean(live.comentarios || live.resumo.quantidade);
    const valor = texto.value;
    texto.value = live.texto;
    original = texto.value;
    if (preservar) texto.value = valor;
    texto.placeholder = live.permissoes.editar
      ? '@perfil: quero duas do BR123\n@perfil: mais uma dessa\n@perfil: troca BR123 por CL005'
      : 'Sem texto original.';
    $('#ajuda-ajustes').hidden = false;
    $('h2', form).textContent = live.titulo;
    $('.titulo p').textContent = 'A ordem das mensagens define a prioridade dos pedidos.';
    conferir.href = link('conferencia', live);
    processar.innerHTML = i('sparkles') + (reimportar ? ' Reimportar comentários' : ' Processar comentários');
    painel.hidden = false;
    painel.innerHTML = `<h2>Dados da live</h2>
      <p>${VZ.status(live.estado)} ${live.arquivada ? VZ.rotulo('Arquivada') : ''}</p>
      <p class="dica">${VZ.data(live.data)} · Criada por ${esc(live.criador)}</p>
      <a class="link" href="historico.html">Gerenciar no histórico</a>`;
    if (acompanhando && reimportar && !preservar) {
      painel.insertAdjacentHTML('beforeend', '<p class="dica">O texto exibido é o da última importação concluída.</p>');
    }
    if (p?.estado === 'falhou') {
      alerta(p.mensagem + (reimportar ? ' A conferência anterior foi preservada.' : ' O rascunho foi preservado.'), true);
    } else if (live.consultando_estoque) {
      alerta('Importação concluída. Acompanhe a consulta de preços e saldos na Conferência.');
    } else if (!live.permissoes.editar && !acompanhando) {
      alerta('Esta live está disponível apenas para consulta.');
    } else if (p?.estado === 'concluida' && p.identificados === 0) {
      alerta(/Foto (?:do|de) perfil de /i.test(original)
        ? 'A última importação ficou sem perfis. Clique em “Reimportar comentários” para identificar os autores no texto salvo do Instagram.'
        : 'Nenhum perfil identificado. Confira se o texto inclui o nome de cada perfil antes da mensagem.', true);
    } else if (p?.estado === 'concluida') {
      const r = p.resultado;
      alerta(`Importação concluída. ${p.identificados} de ${p.comentarios} comentários com perfil. ${r.itens} itens para conferência e ${r.ambiguos} comentários ambíguos. Nenhum pedido enviado ao Bling.`);
    } else {
      alerta('Salve o rascunho para retomar depois ou processe as mensagens com o Gemini. Remova informações pessoais desnecessárias.');
    }
    controles();
    resultados();
  }

  function progressoAtual(p) {
    progresso.max = Math.max(1, p.lotes);
    progresso.value = p.concluidos;
    const etapa = p.estado === 'aguardando'
      ? p.tentativas ? 'Aguardando nova tentativa' : 'Na fila'
      : p.concluidos === p.lotes ? 'Preparando a conferência' : 'Interpretando comentários';
    const detalhe = p.lotes ? `${p.concluidos} de ${p.lotes} lotes concluídos` : 'Sem mensagens com perfil';
    alerta(`${etapa} · ${detalhe}. ${p.worker ? 'Você pode sair e voltar a esta tela.' : 'Aguardando sinal do processador.'}`);
  }
  async function acompanhar(p) {
    acompanhando = true;
    controles();
    $('#resultado').hidden = true;
    progressoAtual(p);
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, document.hidden ? 5000 : 1400));
      try {
        const atual = await VZ.api.requisicao(rota + '/processing');
        if (!atual || atual.id !== p.id) {
          location.reload();
          return;
        }
        if (ativa(atual)) {
          progressoAtual(atual);
          continue;
        }
        Object.assign(live, await VZ.api.requisicao(rota));
        if (ativa(live.processamento)) {
          location.reload();
          return;
        }
        classificacao.value = '';
        exibir(atual.estado === 'falhou' && iniciouNestaAba);
        await lives.carregar();
        if (atual.estado === 'concluida') $('#resultado').scrollIntoView({ block: 'nearest' });
        return;
      } catch (e) {
        alerta('Não foi possível atualizar o progresso. Tentando novamente. ' + e.message, true);
        await new Promise((resolve) => setTimeout(resolve, 5000));
      }
    }
  }
  let iniciouNestaAba = false;
  async function enviar(interpretar) {
    if (ocupada || acompanhando) return;
    ocupada = true;
    controles();
    alerta(interpretar ? 'Preparando os comentários…' : 'Salvando rascunho…');
    try {
      if (interpretar) {
        const p = await VZ.api.requisicao(rota + '/prepare', {
          metodo: 'POST', dados: { versao: live.versao, texto: texto.value, reimportar },
        });
        iniciouNestaAba = true;
        acompanhar(p);
      } else {
        const resultado = await lives.alterar(live, { texto: texto.value });
        live.versao = resultado.versao;
        original = live.texto = texto.value;
        alerta('Rascunho salvo no servidor.');
      }
    } catch (e) {
      const desatualizada = ['LIVE_ALTERADA', 'LIVE_EM_USO'].includes(e.codigo);
      alerta(e.message + (desatualizada ? ' Copie suas alterações antes de recarregar.' : ''), true);
    } finally {
      ocupada = false;
      controles();
    }
  }

  window.addEventListener('beforeunload', (e) => {
    if (!acompanhando && mudou()) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  texto.oninput = controles;
  limpar.onclick = () => { texto.value = ''; controles(); texto.focus(); };
  salvar.onclick = () => {
    if (original && !texto.value.trim()) {
      confirmar('Apagar texto salvo?', 'O rascunho será apagado para a equipe.', 'Apagar texto', () => enviar(false));
    } else enviar(false);
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    if (processar.disabled || processar.hidden) return;
    const detalhe = reimportar
      ? 'Ao concluir, os novos resultados substituirão os comentários, os itens e as correções manuais da live. '
      : '';
    confirmar(reimportar ? 'Reimportar comentários?' : 'Processar comentários?',
      detalhe + 'As mensagens com perfil serão enviadas ao Gemini e poderão consumir a cota da conta. Os pedidos ficarão para conferência.',
      reimportar ? 'Reimportar' : 'Processar', () => enviar(true));
  };
  exibir();
  if (acompanhando) acompanhar(live.processamento);
};
