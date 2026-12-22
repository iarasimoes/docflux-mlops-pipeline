"""Dados artificiais e avaliação. Nenhuma leitura do acervo do portal."""
from random import Random
import re

NOME='docflux-documentos'
LIMIAR=0.76
SEMENTE=2027
TERMOS={
 'Boleto':'boleto|linha digitável|beneficiário|cedente|vencimento|nosso número|compensação bancária|pagador|código de barras|carteira de cobrança|ficha de compensação|banco emissor',
 'Apólice':'apólice|segurado|cobertura|franquia|sinistro|prêmio|indenização|seguradora|assistência|vigência do seguro|risco coberto|corretora',
 'Nota fiscal':'nota fiscal|emitente|ICMS|CFOP|tributos|destinatário|DANFE|chave de acesso|mercadoria|inscrição estadual|NFe|valor dos produtos',
 'Comprovante':'comprovante|transferência|autenticação|PIX|conta de destino|pagamento concluído|transação realizada|banco de origem|débito realizado|identificador bancário|remetente|operação efetuada',
 'Contrato':'contrato|cláusula|contratante|contratada|obrigações|partes|prestação de serviços|prazo de execução|rescisão|foro eleito|assinaturas|termo aditivo'}
ROTULOS=sorted(TERMOS)
FORMATOS=[
 'Registro {n}. {a}. Dados de {b} e {c}. Campo {d}. {x}',
 '{a} / {c} / {d} / {b}. Referência {n}. {x}',
 'Demonstrativo {n} para conferência de {b}. {d}, {a} e {c}. {x}',
 'Emitido sob o número {n}. Item principal {c}. {a}. {x}. {b} {d}',
 'Seção I {d}. Seção II {c}. {x}. Documento {n} de {b} e {a}',
 '{c} referente a {a}. {x}. Consulte {d} e {b}. Protocolo {n}',
 'Resumo de {b} e {a}, com {c}. Anexo {x}. Nº {n} • {d}',
 'Folio {n} | {d} | {a} | {x} | {b} | {c}',
 'Por solicitação, confira {c} e {b}. Arquivo {n}. Observações {x}. {a} {d}',
 'Relatório {n} sobre {a}. Consta também {d}. Complementos {b}, {x}, {c}.']
def gerar():
    rng=Random(SEMENTE)
    saida=[]
    for classe in ROTULOS:
        for grupo,formato in enumerate(FORMATOS):
            for i in range(30):
                a,b,c,d=rng.sample(TERMOS[classe].split('|'),4)
                def ruido():
                    outro=rng.choice([k for k in ROTULOS if k!=classe])
                    return rng.choice(TERMOS[outro].split('|'))
                x=ruido()
                if i%3==0: d=ruido()
                if i%7==0: c=ruido()
                n=str(rng.randrange(10000000,99999999))
                texto=formato.format(a=a,b=b,c=c,d=d,n=n,x=x)
                saida.append((texto,classe,grupo))
    rng.shuffle(saida)
    return saida

def dividir(dados):
    blocos=[]
    vistos=set()
    for grupos in (range(6),range(6,8),range(8,10)):
        itens=[(x,y) for x,y,g in dados if g in grupos]
        if len(itens)!=len(grupos)*150 or set(y for x,y in itens)!=set(ROTULOS):
            raise ValueError('Partição incompleta')
        for texto,_ in itens:
            chave=re.sub(r'\d+','',texto)
            if chave in vistos:
                raise ValueError('Texto duplicado após remover o identificador')
            vistos.add(chave)
        blocos.append(tuple(map(list,zip(*itens))))
    return blocos

def modelos():
    from sklearn.pipeline import make_pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.svm import LinearSVC
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import MultinomialNB
    opcoes={'Regressão logística':LogisticRegression(C=4,max_iter=500,random_state=SEMENTE),
            'Naive Bayes':MultinomialNB(alpha=.4),
            'SVM linear calibrado':CalibratedClassifierCV(LinearSVC(random_state=SEMENTE),cv=3)}
    return {k:make_pipeline(TfidfVectorizer(strip_accents='unicode',ngram_range=(1,2),min_df=2,sublinear_tf=True),m) for k,m in opcoes.items()}

def avaliar(modelo,dados):
    from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix
    x,y=dados
    pred=modelo.predict(x)
    p,r,f,_=precision_recall_fscore_support(y,pred,average='macro',zero_division=0)
    return dict(acuracia=float(accuracy_score(y,pred)),precisao=float(p),recall=float(r),f1_macro=float(f)),confusion_matrix(y,pred,labels=ROTULOS).tolist()

def evidencia(texto,categoria):
    """Uma expressão como 'Valor' sozinha não identifica um tipo documental."""
    import unicodedata
    def normal(t):
        return unicodedata.normalize('NFKD',t.lower()).encode('ascii','ignore').decode()
    s=normal(texto)
    return sum(bool(re.search(r'\b'+re.escape(normal(t))+r'\b',s)) for t in TERMOS[categoria].split('|'))>=2
