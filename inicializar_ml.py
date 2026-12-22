"""Treina na primeira inicialização. Falhas não impedem o processamento por regras."""
import os
import logging
from aprendizado import NOME
from pathlib import Path
from documentos import preparar

def inicializar():
    if os.environ.get('DOCFLUX_ML')!='1':
        return
    from mlflow.tracking import MlflowClient
    from mlflow.exceptions import MlflowException
    from treinar import treinar
    preparar(Path('data'))
    client=MlflowClient()
    try:
        v=client.get_model_version_by_alias(NOME,'champion')
        print('Modelo disponível, versão',v.version)
    except MlflowException as err:
        if err.error_code != 'RESOURCE_DOES_NOT_EXIST':
            raise
        print('Registro sem champion. Iniciando treinamento.')
        treinar()

if __name__=='__main__':
    try:
        inicializar()
    except Exception:
        logging.exception('Treinamento indisponível. A triagem pode usar regras. Verifique o serviço MLflow.')
