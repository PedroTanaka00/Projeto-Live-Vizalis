// Cadastro compartilhado entre Clientes e a Conferência.
(() => {
  if (!VZ.api.http) return;
  const { $, i, esc, modal, avatar, confirmar } = VZ;
  const enviar = (rota, dados, signal) => VZ.api.requisicao(rota, { metodo: 'POST', dados, signal });

  function formulario({ perfil = '', depois, fixa, criar = false, associar = false }) {
    const vincular = !criar && !associar;
    const titulo = vincular ? 'Vincular perfil' : associar ? 'Associar contato Bling' : 'Nova cliente';
    const conferencia = document.body.dataset.pagina === 'conferencia' && !VZ.lives?.real;
    const el = modal(titulo, `<form class="pilha" autocomplete="off">
      ${conferencia ? '<p class="aviso alerta">Esta live é uma demonstração. Ao confirmar, você salvará o vínculo no cadastro real da equipe.</p>' : ''}
      ${vincular ? `<label class="campo">Instagram
        <input name="perfil" placeholder="@perfil" value="${esc(perfil)}" ${perfil ? 'readonly' : ''}
          required maxlength="31" pattern="@?[A-Za-z0-9_.]{1,30}">
      </label>` : ''}
      ${fixa ? `<p>Cliente selecionada · <b>${esc(fixa.nome)}</b></p>` : `
        <label class="campo">Origem do cadastro
          <select id="origem">
            ${criar ? '' : '<option value="local">Clientes cadastradas</option>'}
            <option value="nova">Cadastrar apenas por nome</option>
            <option value="bling">Contatos do Bling</option>
          </select>
        </label>`}
      ${associar ? '<p class="dica">O cadastro receberá o nome e o documento do Bling. Os perfis serão mantidos.</p>' : ''}
      <div id="opcoes" class="pilha"></div>
      <p id="erro-vinculo" class="aviso alerta" role="alert" hidden></p>
      <div class="botoes"><button class="botao" type="button" data-fechar>Cancelar</button>
        <button type="submit" class="botao principal">${i(vincular ? 'link-2' : 'check')} ${criar ? 'Cadastrar' : titulo}</button></div>
    </form>`);
    const form = $('form', el);
    const erro = $('#erro-vinculo', el);
    const origem = $('#origem', el);
    const opcoes = $('#opcoes', el);
    const botao = $('button[type=submit]', el);
    let escolhida, atraso, consulta;
    function cancelar() {
      clearTimeout(atraso);
      consulta?.abort();
      escolhida = null;
      erro.hidden = true;
    }
    function alerta(mensagem) {
      erro.textContent = mensagem;
      erro.hidden = false;
    }
    el.addEventListener('close', cancelar);
    function carregar() {
      cancelar();
      if (origem?.value === 'nova') {
        opcoes.innerHTML = `<label class="campo">Nome da cliente
          <input name="nome" required maxlength="160" pattern=".*\\S.*" placeholder="Nome completo">
          </label><p class="aviso alerta">Sem contato do Bling, o pedido fica em exceção até a associação.</p>`;
        return;
      }
      const bling = associar || origem?.value === 'bling';
      const dica = bling ? 'Nome ou CPF/CNPJ completo' : 'Nome, @perfil ou CPF/CNPJ';
      opcoes.innerHTML = `<div class="acoes">${VZ.pesquisar(dica, 'pesquisar-cliente')}
        ${bling ? '<button type="button" class="botao pequeno" id="buscar-bling">Buscar no Bling</button>' : ''}
        </div><div id="escolhas" class="opcoes" aria-live="polite"></div><div id="navegar"></div>`;
      const busca = $('#pesquisar-cliente', el);
      const lista = $('#escolhas', el);
      const navegar = $('#navegar', el);
      busca.maxLength = 160;
      async function pesquisar(pagina = 1) {
        cancelar();
        const q = busca.value.trim();
        if (bling && q.length < 2) return alerta('Digite pelo menos duas letras ou o documento completo.');
        consulta = new AbortController();
        const { signal } = consulta;
        lista.textContent = 'Buscando…';
        navegar.replaceChildren();
        try {
          const r = await enviar(bling ? 'bling/contacts' : 'customers/search', { q, pagina }, signal);
          if (signal.aborted) return;
          lista.innerHTML = r.itens.map((c, idx) => {
            const info = [c.contato ? 'Bling ' + c.contato : 'Sem contato', c.documento,
              c.perfis?.map((p) => '@' + p).join(', ')].filter(Boolean).join(' · ');
            return `<label class="opcao">${avatar(c.nome)}
              <span class="crescer quebrar">${esc(c.nome)}<small>${esc(info)}</small></span>
              <input type="radio" name="selecionada" value="${idx}"></label>`;
          }).join('') || '<p class="dica">Nenhum resultado. Tente outra busca.</p>';
          lista.onchange = (e) => { escolhida = r.itens[Number(e.target.value)]; };
          const mais = bling ? r.mais : r.pagina < r.paginas;
          if (r.pagina > 1 || mais) {
            navegar.innerHTML = `<div class="paginacao"><span>Página ${r.pagina}</span>
              <button type="button" class="icone" data-passo="-1" aria-label="Anterior" ${r.pagina === 1 ? 'disabled' : ''}>${i('chevron-left')}</button>
              <button type="button" class="icone" data-passo="1" aria-label="Próxima" ${mais ? '' : 'disabled'}>${i('chevron-right')}</button></div>`;
            navegar.onclick = (e) => {
              const passo = e.target.closest('[data-passo]')?.dataset.passo;
              if (passo) pesquisar(r.pagina + Number(passo));
            };
          }
        } catch (e) {
          if (!signal.aborted) {
            lista.replaceChildren();
            alerta(e.message);
          }
        }
      }
      busca.oninput = () => {
        cancelar();
        lista.replaceChildren();
        navegar.replaceChildren();
        if (!bling) atraso = setTimeout(pesquisar, 250);
      };
      busca.onkeydown = (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          pesquisar();
        }
      };
      if (bling) {
        $('#buscar-bling', el).onclick = () => pesquisar();
        lista.innerHTML = '<p class="dica">Pesquise para consultar os contatos do Bling.</p>';
      } else pesquisar();
    }
    if (origem) origem.onchange = carregar;
    if (!fixa || associar) carregar();
    async function salvar(rota, dados) {
      if (botao.disabled) return;
      botao.disabled = true;
      erro.hidden = true;
      try {
        const c = await enviar(rota, dados);
        el.close();
        if (conferencia) {
          VZ.registrarVinculoLive(dados.perfil, c);
          depois();
        } else depois(c);
        VZ.toast(vincular ? 'Perfil vinculado à cliente.' : 'Cadastro salvo.');
      } catch (e) {
        if (e.codigo === 'CONFIRMAR_TRANSFERENCIA' && e.vinculo) {
          confirmar('Transferir perfil?',
            `@${dados.perfil} já pertence a ${e.vinculo.nome}. Transferir para ${fixa?.nome || dados.nome || escolhida?.nome} em todos os pedidos em aberto?`,
            'Transferir', () => salvar(rota, { ...dados, anterior: e.vinculo.id }));
        } else alerta(e.message);
      } finally {
        botao.disabled = false;
      }
    }
    form.onsubmit = (e) => {
      e.preventDefault();
      const campos = new FormData(form);
      let dados;
      if (fixa && !associar) dados = { cliente: fixa.id };
      else if (origem?.value === 'nova') dados = { nome: campos.get('nome').trim() };
      else if (!escolhida) return alerta('Selecione um cadastro para continuar.');
      else if (origem?.value === 'local') dados = { cliente: escolhida.id };
      else dados = { contato: escolhida.contato };
      if (associar) {
        confirmar('Confirmar contato?', `Associar ${fixa.nome} a ${escolhida.nome} no Bling e atualizar os pedidos em aberto?`,
          'Associar', () => salvar('customers/' + fixa.id + '/bling', { ...dados, versao: fixa.versao }));
      } else if (criar) salvar('customers', dados);
      else salvar('customer-links', { ...dados, perfil: VZ.perfil(campos.get('perfil')) });
    };
  }
  VZ.vincular = (perfil = '', depois = () => {}, fixa) => formulario({ perfil, depois, fixa });
  VZ.novaCliente = (depois) => formulario({ depois, criar: true });
  VZ.associarContato = (fixa, depois) => formulario({ fixa, depois, associar: true });
})();
