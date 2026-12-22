"""Escritas do portal. O processamento continua a cargo do Prefect."""
from contextlib import closing
from pathlib import Path
import re, sqlite3, hashlib, os, tempfile
from documentos import MODELOS, preparar

def iniciar(base):
    preparar(base)
    with closing(sqlite3.connect(base/'dados.db',timeout=15)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS envios(
          hash TEXT PRIMARY KEY, arquivo TEXT UNIQUE, enviado TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS decisoes(
          hash TEXT PRIMARY KEY, tipo TEXT, antes TEXT, depois TEXT,
          anterior INTEGER, novo INTEGER, responsavel TEXT, nota TEXT,
          substituto TEXT, instante TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

def enviar(base,nome,raw):
    if not nome.lower().endswith('.pdf') or not raw.startswith(b'%PDF-'):
        raise ValueError('Selecione um PDF com cabeçalho válido.')
    if len(raw)>5*1024*1024:
        raise ValueError('O limite é de 5 MB por arquivo.')
    chave=hashlib.sha256(raw).hexdigest()
    limpo=re.sub(r'[^\w .()-]','_',Path(nome.replace('\\','/')).stem).strip(' .')[:80] or 'documento'
    nome=f'{limpo}--{chave[:12]}.pdf'
    destino=base/'entrada'/nome
    with closing(sqlite3.connect(base/'dados.db',timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM documentos WHERE hash=?',(chave,)).fetchone():
            return 'Já processado',chave
        salvo=db.execute('SELECT arquivo FROM envios WHERE hash=?',(chave,)).fetchone()
        if salvo and (base/'entrada'/salvo[0]).exists():
            return 'Já na fila',chave
        if destino.exists() and destino.read_bytes()!=raw:
            raise ValueError('Conflito de nome. Renomeie o arquivo.')
        with tempfile.NamedTemporaryFile(dir=base/'entrada',suffix='.part',delete=False) as tmp:
            tmp.write(raw)
        try:
            os.replace(tmp.name,destino)
            db.execute('INSERT OR REPLACE INTO envios(hash,arquivo) VALUES (?,?)',(chave,nome))
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return 'Enviado',chave

def centavos(valor):
    if not re.fullmatch(r'\d{1,12}(,\d{1,2})?',valor.strip()):
        raise ValueError('Use um valor como 1250,90, sem ponto de milhar.')
    reais,_,decimal=valor.strip().partition(',')
    return int(reais)*100+int(decimal.ljust(2,'0'))

def decidir(base,chave,responsavel,nota,categoria=None,valor=None,substituto=None):
    if not responsavel.strip() or not nota.strip():
        raise ValueError('Informe seu nome e a justificativa.')
    with closing(sqlite3.connect(base/'dados.db',timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT estado,categoria,centavos FROM documentos WHERE hash=?',(chave,)).fetchone()
        if not row or db.execute('SELECT 1 FROM decisoes WHERE hash=?',(chave,)).fetchone():
            raise ValueError('Esta pendência já foi tratada. Atualize a tela.')
        if row[0]=='Revisão' and categoria in MODELOS and not substituto:
            tipo='Classificação manual'
            novo=centavos(valor)
            db.execute("UPDATE documentos SET estado='Classificado',categoria=?,centavos=? WHERE hash=?",
                       (categoria,novo,chave))
        elif row[0]=='Quarentena' and substituto:
            tipo='Substituição confirmada'
            validado=db.execute("SELECT categoria,centavos FROM documentos WHERE hash=? AND estado='Classificado'",(substituto,)).fetchone()
            if not validado:
                raise ValueError('A nova versão precisa estar classificada.')
            categoria,novo=validado
        else:
            raise ValueError('Confira a situação e a categoria selecionada.')
        db.execute('''INSERT INTO decisoes(hash,tipo,antes,depois,anterior,novo,responsavel,nota,substituto)
                      VALUES (?,?,?,?,?,?,?,?,?)''',
                   (chave,tipo,row[1],categoria,row[2],novo,responsavel.strip(),nota.strip(),substituto))
