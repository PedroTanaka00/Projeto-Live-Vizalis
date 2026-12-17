// A autorização de cada página e operação é conferida pelo Django.
(() => {
  const { $, i, api } = VZ;
  const tela = $('#conta').dataset.tela;
  const form = $('#form-acesso');
  const enviar = form.querySelector('[type="submit"]');
  const retorno = $('#retorno');
  const senhas = [...form.querySelectorAll('.senha input')];
  const parametros = new URLSearchParams(location.hash.slice(1));
  const link = { uid: parametros.get('uid'), token: parametros.get('token') };

  function avisar(texto, erro = false) {
    retorno.hidden = !texto;
    retorno.textContent = texto;
    retorno.classList.toggle('erro', erro);
  }

  function destino(conta) {
    location.replace(conta.aprovado ? 'index.html' : 'aguardando-aprovacao.html');
  }

  function solicitarLink() {
    enviar.hidden = true;
    senhas.forEach((s) => (s.closest('label').hidden = true));
    avisar('Você precisa de um link de recuperação válido para alterar a senha.', true);
    const novo = document.createElement('a');
    novo.className = 'botao principal';
    novo.href = 'recuperar-senha.html';
    novo.textContent = 'Solicitar novo link';
    form.append(novo);
  }

  form.querySelectorAll('.senha button').forEach((b, j) => {
    b.onclick = () => {
      const mostrar = senhas[j].type === 'password';
      senhas[j].type = mostrar ? 'text' : 'password';
      b.innerHTML = i(mostrar ? 'eye-off' : 'eye');
      b.setAttribute('aria-label', mostrar ? 'Ocultar senha' : 'Mostrar senha');
    };
  });
  if (senhas.length > 1)
    form.oninput = () =>
      senhas[1].setCustomValidity(
        senhas[1].value === senhas[0].value ? '' : 'As senhas não coincidem.',
      );

  async function verificar(manual) {
    const conta = await api.requisicao('me');
    if (conta.aprovado) return destino(conta);
    $('#pendente').textContent = 'Acesso pendente para ' + conta.email;
    if (manual) avisar('Seu acesso ainda aguarda aprovação.');
  }

  form.onsubmit = async (evento) => {
    evento.preventDefault();
    if (enviar.disabled || enviar.hidden) return;
    enviar.disabled = true;
    avisar('');
    try {
      if (tela === 'aguardando-aprovacao') return await verificar(true);
      const dados = Object.fromEntries(new FormData(form));
      if (tela === 'redefinir-senha') Object.assign(dados, link);
      const resposta = await api.requisicao('auth/' + tela, { metodo: 'POST', dados });
      form.reset();
      if (tela === 'login' || tela === 'cadastro') return destino(resposta);
      if (tela === 'recuperar-senha') {
        const mensagem = resposta.local
          ? 'Se a conta puder recuperar a senha, abra o arquivo mais recente em .local/emails na pasta do projeto. O link vale por 30 minutos.'
          : 'Se a conta puder recuperar a senha, você receberá um link por e-mail. Verifique também a pasta de spam.';
        avisar(mensagem);
      }
      if (tela === 'redefinir-senha') location.replace('login.html#senha-alterada');
    } catch (erro) {
      if (erro.codigo === 'LINK_INVALIDO') solicitarLink();
      avisar(erro.message, true);
    } finally {
      enviar.disabled = false;
    }
  };

  if (!api.http) {
    enviar.disabled = true;
    avisar('Para usar sua conta, abra o Vizalis pelo servidor Django.', true);
    return;
  }
  // Só permita enviar depois que o formulário já estiver ligado à API.
  enviar.disabled = false;
  if (tela === 'cadastro') {
    api.requisicao('auth/inicial').then(({ primeiro }) => {
      if (!primeiro) return;
      $('#conta header p').textContent =
        'Você vai criar a primeira conta deste ambiente local. Ela será administradora e poderá aprovar a equipe.';
      enviar.innerHTML = 'Criar conta administradora ' + i('arrow-right');
    }).catch((erro) => avisar(erro.message, true));
  }
  if (tela === 'aguardando-aprovacao') {
    $('#sair').onclick = () => api.sair().catch((erro) => avisar(erro.message, true));
    verificar(false).catch((erro) => avisar(erro.message, true));
    setInterval(() => {
      if (!document.hidden && !enviar.disabled)
        verificar(false).catch((erro) => avisar(erro.message, true));
    }, 30000);
  }
  if (tela === 'redefinir-senha') {
    if (!link.uid || !link.token) solicitarLink();
    else history.replaceState(null, '', location.pathname);
  }
  if (tela === 'login' && location.hash === '#senha-alterada') {
    avisar('Senha alterada com sucesso. Entre com a nova senha.');
    history.replaceState(null, '', location.pathname);
  }
})();
