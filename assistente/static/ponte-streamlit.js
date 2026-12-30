/* Ponte do componente: nenhuma chave, identidade ou URL de backend no iframe. */
(()=>{
  'use strict';
  const routes=new Set(['/api/conversa','/api/conversas','/api/nova','/api/abrir','/api/mensagem','/api/preferencias']);
  const pending=new Map();let ready=false;const queue=[];
  let liberarChat;
  window.friedmanChatPronto=new Promise(resolve=>{liberarChat=resolve;});
  const notify=(type,values={})=>window.parent.postMessage({isStreamlitMessage:true,type,...values},'*');
  const send=request=>notify('streamlit:setComponentValue',{value:request,dataType:'json'});
  window.fetch=(path,options={})=>new Promise((resolve,reject)=>{
    if(!routes.has(path)){reject(new Error('Operação não permitida.'));return;}
    let body=null;
    try{if(options.body!==undefined)body=JSON.parse(options.body);}catch(_){reject(new Error('Pedido inválido.'));return;}
    const id=crypto.randomUUID();
    const request={id,path,body,csrf:options.headers?.['X-CSRF-Token']||''};
    const timer=setTimeout(()=>{pending.delete(id);reject(new Error('A consulta demorou demais. Tente novamente.'));},90000);
    pending.set(id,{resolve,reject,timer});
    if(ready)send(request);else queue.push(request);
  });
  window.addEventListener('message',event=>{
    if(event.source!==window.parent||event.data?.type!=='streamlit:render')return;
    const args=event.data.args||{},response=args.resposta;
    if(args.perfis){
      routes.add('/api/perfil');
      window.friedmanPerfis={perfis:args.perfis,filial:args.filial};
      document.dispatchEvent(new CustomEvent('friedman:perfis',{detail:window.friedmanPerfis}));
    }
    if(!args.perfis||args.filial)liberarChat();
    if(response&&pending.has(response.id)){
      const entry=pending.get(response.id);pending.delete(response.id);clearTimeout(entry.timer);
      entry.resolve(new Response(JSON.stringify(response.data),{status:response.status,headers:{'Content-Type':'application/json'}}));
    }
    if(!ready){ready=true;for(const request of queue.splice(0))send(request);}
    notify('streamlit:setFrameHeight',{height:Math.max(600,window.innerHeight||800)});
  });
  notify('streamlit:componentReady',{apiVersion:1});
})();
