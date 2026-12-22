"""Cache local em memória. Confere o alias uma vez por lote com documento novo."""
import os, logging
from aprendizado import LIMIAR, NOME, ROTULOS
_cache={}
_log=logging.getLogger('docflux')

def obter(run):
    if _cache.get('run')==run:
        return _cache.get('atual')
    _cache.update(run=run,atual=None)
    try:
        import mlflow.sklearn
        from mlflow.tracking import MlflowClient
        v=str(MlflowClient().get_model_version_by_alias(NOME,'champion').version)
        if _cache.get('versao')!=v:
            modelo=mlflow.sklearn.load_model(f'models:/{NOME}/{v}')
            if list(modelo.classes_)!=ROTULOS:
                raise ValueError('Categorias incompatíveis')
            _cache.update(versao=v,modelo=modelo)
        _cache['atual']=(_cache['modelo'],v)
    except Exception as exc:
        _log.warning('MLflow indisponível. Usando regras neste lote (%s).',type(exc).__name__)
    return _cache['atual']

def sugerir(texto,run,regra):
    if os.getenv('DOCFLUX_ML')!='1':
        return regra,None,None,'Regras'
    ativo=obter(run)
    if ativo:
        modelo,v=ativo
        try:
            scores=modelo.predict_proba([texto])[0]
            i=int(scores.argmax())
            return str(modelo.classes_[i]),float(scores[i]),v,'ML'
        except Exception:
            _log.exception('Inferência falhou. Usando regras.')
    return regra,None,None,'Contingência'
