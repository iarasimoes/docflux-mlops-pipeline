import unittest
from treinar import promover

class Promocao(unittest.TestCase):
    def test_primeira_versao(self):
        self.assertFalse(promover(.89,None))
        self.assertTrue(promover(.90,None))

    def test_comparacao(self):
        self.assertFalse(promover(.91,.92))
        self.assertFalse(promover(.92,.92))
        self.assertTrue(promover(.93,.92))

    def test_metrica_invalida(self):
        with self.assertRaises(ValueError):
            promover(float('nan'),.91)
