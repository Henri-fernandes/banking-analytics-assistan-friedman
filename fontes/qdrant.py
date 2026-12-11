"""Índice vetorial com IDs estáveis e filtros obrigatórios de escopo/versão."""
import uuid


class IndiceQdrant:
    provedor='qdrant'
    def __init__(self,client,colecao='friedman_regras'):
        self.client=client;self.colecao=colecao

    def sincronizar(self,trechos,vetores,indice,escopo):
        from qdrant_client import models
        if not trechos or len(trechos)!=len(vetores) or not indice or not escopo:
            raise ValueError('indice_invalido: dados ou escopo ausentes')
        if not self.client.collection_exists(self.colecao):
            self.client.create_collection(self.colecao,
                vectors_config=models.VectorParams(size=len(vetores[0]),distance=models.Distance.COSINE))
        points=[]
        for i,(chunk,vector) in enumerate(zip(trechos,vetores)):
            id_=str(uuid.uuid5(uuid.NAMESPACE_URL,f'friedman/{escopo}/{indice}/{chunk["id"]}'))
            points.append(models.PointStruct(id=id_,vector=vector,
                payload={'escopo':escopo,'indice':indice,'ordem':i,'trecho_id':chunk['id']}))
        self.client.upsert(self.colecao,points=points,wait=True)

    def buscar(self,vetor,indice,escopo,limite):
        from qdrant_client import models
        if not indice or not escopo: raise ValueError('indice_invalido: consulta sem escopo/versão')
        filters=models.Filter(must=[
            models.FieldCondition(key='escopo',match=models.MatchValue(value=escopo)),
            models.FieldCondition(key='indice',match=models.MatchValue(value=indice))])
        response=self.client.query_points(self.colecao,query=vetor,query_filter=filters,
            limit=limite,with_payload=True,timeout=5)
        return [(r.payload['ordem'],r.score) for r in response.points]

    def remover(self,indice,escopo):
        """Limpeza administrativa explícita, sempre restrita a escopo e versão."""
        from qdrant_client import models
        if not indice or not escopo: raise ValueError('indice_invalido: exclusão sem escopo/versão')
        self.client.delete(self.colecao,points_selector=models.FilterSelector(filter=models.Filter(must=[
            models.FieldCondition(key='escopo',match=models.MatchValue(value=escopo)),
            models.FieldCondition(key='indice',match=models.MatchValue(value=indice))])),wait=True)
