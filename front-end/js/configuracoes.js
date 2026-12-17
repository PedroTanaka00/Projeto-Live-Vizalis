(() => {
  const { $, db, esc, rotulo, grupo, confirmar } = VZ;
  const abas = [...document.querySelectorAll('#area .aba')];
  let admin = false;
  let versao = 0;
  function render() {
    versao++;
    const hash = location.hash.slice(1);
    const aba = abas.some((a) => !a.hidden && a.hash.slice(1) === hash) ? hash : 'bling';
    for (const a of abas) a.classList.toggle('ativa', a.hash.slice(1) === aba);
    if (aba === 'bling') bling();
    if (aba === 'equipe') equipe(versao);
    if (aba === 'logs') atividades(versao);
  }
  function bling() {
    const id = versao;
    VZ.integracoes.montar($('#config'), admin, () => versao === id)
      .catch((erro) => falha(erro, id));
  }
  function falha(erro, id) {
    if (id !== versao) return;
    $('#config').innerHTML = `<div class="aviso erro">${esc(erro.message)}
      <button class="botao pequeno">Tentar novamente</button></div>`;
    $('#config button').onclick = render;
  }

  async function equipe(id) {
    const papeis = {
      admin: ['Administrador', 'roxo'],
      equipe: ['Equipe', 'verde'],
      pendente: ['Pendente', 'laranja'],
      revogado: ['Revogado', 'vermelho'],
    };
    const area = $('#config');
    area.innerHTML = '<p role="status">Consultando a equipe…</p>';
    try {
      const lista = await VZ.api.requisicao('admin/team');
      if (id !== versao) return;
      lista.sort((a, b) => Number(b.papel === 'pendente') - Number(a.papel === 'pendente'));
      area.innerHTML = `<section class="painel conteudo sessao-config acesso-equipe">
        <div class="entre"><h2>Acesso da equipe</h2>
          <button class="botao pequeno" id="atualizar-equipe">Atualizar</button></div>
        <p>Aprove os novos cadastros ou revogue o acesso de um membro. As alterações valem em todos os dispositivos.</p>
        <div>${lista.map((u) => `<div class="item-lista">
          ${VZ.avatar(u.nome)}<div><b>${esc(u.nome)}</b><small>${esc(u.email)}</small></div>
          ${rotulo(...papeis[u.papel])}
          ${u.papel === 'admin' ? '' : `<button class="botao pequeno" data-acesso="${esc(u.id)}">${u.aprovado ? 'Revogar acesso' : u.papel === 'revogado' ? 'Restaurar acesso' : 'Aprovar acesso'}</button>`}
        </div>`).join('')}</div></section>`;
      $('#atualizar-equipe').onclick = render;
      area.querySelectorAll('[data-acesso]').forEach((b) => {
        b.onclick = () => {
          const u = lista.find((m) => m.id === b.dataset.acesso);
          const aviso = u.aprovado
            ? `${u.nome} perderá o acesso ao painel e precisará de nova aprovação para voltar.`
            : `${u.nome} poderá acessar o sistema como membro da equipe.`;
          confirmar(b.textContent + '?', aviso, 'Confirmar', async () => {
            b.disabled = true;
            try {
              await VZ.api.requisicao('admin/team/' + u.id + '/staff-access', {
                metodo: 'POST', dados: { ativo: !u.aprovado },
              });
              VZ.toast(u.aprovado ? 'Acesso revogado.' : 'Acesso aprovado.');
              if (id === versao) render();
            } catch (erro) {
              VZ.toast(erro.message);
              if (id === versao) render();
            }
          });
        };
      });
    } catch (erro) {
      falha(erro, id);
    }
  }

  async function atividades(id) {
    const area = $('#config');
    area.innerHTML = '<p role="status">Consultando atividades…</p>';
    try {
      const [acessos, integracoes] = await Promise.all([
        admin ? VZ.api.requisicao('admin/atividades') : [],
        VZ.api.http ? VZ.api.requisicao('operation-logs') : [],
      ]);
      if (id !== versao) return;
      const linhas = (itens) => itens.map((log) => `<div class="item-lista">
        ${grupo('history')}<div><b>${esc(log.acao)}</b>
          <small>${log.codigo ? 'Falha · ' + esc(log.codigo) + ' · ' : ''}${esc([log.autor, log.alvo].filter(Boolean).join(' · ') || log.live || 'Sistema')}</small></div>
        <small>${new Date(log.hora).toLocaleString('pt-BR')}</small></div>`).join('') ||
        VZ.vazio('Nenhuma atividade registrada', '', '', 'history');
      area.innerHTML = `<div class="pilha">
        <section class="painel conteudo sessao-config"><h2>Integrações</h2>
          <p>Últimas 30 operações do Bling e do Gemini.</p><div>${linhas(integracoes)}</div></section>
        ${admin ? `<section class="painel conteudo sessao-config"><h2>Contas e acessos</h2>
          <p>Últimas 30 operações registradas no servidor.</p><div>${linhas(acessos)}</div></section>` : ''}
        <section class="painel conteudo sessao-config"><h2>Atividades da demonstração</h2>
          <p>Últimas 30 operações deste navegador.</p><div>${linhas(db.logs)}</div></section></div>`;
    } catch (erro) {
      falha(erro, id);
    }
  }

  const abaEquipe = $('a[href="#equipe"]');
  abaEquipe.hidden = true;
  VZ.contaPronta.then((conta) => {
    admin = conta?.papel === 'admin';
    abaEquipe.hidden = !admin;
    if (!admin && location.hash === '#equipe') history.replaceState(null, '', '#bling');
    window.addEventListener('hashchange', render);
    render();
  });
})();
