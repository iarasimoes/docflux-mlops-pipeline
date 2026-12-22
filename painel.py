from contextlib import closing
from pathlib import Path
import sqlite3, re, csv, io, threading
from html import escape as esc
import streamlit as st
import pandas as pd
from pagina_ml import brasil,mostrar
from operacoes import iniciar, enviar, decidir, MODELOS

st.set_page_config(page_title='DocFlux • Central de documentos',page_icon='📂',layout='wide')
base=Path('data')
iniciar(base)
st.html("""<style>
[data-testid=stSidebar]{background:#102e39;min-width:245px!important;max-width:245px!important}
[data-testid=stSidebar] [data-testid=stSidebarContent]{background:#102e39}
[data-testid=stSidebar] button{color:#d7e6e9;background:transparent;border:0;justify-content:flex-start;padding:.6rem .8rem;min-height:43px}
[data-testid=stSidebar] button[kind=primary]{background:#24505a;color:#91f1d5}
[data-testid=stSidebar] button:hover{background:#20454e;color:white}
[data-testid=stSidebar] [data-testid=stVerticalBlock]{gap:.32rem}
[data-testid=stSidebarUserContent]{padding:0!important}
[data-testid=stToolbar]{display:none}
[data-testid=stHeader]{background:transparent;height:2.8rem}
[data-testid=stMainBlockContainer]{max-width:1350px;padding:2.5rem 3.8% 3rem}
[data-testid=stVerticalBlockBorderWrapper], [data-testid=stVerticalBlock][data-border=true]{background:white;border-radius:16px}
[data-testid=stBaseButton-secondary]{background:white}
h1{font-size:32px!important;letter-spacing:-1px;padding:0!important}
h3{font-size:18px!important;padding:0!important}
.logo{font-size:26px;letter-spacing:-1px;color:white;font-weight:750;margin:0 10px 25px}
.logo b{color:#69dfbd}
.mark{display:inline-block;width:24px;height:26px;border:2px solid #65dfbf;border-radius:5px;box-shadow:5px 5px 0 -1px #65dfbf;margin:0 15px -2px 0;transform:rotate(-9deg)}
.slabel,.eyebrow{font-size:11px;letter-spacing:1.6px;font-weight:700;text-transform:uppercase;color:#93b3bc;margin:20px 12px 9px}
.eyebrow{margin:0 0 -10px;color:#18796d}
.sub{color:#647783;font-size:14px;margin-top:5px}
.card,.box{border:1px solid #dfe6e9;border-radius:15px;background:#fff;padding:19px 21px}
.card{min-height:136px}.card strong{font-size:34px;letter-spacing:-1.4px;display:block;margin:6px 0 0}
.small{font-size:13px;color:#60727d}.dot{display:inline-block;border-radius:50%;width:9px;height:9px;margin-right:8px}
.boxtitle{font-size:17px;font-weight:700;margin-bottom:5px;letter-spacing:-.25px}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:14px}
.bar{height:7px;background:#eff4f6;border-radius:6px;margin:6px 0 14px}.bar i{display:block;height:100%;border-radius:6px;background:#259c89}
.ring{width:158px;height:158px;border-radius:100%;display:grid;place-items:center;flex-shrink:0}
.hole{background:white;border-radius:100%;width:124px;height:124px;display:grid;place-content:center;text-align:center}
.rail{border-top:1px solid #34515b;padding:20px 10px;color:#9abac4;font-size:12px;margin-top:35px}
.df-table{width:100%;font-size:13px;border:none!important}.df-table td,.df-table th{padding:11px 5px!important;text-align:left;border:0!important;border-bottom:1px solid #edf1f3!important}
.df-table th{color:#667982;font-weight:500}.df-table td:last-child{text-align:right}
@media(max-width:1050px){.ring{width:120px;height:120px}.hole{width:95px;height:95px}.card,.box{padding:13px}.row{flex-wrap:wrap}}
</style>""")

def ler(sql):
    with closing(sqlite3.connect(base/'dados.db',timeout=15)) as db:
        return pd.read_sql_query(sql,db)

docs=ler("""SELECT d.hash,d.nome,d.estado,d.categoria,d.centavos,d.motivo,d.criado,d.execucao,
            a.tipo,a.substituto, i.metodo,i.confianca,i.sugestao,i.versao
            FROM documentos d LEFT JOIN decisoes a ON a.hash=d.hash
            LEFT JOIN inferencias i ON d.hash=i.hash
            ORDER BY d.criado DESC,d.nome""")
docs['nome']=docs.nome.map(lambda n: re.sub(r'--[a-f0-9]{12}\.pdf$','.pdf',n))
lotes=ler('SELECT * FROM lotes ORDER BY rowid DESC LIMIT 500')
fila=ler('SELECT e.* FROM envios e LEFT JOIN documentos d ON e.hash=d.hash WHERE d.hash IS NULL')
rev=docs[docs.estado=='Revisão']
qua=docs[(docs.estado=='Quarentena') & docs.tipo.isna()]
ok=docs[docs.estado=='Classificado']
def moeda(n):
    return '—' if pd.isna(n) else 'R$ '+f'{n/100:,.2f}'.replace(',','_').replace('.',',').replace('_','.')
def ir(p):
    st.session_state.pagina=p
def botao(txt,p,ico):
    st.button(txt,icon=':material/'+ico+':',type='primary' if pag==p else 'secondary',
              width='stretch',on_click=ir,args=(p,),key='nav'+p)
pag=st.session_state.get('pagina','Visão geral')
with st.sidebar:
    st.html('<div class="logo"><span class="mark"></span>Doc<b>Flux</b></div><div class="slabel">Espaço de trabalho</div>')
    botao('Visão geral','Visão geral','space_dashboard')
    botao('Enviar PDFs','Enviar PDFs','cloud_upload')
    botao('Documentos','Documentos','folder_open')
    st.html('<div class="slabel">Conferência</div>')
    botao(f'Revisão   ·   {len(rev)}','Revisão','fact_check')
    botao(f'Quarentena   ·   {len(qua)}','Quarentena','shield')
    st.html('<div class="slabel">Monitoramento</div>')
    botao('Inteligência artificial','Inteligência artificial','psychology')
    botao('Execuções','Execuções','timeline')
    botao('Auditoria','Auditoria','history')
    st.html('<div class="rail">DocFlux &nbsp; / &nbsp; Laboratório PUC<br>Ambiente de demonstração<br>Horário de Brasília</div>')

a,b=st.columns([4,1],vertical_alignment='center')
a.html('<div class="eyebrow">Operação documental</div><h1>'+pag+'</h1>')
if pag=='Visão geral':
    b.button('Enviar PDFs',icon=':material/add:',type='primary',width='stretch',on_click=ir,args=('Enviar PDFs',))
else:
    b.button('Atualizar',icon=':material/refresh:',width='stretch')
if 'msg' in st.session_state:
    st.success(st.session_state.pop('msg'))
def exportar(df,nome):
    buf=io.StringIO()
    out=csv.writer(buf,delimiter=';')
    out.writerow(df.columns)
    for row in df.fillna('').itertuples(index=False,name=None):
        out.writerow([("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for v in row])
    st.download_button('Exportar CSV',buf.getvalue().encode('utf-8-sig'),nome+'.csv','text/csv',icon=':material/download:')
def tabela(df,nome):
    st.dataframe(df.drop(columns=['SHA-256'],errors='ignore'),hide_index=True,width='stretch',height='auto')
    exportar(df,nome)
def historico():
    return lotes.assign(fim=lotes.fim.map(brasil)).rename(columns={'fim':'Conclusão (BRT)','novos':'Classificados','repetidos':'Repetidos','revisao':'Revisão','erros':'Quarentena','id':'Execução Prefect'})[['Conclusão (BRT)','Classificados','Repetidos','Revisão','Quarentena','Execução Prefect']]

if pag=='Visão geral':
    c,d=st.columns([5,1],vertical_alignment='center')
    c.html('<div class="sub">'+('Último lote em '+brasil(lotes.iloc[0].fim)+' BRT' if len(lotes) else 'Aguardando primeiro lote')+' &nbsp; · &nbsp; '+str(len(fila))+' na fila de envio</div>')
    d.button('Atualizar',icon=':material/refresh:',width='stretch')
    total=len(docs)
    taxa=len(ok)*100/total if total else 0
    cores=['#4b74bb','#169b83','#d89522','#d36963']
    cards=[('Documentos únicos',total,'Por conteúdo'),('Classificados',len(ok),f'{taxa:.1f}% do total'.replace('.',',')),('Em revisão',len(rev),'Aguardam decisão'),('Quarentena',len(qua),'Sem substituição')]
    for col,(label,n,desc),cor in zip(st.columns(4),cards,cores):
        col.html(f'<div class="card"><div class="small"><i class="dot" style="background:{cor}"></i>{label}</div><strong>{n}</strong><div class="small">{desc}</div></div>')
    left,right=st.columns([1.1,1])
    gold=ler('SELECT * FROM gold ORDER BY quantidade DESC,categoria')
    s='<div class="box" style="min-height:358px"><div class="boxtitle">Classificados por categoria</div><div class="small" style="margin-bottom:19px">Volume e valor informado nos documentos</div>'
    for r in gold.itertuples():
        s+=f'<div class="row"><span>{esc(r.categoria)} &nbsp; <b>{r.quantidade}</b></span><span>{moeda(r.total_centavos)}</span></div><div class="bar"><i style="width:{100*r.quantidade/max(1,len(ok))}%"></i></div>'
    left.html(s+('' if len(gold) else 'Nenhum documento classificado.')+'</div>')
    q=100*len(rev)/max(total,1)+taxa
    s=f"""<div class="box" style="min-height:358px"><div class="boxtitle">Situação dos documentos</div><div class="small">Inclui originais substituídos na quarentena</div>
    <div class="row" style="margin:33px 0;gap:20px"><div class="ring" style="background:conic-gradient(#169b83 0% {taxa}%,#d89522 {taxa}% {q}%,{'#d36963' if total else '#eee'} {q}% 100%)">
    <div class="hole"><b style="font-size:26px">{taxa:.0f}%</b><span class="small">classificados</span></div></div><div style="flex:1">"""
    for label,n,cor in zip(['Classificados','Revisão','Quarentena'],[len(ok),len(rev),total-len(ok)-len(rev)],cores[1:]):
        s+=f'<div class="row" style="padding:10px 0"><span><i class="dot" style="background:{cor}"></i>{label}</span><b>{n}</b></div>'
    right.html(s+'</div></div></div>')
    s='<div class="box"><div class="boxtitle">Últimas execuções</div><div style="overflow:auto"><table class="df-table"><thead><tr>'+''.join(f'<th>{k}</th>' for k in historico().columns[:-1])+'</tr></thead><tbody>'
    for row in historico().head(4).itertuples(index=False,name=None):
        s+='<tr>'+''.join(f'<td>{esc(str(v))}</td>' for v in row[:-1])+'</tr>'
    st.html(s+'</tbody></table></div></div>')
    st.caption('A cada lote, o fluxo verifica novamente a entrada. Repetidos inclui os arquivos que já estavam na pasta.')

elif pag=='Enviar PDFs':
    st.write('Envie até 10 PDFs fictícios por vez. Cada arquivo pode ter até 5 MB e 20 páginas com texto selecionável.')
    with st.form('enviar',clear_on_submit=True):
        arquivos=st.file_uploader('Selecione ou arraste os documentos',type=['pdf'],accept_multiple_files=True)
        if st.form_submit_button('Enviar para a fila',type='primary'):
            if not 1<=len(arquivos)<=10:
                st.warning('Selecione de 1 a 10 arquivos.')
            else:
                saida=[]
                for item in arquivos:
                    try:
                        status,chave=enviar(base,item.name,item.getvalue())
                    except ValueError as exc:
                        status,chave=str(exc),''
                    saida.append([item.name,status,chave])
                st.session_state.ultimo=saida
    @st.fragment(run_every=5)
    def recibo():
        if 'ultimo' in st.session_state:
            estados=dict(ler('SELECT hash,estado FROM documentos').values)
            st.subheader('Último envio')
            st.dataframe(pd.DataFrame([[n,s,estados.get(h,'Aguardando' if h else 'Recusado')] for n,s,h in st.session_state.ultimo],columns=['Arquivo','Envio','Processamento']),hide_index=True,width='stretch')
            st.caption('Esta lista atualiza a cada 5 segundos. O Prefect agenda lotes a cada 30 segundos por padrão.')
    recibo()
    st.info('Cópias idênticas são reconhecidas mesmo com outro nome. Para testar, use os PDFs da pasta demonstracao do projeto.')

elif pag=='Inteligência artificial':
    mostrar(docs,ler)
elif pag=='Execuções':
    st.write('Últimos 500 lotes concluídos. Os totais mostram o resultado original de cada lote, antes das decisões manuais.')
    st.link_button('Abrir Prefect', 'http://127.0.0.1:14221/runs',icon=':material/open_in_new:')
    if len(lotes):
        st.subheader('Novos documentos por lote')
        st.bar_chart(historico().head(20),x='Conclusão (BRT)',y=['Classificados','Revisão','Quarentena'],color=['#169b83','#d89522','#d36963'])
    tabela(historico(),'lotes')
    st.subheader('Falhas de fluxo')
    falhas=ler('SELECT criado,fluxo,id,motivo FROM falhas ORDER BY rowid DESC LIMIT 100')
    if falhas.empty:
        st.caption('Nenhuma falha final registrada. Retentativas recuperadas aparecem no Prefect.')
    else:
        falhas['criado']=falhas.criado.map(brasil)
        st.dataframe(falhas.rename(columns={'criado':'Data (BRT)','fluxo':'Fluxo','id':'Execução Prefect','motivo':'Mensagem'}),hide_index=True)
elif pag=='Auditoria':
    st.write('Registro das decisões manuais. O responsável é declarado no formulário.')
    a=ler("""SELECT instante AS UTC,d.nome AS Arquivo,tipo AS Decisão,responsavel AS Responsável,nota AS Justificativa,
          antes AS Original,depois AS Final, anterior AS 'Antes (centavos)',novo AS 'Depois (centavos)',a.hash,substituto
          FROM decisoes a JOIN documentos d ON d.hash=a.hash ORDER BY instante DESC""")
    if len(a):
        a['Brasília']=a.pop('UTC').map(brasil)
        tabela(a.fillna({'substituto':'—'}),'auditoria')
    else: st.info('Nenhuma decisão registrada até agora.')
else:
    fonte={'Revisão':rev,'Quarentena':qua,'Documentos':docs}[pag].copy()
    if pag=='Quarentena':
        st.info('Envie uma versão corrigida em Enviar PDFs. Depois da classificação, vincule a nova versão aqui. O original fica preservado.')
    if pag=='Documentos':
        c1,c2,c3=st.columns([2,1,1])
        busca=c1.text_input('Buscar por nome ou hash')
        estado=c2.selectbox('Situação',['Todas','Classificado','Revisão','Quarentena'])
        categoria=c3.selectbox('Categoria',['Todas',*MODELOS,'Indefinido'])
        if busca:
            fonte=fonte[fonte.nome.str.contains(busca,case=False,regex=False)|fonte.hash.str.contains(busca,case=False,regex=False)]
        if estado!='Todas': fonte=fonte[fonte.estado==estado]
        if categoria!='Todas': fonte=fonte[fonte.categoria==categoria]
        if len(fonte):
            fonte['Valor']=fonte.centavos.map(moeda)
            vis=fonte[['nome','categoria','Valor','estado']].copy()
            vis['Método inicial']=fonte.metodo.fillna('Anterior ao ML')
            vis['Confiança']=fonte.confianca.map(lambda x:'—' if pd.isna(x) else f'{x:.1%}'.replace('.',','))
            vis['Versão']=fonte.versao.fillna('—')
            vis['Entrada (BRT)']=fonte.criado.map(brasil)
            vis['Decisão']=fonte.tipo.fillna('—')
            vis['ID']=fonte.hash.str[:10]
            vis['SHA-256']=fonte.hash
            vis['estado']=vis.estado.map({'Revisão':'🟠 Revisão','Quarentena':'🔴 Quarentena','Classificado':'🟢 Classificado'})
            tabela(vis.rename(columns={'nome':'Arquivo','categoria':'Categoria','estado':'Situação'}),'documentos')
    if not len(fonte):
        st.info('Nenhum documento nesta seleção.')
        st.stop()
    nomes={r.hash:f'{r.nome} · {r.hash[:8]}' for r in fonte.itertuples()}
    escolha=st.selectbox('Abrir documento',list(nomes.values()))
    chave=next(h for h,n in nomes.items() if n==escolha)
    r=fonte[fonte.hash==chave].iloc[0]
    l,rgt=st.columns(2)
    with l:
        st.subheader('Prévia do documento')
        caminho=base/'bronze'/f'{chave}.pdf'
        if r.estado=='Quarentena':
            st.warning('Prévia indisponível para arquivos em quarentena.')
        elif caminho.is_file() and re.fullmatch('[a-f0-9]{64}',chave):
            import pypdfium2 as pdfium
            @st.cache_resource
            def trava():
                return threading.Lock()
            try:
                with trava():
                    with pdfium.PdfDocument(str(caminho)) as pdf:
                        num=st.number_input('Página',1,len(pdf),key='pag'+chave)
                        p=pdf[num-1]
                        escala=min(2,1200/max(p.get_size()))
                        imagem=p.render(scale=escala).to_pil().copy()
                st.image(imagem,width='stretch')
            except Exception:
                st.info('Não foi possível renderizar este PDF. Consulte o texto extraído.')
            st.download_button('Baixar original',caminho.read_bytes(),r.nome,'application/pdf')
        else:
            st.info('Original indisponível.')
    with rgt:
        st.subheader('Dados do processamento')
        st.write(r.estado+' · '+r.categoria+' · '+moeda(r.centavos))
        st.caption('Entrada em '+brasil(r.criado)+' BRT')
        if r.metodo=='ML':
            st.caption(f'Sugestão original • {r.sugestao} · {r.confianca:.1%} · Modelo v{r.versao}')
        else:
            st.caption('Método inicial • '+(r.metodo or 'Anterior à integração com ML'))
        if r.motivo: st.text('Motivo inicial: '+r.motivo)
        if r.tipo: st.text(r.tipo)
        if r.substituto: st.code(r.substituto)
        with st.expander('Texto extraído e rastreabilidade'):
            with closing(sqlite3.connect(base/'dados.db')) as db:
                st.text(db.execute('SELECT texto FROM documentos WHERE hash=?',(chave,)).fetchone()[0] or 'Sem texto')
            st.caption('SHA-256')
            st.code(chave)
            st.caption('Execução Prefect')
            st.code(r.execucao)
        if pag in ('Revisão','Quarentena'):
            with st.form('decidir'+chave):
                cat=valor=sub=None
                if pag=='Revisão':
                    cat=st.selectbox('Categoria confirmada',list(MODELOS),index=None)
                    valor=st.text_input('Valor em reais',value='' if pd.isna(r.centavos) else f'{r.centavos/100:.2f}'.replace('.',','),placeholder='1250,90')
                else:
                    opcoes={x.hash:f'{x.nome} · {x.hash[:8]}' for x in ok.itertuples() if x.criado>=r.criado}
                    escolha_sub=st.selectbox('Versão corrigida já classificada',list(opcoes.values()),index=None)
                    sub=next((h for h,n in opcoes.items() if n==escolha_sub),None)
                pessoa=st.text_input('Responsável',max_chars=80)
                nota=st.text_area('Justificativa',max_chars=400)
                if st.form_submit_button('Confirmar decisão',type='primary'):
                    try:
                        decidir(base,chave,pessoa,nota,cat,valor,sub)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state.msg='Decisão registrada na auditoria.'
                        st.rerun()
