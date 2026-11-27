"use strict";
(()=>{
  const el=id=>document.getElementById(id);
  const app=el('aplicacao'),collapse=el('recolher');
  const sources=el('fontes'),search=el('busca');
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  function ler(key){try{return window.localStorage.getItem(key);}catch{return null;}}
  function salvar(key,value){try{window.localStorage.setItem(key,value);}catch{/* Preferências são opcionais. */}}
  const savedMenu=ler('friedman:menu');
  let closed=savedMenu?savedMenu==='recolhido':window.matchMedia('(max-width:850px)').matches;
  function menu(){
    if(closed)app.classList.add('recolhida');else app.classList.remove('recolhida');
    collapse.setAttribute('aria-expanded',String(!closed));
    collapse.setAttribute('aria-label',closed?'Expandir menu':'Recolher menu');
  }
  collapse.addEventListener('click',()=>{closed=!closed;menu();salvar('friedman:menu',closed?'recolhido':'aberto');});menu();
  for(const id of ['abrir-fontes','escopo'])el(id).addEventListener('click',()=>sources.showModal());
  el('fechar-fontes').addEventListener('click',()=>sources.close());
  el('buscar').addEventListener('click',()=>{
    search.hidden=!search.hidden;el('buscar').setAttribute('aria-expanded',String(!search.hidden));
    if(!search.hidden)search.focus();else{search.value='';document.dispatchEvent(new CustomEvent('friedman:filtrar'));}
  });
  let paused=reduced.matches||ler('friedman:movimento')==='pausado';
  const motion=el('movimento');
  function movimento(){
    motion.textContent=paused?'Ativar animação':'Pausar animação';motion.setAttribute('aria-pressed',String(paused));
    document.dispatchEvent(new CustomEvent('friedman:movimento',{detail:{pausado:paused}}));
  }
  motion.addEventListener('click',()=>{paused=!paused;salvar('friedman:movimento',paused?'pausado':'ativo');movimento();});
  reduced.addEventListener?.('change',event=>{paused=event.matches;movimento();});movimento();
})();
