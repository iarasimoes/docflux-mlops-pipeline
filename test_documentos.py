import unittest
import tempfile
from pathlib import Path
import sqlite3
from documentos import amostras, processar, classificar
from collections import Counter

class Testes(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        amostras(self.base)
        self.db=sqlite3.connect(self.base/'dados.db')
        self.addCleanup(self.db.close)

    def lote(self):
        return Counter(processar(self.base,p,'teste') for p in sorted((self.base/'entrada').glob('*.pdf')))

    def test_gold(self):
        self.assertEqual(self.lote(),{'Classificado':10})
        self.assertEqual(self.db.execute('select count(*),sum(total_centavos) from gold').fetchone(),(5,305500))

    def test_idempotencia(self):
        self.lote()
        self.assertEqual(self.lote(),{'Repetido':10})

    def test_extras(self):
        self.lote()
        amostras(self.base,True)
        self.assertEqual(self.lote(),{'Repetido':11,'Quarentena':1,'Revisão':1})
        self.assertEqual(self.db.execute('select count(*) from documentos').fetchone()[0],12)
        self.assertEqual(len(list((self.base/'quarentena').glob('*.pdf'))),1)

    def test_versao(self):
        self.lote()
        p=self.base/'entrada'/'exemplo-0-0.pdf'
        p.write_bytes(p.read_bytes()+b'\n')
        self.assertEqual(self.lote()['Classificado'],1)

    def test_empate(self):
        self.assertEqual(classificar('Contrato CLÁUSULA boleto beneficiário'),'Indefinido')

if __name__=='__main__':
    unittest.main()
