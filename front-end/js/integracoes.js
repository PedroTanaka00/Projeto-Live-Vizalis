// A conexão, os resultados e o modo pertencem à loja e são lidos do Django.
(() => {
  const { api, esc, i, rotulo, grupo, confirmar, toast } = VZ;
  const etapas = [
    ['autenticacao', 'Autenticação'],
    ['clientes', 'Consulta de clientes'],
    ['produtos', 'Consulta de produto'],
    ['estoque', 'Saldo em estoque'],
    ['situacoes', 'Pedidos e situações de venda'],
  ];
  const data = (valor) => new Date(valor).toLocaleString('pt-BR');
  const post = (rota, dados = {}) => api.requisicao(rota, { metodo: 'POST', dados });
  const etiqueta = (registro) =>
    registro?.ok ? rotulo('Aprovado', 'verde') : registro ? rotulo('Falhou', 'vermelho') : rotulo('Pendente');

  async function montar(area, admin, ativa) {
    const $ = (seletor) => area.querySelector(seletor);
    let estado, codigo = '', executando = false;
    const aviso = new URLSearchParams(location.search).get('bling');
    if (aviso) history.replaceState(null, '', location.pathname + '#bling');
    area.innerHTML = '<p role="status">Consultando integrações…</p>';
    if (!api.http) {
      area.textContent = 'Abra o Vizalis pelo servidor Django para consultar as integrações.';
      return;
    }

    async function carregar() {
      estado = await api.requisicao('settings');
      codigo ||= estado.bling.testes.produtos?.codigo || '';
      desenhar();
    }
    function mensagem(texto, erro = false) {
      if (!ativa()) return;
      const alvo = $('#resultado-integracao');
      alvo.className = erro ? 'aviso erro' : 'aviso';
      alvo.textContent = texto;
      alvo.hidden = !texto;
      if (erro) alvo.scrollIntoView({ block: 'nearest' });
    }
    async function executar(texto, tarefa) {
      if (executando || !ativa()) return;
      executando = true;
      area.querySelectorAll('button,input,select').forEach((el) => (el.disabled = true));
      area.setAttribute('aria-busy', 'true');
      mensagem(texto);
      try {
        const resultado = await tarefa();
        if (!ativa()) return;
        await carregar();
        if (resultado) mensagem(resultado);
      } catch (erro) {
        if (!ativa()) return;
        try { await carregar(); } catch { desenhar(); }
        mensagem(erro.message, true);
      } finally {
        executando = false;
        area.removeAttribute('aria-busy');
      }
    }

    function instrucoes(b) {
      const local = estado.ambiente_local;
      return `<details class="guia-integracao" ${!b.configurado ? 'open' : ''}>
        <summary>Como configurar o Bling</summary>
        <p>Informe <code>BLING_CLIENT_ID</code> e <code>BLING_CLIENT_SECRET</code> ${local ? 'no arquivo privado <code>.local/integracoes.env</code>' : 'nas variáveis do servidor'}. Reinicie a aplicação após salvar.</p>
        <p>Endereço de retorno deste ambiente</p>
        <code class="retorno-bling">${esc(b.retorno || 'Configure VIZALIS_PUBLIC_URL no servidor.')}</code>
        ${b.retorno_valido ? '' : '<p>Confira se BLING_REDIRECT_URI corresponde à origem e à rota de retorno da aplicação.</p>'}
        <p>Use um aplicativo de teste se o endereço cadastrado na loja for diferente. Mantenha a configuração da loja em produção.</p>
      </details>`;
    }

    function desenhar() {
      if (!ativa()) return;
      const { bling: b, gemini: ia, modo, validada } = estado;
      const automatico = modo === 'automatico';
      const testes = b.testes;
      const quantidade = etapas.filter(([k]) => testes[k]?.ok).length;
      const opcoes = testes.situacoes?.opcoes || [];
      const desativado = b.conectado ? '' : 'disabled';
      const conexao = document.querySelector('.conexao small');
      if (conexao) conexao.textContent = b.conectado ? 'Conectado' : 'Desconectado';
      area.innerHTML = `<div class="pilha integracoes">
        <div class="aviso" role="status" aria-live="polite" id="resultado-integracao" hidden></div>
        <div class="colunas">
          <section class="painel conteudo sessao-config">
            <div class="entre"><h2>Integração Bling</h2>
              ${b.conectado ? rotulo('Conectado','verde') : rotulo(b.configurado ? 'Desconectado' : 'Sem configuração')}</div>
            <p>${b.conectado ? 'A autorização é compartilhada pela equipe. Os testes consultam a conta vinculada.' :
                'Autorize a leitura dos dados da loja para verificar o acesso ao Bling.'}</p>
            ${admin ? `${instrucoes(b)}
              <button id="conectar" class="botao ${b.conectado ? '' : 'principal'}" ${b.configurado ? '' : 'disabled'}>
                ${i(b.conectado ? 'unlink' : 'link-2')} ${b.conectado ? 'Desconectar Bling' : 'Conectar Bling'}</button>` :
                '<p>Somente administradores podem gerenciar as integrações.</p>'}
            <hr class="divisor">
            <div class="entre"><h2>Testes de leitura</h2><span class="dica">${quantidade} de 5 aprovados</span></div>
            ${admin ? `<label class="campo">Código de produto ou variação no Bling
              <input id="codigo-teste" type="text" maxlength="80" autocomplete="off"
                placeholder="Digite o código exato da peça" value="${esc(codigo)}" ${desativado}></label>` : ''}
            <div>${etapas.map(([chave, nome]) => {
              const r = testes[chave];
              return `<div class="item-lista">
                ${grupo(r?.ok ? 'circle-check' : 'circle-minus', r?.ok ? 'verde' : '')}
                <div><b>${nome}</b><small>${esc(r?.mensagem || (r?.ok ? 'Aprovado' : r ? 'Falhou' : 'Ainda não executado'))}</small>
                ${r ? `<small>${r.codigo ? esc(r.codigo) + ' · ' : ''}${data(r.hora)}</small>` : ''}</div>
                ${admin ? `<button class="botao pequeno" data-teste="${chave}" aria-label="Testar ${nome}" ${desativado}>Testar</button>` : etiqueta(r)}
              </div>`;
            }).join('')}</div>
            ${admin ? `<button class="botao" id="todos" ${desativado}>${i('play')} Executar os cinco testes</button>` : ''}
          </section>
          <div class="pilha">
            <section class="apoio sessao-config">
              <div class="entre"><h2>Modo de operação</h2>${rotulo(automatico ? 'Automático' : 'Teste',automatico ? 'roxo' : 'azul')}</div>
              <p>${validada ? 'As cinco consultas foram aprovadas.' : 'O modo automático exige conexão e aprovação dos cinco testes.'}</p>
              ${testes.situacoes?.pedidos_padrao
                ? '<p>A loja usa a situação padrão do Bling. A escolha de outra situação exige permissão de leitura das situações de venda.</p>'
                : ''}
              ${admin && opcoes.length ? `<label class="campo">Situação dos pedidos
                <select id="situacao"><option value="">Padrão do Bling</option>
                ${opcoes.map((op) => `<option value="${esc(op.id)}" ${b.situacao === op.id ? 'selected' : ''}>${esc(op.nome)}</option>`).join('')}</select></label>
                <button id="salvar-situacao" class="botao pequeno" disabled>Salvar situação</button>` : ''}
              ${admin ? `<button id="modo" class="botao" ${validada ? '' : 'disabled'}>${i('shield-check')}
                ${automatico ? 'Voltar ao modo de teste' : 'Ativar modo automático'}</button>` : ''}
              <div class="aviso alerta">${i('info')}${estado.envio_habilitado
                ? 'A equipe pode confirmar vendas reais na Conferência. A situação do pedido pode movimentar estoque no Bling.'
                : !estado.escrita_liberada ? 'O servidor mantém a criação de vendas desativada.'
                : 'O envio exige modo automático validado e confirmação na Conferência.'}</div>
            </section>
            <section class="apoio sessao-config">
              <div class="entre"><h2>Google Gemini</h2>${ia.configurado ? etiqueta(ia.teste.hora ? ia.teste : null) : rotulo('Sem chave')}</div>
              <p>Modelo <b>${esc(ia.modelo)}</b></p>
              ${admin && !ia.configurado ? `<p>Defina <code>GEMINI_API_KEY</code> ${estado.ambiente_local ? 'em <code>.local/integracoes.env</code>' : 'no servidor'} e reinicie a aplicação.</p>` : ''}
              <p>O teste usa um comentário fictício para conferir o código e a quantidade. Consome uma chamada à API.</p>
              ${ia.teste.hora ? `<div><b>${esc(ia.teste.mensagem)}</b><p>${data(ia.teste.hora)}</p></div>` : ''}
              ${admin ? `<button id="gemini" class="botao" ${ia.configurado ? '' : 'disabled'}>Testar Gemini</button>` : ''}
            </section>
          </div>
        </div></div>`;
      if (!admin) return;
      if (!automatico && codigo !== testes.produtos?.codigo) $('#modo').disabled = true;
      $('#conectar').onclick = () => {
        if (b.conectado) {
          confirmar('Desconectar o Bling?', 'A autorização e os testes da loja serão removidos. O sistema voltará ao modo de teste.',
            'Desconectar', () => executar('Desconectando…', async () => (await post('bling/disconnect')).aviso));
        } else {
          const botao = $('#conectar');
          botao.disabled = true;
          mensagem('Abrindo autorização…');
          post('bling/authorization').then(({ url }) => {
            if (ativa()) location.assign(url);
          }).catch((erro) => {
            botao.disabled = false;
            mensagem(erro.message, true);
          });
        }
      };
      $('#codigo-teste').oninput = (e) => {
        codigo = e.target.value.trim();
        $('#modo').disabled = !automatico && (!validada || codigo !== testes.produtos?.codigo);
      };
      const testar = async (chaves) => {
        for (const etapa of chaves) {
          if (!ativa()) return;
          if (['produtos','estoque'].includes(etapa) && !codigo) throw new Error('Informe o código de produto ou variação.');
          const nome = etapas.find(([k]) => k === etapa)[1];
          mensagem('Testando ' + nome.toLowerCase() + '…');
          await post('bling/tests/' + etapa, { codigo });
        }
        return chaves.length === 5 ? 'As cinco verificações foram aprovadas.' : 'Consulta realizada com sucesso.';
      };
      area.querySelectorAll('[data-teste]').forEach((btn) => {
        btn.onclick = () => executar('Consultando…', () => testar([btn.dataset.teste]));
      });
      $('#todos').onclick = () => {
        if (!codigo) {
          mensagem('Informe o código da peça para testar produto e estoque.',true);
          $('#codigo-teste').focus();
          return;
        }
        executar('Consultando…', () => testar(etapas.map(([k]) => k)));
      };
      if ($('#situacao')) {
        $('#situacao').onchange = () => {
          $('#salvar-situacao').disabled = $('#situacao').value === b.situacao;
        };
        $('#salvar-situacao').onclick = () => executar('Salvando…', async () => {
          await post('settings/sales-status', { id: $('#situacao').value });
          return 'Situação salva. O modo de teste está ativo.';
        });
      }
      $('#modo').onclick = () => {
        const trocar = () => executar('Alterando modo…', async () => {
          await post(automatico ? 'settings/test-mode' : 'settings/automatic-mode');
          return 'Modo de operação atualizado.';
        });
        if (automatico) trocar();
        else confirmar('Ativar modo automático?', estado.escrita_liberada ? 'A equipe poderá confirmar vendas reais na Conferência. A importação não envia pedidos.' : 'A configuração vale para toda a equipe. A criação de vendas continua bloqueada no servidor.', 'Ativar', trocar);
      };
      $('#gemini').onclick = () => executar('Testando o Gemini…', async () => (await post('gemini/test')).mensagem);
    }

    await carregar();
    if (aviso && ativa()) {
      if (aviso === 'conectado' && estado.bling.conectado) toast('Bling conectado. Execute os testes de leitura.');
      else mensagem(aviso === 'invalido' ? 'Autorização expirada ou de outra sessão. Inicie a conexão novamente.' :
        aviso === 'negado' ? 'Autorização cancelada ou recusada.' : 'Não foi possível concluir a autorização. Verifique o aplicativo no Bling.',true);
    }
  }
  VZ.integracoes = { montar };
})();
