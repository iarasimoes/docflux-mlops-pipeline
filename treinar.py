"""Treinamento orquestrado. O conjunto de teste não participa da seleção."""
import json, os, sqlite3, logging
from pathlib import Path
from contextlib import closing
from prefect import flow, task, unmapped, get_run_logger
from prefect.cache_policies import NO_CACHE
from aprendizado import NOME, SEMENTE, LIMIAR, ROTULOS, gerar, dividir, modelos, avaliar
from documentos import preparar, registrar_falha
from math import isfinite

F1_MINIMO=0.90

def promover(novo,atual):
    if not isfinite(novo) or (atual is not None and not isfinite(atual)):
        raise ValueError('F1 inválido')
    return novo>=F1_MINIMO and (atual is None or novo>atual)


@task(cache_policy=NO_CACHE)
def validar():
    return dividir(gerar())

@task(cache_policy=NO_CACHE)
def ajustar(nome,treino,validacao,experimento):
    import mlflow
    modelo=modelos()[nome]
    modelo.fit(*treino)
    metricas,matriz=avaliar(modelo,validacao)
    with mlflow.start_run(experiment_id=experimento,run_name=nome) as run:
        mlflow.log_params(dict(algoritmo=nome,semente=SEMENTE,treino=len(treino[0]),
                              validacao=len(validacao[0]),representacao='TF-IDF 1-2',origem='sintética'))
        mlflow.log_metrics(metricas)
        mlflow.log_dict({'ordem':ROTULOS,'matriz':matriz},'validacao.json')
        return dict(nome=nome,run=run.info.run_id,**metricas)

@task(cache_policy=NO_CACHE)
def publicar(candidatos,treino,teste):
    import mlflow, mlflow.sklearn
    from mlflow.models import infer_signature
    import sklearn, skops
    from mlflow.tracking import MlflowClient
    cliente=MlflowClient()
    vencedor=max(candidatos,key=lambda z:z['f1_macro'])
    from mlflow.exceptions import MlflowException
    try:
        atual=cliente.get_model_version_by_alias(NOME,'champion')
    except MlflowException as erro:
        if erro.error_code!='RESOURCE_DOES_NOT_EXIST':
            raise
        atual=None
    referencia=cliente.get_run(atual.run_id).data.metrics['f1_macro'] if atual else None
    if not promover(vencedor['f1_macro'],referencia):
        get_run_logger().warning('Sem promoção. F1 de validação %.5f, mínimo %.2f, champion %s',
                                 vencedor['f1_macro'],F1_MINIMO,referencia)
        return atual.version if atual else None
    # Reproduz o mesmo ajuste determinístico sem incorporar validação ou teste.
    modelo=modelos()[vencedor['nome']].fit(*treino)
    metricas,matriz=avaliar(modelo,teste)
    with mlflow.start_run(run_id=vencedor['run']):
        mlflow.log_metrics({'teste_'+k:v for k,v in metricas.items()})
        mlflow.log_dict({'ordem':ROTULOS,'matriz':matriz},'teste.json')
        mlflow.log_param('limiar',LIMIAR)
        mlflow.log_param('teste',len(teste[0]))
        info=mlflow.sklearn.log_model(modelo,name='classificador',serialization_format='skops',
            skops_trusted_types=['sklearn.calibration._CalibratedClassifier','sklearn.calibration._SigmoidCalibration'],
            signature=infer_signature(treino[0][:5],modelo.predict(treino[0][:5])),
            pip_requirements=['scikit-learn=='+sklearn.__version__,'skops=='+skops.__version__])
        versao=mlflow.register_model(info.model_uri,NOME,await_registration_for=60)
    versao=str(versao.version)
    validado=mlflow.sklearn.load_model(f'models:/{NOME}/{versao}')
    if list(validado.classes_)!=ROTULOS or validado.predict_proba(teste[0][:1]).shape!=(1,5):
        raise RuntimeError('O modelo registrado não passou na validação')
    relatorio=dict(versao=versao,modelo=vencedor['nome'],run=vencedor['run'],
        validacao=candidatos,teste=metricas,matriz=matriz,rotulos=ROTULOS,limiar=LIMIAR)
    with closing(sqlite3.connect('data/dados.db',timeout=20)) as db,db:
        db.execute('INSERT OR REPLACE INTO treinamentos(versao,relatorio) VALUES (?,?)',
                   (versao,json.dumps(relatorio,ensure_ascii=False)))
    cliente.set_registered_model_alias(NOME,'champion',versao)
    return versao

@flow(name='docflux-treinamento',on_failure=[registrar_falha])
def treinar():
    import mlflow
    preparar(Path('data'))
    treino,val,teste=validar()
    experimento=mlflow.set_experiment('DocFlux - Classificacao').experiment_id
    candidatos=ajustar.map(list(modelos()),unmapped(treino),unmapped(val),unmapped(experimento)).result()
    return publicar(candidatos,treino,teste)

if __name__=='__main__':
    treinar()
