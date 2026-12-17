// Regras visuais do protótipo. Saldos fictícios. O cadastro da equipe só é usado por escolha explícita.
(() => {
  const norm = (texto) =>
    String(texto)
      .trim()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();
  VZ.norm = norm;
  VZ.perfil = (valor) => valor.trim().replace(/^@/, '').toLowerCase();
  VZ.preco = (n) => n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

  // Os pedidos são agrupados por perfil dentro de cada live.
  VZ.resolver = (live) => {
    const saldos = new Map(),
      fila = new Map(),
      grupos = new Map();
    // Na cópia local, reserve a quantidade já enviada antes de redistribuir as sobras.
    const enviados = new Map(live.enviados.map((p) => [p.perfil, p]));
    const reservados = new Map();
    // Um grupo enviado pode incluir outras peças que continuam na lista de espera.
    const quantidadeEnviada = (it) => enviados.get(it.perfil)?.quantidades?.[it.id] ?? it.qtd;
    for (const it of live.itens) {
      if (!enviados.has(it.perfil)) continue;
      const chave = it.codigo + '|' + norm(it.variacao);
      reservados.set(chave, (reservados.get(chave) || 0) + quantidadeEnviada(it));
    }
    function obter(perfil) {
      if (!grupos.has(perfil))
        grupos.set(perfil, {
          perfil,
          cliente: VZ.cliente(perfil),
          itens: [],
          problemas: [],
          total: 0,
          comentarios: [],
          enviado: enviados.get(perfil),
        });
      return grupos.get(perfil);
    }
    const itens = [...live.itens]
      .sort((a, b) => a.seq - b.seq)
      .map((origem) => {
        const item = { ...origem, alocada: 0 };
        const pedido = obter(item.perfil);
        pedido.itens.push(item);
        const produto = VZ.catalogo.find((p) => p.codigo === item.codigo);
        item.nome = produto?.nome || 'Código não encontrado';
        item.preco = produto?.preco || 0;
        if (item.duplicado) pedido.problemas.push('Possível duplicidade');
        if (!produto) {
          item.status = 'nao_encontrado';
          pedido.problemas.push('Produto não encontrado');
        } else if (
          (produto.opcoes.length || item.variacao) &&
          !produto.opcoes.some((op) => norm(op) === norm(item.variacao))
        ) {
          item.status = 'variacao';
          pedido.problemas.push('Verifique a variação');
        } else {
          const variacao =
            produto.opcoes.find((op) => norm(op) === norm(item.variacao)) || item.variacao;
          const chave = item.codigo + '|' + variacao;
          item.chave = chave;
          if (!saldos.has(chave)) {
            const reserva = reservados.get(item.codigo + '|' + norm(variacao)) || 0;
            saldos.set(chave, Math.max(0, (live.estoque[chave] ?? produto.saldo) - reserva));
          }
          item.alocada = pedido.enviado
            ? quantidadeEnviada(item)
            : Math.min(saldos.get(chave), item.qtd);
          if (!pedido.enviado) saldos.set(chave, saldos.get(chave) - item.alocada);
          item.status =
            item.alocada === item.qtd ? 'atendido' : item.alocada ? 'parcial' : 'espera';
          if (item.status === 'atendido') pedido.total += item.preco * item.qtd;
          else {
            item.posicao = (fila.get(chave) || 0) + 1;
            fila.set(chave, item.posicao);
            if (item.status === 'parcial') pedido.problemas.push('Quantidade parcial');
          }
        }
        return item;
      });
    const ambiguos = live.comentarios.filter((c) => c.tipo === 'ambiguo' && !c.revisado);
    for (const c of ambiguos) {
      if (!c.perfil) continue;
      const pedido = obter(c.perfil);
      pedido.comentarios.push(c);
      pedido.problemas.push('Comentário ambíguo');
    }
    const pedidos = [...grupos.values()];
    for (const p of pedidos) {
      if (!p.cliente) p.problemas.push('Cliente não identificada');
      else if (!p.cliente.contato) p.problemas.push('Sem contato Bling');
      p.problemas = [...new Set(p.problemas)];
      p.status = p.enviado
        ? 'enviado'
        : p.problemas.length
          ? 'excecao'
          : p.itens.some((i) => i.status === 'atendido')
            ? 'valido'
            : 'espera';
      if (p.enviado) {
        p.cliente = p.enviado.cliente;
        p.total = p.enviado.total;
        p.problemas = [];
      }
    }
    return { itens, pedidos, ambiguos };
  };

  VZ.resumo = (live) => {
    const { itens, pedidos, ambiguos } = VZ.resolver(live);
    const atendidos = itens.filter((i) => i.status === 'atendido');
    const status = { valido: 0, excecao: 0, enviado: 0, espera: 0 };
    pedidos.forEach((p) => status[p.status]++);
    return {
      live,
      status,
      quantidade: pedidos.length,
      pedidos: pedidos.length - status.espera,
      pendencias: status.excecao + ambiguos.filter((c) => !c.perfil).length,
      clientes: new Set(atendidos.map((i) => i.perfil)).size,
      pecas: atendidos.reduce((n, i) => n + i.alocada, 0),
      solicitadas: itens.reduce((n, i) => n + i.qtd, 0),
      espera: itens.filter((i) => i.posicao).length,
    };
  };

  // Exemplo de envios históricos, usado só para preencher o painel.
  VZ.marcarHistorico = () => {
    for (const live of VZ.db.lives) {
      if (!live.id.startsWith('demo-') || live.inicializada) continue;
      const { pedidos } = VZ.resolver(live);
      const n = Number(live.id.slice(5));
      live.enviados = pedidos
        .filter((p, j) => p.status === 'valido' && (n >= 3 || (n === 2 && j < 15)))
        .map((p) => ({ perfil: p.perfil, cliente: { nome: p.cliente.nome }, total: p.total }));
      live.inicializada = true;
    }
  };
  VZ.marcarHistorico();
})();
