#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose config -q
docker compose ps
docker compose exec -T -e DOCFLUX_ML=0 fluxo python -m unittest -v
for n in {1..60}; do
    echo "Conferindo execução e registro do modelo..."
    if ! curl -fsS "http://127.0.0.1:15051/api/2.0/mlflow/registered-models/alias?name=docflux-documentos&alias=champion" >/dev/null; then sleep 5; continue; fi
    if curl -fsS http://127.0.0.1:14221/api/health >/dev/null &&
       curl -fsS http://127.0.0.1:18512/_stcore/health >/dev/null &&
       docker compose exec -T fluxo python - <<'PY'
import sqlite3, os, json, urllib.request
api=os.environ['PREFECT_API_URL']
def consulta(path,payload=None):
    req=urllib.request.Request(api+path,data=json.dumps(payload).encode() if payload else None,
                               headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=8) as resp:
        return json.load(resp)
for nome in ('docflux-treinamento/docflux-treinamento','docflux/docflux-lote'):
    dep=consulta('/deployments/name/'+nome)
    if dep['paused'] or not any(s['active'] for s in dep['schedules']):
        raise SystemExit('Agendamento inativo em '+nome)
runs=consulta('/flow_runs/filter',{'flow_runs':{'deployment_id':{'any_':[dep['id']]},
               'state':{'type':{'any_':['COMPLETED']}}},'limit':10,'sort':'END_TIME_DESC'})
if len(runs)<2: raise SystemExit('Aguardando duas execuções do deployment de lotes')
with sqlite3.connect('file:data/dados.db?mode=ro',uri=True) as db:
    for r in runs[:2]:
        if not db.execute('select 1 from lotes where id=?',(r['id'],)).fetchone(): raise SystemExit(1)
    print('Lotes, únicos e categorias',db.execute('select (select count(*) from lotes),(select count(*) from documentos),(select count(*) from gold)').fetchone())
    if db.execute('select count(*) from lotes').fetchone()[0]<2: raise SystemExit(1)
    if not db.execute("select 1 from treinamentos").fetchone(): raise SystemExit(1)
    assert db.execute('select count(*) from documentos').fetchone()[0]>=10
    assert db.execute('select count(*) from gold').fetchone()[0]>=5
PY
    then
        echo 'Interfaces disponíveis, dois agendamentos ativos, alias champion confirmado e pelo menos dois lotes registrados.'
        exit 0
    fi
    echo 'Aguardando o segundo lote...'
    sleep 5
done
docker compose logs --tail 40 fluxo
exit 1
