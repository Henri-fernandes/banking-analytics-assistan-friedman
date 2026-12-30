"use strict";
const app=document.getElementById('aplicacao');
const log=document.getElementById('mensagens');
const input=document.getElementById('pergunta');
const send=document.getElementById('enviar');
const fresh=document.getElementById('nova');
const error=document.getElementById('erro');
let csrf='',busy=false;
let conversaId='',conversas=[];
const drafts=new Map();
const pendingRequests=new Map();
function pedido(question){
  if(!conversaId)return {mensagem:question};
  let pending=pendingRequests.get(conversaId);
  if(!pending||pending.question!==question){
    const id=window.crypto?.randomUUID?.()||Date.now().toString(36)+'_'+Math.random().toString(36).slice(2)+'_'+Math.random().toString(36).slice(2);
    pending={question,id};pendingRequests.set(conversaId,pending);
  }
  return {mensagem:question,conversa_id:conversaId,requisicao_id:pending.id};
}
const historyList=document.getElementById('recentes');
const historySearch=document.getElementById('busca');
const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');

function habilitar(){send.disabled=busy||!csrf||!input.value.trim();fresh.disabled=busy||!csrf;input.disabled=busy||!csrf;
  if(historyList)for(const button of historyList.children)button.disabled=busy||!csrf;}
function ajustar(){input.style.height='auto';input.style.height=Math.min(input.scrollHeight,168)+'px';habilitar();}
function falha(text){error.textContent=text;error.hidden=!text;}
function listarHistorico(data){
  if(data?.conversa_id)conversaId=data.conversa_id;
  if(data?.conversas)conversas=data.conversas;
  const title=document.getElementById('titulo-conversa');
  if(title)title.textContent=conversas.find(c=>c.conversa_id===conversaId)?.titulo||'Análise da carteira de crédito';
  if(!historyList)return;
  const term=(historySearch?.value||'').trim().toLocaleLowerCase('pt-BR');historyList.replaceChildren();
  for(const item of conversas){
    if(term&&!item.titulo.toLocaleLowerCase('pt-BR').includes(term))continue;
    const button=document.createElement('button');button.type='button';button.textContent=item.titulo;button.title=item.titulo;
    if(item.conversa_id===conversaId){button.className='selecionada';button.setAttribute('aria-current','page');}
    button.addEventListener('click',()=>abrirConversa(item.conversa_id));historyList.append(button);
  }
  const empty=document.getElementById('sem-perguntas');
  if(empty){empty.hidden=historyList.children.length>0;empty.textContent=term?'Nenhuma conversa encontrada.':'Suas conversas aparecerão aqui.';}
  habilitar();
}
function estadoVisual(state){
  log.replaceChildren();app.classList.remove('em-conversa');
  for(const m of state.mensagens)mostrar(m.papel,m.texto,m.grafico,m.graficos,m.fontes);
  listarHistorico(state);
}
async function abrirConversa(id){
  if(busy||!csrf)return;
  drafts.set(conversaId,input.value);busy=true;habilitar();falha('');
  try{const state=await chamar('/api/abrir',{conversa_id:id});estadoVisual(state);input.value=drafts.get(id)||'';rolar();}
  catch(e){falha(e.message);}
  finally{busy=false;ajustar();}
}
function mostrar(papel,texto,grafico,graficos,fontes){
  app.classList.add('em-conversa');
  const article=document.createElement('article');article.className='mensagem '+papel;
  const label=document.createElement('div');label.className='rotulo';label.textContent=papel==='usuario'?'Você':'Friedman';
  const content=document.createElement('div');content.className='texto';
  if(papel==='assistente')content.append(renderizarMensagem(document,texto));
  else content.textContent=texto;
  article.append(label,content);
  if(papel==='assistente')article.append(...renderizarGraficos(document,graficos||(grafico?[grafico]:[])));
  if(papel==='assistente'&&Array.isArray(fontes)&&fontes.length){
    const details=document.createElement('details');details.className='fontes-resposta';
    const summary=document.createElement('summary');summary.textContent='Fontes consultadas';details.append(summary);
    const exibidas=new Set();
    for(const fonte of fontes){
      if(!fonte||typeof fonte.fonte!=='string')continue;
      const item=document.createElement('p');
      item.textContent=fonte.fonte+(fonte.secao?' · '+fonte.secao:'')+
        (Array.isArray(fonte.paginas)?' · páginas '+fonte.paginas.join(', '):'')+
        (fonte.recorte?.referencia?' · '+fonte.recorte.referencia:'')+
        (fonte.recorte?.inicio&&fonte.recorte?.fim?' · '+fonte.recorte.inicio+' a '+fonte.recorte.fim:'')+
        (fonte.produto?' · '+fonte.produto+(fonte.recorte?.publico?' · '+fonte.recorte.publico:''):
          fonte.recorte?.publico?' · '+fonte.recorte.publico:
          ['saldo','over','serie_over','contribuicao_over','safras'].includes(fonte.indicador)&&fonte.tipo==='dados'
            ?' · Carteira consolidada (PF e PJ)':'')+
        (fonte.consultado_em?' · '+fonte.consultado_em:'')+
        (fonte.recorte?.filial?' · '+fonte.recorte.filial:'')+
        (fonte.recorte?.limiar?' · Over'+fonte.recorte.limiar:'')+
        (Array.isArray(fonte.recorte?.limiares)?' · '+fonte.recorte.limiares.map(n=>'Over'+n).join(', '):'');
      const chave=JSON.stringify([item.textContent,fonte.versao_fonte,fonte.indicador,fonte.recorte]);
      if(exibidas.has(chave))continue;
      exibidas.add(chave);
      details.append(item);
    }
    article.append(details);
  }
  log.append(article);return article;
}
function rolar(){log.lastElementChild?.scrollIntoView({behavior:reduced.matches?'instant':'smooth',block:'end'});}
function esperando(){
  const node=document.createElement('div');node.className='aguardando';node.setAttribute('role','status');
  const dot=document.createElement('span');dot.className='indicador';dot.setAttribute('aria-hidden','true');
  const text=document.createElement('span');text.textContent='Preparando resposta…';node.append(dot,text);log.append(node);rolar();return node;
}
async function chamar(path,body){
  const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)};
  const response=await fetch(path,options);
  const invalid='Não foi possível ler a resposta do servidor. Tente novamente.';
  let data;
  try{data=await response.json();if(!data||typeof data!=='object'||Array.isArray(data))throw new Error();}
  catch{throw new Error(invalid);}
  if(!response.ok)throw new Error(typeof data.erro==='string'?data.erro:'Não foi possível concluir a solicitação.');
  if(path==='/api/mensagem'&&(typeof data.mensagem!=='string'||!data.mensagem.trim()))throw new Error(invalid);
  if(path==='/api/nova'&&(!Array.isArray(data.mensagens)||data.mensagens.length!==0))throw new Error(invalid);
  if(data.conversas!==undefined&&(!Array.isArray(data.conversas)||data.conversas.some(c=>!c||typeof c.conversa_id!=='string'||!c.conversa_id||typeof c.titulo!=='string')))throw new Error(invalid);
  if(path==='/api/abrir'&&(typeof data.conversa_id!=='string'||!Array.isArray(data.mensagens)||data.mensagens.some(m=>!m||!['usuario','assistente'].includes(m.papel)||typeof m.texto!=='string')))throw new Error(invalid);
  if(path==='/api/conversa'&&(typeof data.csrf!=='string'||!data.csrf||!Array.isArray(data.mensagens)||
    data.mensagens.some(m=>!m||!['usuario','assistente'].includes(m.papel)||typeof m.texto!=='string')))throw new Error(invalid);
  return data;
}
async function iniciar(){
  busy=true;habilitar();
  try{const state=await chamar('/api/conversa');csrf=state.csrf;estadoVisual(state);app.classList.remove('carregando');if(state.mensagens.length)rolar();}
  catch{csrf='';app.classList.add('falha-carga');document.getElementById('status-carregamento').textContent='Não foi possível carregar sua sessão.';
    document.getElementById('sem-perguntas').textContent='Histórico indisponível.';
    falha('Não foi possível conectar. Atualize a página ou confira se o servidor local está ativo.');}
  finally{busy=false;app.setAttribute('aria-busy','false');habilitar();}
}
document.getElementById('formulario').addEventListener('submit',async event=>{
  event.preventDefault();const question=input.value.trim();if(busy||!csrf||!question)return;
  busy=true;falha('');const sent=mostrar('usuario',question);input.value='';ajustar();const wait=esperando();
  try{const answer=await chamar('/api/mensagem',pedido(question));pendingRequests.delete(conversaId);wait.remove();mostrar('assistente',answer.mensagem,answer.grafico,answer.graficos,answer.fontes);listarHistorico(answer);rolar();}
  catch(e){wait.remove();sent.remove();if(!log.children.length)app.classList.remove('em-conversa');falha(e instanceof TypeError?'A conexão foi interrompida. Confira o servidor local antes de tentar novamente.':e.message);input.value=question;}
  finally{busy=false;ajustar();if(window.matchMedia('(hover:hover)').matches)input.focus();}
});
input.addEventListener('input',ajustar);
input.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();if(!send.disabled)document.getElementById('formulario').requestSubmit();}});
fresh.addEventListener('click',async()=>{
  if(busy||!csrf)return;busy=true;habilitar();falha('');
  try{const state=await chamar('/api/nova',{});drafts.set(conversaId,input.value);estadoVisual(state);input.value='';window.scrollTo({top:0,behavior:'instant'});}
  catch(e){falha(e.message);}
  finally{busy=false;ajustar();}
});
document.querySelectorAll('[data-pergunta]').forEach(button=>button.addEventListener('click',()=>{if(busy)return;input.value=button.dataset.pergunta;ajustar();input.focus();}));
historySearch?.addEventListener('input',()=>listarHistorico());
document.addEventListener?.('friedman:filtrar',()=>listarHistorico());
habilitar();
if(window.friedmanChatPronto)window.friedmanChatPronto.then(iniciar);
else iniciar();
