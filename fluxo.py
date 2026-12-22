from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import os
import sys
from prefect import flow, task, get_run_logger, serve
from prefect.schedules import Cron
from prefect.runtime import flow_run
from prefect.cache_policies import NO_CACHE
import documentos as docs
from treinar import treinar

opcoes=dict(retries=2,retry_delay_seconds=3,cache_policy=NO_CACHE,persist_result=False)

@task(**opcoes)
def listar(base):
    docs.preparar(base)
    return sorted(p for p in (base/'entrada').iterdir() if p.suffix.lower()=='.pdf')

@task(name='Bronze',**opcoes)
def bronze(base,arquivo):
    marcador=base/'simular-falha'
    if marcador.exists():
        marcador.unlink()
        raise OSError('Falha transitória simulada para demonstrar retry')
    return docs.bronze(base,arquivo)

silver=task(docs.silver,name='Silver',**opcoes)
classificar=task(docs.classificar_doc,name='Classificar',**opcoes)
gravar=task(docs.gravar,name='Gravar',**opcoes)

@task(name='Gold',**opcoes)
def gold(base):
    with closing(sqlite3.connect(base/'dados.db',timeout=20)) as db:
        linhas=db.execute('SELECT * FROM gold ORDER BY categoria').fetchall()
    get_run_logger().info('Gold (categoria, quantidade, centavos) %s',linhas)
    return linhas

@task(**opcoes)
def registrar(base,run,contagem):
    with closing(sqlite3.connect(base/'dados.db',timeout=20)) as db, db:
        db.execute('INSERT OR REPLACE INTO lotes(id,novos,repetidos,revisao,erros) VALUES (?,?,?,?,?)',
                   (run,*(contagem[k] for k in ['Classificado','Repetido','Revisão','Quarentena'])))

@flow(name='docflux',on_failure=[docs.registrar_falha])
def pipeline():
    base=Path('data')
    run=str(flow_run.id)
    contagem=Counter()
    lista=listar.submit(base)
    arquivos=lista.result()
    marcador=base/'simular-falha-lote'
    if marcador.exists():
        marcador.unlink()
        raise RuntimeError('Falha de lote simulada para demonstração')
    finais=[]
    for pdf in arquivos:
        original=bronze.submit(base,pdf,wait_for=[lista])
        estado='Repetido'
        if original.result() is not None:
            doc=silver.submit(base,original)
            if doc.result().get('estado')!='Quarentena':
                doc=classificar.submit(doc,run)
            fim=gravar.submit(base,doc,run)
            estado=fim.result()
            finais.append(fim)
        else:
            finais.append(original)
        get_run_logger().info('%s → %s',pdf.name,estado)
        contagem[estado]+=1
    totais=gold.submit(base,wait_for=finais)
    totais.result()
    registrar(base,run,contagem,wait_for=[totais])
    get_run_logger().info('Resumo do lote %s',dict(contagem))
    return dict(contagem)

if __name__=='__main__':
    if '--servir' in sys.argv:
        intervalo=max(5,int(os.getenv('INTERVALO','30')))
        serve(pipeline.to_deployment(name='docflux-lote',interval=intervalo),
              treinar.to_deployment(name='docflux-treinamento',
                  schedules=[Cron('0 3 * * 0',timezone='America/Sao_Paulo')]),
              limit=1)
    else:
        pipeline()
