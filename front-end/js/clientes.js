(() => {
  if (!VZ.api.http) return;
  const { $, i, esc, avatar, modal, confirmar, toast, tabela, vazio } = VZ;
  const { requisicao } = VZ.api;
  const alvo = $('#clientes');
  const busca = $('#buscar');
  let aba = 'todas', pagina = 1, atraso, consulta;
  $('.titulo p').textContent = 'Cadastros compartilhados com a equipe e salvos no servidor.';
  $('#nova-cliente').hidden = false;
  $('#nova-cliente').onclick = () => VZ.novaCliente(reabrir);
  $('#vincular').onclick = () => VZ.vincular('', render);
  busca.placeholder = 'Nome, @perfil ou CPF/CNPJ';
  busca.setAttribute('aria-label', busca.placeholder);
  busca.maxLength = 160;
  busca.autocomplete = 'off';

  function linhas(itens) {
    if (!itens.length) {
      if (busca.value.trim()) return vazio('Nenhum resultado', 'Tente mudar os termos da busca.');
      return aba === 'pendentes'
        ? vazio('Nenhum perfil pendente', 'Perfis sem vínculo de pedidos em aberto aparecerão aqui.', '', 'check')
        : vazio('Nenhuma cliente cadastrada', 'Use Nova cliente ou vincule um perfil para começar.', '', 'users');
    }
    if (aba === 'pendentes') return tabela(['Perfil', 'Última live', 'Ação'],
      itens.map((p) => `<tr><td><strong>@${esc(p.perfil)}</strong></td><td>${esc(p.live)}</td>
        <td><button class="botao pequeno" data-vincular="${esc(p.perfil)}">Vincular</button></td></tr>`));
    return tabela(['Cliente', 'Instagram', 'Contato Bling', 'Ação'],
      itens.map((c) => `<tr>
        <td><button class="linha" data-cliente="${esc(c.id)}">${avatar(c.nome)}
          <span class="quebrar"><b>${esc(c.nome)}</b><small>${esc(c.documento)}</small></span></button></td>
        <td class="quebrar">${c.perfis.map((p) => '@' + esc(p)).join(', ') || 'Sem perfil'}</td>
        <td>${c.contato ? VZ.rotulo('Vinculado', 'verde') : VZ.rotulo('Sem contato', 'laranja')}</td>
        <td><button class="botao pequeno" data-cliente="${esc(c.id)}">Detalhes ${i('chevron-right')}</button></td>
      </tr>`));
  }

  async function render() {
    clearTimeout(atraso);
    consulta?.abort();
    consulta = new AbortController();
    const { signal } = consulta;
    alvo.setAttribute('aria-busy', 'true');
    $('#total').textContent = 'Buscando…';
    try {
      const r = await requisicao('customers/search', {
        metodo: 'POST', dados: { q: busca.value.trim(), aba, pagina }, signal,
      });
      if (signal.aborted) return;
      pagina = r.pagina;
      $('#abas').innerHTML = [
        ['todas', 'Cadastradas', r.cadastradas],
        ['pendentes', 'Perfis sem vínculo', r.pendentes],
      ].map(([k, n, total]) =>
        `<button class="aba ${aba === k ? 'ativa' : ''}" data-aba="${k}">${n}<span>${total}</span></button>`,
      ).join('');
      $('#total').textContent = r.total + (r.total === 1 ? ' registro' : ' registros');
      alvo.innerHTML = linhas(r.itens) + (r.paginas > 1 ? `<div class="paginacao">
        <span>Página ${pagina} de ${r.paginas}</span>
        <button class="icone" data-pag="-1" aria-label="Anterior" ${pagina === 1 ? 'disabled' : ''}>${i('chevron-left')}</button>
        <button class="icone" data-pag="1" aria-label="Próxima" ${pagina === r.paginas ? 'disabled' : ''}>${i('chevron-right')}</button></div>` : '');
    } catch (e) {
      if (signal.aborted) return;
      $('#total').textContent = '';
      alvo.innerHTML = vazio('Falha ao carregar clientes', e.message,
        '<button class="botao" data-repetir>Tentar novamente</button>');
    } finally {
      if (!signal.aborted) alvo.removeAttribute('aria-busy');
    }
  }
  function reabrir(c) {
    render();
    detalhes(c.id);
  }
  async function detalhes(id) {
    if (!/^[a-f0-9-]{36}$/i.test(id)) return toast('Cadastro inválido.');
    const rota = 'customers/' + id;
    let c;
    try {
      c = await requisicao(rota);
    } catch (e) {
      return toast(e.message);
    }
    const el = modal('Detalhes da cliente', `<div class="pilha">
      <div class="entre"><div class="linha">${avatar(c.nome)}
      <div class="quebrar"><h3>${esc(c.nome)}</h3>
        <p class="dica">${esc(c.contato ? 'Contato Bling ' + c.contato : 'Sem contato Bling')}
          ${c.documento ? ' · ' + esc(c.documento) : ''}</p></div></div>
        <button class="botao pequeno" id="editar-nome">Editar nome</button></div>
      <form id="alterar-nome" class="pilha" hidden>
        <label class="campo">Nome da cliente<input name="nome" required maxlength="160" value="${esc(c.nome)}"></label>
        <button type="submit" class="botao principal">Salvar nome</button></form>
      ${c.contato ? '' : '<button class="botao" id="associar-bling">Associar contato Bling</button>'}
      <div><h3>Perfis do Instagram</h3>${c.perfis.map((p) =>
        `<div class="item-lista"><div class="quebrar">@${esc(p)}</div>
        <button class="botao pequeno" data-remover="${esc(p)}">${i('unlink')} Desvincular</button></div>`
        ).join('') || '<p class="dica">Nenhum perfil associado.</p>'}</div>
      <button class="botao" id="adicionar-perfil">${i('plus')} Adicionar perfil</button>
      ${c.excluivel ? '<button class="botao pequeno" id="excluir-cliente">Excluir cadastro</button>' : ''}
      <p id="erro-cadastro" class="aviso alerta" role="alert" hidden></p></div>`);

    async function alterar(caminho, metodo, dados, mensagem, excluir = false) {
      const botoes = el.querySelectorAll('.corpo button');
      botoes.forEach((b) => { b.disabled = true; });
      try {
        await requisicao(caminho, { metodo, dados });
        el.close();
        toast(mensagem);
        if (excluir) render();
        else reabrir(c);
      } catch (e) {
        const aviso = $('#erro-cadastro', el);
        aviso.textContent = e.message;
        aviso.hidden = false;
        botoes.forEach((b) => { b.disabled = false; });
      }
    }
    const form = $('#alterar-nome', el);
    $('#editar-nome', el).onclick = () => {
      form.hidden = !form.hidden;
      if (!form.hidden) form.elements.nome.select();
    };
    form.onsubmit = (e) => {
      e.preventDefault();
      alterar(rota, 'PATCH', { nome: form.elements.nome.value.trim(), versao: c.versao }, 'Nome atualizado.');
    };
    $('#adicionar-perfil', el).onclick = () => {
      el.close();
      VZ.vincular('', reabrir, c);
    };
    if (!c.contato) $('#associar-bling', el).onclick = () => {
      el.close();
      VZ.associarContato(c, reabrir);
    };
    if (c.excluivel) $('#excluir-cliente', el).onclick = () =>
      confirmar('Excluir cadastro?', `Excluir ${c.nome} do Vizalis? Esta ação é permanente e preserva o contato no Bling.`,
        'Excluir', () => alterar(rota, 'DELETE', { versao: c.versao }, 'Cadastro excluído.', true));
    el.querySelectorAll('[data-remover]').forEach((b) => {
      const perfil = b.dataset.remover;
      b.onclick = () => confirmar('Desvincular perfil?',
        `Os pedidos em aberto de @${perfil} voltarão à conferência. O cadastro será mantido.`,
        'Desvincular', () => alterar('customer-links/unlink', 'DELETE',
          { perfil, vinculo: c.vinculos[perfil] }, 'Vínculo removido.'));
    });
  }
  $('#area').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.aba) {
      aba = b.dataset.aba;
      pagina = 1;
      busca.value = '';
      busca.placeholder = aba === 'todas' ? 'Nome, @perfil ou CPF/CNPJ' : 'Buscar por @perfil';
      busca.setAttribute('aria-label', busca.placeholder);
      alvo.replaceChildren();
      render();
    }
    if (b.dataset.cliente) detalhes(b.dataset.cliente);
    if (b.dataset.vincular) VZ.vincular(b.dataset.vincular, render);
    if (b.dataset.pag) {
      pagina += Number(b.dataset.pag);
      render();
    }
    if (b.hasAttribute('data-repetir')) render();
  };
  busca.oninput = () => {
    consulta?.abort();
    clearTimeout(atraso);
    pagina = 1;
    atraso = setTimeout(render, 250);
  };
  render();
  if (VZ.param('cliente')) detalhes(VZ.param('cliente'));
})();
