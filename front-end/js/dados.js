// Persistência de demonstração. O backend Django substituirá esta camada.
// Não armazene chaves de API, documentos, senhas ou tokens aqui.
(() => {
  const chave = 'vizalis.front.v1';
  let dados;
  try {
    dados = JSON.parse(localStorage.getItem(chave));
  } catch {
    VZ.semArmazenamento = true;
  }
  VZ.db = dados || VZ.criarBase();
  VZ.id = () =>
    crypto.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2);
  VZ.param = (nome) => new URLSearchParams(location.search).get(nome) || '';
  VZ.lista = () =>
    [...VZ.db.lives].sort((a, b) => b.data.localeCompare(a.data) || b.criada - a.criada);
  VZ.atual = () => VZ.db.lives.find((l) => l.id === VZ.param('live')) || VZ.lista()[0];
  // A demonstração só consulta perfis vinculados explicitamente na Conferência.
  // Guarda apenas a opção no item local. Dados do cadastro ficam em memória.
  const equipe = new Map();
  VZ.cliente = (perfil) => equipe.has(perfil)
    ? equipe.get(perfil)
    : VZ.db.clientes.find((c) => c.perfis.includes(perfil));
  VZ.registrarVinculoLive = (perfil, cliente) => {
    equipe.set(perfil, { nome: cliente.nome, contato: cliente.contato, real: true });
    for (const live of VZ.db.lives) {
      for (const item of live.itens) {
        if (item.perfil === perfil) item.consultarVinculo = true;
      }
    }
    VZ.gravar();
    VZ.atualizarAvisos();
  };
  VZ.carregarVinculos = async (live) => {
    if (!VZ.api.http) return;
    const marcados = new Set(VZ.db.lives.flatMap((l) =>
      l.itens.filter((item) => item.consultarVinculo).map((item) => item.perfil)));
    const perfis = [...new Set(live.itens.map((item) => item.perfil).filter((p) => marcados.has(p)))];
    for (const perfil of perfis) equipe.set(perfil, null);
    try {
      for (let n = 0; n < perfis.length; n += 50) {
        const clientes = await VZ.api.requisicao('customer-links/resolve', {
          metodo: 'POST', dados: { perfis: perfis.slice(n, n + 50) },
        });
        for (const [perfil, c] of Object.entries(clientes)) equipe.set(perfil, { ...c, real: true });
      }
      if (perfis.length) VZ.atualizarAvisos();
    } catch (erro) {
      VZ.toast('Falha ao consultar os vínculos da equipe. ' + erro.message);
    }
  };
  VZ.gravar = (acao, live) => {
    if (acao) {
      VZ.db.logs.unshift({ hora: new Date().toISOString(), acao, live: live?.titulo });
      VZ.db.logs = VZ.db.logs.slice(0, 30);
    }
    try {
      localStorage.setItem(chave, JSON.stringify(VZ.db));
      return true;
    } catch {
      VZ.semArmazenamento = true;
      VZ.toast?.('O navegador não conseguiu salvar. Libere espaço ou use um servidor local.');
      return false;
    }
  };
  VZ.reset = (preencher) => {
    VZ.db = VZ.criarBase(preencher);
    if (VZ.gravar()) location.href = 'index.html';
  };
  if (!dados) VZ.gravar();
})();
