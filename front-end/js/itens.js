// Inclusão e edição preservam a sequência original, inclusive em itens manuais.
VZ.editarItem = function (live, { item = null, perfil = '', comentario = null }, salvar) {
  const { $, esc, i } = VZ;
  const el = VZ.modal(
    item ? 'Editar item' : 'Adicionar item',
    `<form class="pilha">
    ${comentario ? `<p class="aviso">#${comentario.seq} · ${esc(comentario.texto)}</p>` : ''}
    <label class="campo">Perfil do Instagram
      <input name="perfil" value="${esc(perfil)}" required maxlength="31" pattern="@?[A-Za-z0-9_.]{1,30}" ${perfil ? 'readonly' : ''} placeholder="@perfil">
    </label>
    <div class="campos">
      <label class="campo">Código
        <input name="codigo" list="codigos" value="${esc(item?.codigo)}" required pattern=".*\\S.*" maxlength="80" placeholder="BR123" autocomplete="off">
        <datalist id="codigos">${(VZ.lives.real ? [] : VZ.catalogo).map((p) => `<option value="${p.codigo}">${p.nome}</option>`).join('')}</datalist>
      </label>
      <label class="campo">Quantidade<input type="number" min="1" max="99" name="qtd" value="${item?.qtd || 1}" required></label>
    </div>
    <label class="campo">Variação<input name="variacao" maxlength="100" value="${esc(item?.variacao)}" placeholder="Cor ou tamanho"><small id="produto"></small></label>
    <p class="aviso alerta" id="erro-item" hidden></p>
    <div class="botoes"><button type="button" class="botao" data-fechar>Cancelar</button>
      <button class="botao principal">${i('check')} Salvar item</button></div>
  </form>`,
  );
  const codigo = $('[name="codigo"]', el);
  codigo.oninput = () => {
    if (VZ.lives.real) {
      $('#produto', el).textContent = 'A conferência verifica o código e a variação no Bling após salvar.';
      return;
    }
    const p = VZ.catalogo.find((p) => p.codigo === codigo.value.trim().toUpperCase());
    $('#produto', el).textContent = p
      ? p.nome + ' · ' + (p.opcoes.join(' / ') || 'Sem variação')
      : 'O catálogo de demonstração tem oito produtos. Selecione um código da lista.';
  };
  codigo.oninput();
  $('form', el).onsubmit = async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    const novo = {
      perfil: VZ.perfil(form.get('perfil')),
      qtd: Number(form.get('qtd')),
      codigo: form.get('codigo').trim().toUpperCase(),
      variacao: form.get('variacao').trim(),
      manual: true,
    };
    if (VZ.lives.real) {
      const dados = { codigo: novo.codigo, variacao: novo.variacao, quantidade: novo.qtd };
      if (!item) dados.perfil = novo.perfil;
      if (comentario) dados.comentario = comentario.id;
      const rota = item ? 'order-items/' + item.id : 'order-items';
      const botao = $('button.principal', el);
      const erro = $('#erro-item', el);
      erro.hidden = true;
      botao.disabled = true;
      const ok = await VZ.conferencia.executar(live, rota, item ? 'PATCH' : 'POST', dados, erro);
      botao.disabled = false;
      if (ok) {
        el.close();
        salvar(item ? 'Item atualizado' : 'Item adicionado');
      }
      return;
    }
    if (live.enviados.some((p) => p.perfil === novo.perfil)) {
      const erro = $('#erro-item', el);
      erro.hidden = false;
      erro.textContent = 'O pedido deste perfil já foi enviado.';
      return;
    }
    if (item)
      Object.assign(
        live.itens.find((it) => it.id === item.id),
        novo,
      );
    else {
      const seq =
        comentario?.seq ||
        live.itens.reduce((maior, it) => Math.max(maior, it.seq), live.comentarios.length) + 1;
      const duplicado = live.itens.some(
        (it) =>
          it.perfil === novo.perfil &&
          it.codigo === novo.codigo &&
          VZ.norm(it.variacao) === VZ.norm(novo.variacao),
      );
      live.itens.push({ ...novo, seq, id: VZ.id(), duplicado });
    }
    el.close();
    salvar(item ? 'Item atualizado' : 'Item adicionado');
  };
};
