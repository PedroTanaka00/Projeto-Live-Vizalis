(() => {
  const { $, avatar, i, esc, api, modal, toast } = VZ;
  const botao = $('.perfil');
  let atual;
  const cargo = (u) => (u.papel === 'admin' ? 'Administrador' : 'Equipe');

  function trocarSenha() {
    const el = modal(
      'Alterar senha',
      `<form class="pilha" method="post">
        <label class="campo">Senha atual<input name="atual" type="password" autocomplete="current-password" maxlength="256" required></label>
        <label class="campo">Nova senha<input name="senha" type="password" autocomplete="new-password" minlength="8" maxlength="256" required></label>
        <label class="campo">Confirme a nova senha<input name="confirmacao" type="password" autocomplete="new-password" minlength="8" maxlength="256" required></label>
        <p class="dica" role="status">Use no mínimo oito caracteres. As outras sessões serão encerradas.</p>
        <button class="botao principal" type="submit">Salvar senha</button>
      </form>`,
    );
    const form = $('form', el);
    form.onsubmit = async (e) => {
      e.preventDefault();
      const salvar = $('button', form);
      if (salvar.disabled) return;
      salvar.disabled = true;
      try {
        await api.requisicao('auth/alterar-senha', {
          metodo: 'POST', dados: Object.fromEntries(new FormData(form)),
        });
        el.close();
        toast('Senha alterada com sucesso.');
      } catch (erro) {
        $('[role="status"]', form).textContent = erro.message;
      } finally {
        salvar.disabled = false;
      }
    };
  }

  function abrir() {
    const usuario = atual;
    const el = modal(
      'Minha conta',
      `<div class="linha dados-conta">${avatar(usuario.nome)}
        <div><b>${esc(usuario.nome)}</b><p class="secundario menor">${esc(usuario.email)} · ${cargo(usuario)}</p></div>
      </div>
      <hr class="divisor">
      ${usuario.papel === 'admin' ? `<a class="item-lista" href="configuracoes.html#equipe">${i('users')} Gerenciar equipe</a>` : ''}
      <button class="item-lista" id="alterar-senha">${i('shield-check')} Alterar senha</button>
      <button class="item-lista" id="sair">${i('log-out')} Sair da conta</button>
      <p class="dica" role="status"></p>`,
    );
    $('#alterar-senha', el).onclick = () => {
      el.close();
      trocarSenha();
    };
    $('#sair', el).onclick = async (e) => {
      const sair = e.currentTarget;
      sair.disabled = true;
      try {
        await api.sair();
      } catch (erro) {
        $('[role="status"]', el).textContent = erro.message;
        sair.disabled = false;
      }
    };
  }

  async function consultar() {
    if (!api.http) {
      botao.textContent = 'Prévia local';
      return null;
    }
    try {
      const u = await api.requisicao('me');
      if (!u.aprovado) {
        location.replace('aguardando-aprovacao.html');
        return null;
      }
      if (atual && (atual.id !== u.id || atual.papel !== u.papel)) {
        location.reload();
        return null;
      }
      atual = u;
      botao.innerHTML = `${avatar(u.nome)}<span><b>${esc(u.nome)}</b><small>${cargo(u)}</small></span>${i('chevron-down')}`;
      botao.onclick = abrir;
      botao.disabled = false;
      return u;
    } catch (erro) {
      if (erro.codigo !== 'SESSAO_NECESSARIA') {
        toast(erro.message);
        botao.disabled = false;
        botao.textContent = 'Reconectar';
        botao.onclick = () => location.reload();
      }
      return null;
    }
  }

  VZ.contaPronta = consultar();
  if (api.http && (document.body.dataset.pagina !== 'configuracoes' || ['#equipe', '#logs'].includes(location.hash))) {
    VZ.contaPronta.then(async (u) => {
      if (!u) return;
      const status = $('.conexao small');
      try {
        const bling = await api.requisicao('bling/status');
        status.textContent = bling.conectado ? 'Conectado' : 'Desconectado';
      } catch {
        status.textContent = 'Indisponível';
      }
    });
  }
  if (api.http) {
    const revalidar = () => {
      if (!document.hidden) consultar();
    };
    document.addEventListener('visibilitychange', revalidar);
    setInterval(revalidar, 30000);
  }
})();
