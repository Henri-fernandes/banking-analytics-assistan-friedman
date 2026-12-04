"""Cross-encoder opcional, com pesos locais de revisão fixa e download explícito."""
import hashlib
import json
from pathlib import Path

from fontes.embeddings import assinatura

MODELO='BAAI/bge-reranker-v2-m3-int8'
REPOSITORIO='onnx-community/bge-reranker-v2-m3-ONNX'
REVISAO='6f5ff65298512715a1e669753bc754d2bc8f367b'
CACHE=Path(__file__).resolve().parents[1]/'.tools/modelos/reranker'
ARQUIVOS=['onnx/model_int8.onnx','config.json','tokenizer.json',
          'tokenizer_config.json','special_tokens_map.json']


def preparar_reranker(cache_dir=CACHE):
    from huggingface_hub import snapshot_download
    path=Path(snapshot_download(REPOSITORIO,revision=REVISAO,allow_patterns=ARQUIVOS,
                                local_dir=cache_dir,token=False))
    manifest={'modelo':MODELO,'repositorio':REPOSITORIO,'revisao':REVISAO,
              'arquivos':{name:assinatura(path/name) for name in ARQUIVOS}}
    (path/'manifesto.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


class RerankerLocal:
    def __init__(self,cache_dir=CACHE):
        try:
            path=Path(cache_dir)
            manifest=json.loads((path/'manifesto.json').read_text(encoding='utf-8'))
            if (manifest['modelo'],manifest['repositorio'],manifest['revisao'])!=(MODELO,REPOSITORIO,REVISAO):
                raise ValueError('Modelo/revisão diferente')
            if set(manifest['arquivos'])!=set(ARQUIVOS): raise ValueError('Manifesto incompleto')
            for name in ARQUIVOS:
                if assinatura(path/name)!=manifest['arquivos'][name]: raise ValueError('Pesos alterados')
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            self.model=TextCrossEncoder(MODELO,specific_model_path=str(path.resolve()),
                                       local_files_only=True,threads=2,providers=['CPUExecutionProvider'])
            self.identidade=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
        except Exception as exc:
            raise ValueError('modelo_indisponivel: prepare o reranker local antes de ativá-lo') from exc

    def pontuar(self,pergunta,trechos):
        texts=[chunk['secao']+'\n'+chunk['texto'] for chunk in trechos]
        return [float(score) for score in self.model.rerank(pergunta,texts,batch_size=2)]
