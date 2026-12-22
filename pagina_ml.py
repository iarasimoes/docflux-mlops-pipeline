"""Resultados do treino e inferência observada no acervo."""
import json
import pandas as pd
import streamlit as st
import requests
import os
from html import escape
from aprendizado import NOME

def brasil(data):
    return pd.to_datetime(data,utc=True).tz_convert('America/Sao_Paulo').strftime('%d/%m/%Y %H:%M:%S')

def mostrar(docs,ler):
    registros=ler('SELECT * FROM treinamentos ORDER BY rowid DESC')
    a,b=st.columns([3,1],vertical_alignment='center')
    a.caption('Classificação de textos em português  •  TF-IDF  •  Cinco categorias')
    b.link_button('Abrir MLflow','http://127.0.0.1:15051',width='stretch',icon=':material/open_in_new:')
    if registros.empty:
        st.info('Nenhum treinamento registrado. Aguarde a inicialização ou consulte os logs do serviço fluxo.')
        return
    ativo=None
    try:
        resp=requests.get(os.getenv('MLFLOW_TRACKING_URI','http://127.0.0.1:15051')+'/api/2.0/mlflow/registered-models/alias',
                          params={'name':NOME,'alias':'champion'},timeout=2)
        resp.raise_for_status()
        ativo=str(resp.json()['model_version']['version'])
    except (requests.RequestException,KeyError,ValueError):
        st.warning('Sem confirmação do alias no MLflow. Exibindo o último treinamento salvo.')
    opcoes=registros.versao.tolist()
    if ativo and ativo not in opcoes:
        st.warning('A versão ativa não possui relatório salvo no portal.')
    v=st.selectbox('Versão do treinamento',opcoes,index=opcoes.index(ativo) if ativo in opcoes else 0,
        format_func=lambda n:'Versão '+n+('   •   champion' if n==ativo else '')) if len(opcoes)>1 else opcoes[0]
    registro=registros[registros.versao==v].iloc[0]
    r=json.loads(registro.relatorio)
    nome=escape(r['modelo'])
    tag='CHAMPION' if v==ativo else 'RELATÓRIO SALVO'
    st.html(f"""<div style="background:#113843;border-radius:16px;color:white;padding:22px 26px">
    <div style="font-size:11px;color:#86e6c9;font-weight:700;letter-spacing:2px">{tag} &nbsp; / &nbsp; VERSÃO {escape(v)}</div>
    <div style="font-size:25px;font-weight:700;margin:6px 0">{nome}</div>
    <div style="color:#d2e4e8;font-size:14px">Treinado em {brasil(registro.criado)} &nbsp; · &nbsp; 900 textos de treino &nbsp; · &nbsp; 300 de validação &nbsp; · &nbsp; 300 de teste</div></div>""")
    for col,(k,t) in zip(st.columns(4),[('acuracia','Acurácia'),('precisao','Precisão macro'),('recall','Recall macro'),('f1_macro','F1 macro')]):
        col.html(f'<div class="box"><div class="small">{t} no teste</div><b style="font-size:28px">{r["teste"][k]*100:.2f}%</b></div>'.replace('.',','))
    st.caption('Resultados de teste em textos sintéticos com formatos separados. A matriz considera a categoria mais provável antes da triagem por confiança.')
    t1,t2,t3=st.tabs(['Comparação dos modelos','Matriz de confusão','Uso no portal'])
    with t1:
        st.subheader('Seleção pelo F1 macro de validação')
        dados=sorted(r['validacao'],key=lambda x:x['f1_macro'],reverse=True)
        conteudo=''
        for i,item in enumerate(dados):
            n=escape(item['nome'])
            f=item['f1_macro']*100
            conteudo+=f'<div class="row"><b>{n}</b><span>{f:.2f}%</span></div><div class="bar"><i style="width:{f}%;background:{"#168b76" if not i else "#90b6c4"}"></i></div>'
        st.html('<div class="box">'+conteudo+'</div>')
        tab=pd.DataFrame(dados).rename(columns={'nome':'Modelo','acuracia':'Acurácia','precisao':'Precisão','recall':'Recall','f1_macro':'F1 macro','run':'ID no MLflow'})
        st.dataframe(tab[['Modelo','Acurácia','Precisão','Recall','F1 macro','ID no MLflow']].round(4),hide_index=True,width='stretch')
        st.caption('As três últimas métricas usam média macro. A escolha dá o mesmo peso às cinco classes.')
    with t2:
        st.caption('Linhas indicam a classe verdadeira. Colunas indicam a previsão. A diagonal mostra os acertos.')
        tabela=pd.DataFrame(r['matriz'],columns=r['rotulos'],index=r['rotulos'])
        st.dataframe(tabela.style.background_gradient(cmap='BuGn',axis=None),width='stretch')
        st.write(f"{sum(row[i] for i,row in enumerate(r['matriz']))} acertos em 300 exemplos.")
    with t3:
        d=docs[(docs.metodo=='ML')&(docs.versao==v)]
        baixos=d[d.confianca<r['limiar']]
        st.write(f"{len(d)} previsões com a versão {v}. {len(baixos)} ficaram abaixo do limite de {r['limiar']:.0%} no processamento inicial.")
        st.caption('A confiança é a probabilidade estimada para a categoria sugerida. Valor ausente ou menos de duas expressões específicas também exigem revisão. Registros anteriores à integração ficam fora deste gráfico.')
        if len(d):
            contagem=pd.cut(d.confianca,[-1,.499999999,.759999999,.899999999,1],labels=['A • <50%','B • 50 a <76%','C • 76 a <90%','D • 90 a 100%']).value_counts(sort=False)
            st.bar_chart(pd.DataFrame({'Intervalo':contagem.index.astype(str),'Quantidade':contagem.values}),x='Intervalo',y='Quantidade',color='#138673')
            st.dataframe(d[['nome','sugestao','confianca','estado']].rename(columns={'nome':'Arquivo','sugestao':'Sugestão','confianca':'Probabilidade','estado':'Situação atual'}),hide_index=True,width='stretch')
        else:
            st.info('Envie os arquivos 05 e 06 da pasta demonstracao para testar as primeiras previsões.')
