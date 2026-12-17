// Somente para a demonstração local.
if (!VZ.api.http) {
(() => {
  const { $, db, esc, avatar, i } = VZ;
  let aba = 'todas';

  const vincular = (perfil = '', c) => VZ.vincular(perfil, render, c);
  $('#vincular').onclick = () => vincular();
  function render() {
    const pendentes = VZ.pendentes(),
      filtro = VZ.norm($('#buscar').value).replace(/^@/, '');
    $('#abas').innerHTML = [
      ['todas', 'Cadastradas', db.clientes.length],
      ['pendentes', 'Perfis sem vínculo', pendentes.length],
    ]
      .map(
        ([k, n, total]) =>
          `<button class="aba ${aba === k ? 'ativa' : ''}" data-aba="${k}">${n}<span>${total}</span></button>`,
      )
      .join('');
    const lista =
      aba === 'todas'
        ? db.clientes.filter((c) => VZ.norm([c.nome, ...c.perfis].join(' ')).includes(filtro))
        : pendentes.filter((p) => p.includes(filtro));
    $('#total').textContent = lista.length + ' registro(s)';
    VZ.paginar($('#clientes'), lista, (pagina) => {
      if (!pagina.length)
        return VZ.vazio(
          'Nenhum registro encontrado',
          filtro ? 'Tente outro nome ou perfil.' : 'Os registros aparecerão aqui.',
        );
      if (aba === 'pendentes')
        return VZ.tabela(
          ['Perfil', 'Última live', 'Ação'],
          pagina.map(
            (p) => `<tr>
        <td><strong>@${esc(p)}</strong></td><td>${esc(VZ.lista().find((l) => l.itens.some((i) => i.perfil === p))?.titulo)}</td>
        <td><button class="botao pequeno" data-vincular="${esc(p)}">Vincular</button></td></tr>`,
          ),
        );
      return VZ.tabela(
        ['Cliente', 'Instagram', 'Contato Bling', 'Ação'],
        pagina.map(
          (c) => `<tr>
        <td><button class="linha" data-cliente="${c.id}">${avatar(c.nome)}<b>${esc(c.nome)}</b></button></td>
        <td class="quebrar">${c.perfis.map((p) => '@' + esc(p)).join(', ') || 'Sem perfil'}</td>
        <td>${c.contato ? VZ.rotulo('Simulado', 'verde') : VZ.rotulo('Sem contato', 'laranja')}</td>
        <td><button class="botao pequeno" data-cliente="${c.id}">Detalhes ${i('chevron-right')}</button></td></tr>`,
        ),
      );
    });
  }
  function detalhes(id) {
    const c = db.clientes.find((c) => String(c.id) === id);
    if (!c) return;
    const el = VZ.modal(
      c.nome,
      `<div class="pilha"><div class="linha">${avatar(c.nome)}
      <div><h3>${esc(c.nome)}</h3><p class="dica">${esc(c.contato ? 'Contato fictício ' + c.contato : 'Sem contato Bling')}</p></div></div>
      <div><h3>Perfis do Instagram</h3>${
        c.perfis
          .map(
            (p) => `<div class="item-lista"><div>@${esc(p)}</div>
        <button class="botao pequeno" data-remover="${esc(p)}">${i('unlink')} Desvincular</button></div>`,
          )
          .join('') || '<p class="dica">Nenhum perfil associado.</p>'
      }</div>
      <button class="botao" id="adicionar-perfil">${i('plus')} Adicionar perfil</button></div>`,
    );
    $('#adicionar-perfil', el).onclick = () => {
      el.close();
      vincular('', c);
    };
    el.querySelectorAll('[data-remover]').forEach(
      (b) =>
        (b.onclick = () =>
          VZ.confirmar(
            'Remover vínculo?',
            'Os pedidos em aberto deste perfil voltarão para conferência.',
            'Desvincular',
            () => {
              c.perfis = c.perfis.filter((p) => p !== b.dataset.remover);
              VZ.gravar('Vínculo removido');
              VZ.atualizarAvisos();
              el.close();
              render();
              VZ.toast('Vínculo removido.');
            },
          )),
    );
  }
  $('#area').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.aba) {
      aba = b.dataset.aba;
      $('#buscar').value = '';
      render();
    }
    if (b.dataset.cliente) detalhes(b.dataset.cliente);
    if (b.dataset.vincular) vincular(b.dataset.vincular);
  };
  $('#buscar').oninput = render;
  render();
  if (VZ.param('cliente')) detalhes(VZ.param('cliente'));
})();
}
