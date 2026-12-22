from unittest import TestCase
from unittest.mock import patch
from aprendizado import gerar, dividir, evidencia, modelos, avaliar
from predicao import sugerir
from operacoes import iniciar
from documentos import processar, amostras
from pathlib import Path
import tempfile,sqlite3
from contextlib import closing

class TesteML(TestCase):
    def test_particoes(self):
        treino,val,teste=dividir(gerar())
        self.assertEqual([len(k[0]) for k in (treino,val,teste)],[900,300,300])
        self.assertFalse(set(treino[0]) & set(teste[0]))

    def test_ajuste(self):
        treino,val,_=dividir(gerar())
        for m in modelos().values():
            m.fit(*treino)
            self.assertEqual(m.predict_proba(['exemplo']).shape,(1,5))
            self.assertEqual(sum(map(sum,avaliar(m,val)[1])),300)

    def test_criterio(self):
        self.assertFalse(evidencia('Valor de R$ 45,00','Nota fiscal'))
        self.assertTrue(evidencia('EmITente e ICMS','Nota fiscal'))

    @patch.dict('os.environ',DOCFLUX_ML='1')
    @patch('predicao.obter',return_value=None)
    def test_contingencia(self,_):
        self.assertEqual(sugerir('exemplo','1','Contrato'),('Contrato',None,None,'Contingência'))

    def test_preservar_e_revisar(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            amostras(base)
            arquivo=base/'entrada'/'exemplo-0-0.pdf'
            with patch('predicao.sugerir',return_value=('Nota fiscal',.51,'8','ML')):
                self.assertEqual(processar(base,arquivo,'novo'),'Revisão')
            iniciar(base)
            self.assertEqual(processar(base,arquivo,'outro'),'Repetido')
            with closing(sqlite3.connect(base/'dados.db')) as db:
                self.assertEqual(db.execute('select versao,confianca from inferencias').fetchall(),[('8',.51)])
