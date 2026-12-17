// Somente para a demonstração local.
if (!VZ.api.http) {
// O mesmo diálogo é usado em Clientes e na Conferência.
(() => {
  const { $, i, esc, db, modal, avatar } = VZ;
  const simulado = [
    { nome: 'Mariana Sol', contato: 'DEMO-2050' },
    { nome: 'Luiza Luz', contato: 'DEMO-2051' },
    { nome: 'Fernanda Luz', contato: 'DEMO-2052' },
    { nome: 'Renata Almeida', contato: 'DEMO-2053' },
  ];
  VZ.pendentes = () =>
    [...new Set(db.lives.flatMap((l) => l.itens.map((i) => i.perfil)))].filter(
      (p) => !VZ.cliente(p),
    );
  VZ.vincular = (perfil = '', depois = () => {}, clienteFixo = null) => {
    const el = modal(
      'Vincular perfil',
      `<form class="pilha">
      <label class="campo">Instagram
        <input name="perfil" placeholder="@perfil" value="${esc(perfil)}" ${perfil ? 'readonly' : ''} required maxlength="31" pattern="@?[A-Za-z0-9_.]{1,30}">
      </label>
      ${
        clienteFixo
          ? `<p>Cliente selecionada · <b>${esc(clienteFixo.nome)}</b></p>`
          : `
        <label class="campo">Origem do cadastro
          <select id="origem">
            <option value="local">Clientes cadastradas</option>
            <option value="bling">Contatos Bling · simulação</option>
            <option value="nova">Cadastrar apenas por nome</option>
          </select>
        </label>
        <div id="opcoes" class="pilha"></div>`
      }
      <p id="erro-vinculo" class="aviso alerta" role="alert" hidden></p>
      <div class="botoes"><button class="botao" type="button" data-fechar>Cancelar</button>
        <button class="botao principal">${i('link-2')} Vincular perfil</button></div>
    </form>`,
    );
    const erro = $('#erro-vinculo', el),
      origem = $('#origem', el);
    let selecionada = clienteFixo;
    function carregar() {
      selecionada = null;
      erro.hidden = true;
      const nova = origem.value === 'nova',
        bling = origem.value === 'bling';
      $('#opcoes', el).innerHTML = nova
        ? `<label class="campo">Nome<input name="nome" required maxlength="90" pattern=".*\\S.*" placeholder="Nome da cliente"></label>
        <p class="aviso alerta">Um cadastro sem contato do Bling mantém o pedido em exceção.</p>`
        : VZ.pesquisar(
            bling ? 'Buscar contato fictício' : 'Buscar pelo nome ou perfil',
            'pesquisar-cliente',
          ) + '<div class="opcoes" id="escolhas"></div>';
      if (nova) return;
      const lista = bling ? [...simulado, ...db.clientes.filter((c) => c.contato)] : db.clientes;
      const busca = $('#pesquisar-cliente', el);
      busca.oninput = () => {
        selecionada = null;
        const filtro = VZ.norm(busca.value).replace(/^@/, '');
        const encontrados = lista
          .filter((c) =>
            VZ.norm([c.nome, c.contato, ...(c.perfis || [])].join(' ')).includes(filtro),
          )
          .slice(0, 25);
        $('#escolhas', el).innerHTML =
          encontrados
            .map(
              (c, idx) => `<label class="opcao">${avatar(c.nome)}
          <span class="crescer">${esc(c.nome)}<small>${esc(c.contato || 'Sem contato')}</small></span>
          <input type="radio" name="selecionada" required value="${idx}"></label>`,
            )
            .join('') ||
          '<p class="dica">Sem resultados. Tente outro nome ou cadastre uma cliente.</p>';
        $('#escolhas', el).onchange = (e) => (selecionada = encontrados[Number(e.target.value)]);
      };
      busca.oninput();
    }
    if (origem) {
      origem.onchange = carregar;
      carregar();
    }
    $('form', el).onsubmit = (e) => {
      e.preventDefault();
      const form = new FormData(e.target),
        handle = VZ.perfil(form.get('perfil'));
      const anterior = VZ.cliente(handle);
      if (origem?.value === 'nova') selecionada = { nome: form.get('nome').trim(), contato: null };
      if (!selecionada?.nome) {
        erro.textContent = 'Selecione um cadastro.';
        erro.hidden = false;
        return;
      }
      const escolhida = selecionada;
      const aplicar = () => {
        let cliente = escolhida.id
          ? escolhida
          : db.clientes.find((c) => escolhida.contato && c.contato === escolhida.contato);
        if (!cliente) {
          cliente = { ...escolhida, id: VZ.id(), perfis: [] };
          db.clientes.unshift(cliente);
        }
        if (anterior) anterior.perfis = anterior.perfis.filter((p) => p !== handle);
        cliente.perfis.push(handle);
        VZ.gravar('Perfil vinculado');
        VZ.atualizarAvisos();
        el.close();
        depois();
        VZ.toast('Perfil vinculado à cliente.');
      };
      if (anterior && anterior.id !== escolhida.id)
        VZ.confirmar(
          'Alterar vínculo?',
          `@${handle} já está associado a ${anterior.nome}. A nova associação valerá para todos os pedidos em aberto.`,
          'Alterar vínculo',
          aplicar,
        );
      else aplicar();
    };
  };
})();
}
