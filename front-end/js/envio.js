// Envio da equipe. A demonstração mantém suas ações locais na Conferência.
(() => {
  const { $, esc, i, preco, modal } = VZ;
  const operacoes = {
    enviar: 'Enviar ao Bling',
    consultar: 'Localizar venda no Bling',
    situacao: 'Atualizar situação no Bling',
  };
  const emCurso = (r) => ['aguardando', 'executando'].includes(r?.estado);

  function andamento(r, worker) {
    if (!r) return '';
    if (emCurso(r)) {
      const fase = worker ? 'Processando vendas' : 'Aguardando o processador';
      return `${fase} · ${r.concluidos || 0} de ${r.total} pedidos. Você pode sair e voltar.`;
    }
    const avisos = [];
    if (r.criados) avisos.push('Vendas criadas ' + r.criados);
    if (r.reutilizados) avisos.push('Já existentes ' + r.reutilizados);
    if (r.confirmados) avisos.push('Confirmadas ' + r.confirmados);
    if (r.situacoes) avisos.push('Situações atualizadas ' + r.situacoes);
    if (r.avisos) avisos.push('Situações pendentes ' + r.avisos);
    if (r.falhas) avisos.push('Falhas ' + r.falhas);
    if (r.erro) avisos.push(r.erro);
    return 'Última operação em ' + new Date(r.hora).toLocaleString('pt-BR') + ' · ' + avisos.join(' · ');
  }

  function montar(live, render) {
    const { envio, pedidos, editavel, worker } = live.dados;
    const botao = $('#enviar');
    const resumo = $('#resultado-envio');
    resumo.hidden = !envio.progresso;
    resumo.textContent = andamento(envio.progresso, worker);
    const lote = pedidos.filter((p) => ['enviar', 'consultar'].includes(p.envio.operacao));
    const pendencias = pedidos.filter((p) => p.envio.operacao === 'situacao').length;
    const quantidades = [
      lote.length === 1 ? '1 pedido na seleção' : lote.length + ' pedidos na seleção',
      pendencias ? 'Situações pendentes ' + pendencias + '. Abra os detalhes de cada venda.' : '',
      envio.motivo,
    ];
    $('#texto-envio').textContent = live.estado === 'concluida'
      ? 'Live concluída. Consulte as vendas na aba Enviados.'
      : quantidades.filter(Boolean).join(' · ');
    botao.disabled = !editavel || !envio.habilitado || !lote.length;
    botao.classList.toggle('principal', !botao.disabled);
    botao.innerHTML = i('send') + (lote.length && lote.every((p) => p.envio.operacao === 'consultar')
      ? ' Localizar vendas' : ' Enviar ao Bling');
    botao.onclick = () => confirmar(live, lote, render);
  }

  function detalhe(live, p) {
    const e = p.envio;
    const texto = [];
    if (e.id_bling) texto.push('Venda no Bling ' + (e.numero || e.id_bling));
    if (e.enviado_em) texto.push(new Date(e.enviado_em).toLocaleString('pt-BR'));
    if (e.tentativas) texto.push('Tentativas ' + e.tentativas);
    const pode = e.operacao && live.dados.editavel && live.dados.envio.habilitado;
    return `${texto.length ? `<p class="dica">${esc(texto.join(' · '))}</p>` : ''}
      ${e.referencia ? `<details><summary>Referência da venda</summary><p class="quebrar">${esc(e.referencia)}</p></details>` : ''}
      ${pode ? `<button id="enviar-pedido" class="botao">${i('send')} ${operacoes[e.operacao]}</button>` : ''}`;
  }

  function confirmar(live, lote, render, anterior = null) {
    if (!live.dados.editavel || !live.dados.envio.habilitado || !lote.length || live.ocupada) return;
    const individual = Boolean(anterior);
    const situacao = lote[0].envio.operacao === 'situacao';
    const novos = lote.filter((p) => p.envio.operacao === 'enviar');
    const consultas = lote.length - novos.length;
    const total = novos.reduce((s, p) => s + Math.round(p.total * 100), 0) / 100;
    const acao = situacao ? 'Atualizar situação' : novos.length ? 'Confirmar envio' : 'Localizar vendas';
    const el = modal(acao + ' no Bling', `<div class="pilha">
      ${situacao ? '<p>A venda já existe. Somente a situação selecionada será atualizada.</p>' : `
        ${novos.length ? `<p class="aviso alerta">Você autoriza a criação de até ${novos.length} ${novos.length === 1 ? 'venda real' : 'vendas reais'} no Bling, com total de ${preco(total)}. A situação da venda pode movimentar estoque.</p>` : ''}
        ${consultas ? `<p>Para ${consultas} ${consultas === 1 ? 'pedido' : 'pedidos'} sem confirmação, o sistema buscará a venda existente sem criar outra.</p>` : ''}
        <p class="dica">Apenas os itens atendidos entram na venda, sem frete. Confira abaixo a seleção completa, inclusive pedidos fora do filtro da tela.</p>`}
      <div>${lote.map((p) => `<div class="item-lista"><div class="quebrar"><b>${esc(p.cliente?.nome)}</b>
        <small>@${esc(p.perfil)} · ${operacoes[p.envio.operacao]}</small></div><b>${preco(p.total)}</b></div>`).join('')}</div>
      <div class="botoes"><button class="botao" data-fechar>Cancelar</button>
        <button id="confirmar-envio" class="botao principal">${acao}</button></div></div>`);
    $('#confirmar-envio', el).onclick = async (event) => {
      event.currentTarget.disabled = true;
      const selecao = individual ? { revisao: lote[0].envio.revisao }
        : { pedidos: Object.fromEntries(lote.map((p) => [p.id, p.envio.revisao])) };
      const rota = individual ? 'orders/' + lote[0].id + '/send' : 'lives/' + live.id + '/send';
      el.close();
      anterior?.close();
      if (await VZ.conferencia.executar(live, rota, 'POST', { ...selecao, confirmar: true }, null, true)) {
        render();
        $('#resultado-envio').scrollIntoView({ block: 'nearest' });
      }
    };
  }

  VZ.envio = { montar, detalhe, confirmar, emCurso, andamento };
})();
