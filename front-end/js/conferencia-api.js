// A conferência e a espera da equipe exibem o mesmo cálculo publicado pelo servidor.
(() => {
  const { $, link, api } = VZ;
  const motivos = {
    cliente_nao_identificada: 'Cliente não identificada',
    cliente_sem_bling: 'Cliente sem contato Bling',
    comentario_ambiguo: 'Comentário para revisar',
    possivel_duplicidade: 'Possível duplicidade',
    estoque_pendente: 'Aguardando consulta de estoque',
    sem_bling: 'Sem consulta ao Bling',
    erro_bling: 'Falha ao consultar o Bling',
    nao_encontrado: 'Código não encontrado',
    variacao: 'Confira a variação',
    parcial: 'Quantidade atendida parcialmente',
    total_invalido: 'Verifique os valores dos produtos',
  };

  function aplicar(live, dados) {
    const porId = new Map(dados.itens.map((it) => [it.id, it]));
    const ambiguos = dados.comentarios.filter((c) => c.pendente);
    const porPerfil = new Map();
    for (const c of ambiguos) {
      if (!porPerfil.has(c.perfil)) porPerfil.set(c.perfil, []);
      porPerfil.get(c.perfil).push(c);
    }
    for (const p of dados.pedidos) {
      p.problemas = p.excecoes.map((k) => motivos[k] || k);
      if (p.envio.aviso) p.problemas.unshift(p.envio.aviso);
      p.total = Number(p.total);
      p.enviado = p.protegido || !dados.editavel;
      p.comentarios = porPerfil.get(p.perfil) || [];
      for (const c of p.comentarios) c.protegido = p.protegido;
      p.itens = p.itens.map((id) => porId.get(id));
      for (const it of p.itens) {
        it.cliente = p.cliente;
        if (it.preco !== null) it.preco = Number(it.preco);
        if (it.saldo !== null && ['atendido', 'parcial', 'espera'].includes(it.status))
          it.chave = it.produto;
      }
    }
    live.estado = dados.estado;
    live.versao = dados.versao;
    live.dados = { ...dados, ambiguos };
    live.comentarios = dados.comentarios;
    live.itens = dados.itens;
  }

  function informar(dados) {
    const el = $('#estado-estoque');
    const hora = dados.estoque_verificado_em;
    const falha = dados.erro || dados.itens.some((it) => it.status === 'erro_bling');
    const falta = dados.itens.some((it) => ['pendente', 'sem_bling'].includes(it.status));
    el.className = 'aviso';
    if (dados.processando && VZ.envio?.emCurso(dados.envio.progresso)) {
      el.textContent = VZ.envio.andamento(dados.envio.progresso, dados.worker);
    } else if (dados.processando) {
      el.textContent = 'A consulta está na fila. A tela será atualizada quando o processamento terminar.';
    } else if (!dados.conectado) {
      el.classList.add('alerta');
      el.textContent = hora
        ? 'Bling desconectado. Exibindo a consulta de ' + new Date(hora).toLocaleString('pt-BR') + '.'
        : 'Bling desconectado. Conecte em Configurações e use Reprocessar na Conferência para consultar preços e saldos.';
    } else if (falha || falta) {
      el.classList.add('alerta');
      el.textContent = (dados.erro === 'LIMITE' ? 'Limite de consultas atingido. Aguarde alguns instantes.'
        : falha ? 'Não foi possível consultar todos os produtos e saldos.' : 'Há itens sem consulta de estoque.')
        + ' Use Reprocessar na Conferência para consultar novamente.';
    } else if (hora) {
      el.className = 'dica';
      el.textContent = 'Consulta ao Bling em ' + new Date(hora).toLocaleString('pt-BR') +
        ' · A distribuição vale apenas para esta live e não reserva peças.';
    } else {
      el.className = 'dica';
      el.textContent = 'Nenhum item em aberto para consultar.';
    }
  }

  async function carregar(live) {
    const rota = 'lives/' + live.id + '/conference';
    const el = $('#estado-estoque');
    let dados = await api.requisicao(rota + '?aguardar=1');
    for (let n = 0; dados.processando && n < 8; n++) {
      el.textContent = VZ.envio?.emCurso(dados.envio.progresso)
        ? VZ.envio.andamento(dados.envio.progresso, dados.worker)
        : dados.worker ? 'Consultando produtos, preços e saldos no Bling…'
        : 'Aguardando o processador de estoque…';
      await new Promise((resolve) => setTimeout(resolve, 950));
      dados = await api.requisicao(rota + (n === 7 ? '' : '?aguardar=1'));
    }
    aplicar(live, dados);
    informar(dados);
    if (dados.processando) {
      // Permite consultar os itens mesmo se o worker estiver temporariamente offline.
      const acompanhar = async () => {
        try {
          const atual = await api.requisicao(rota + '?aguardar=1');
          if (!atual.processando) return location.reload();
          if (VZ.envio?.emCurso(atual.envio.progresso)) {
            el.textContent = VZ.envio.andamento(atual.envio.progresso, atual.worker);
            $('#resultado-envio').textContent = el.textContent;
          }
          setTimeout(acompanhar, atual.worker ? 2500 : 10000);
        } catch {
          el.textContent = 'Acompanhamento interrompido. Atualize a página para conferir o resultado.';
        }
      };
      setTimeout(acompanhar, 3000);
    }
  }

  async function abrir() {
    const area = $('#area');
    area.hidden = true;
    const live = await VZ.lives.abrir(area);
    area.hidden = false;
    if (!live) return;
    $('#estado-estoque').hidden = false;
    if ($('#nota-espera')) $('#nota-espera').textContent =
      'A fila segue a ordem dos comentários desta live. A equipe decide como entrar em contato com cada cliente.';
    if (!['conferencia', 'concluida'].includes(live.estado)) {
      const titulo = live.estado === 'interpretando' ? 'Interpretando comentários'
        : live.estado === 'rascunho' ? 'Esta live está em rascunho' : 'Confira a importação';
      area.innerHTML = VZ.vazio(titulo, 'Os pedidos aparecem após a interpretação dos comentários.',
        `<a class="botao principal" href="${link('importar', live)}">Abrir importação</a>`);
      return;
    }
    try {
      area.inert = true;
      await carregar(live);
      if (live.consultando_estoque && !live.dados.processando) await VZ.lives.carregar();
      return live;
    } catch (e) {
      area.innerHTML = VZ.vazio('Não foi possível abrir a conferência', e.message,
        '<button type="button" class="botao" data-repetir>Tentar novamente</button>');
      $('[data-repetir]', area).onclick = () => location.reload();
    } finally {
      area.inert = false;
    }
  }

  async function executar(live, rota, metodo = 'POST', campos = {}, erro, envio = false) {
    if (live.ocupada || !live.dados.editavel) return false;
    const area = $('#area');
    const el = $('#estado-estoque');
    live.ocupada = area.inert = true;
    let salvo = false;
    const dialogo = document.querySelector('dialog[open]:last-of-type');
    const mensagem = document.createElement('p');
    mensagem.setAttribute('role', 'status');
    mensagem.className = 'dica';
    mensagem.textContent = 'Salvando e atualizando a conferência…';
    dialogo?.append(mensagem);
    el.textContent = mensagem.textContent;
    try {
      await api.requisicao(envio ? rota : 'lives/' + live.id + '/' + rota, {
        metodo, dados: { ...campos, versao: live.versao },
      });
      salvo = true;
      await carregar(live);
      await VZ.lives.carregar();
      return true;
    } catch (e) {
      informar(live.dados);
      const texto = envio ? (e.codigo ? e.message : 'Confira o resultado antes de tentar um novo envio.') : salvo ? 'Alteração salva. Atualize a página para conferir o resultado.' : e.message;
      if (erro) {
        erro.textContent = texto;
        erro.hidden = false;
      } else VZ.toast(texto);
      if (salvo || envio || ['LIVE_ALTERADA', 'LIVE_EM_USO', 'LIVE_PROTEGIDA'].includes(e.codigo)) {
        el.textContent = texto + ' ';
        const botao = document.createElement('button');
        botao.className = 'link';
        botao.textContent = 'Atualizar página';
        botao.onclick = () => location.reload();
        el.append(botao);
      }
      return false;
    } finally {
      mensagem.remove();
      live.ocupada = area.inert = false;
    }
  }
  VZ.conferencia = { abrir, executar };
})();
