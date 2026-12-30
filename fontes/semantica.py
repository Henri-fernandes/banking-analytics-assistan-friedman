"""Recuperação semântica e fusão por posição, com cache reconstruível."""
import hashlib
import json
import tempfile
import math
from pathlib import Path

from fontes.documentos import Documento
from fontes.embeddings import ModeloLocal,normalizar_vetor

class BuscaSemantica:
    def __init__(self,pdf,backend=None,cache_dir=None,indice=None,escopo='local',reranker=None):
        self.documento=Documento(pdf)
        self.indice=indice;self.escopo=escopo;self.reranker=reranker
        self.backend=backend if backend is not None else ModeloLocal()
        chunks=self.documento.trechos
        payload={'algoritmo':'coseno_rrf60_v1','fonte':self.documento.assinatura,
                 'trechos':chunks,'backend':self.backend.identidade}
        self.chave=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        directory=Path(cache_dir) if cache_dir is not None else Path(__file__).resolve().parents[1]/'.tools/indices'
        directory.mkdir(parents=True,exist_ok=True)
        cache=directory/(self.chave+'.json')
        def validar(vectors):
            if not isinstance(vectors,list) or len(vectors)!=len(chunks): raise ValueError('vetor_invalido: quantidade')
            result=[normalizar_vetor(v) for v in vectors]
            if len({len(v) for v in result})!=1: raise ValueError('vetor_invalido: dimensões diferentes')
            return result
        try:
            stored=json.loads(cache.read_text(encoding='utf-8'))
            if stored['chave']!=self.chave: raise ValueError('cache incompatível')
            self.vetores=validar(stored['vetores'])
        except (OSError,ValueError,KeyError,TypeError):
            self.vetores=validar(self.backend.documentos([t['secao']+'\n'+t['texto'] for t in chunks]))
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=directory,delete=False) as f:
                json.dump({'chave':self.chave,'vetores':self.vetores},f,allow_nan=False)
                temporary=Path(f.name)
            temporary.replace(cache)
        if self.indice is not None:
            self.indice.sincronizar(chunks,self.vetores,self.chave,self.escopo)

    def buscar(self,pergunta,limite=5,metodo='semantica'):
        if metodo not in ('semantica','hibrida'): raise ValueError('filtro_invalido: método desconhecido')
        if type(limite) is not int or not 1<=limite<=5: raise ValueError('filtro_invalido: limite de 1 a 5')
        # A busca textual aplica os mesmos limites e verifica a assinatura da fonte.
        candidatos=5 if self.reranker is not None else limite
        lexical=self.documento.buscar(pergunta,limite=candidatos)
        vector=normalizar_vetor(self.backend.pergunta(pergunta),len(self.vetores[0]))
        if self.indice is None:
            scores=[sum(a*b for a,b in zip(vector,v)) for v in self.vetores]
            ranking=[(i,scores[i]) for i in sorted(range(len(scores)),key=lambda i:(-scores[i],i))[:candidatos]]
        else:
            ranking=self.indice.buscar(vector,self.chave,self.escopo,candidatos)
        semantic=[{**self.documento.trechos[i],'similaridade_cosseno':score} for i,score in ranking]
        result=semantic
        if metodo=='hibrida':
            merged={};fusion={}
            for lista in (semantic,lexical['trechos']):
                for rank,chunk in enumerate(lista,1):
                    id_=chunk['id'];merged[id_]={**merged.get(id_,{}),**chunk}
                    fusion[id_]=fusion.get(id_,0)+1/(60+rank)
            result=[{**merged[id_],'pontuacao_fusao':fusion[id_]} for id_ in
                    sorted(merged,key=lambda id_:(-fusion[id_],id_))[:candidatos]]
        if self.reranker is not None and result:
            scores=list(self.reranker.pontuar(pergunta,result))
            if len(scores)!=len(result) or any(type(s) not in (int,float) or not math.isfinite(s) for s in scores):
                raise ValueError('rerank_invalido: pontuações ausentes ou inválidas')
            result=[{**result[i],'pontuacao_rerank':scores[i]} for i in sorted(range(len(scores)),key=lambda i:(-scores[i],i))]
            metodo+='+rerank'
        result=result[:limite]
        return {'status':'ok' if result else 'sem_resultado','metodo':metodo,'trechos':result,
                'provedor_indice':getattr(self.indice,'provedor','memoria' if self.indice is None else 'externo'),
                **({'comparacao_qdrant':self.indice.comparacao_qdrant} if getattr(self.indice,'comparacao_qdrant',None) else {}),
                'reranker_sha256':getattr(self.reranker,'identidade',None),
                'fonte_sha256':self.documento.assinatura,'indice_sha256':self.chave,
                'aviso':'Ranking de recuperação; pontuações não medem confiança na resposta.'}
