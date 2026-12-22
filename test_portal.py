import tempfile
import unittest
from pathlib import Path
from contextlib import closing
import sqlite3
from documentos import amostras,processar
from operacoes import iniciar,enviar,decidir,centavos

class Portal(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.b=Path(temp.name)
        iniciar(self.b)
        amostras(self.b,True)
        self.e=self.b/'entrada'
        self.raw=(self.e/'exemplo-0-0.pdf').read_bytes()

    def query(self,sql):
        with closing(sqlite3.connect(self.b/'dados.db')) as db:
            return db.execute(sql).fetchone()

    def test_envio_duplicado(self):
        self.assertEqual(enviar(self.b,'../../a.pdf',self.raw)[0],'Enviado')
        self.assertEqual(enviar(self.b,'b.pdf',self.raw)[0],'Já na fila')
        p=self.e/self.query('SELECT arquivo FROM envios')[0]
        self.assertEqual(p.parent,self.e)
        processar(self.b,p,'run')
        self.assertEqual(enviar(self.b,'c.pdf',self.raw)[0],'Já processado')

    def test_envio_rejeitado(self):
        for dados in (b'invalido',b'%PDF-'+b'0'*5242880):
            with self.assertRaises(ValueError):
                enviar(self.b,'x.pdf',dados)

    def test_revisao_e_auditoria(self):
        processar(self.b,self.e/'duvida.pdf','run')
        chave=self.query('SELECT hash FROM documentos')[0]
        for _ in range(2): iniciar(self.b)
        decidir(self.b,chave,'Iara','Teste','Contrato','130,15')
        self.assertEqual(self.query('SELECT total_centavos FROM gold')[0],13015)
        self.assertEqual(self.query('SELECT responsavel,antes,depois FROM decisoes'),('Iara','Indefinido','Contrato'))
        with self.assertRaises(ValueError):
            decidir(self.b,chave,'Igor','Teste','Contrato','1,00')

    def test_substituicao(self):
        for n in ('invalido.pdf','exemplo-1-0.pdf'):
            processar(self.b,self.e/n,'teste')
        orig=self.query("SELECT hash FROM documentos WHERE estado='Quarentena'")[0]
        novo=self.query("SELECT hash FROM documentos WHERE estado='Classificado'")[0]
        decidir(self.b,orig,'Heraldo','Reenvio',substituto=novo)
        self.assertEqual(self.query('SELECT substituto FROM decisoes')[0],novo)
        self.assertEqual(self.query('SELECT sum(quantidade) FROM gold')[0],1)

    def test_valor(self):
        self.assertEqual(centavos('30,5'),3050)
        for v in ('-1','13.00','','1,001'):
            with self.assertRaises(ValueError): centavos(v)
