(() => {
  'use strict';
  const dialogo = document.getElementById('perfis-filial');
  const opcoes = document.getElementById('opcoes-filial');
  const trocar = document.getElementById('trocar-filial');
  const fechar = document.getElementById('fechar-perfil');
  const estado = document.getElementById('estado-perfil');
  let filialAtiva;
  let pendente = false;

  async function selecionar(codigo, nome) {
    if (pendente) return;
    if (codigo === filialAtiva) {
      dialogo.close();
      return;
    }
    pendente = true;
    estado.hidden = false;
    estado.textContent = `Abrindo a filial ${nome}…`;
    dialogo.setAttribute('aria-busy', 'true');
    try {
      const resposta = await fetch('/api/perfil', {
        method: 'POST',
        body: JSON.stringify({filial: codigo}),
      });
      if (!resposta.ok) throw new Error((await resposta.json()).erro);
      dialogo.close();
    } catch (erro) {
      estado.textContent = erro.message || 'Não foi possível trocar de filial. Tente novamente.';
    } finally {
      pendente = false;
      dialogo.removeAttribute('aria-busy');
    }
  }

  function atualizar({perfis, filial}) {
    filialAtiva = filial;
    trocar.hidden = !filial;
    fechar.hidden = !filial;
    document.body.classList.toggle('aguardando-perfil', !filial);
    if (filial) document.getElementById('filial-ativa').textContent = `Filial ${perfis[filial]}`;
    opcoes.replaceChildren();
    for (const [codigo, nome] of Object.entries(perfis)) {
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'opcao-filial';
      botao.textContent = nome;
      if (codigo === filial) botao.setAttribute('aria-current', 'true');
      botao.addEventListener('click', () => selecionar(codigo, nome));
      opcoes.append(botao);
    }
    if (!filial && !dialogo.open) dialogo.showModal();
  }

  trocar.addEventListener('click', () => {
    estado.hidden = true;
    dialogo.showModal();
  });
  fechar.addEventListener('click', () => dialogo.close());
  dialogo.addEventListener('cancel', evento => {
    if (!filialAtiva || pendente) evento.preventDefault();
  });
  document.addEventListener('friedman:perfis', evento => {
    const {filial} = evento.detail;
    if (!opcoes.children.length || filial !== filialAtiva) atualizar(evento.detail);
  });
  if (window.friedmanPerfis) atualizar(window.friedmanPerfis);
})();
