"""Controles independientes de la simulación ampliada de políticas."""
from django.test import SimpleTestCase
from evidencia_tesis.politicas import simular


class SimulacionAmpliadaTest(SimpleTestCase):
    def test_cp12_balance_y_costo_con_referencia_manual(self):
        r = simular([2, 2, 2], [2] * 10, plazo=1, cobertura=1,
                    inventario_inicial=2, precio=3)
        self.assertEqual(r['atendida'], 6)
        self.assertEqual(r['faltante'], 0)
        self.assertEqual(r['compras'], 8)
        self.assertEqual(r['ordenes'], 3)
        self.assertAlmostEqual(r['inventario_medio'], 4/3)
        self.assertAlmostEqual(r['costo_simulado'], 24.08)

    def test_cp12_seguridad_comun_incrementa_objetivo(self):
        r = simular([2, 2, 2], [2] * 10, plazo=1, cobertura=1,
                    inventario_inicial=2, precio=3, stock_seguridad=2)
        self.assertEqual(r['compras'], 10)
        self.assertAlmostEqual(r['inventario_medio'], 8/3)
        self.assertAlmostEqual(r['costo_simulado'], 30.16)

    def test_cp12_demanda_nula_no_crea_compras(self):
        r = simular([0] * 10, [0] * 20, plazo=2, cobertura=7,
                    inventario_inicial=0, precio=3)
        self.assertEqual(r['compras'], 0)
        self.assertEqual(r['costo_simulado'], 0)
        self.assertEqual(r['nivel_atencion_pct'], 100)

    def test_cp12_rechaza_horizonte_insuficiente(self):
        with self.assertRaises(ValueError):
            simular([2] * 10, [2] * 10, plazo=2, cobertura=7,
                    inventario_inicial=2, precio=3)
