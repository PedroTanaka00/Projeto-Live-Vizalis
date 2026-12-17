// Base fictícia para navegar sem uma API. Nenhum destes registros vem do Bling.
window.VZ = {
  catalogo: [
    { codigo: 'BR123', nome: 'Brinco Aurora', opcoes: ['Dourado', 'Prata'], preco: 89.9, saldo: 3 },
    { codigo: 'AN456', nome: 'Anel Solitário', opcoes: ['16', '18', '20'], preco: 129, saldo: 1 },
    { codigo: 'CL102', nome: 'Colar Ponto de Luz', opcoes: [], preco: 149, saldo: 5 },
    { codigo: 'PL205', nome: 'Pulseira Riviera', opcoes: [], preco: 179.9, saldo: 0 },
    { codigo: 'BR204', nome: 'Argola Lívia', opcoes: [], preco: 99, saldo: 8 },
    { codigo: 'AN370', nome: 'Anel Trama', opcoes: [], preco: 135, saldo: 6 },
    { codigo: 'CL308', nome: 'Choker Pérola', opcoes: [], preco: 119, saldo: 7 },
    { codigo: 'PL490', nome: 'Pulseira Elo', opcoes: [], preco: 85, saldo: 8 },
  ],
  dia(offset = 0) {
    const d = new Date();
    d.setDate(d.getDate() - offset);
    return [
      d.getFullYear(),
      String(d.getMonth() + 1).padStart(2, '0'),
      String(d.getDate()).padStart(2, '0'),
    ].join('-');
  },
};

VZ.exemplo = `@ana.lima: quero 2 BR123 dourado
@marina.costa: BR123 dourado
@beatriz.alves: 2 BR123 dourado
@carla.silva: AN456 tamanho 18
@julia.melo: PL205
@ana.lima: agora só 1 BR123 dourado
@luiza.luz: CL102
@marina.costa: BR123 dourado
@sofia.rocha: BR204
@sofia.rocha: cancela o BR204
@bruna.martins: eu quero esse!
@carla.silva: que lindo!`;

VZ.criarBase = function (preencher = true) {
  const dados = {
    lives: [],
    clientes: [],
    logs: [],
    lidas: [],
    simulacao: false,
    testes: [],
    modo: 'teste',
  };
  if (!preencher) return dados;

  const nomes = [
    'Ana',
    'Marina',
    'Beatriz',
    'Carla',
    'Júlia',
    'Sofia',
    'Bruna',
    'Isabela',
    'Letícia',
    'Helena',
    'Lorena',
    'Raquel',
    'Alice',
    'Flávia',
    'Larissa',
    'Cecília',
  ];
  const sobrenomes = [
    'Lima',
    'Costa',
    'Alves',
    'Silva',
    'Melo',
    'Rocha',
    'Martins',
    'Santos',
    'Prado',
    'Bueno',
    'Lopes',
    'Gomes',
    'Pires',
    'Dias',
    'Pinto',
    'Sousa',
  ];
  for (let i = 0; i < 112; i++) {
    const nome = nomes[i % 16] + ' ' + sobrenomes[(i + Math.floor(i / 16)) % 16];
    const perfil = nome
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(' ', '.');
    dados.clientes.push({ id: i + 1, nome, perfis: [perfil], contato: 'DEMO-' + (1001 + i) });
  }
  const titulos = [
    'Especial de Natal',
    'Coleção Aurora',
    'Sexta das Semijoias',
    'Lançamento Verão',
    'Clássicos em Prata',
    'Noite de Ofertas',
    'Coleção Essência',
    'Especial de Anéis',
    'Novidades da Semana',
    'Mix de Colares',
    'Especial Dourados',
    'Live Exclusiva VIP',
    'Acessórios de Festa',
    'Coleção Luz',
    'Joias do Dia',
    'Especial de Argolas',
    'Mix de Pulseiras',
    'Clássicos Vizalis',
    'Coleção Primavera',
    'Seleção da Semana',
    'Pérolas e Zircônias',
    'Especial de Domingo',
  ];
  const dias = [0, 2, 3, 7, 10, 11, 13, 17, 20, 21, 25, 29, 31, 34, 37, 40, 43, 46, 49, 52, 55, 58];
  const totais = [
    68, 53, 82, 61, 47, 58, 39, 44, 29, 51, 35, 24, 60, 38, 48, 34, 55, 46, 36, 47, 36, 40,
  ];
  titulos.forEach((titulo, i) => {
    const live = {
      id: 'demo-' + i,
      titulo,
      data: VZ.dia(dias[i]),
      criada: Date.now() - dias[i] * 86400000,
      cor: i % 5,
      comentarios: [],
      itens: [],
      enviados: [],
      estado: i < 3 ? 'conferencia' : 'concluida',
      estoque: {},
    };
    const n = totais[i];
    for (let j = 0; j < n; j++) {
      const cliente = dados.clientes[(i * 17 + j) % dados.clientes.length];
      const perfil = i === 0 && j === 1 ? 'mariana.sol' : cliente.perfis[0];
      const p = VZ.catalogo[j % 8];
      const variacao = p.opcoes[j % p.opcoes.length] || '';
      const codigo = i === 0 && j === 4 ? 'BR999' : p.codigo;
      const qtd = j % [4, 7, 6, 3, 2, 8, 3, 7, 2, 8, 4, 7][i % 12] === 0 ? 2 : 1;
      const seq = j + 1;
      const texto = [qtd, codigo, variacao].join(' ').trim();
      live.comentarios.push({ seq, perfil, texto, tipo: 'adicionar', revisado: false });
      const item = { seq, id: 'i' + j, perfil, codigo, qtd, variacao };
      const chave = codigo + '|' + variacao;
      // Saldos fictícios de cada transmissão no momento da conferência.
      live.estoque[chave] = (live.estoque[chave] || 0) + qtd;
      if (i === 0 && j === 2) item.duplicado = true;
      live.itens.push(item);
    }
    if (i < 3) {
      for (const k of Object.keys(live.estoque))
        live.estoque[k] = Math.max(1, live.estoque[k] - (i === 0 ? 2 : 1));
    }
    if (!i) {
      live.comentarios.push({
        seq: n + 1,
        perfil: 'ana.lima',
        texto: 'E aquele que mostrou?',
        tipo: 'ambiguo',
        revisado: false,
      });
    }
    live.texto = live.comentarios.map((c) => '@' + c.perfil + ': ' + c.texto).join('\n');
    dados.lives.push(live);
  });
  return dados;
};
