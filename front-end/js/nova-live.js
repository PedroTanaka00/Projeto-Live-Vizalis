(() => {
  const { $ } = VZ;
  const form = $('#form-live');
  const erro = $('#erro-live');
  const salvar = $('button[type=submit]', form);
  if (!$('#data').value) $('#data').value = VZ.dia();
  let chave = crypto.randomUUID?.();
  if (VZ.lives.real) {
    $('.apoio .aviso').textContent = 'A live será salva como rascunho e ficará disponível para a equipe.';
    form.oninput = () => { chave = crypto.randomUUID?.(); };
  }
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (salvar.disabled) return;
    const campos = new FormData(form);
    const titulo = campos.get('titulo').trim();
    const data = campos.get('data');
    if (!titulo) return;
    if (VZ.lives.real) {
      erro.hidden = true;
      const original = salvar.innerHTML;
      salvar.textContent = 'Salvando…';
      for (const el of form.elements) el.disabled = true;
      try {
        const live = await VZ.api.requisicao('lives', {
          metodo: 'POST', dados: { titulo, data, chave },
        });
        location.href = VZ.link('importar', live);
      } catch (e) {
        erro.textContent = e.message;
        erro.hidden = false;
        salvar.innerHTML = original;
        for (const el of form.elements) el.disabled = false;
      }
      return;
    }
    const live = {
      id: 'demo-local-' + VZ.id(), titulo, data, criada: Date.now(), cor: VZ.db.lives.length % 5,
      estado: 'rascunho', itens: [], comentarios: [], texto: '', enviados: [], estoque: {},
      inicializada: true,
    };
    VZ.db.lives.unshift(live);
    if (VZ.gravar('Live criada', live)) location.href = VZ.link('importar', live);
    else VZ.db.lives.shift();
  };
  salvar.disabled = false;
})();
