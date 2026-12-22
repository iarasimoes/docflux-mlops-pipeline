"""Núcleo independente do orquestrador. Apenas PDFs sintéticos com texto."""
import hashlib
import io
import re
import sqlite3
import unicodedata
from pathlib import Path
from contextlib import closing
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from reportlab.pdfgen.canvas import Canvas

MODELOS = {
    "Nota fiscal": ("NOTA FISCAL", "ICMS", "EMITENTE"),
    "Contrato": ("CONTRATO", "CLAUSULA", "CONTRATANTE"),
    "Boleto": ("BOLETO", "LINHA DIGITAVEL", "BENEFICIARIO"),
    "Apólice": ("APOLICE", "SEGURADO", "COBERTURA"),
    "Comprovante": ("COMPROVANTE", "TRANSFERENCIA", "AUTENTICACAO"),
}

def preparar(base):
    for pasta in ('entrada','bronze','quarentena'):
        (base/pasta).mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(base/'dados.db', timeout=20)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS documentos(
          hash TEXT PRIMARY KEY, nome TEXT, texto TEXT, categoria TEXT,
          centavos INTEGER, estado TEXT, motivo TEXT, execucao TEXT,
          criado TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS treinamentos(
             versao TEXT PRIMARY KEY, relatorio TEXT, criado TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS inferencias(
             hash TEXT PRIMARY KEY, metodo TEXT, sugestao TEXT, confianca REAL, versao TEXT);
        CREATE VIEW IF NOT EXISTS gold AS
          SELECT categoria, COUNT(*) quantidade, SUM(centavos) total_centavos
          FROM documentos WHERE estado='Classificado' GROUP BY categoria;
        CREATE TABLE IF NOT EXISTS falhas(
          id TEXT PRIMARY KEY, fluxo TEXT, motivo TEXT, criado TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS lotes(
          id TEXT PRIMARY KEY, novos INTEGER, repetidos INTEGER,
          revisao INTEGER, erros INTEGER, fim TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

def amostras(base, extra=False):
    preparar(base)
    pasta = base/'entrada'
    for i, termos in enumerate(MODELOS.values()):
        for n in range(2):
            caminho = pasta/f'exemplo-{i}-{n}.pdf'
            if caminho.exists():
                continue
            c = Canvas(str(caminho), invariant=1)
            c.setFont('Helvetica-Bold',20)
            c.drawString(55,770,termos[0])
            c.setFont('Helvetica',13)
            for y,linha in enumerate(['DOCFLUX | EXEMPLO FICTICIO',termos[1],termos[2],
                                      f'Referencia DF-{i}{n}',f'Valor: R$ {100+i*100+n*10},50']):
                c.drawString(55,715-28*y,linha)
            c.save()
    if extra:
        (pasta/'renomeado.pdf').write_bytes((pasta/'exemplo-0-0.pdf').read_bytes())
        (pasta/'invalido.pdf').write_bytes(b'Exemplo sem estrutura de PDF')
        c = Canvas(str(pasta/'duvida.pdf'), invariant=1)
        c.drawString(50,750,'Documento sem categoria conhecida')
        c.save()

def extrair(raw):
    pdf = PdfReader(io.BytesIO(raw))
    if pdf.is_encrypted or len(pdf.pages)>20:
        raise ValueError('PDF protegido ou acima de 20 páginas')
    texto = ' '.join(' '.join(p.extract_text() or '' for p in pdf.pages).split())
    if not texto:
        raise ValueError('Sem texto selecionável')
    return texto

def classificar(texto):
    norm = unicodedata.normalize('NFKD',texto.upper()).encode('ascii','ignore').decode()
    pontos = {cat:sum(t in norm for t in termos) for cat,termos in MODELOS.items()}
    maior = max(pontos.values())
    if maior<2 or list(pontos.values()).count(maior)>1:
        return 'Indefinido'
    return max(pontos,key=pontos.get)

def bronze(base, arquivo):
    if arquivo.is_symlink() or not arquivo.is_file():
        raise OSError('Somente arquivos regulares são permitidos')
    raw = arquivo.read_bytes()
    chave = hashlib.sha256(raw).hexdigest()
    with closing(sqlite3.connect(base/'dados.db', timeout=20)) as db:
        if db.execute('SELECT 1 FROM documentos WHERE hash=?',(chave,)).fetchone():
            return None
    (base/'bronze'/f'{chave}.pdf').write_bytes(raw)
    return dict(chave=chave,nome=arquivo.name)

def silver(base, original):
    doc=dict(original, texto='', cat='Indefinido', valor=None, motivo='',
             metodo='Sem leitura', confianca=None, versao=None)
    nome=doc['chave']+'.pdf'
    raw=(base/'bronze'/nome).read_bytes()
    try:
        texto=extrair(raw)
    except (PyPdfError,ValueError,IndexError,KeyError,RecursionError,OverflowError) as exc:
        (base/'quarentena'/nome).write_bytes(raw)
        doc.update(estado='Quarentena', motivo=str(exc)[:150])
        return doc
    doc['texto']=texto
    m = re.search(r'R\$\s*([\d.]+),(\d{2})\b',texto)
    if m and re.fullmatch(r'\d{1,12}|\d{1,3}(?:\.\d{3}){1,3}',m[1]):
        doc['valor']=int(m[1].replace('.','')+m[2])
    return doc

def classificar_doc(doc,run):
    from predicao import sugerir,LIMIAR
    from aprendizado import evidencia
    texto,valor=doc['texto'],doc['valor']
    cat,confianca,versao,metodo=sugerir(texto,run,classificar(texto))
    motivo=''
    if cat=='Indefinido' or valor is None:
        motivo='Categoria ambígua ou valor ausente'
    if confianca is not None and not evidencia(texto,cat):
        motivo='Menos de duas expressões específicas da categoria sugerida'
    if confianca is not None and confianca<LIMIAR:
        motivo='Confiança abaixo de 76%' + (' e valor ausente' if valor is None else '')
    return dict(doc,cat=cat,confianca=confianca,versao=versao,metodo=metodo,
                motivo=motivo,estado='Revisão' if motivo else 'Classificado')

def gravar(base,doc,run):
    with closing(sqlite3.connect(base/'dados.db',timeout=20)) as db,db:
        res=db.execute("""INSERT INTO documentos
            (hash,nome,texto,categoria,centavos,estado,motivo,execucao)
            VALUES (:chave,:nome,:texto,:cat,:valor,:estado,:motivo,:run)
            ON CONFLICT(hash) DO NOTHING""",dict(doc,run=run))
        if not res.rowcount:
            return 'Repetido'
        db.execute('INSERT INTO inferencias VALUES (:chave,:metodo,:cat,:confianca,:versao)',doc)
        return doc['estado']

def processar(base,arquivo,run):
    original=bronze(base,arquivo)
    if original is None:
        return 'Repetido'
    doc=silver(base,original)
    if doc.get('estado')!='Quarentena':
        doc=classificar_doc(doc,run)
    return gravar(base,doc,run)

def registrar_falha(flow,flow_run,state):
    base=Path('data')
    preparar(base)
    with closing(sqlite3.connect(base/'dados.db',timeout=20)) as db,db:
        db.execute('INSERT OR IGNORE INTO falhas(id,fluxo,motivo) VALUES (?,?,?)',
                   (str(flow_run.id),flow.name,str(state.message or state.name)[:250]))

if __name__=='__main__':
    import sys
    amostras(Path('data'), '--extras' in sys.argv)
