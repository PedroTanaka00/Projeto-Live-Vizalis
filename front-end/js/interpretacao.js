// Leitura local para a demonstração. Na equipe, a referência é importacao/leitura.py.
function* lerMensagensDemo(texto) {
  const linhas = texto.split(/\r\n?|\n/)
    .map((s) => s.trim().replace(/^[\u200b\ufeff]+|[\u200b\ufeff]+$/g, '').replace(/\\+$/, '').trim())
    .filter(Boolean);
  const nome = '[a-z0-9_](?:[a-z0-9_.]{0,28}[a-z0-9_])?';
  const foto = new RegExp('^Foto (?:do|de) perfil de @?(' + nome + '):?$', 'i');
  const usuario = new RegExp('^@?(' + nome + '):?$', 'i');
  const entrada = new RegExp('^(?:@?' + nome + ',\\s*)*@?' + nome +
    '(?: e (?:outras? \\d+ pessoas?|@?' + nome + '))? entr(?:ou|aram)[.!]?$', 'i');
  const limite = (s) => /^responder$/i.test(s) || foto.test(s) || entrada.test(s);
  let esperaPerfil = '';
  for (let i = 0; i < linhas.length;) {
    const linha = linhas[i++];
    const cabecalho = linha.match(foto);
    if (cabecalho) {
      esperaPerfil = '';
      let perfil = cabecalho[1].toLowerCase();
      let inicio = i;
      while (i < linhas.length && !limite(linhas[i])) i++;
      const repetido = inicio < i && linhas[inicio].match(usuario);
      if (repetido && repetido[1].toLowerCase() === perfil) inicio++;
      else if (repetido && i - inicio > 1) perfil = '';
      if (perfil.includes('..')) perfil = '';
      if (!/^responder$/i.test(linhas[i])) i = Math.min(i, inicio + 1);
      if (inicio < i) yield [perfil, linhas.slice(inicio, i).join(' ')];
      continue;
    }
    if (limite(linha)) {
      esperaPerfil = '';
      continue;
    }
    const soPerfil = linha.match(/^@([\w.]+):?$/);
    if (soPerfil) {
      esperaPerfil = soPerfil[1].toLowerCase();
      continue;
    }
    const m = linha.match(/^(?:@([\w.]+)(?:\s*[:|–-]\s*|\s+)|([\w.]+)\s*:\s*)(.+)$/);
    const perfil = VZ.perfil(m?.[1] || m?.[2] || esperaPerfil);
    esperaPerfil = '';
    yield [perfil, m?.[3] || linha];
  }
}

VZ.interpretar = function (texto) {
  const comentarios = [],
    itens = [];
  for (const [perfil, mensagem] of lerMensagensDemo(texto)) {
    const seq = comentarios.length + 1;
    const c = { seq, perfil, texto: mensagem, tipo: 'ambiguo', revisado: false };
    comentarios.push(c);
    const normal = VZ.norm(mensagem);
    const codigos = normal.match(/\b[a-z]{1,6}[-.]?\d{2,8}\b/g) || [];
    const codigo = codigos[0]?.toUpperCase() || '';
    const cancelar = /\b(cancel\w*|desisti|nao quero)\b/.test(normal);
    const alterar = /\b(troc\w*|muda\w*|alter\w*|agora|so|na verdade)\b/.test(normal);
    if (!perfil || codigos.length > 1) {
      if (!codigo && !perfil) c.tipo = 'ignorar';
      continue;
    }
    const anteriores = itens.filter((i) => i.perfil === perfil);
    const anterioresCodigo = anteriores.filter((i) => i.codigo === codigo);
    if (cancelar) {
      const alvos = codigo ? anterioresCodigo : anteriores;
      if (!alvos.length || (codigo && alvos.length > 1)) continue;
      for (const a of alvos) itens.splice(itens.indexOf(a), 1);
      c.tipo = 'cancelar';
      continue;
    }
    if (!codigo && !alterar) {
      if (!/\b(quero|meu|minha|esse|essa|reserva|separa|pra mim|mais)\b|\d/.test(normal))
        c.tipo = 'ignorar';
      continue;
    }
    const alvo = alterar
      ? anterioresCodigo.length === 1
        ? anterioresCodigo[0]
        : anteriores.length === 1
          ? anteriores[0]
          : null
      : null;
    if (alterar && !alvo) continue;
    const produto = VZ.catalogo.find((p) => p.codigo === (codigo || alvo?.codigo));
    const opcoes = produto?.opcoes || [];
    const frase = normal.replace(codigos[0] || '', '');
    const opcao = opcoes.find((op) => frase.split(/\W+/).includes(VZ.norm(op)));
    const numeros =
      frase.replace(opcao ? VZ.norm(opcao) : '', '').match(/-?\d+(?:[.,]\d+)?/g) || [];
    const qtd = numeros.length ? Number(numeros[0]) : alvo?.qtd || 1;
    if (numeros.length > 1 || !Number.isInteger(qtd) || qtd < 1 || qtd > 99) continue;
    const variacao = opcao || (alvo && (!codigo || codigo === alvo.codigo) ? alvo.variacao : '');
    if (alterar) {
      if (!codigo && !numeros.length && !opcao) continue;
      Object.assign(alvo, { codigo: codigo || alvo.codigo, variacao, qtd });
      c.tipo = 'alterar';
      continue;
    }
    const repetido = anterioresCodigo.find((i) => i.variacao === variacao);
    if (repetido) {
      c.tipo = 'repetido';
      if (VZ.norm(comentarios[repetido.seq - 1].texto) !== normal) repetido.duplicado = true;
      continue;
    }
    itens.push({ id: VZ.id(), seq, perfil, codigo, variacao, qtd });
    c.tipo = 'adicionar';
  }
  return { comentarios, itens };
};
