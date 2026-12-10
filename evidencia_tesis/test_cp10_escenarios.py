"""CP-10 ampliado: 40 escenarios contra una referencia aritmética independiente.

Las entradas de pronóstico son controladas: se verifica reposición, no precisión.
OPERA_CP10_OUTPUT permite conservar entradas, esperados y observados del ensayo.
"""
import json
import os
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING
from itertools import product
from math import sqrt
from pathlib import Path
from statistics import NormalDist, pstdev
from unittest.mock import patch

import pandas as pd
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from inventario.models import MateriaPrima, Proveedor, ProductoTerminado
from inventario.abastecimiento_models import (MateriaPrimaProveedor, ReservaInventario,
    LoteMateriaPrima, OrdenCompra, DetalleOrdenCompra)
from inventario.procurement import analizar
from produccion.models import OrdenProduccion
from produccion.forecast_models import Entrenamiento, Pronostico

D = lambda x: Decimal(str(x))
PROFILES = {
    'constante': lambda i: 5.,
    'semanal': lambda i: [2., 8., 0., 12., 4., 0., 10.][i % 7],
    'creciente': lambda i: round(2 + .03 * i, 4),
    'intermitente': lambda i: 20. if i % 5 == 0 else 0.,
}
CASES = [dict(id=f'CP10-{i:02}', perfil=p, stock=s, plazo=l, cobertura=c,
              moq=m, multiplo=mult)
         for i, (p, s, (l, c, m, mult)) in enumerate(product(
             PROFILES, [0, 5, 50, 500], [(1, 7, 5, 4), (7, 14, 25, 10)]), 1)]
for i, extra in enumerate([
    {'variante': 'sin_demanda'}, {'reserva': 20}, {'vencido': 15},
    {'entrada': 30, 'llegada': 1}, {'entrada': 30, 'llegada': 30},
    {'entrada': 30, 'llegada': -1}, {'entrada': 30, 'llegada': 10},
    {'variante': 'horizonte_insuficiente'},
], 33):
    CASES.append(dict(id=f'CP10-{i:02}', perfil='semanal', stock=50,
                      plazo=3, cobertura=7, moq=5, multiplo=4, **extra))


def referencia(c, history, future):
    """Reglas expresadas con sumas acumuladas, sin invocar helpers del sistema."""
    if len(future) < c['plazo'] + c['cobertura']:
        return {'cantidad': 0., 'dias_hasta_pedido': None, 'sin_horizonte': True}
    sigma = pstdev(history)
    ss = D(NormalDist().inv_cdf(.95) * sigma * sqrt(c['plazo']))
    rop = sum(map(D, future[:c['plazo']]), D(0)) + ss
    objetivo = sum(map(D, future[:c['plazo'] + c['cobertura']]), D(0)) + ss
    util = max(D(0), D(c['stock']) - D(c.get('reserva', 0)) - D(c.get('vencido', 0)))
    llegada = c.get('llegada', -1)
    oportuno = D(c.get('entrada', 0)) if 0 <= llegada < c['plazo'] + c['cobertura'] else D(0)
    deficit = objetivo - util - oportuno
    q = D(0) if deficit <= 0 else (max(deficit, D(c['moq'])) / D(c['multiplo'])).to_integral_value(rounding=ROUND_CEILING) * D(c['multiplo'])
    balances = [util]
    saldo = util
    for i, demand in enumerate(future):
        saldo += (D(c.get('entrada', 0)) if i == llegada else D(0)) - D(demand)
        balances.append(saldo)
    def first(threshold):
        if balances[0] <= threshold: return 0
        return next((i for i, saldo in enumerate(balances[1:]) if saldo <= threshold), None)
    rop_day, ss_day = first(rop), first(ss)
    deadline = max(0, ss_day - c['plazo']) if ss_day is not None else rop_day
    day = min((v for v in [deadline, rop_day] if v is not None), default=None)
    return {'seguridad': float(ss), 'rop': float(rop), 'objetivo': float(objetivo),
            'cantidad': float(q), 'dias_hasta_pedido': day, 'utilizable': float(util)}


class ReposicionEscenariosTest(TestCase):
    records = []

    @classmethod
    def tearDownClass(cls):
        path = os.environ.get('OPERA_CP10_OUTPUT')
        if path:
            Path(path).write_text(json.dumps({'escenarios': len(cls.records),
                'fuente': 'entradas generadas de prueba; sin datos de empresa',
                'resultados': cls.records}, ensure_ascii=False, indent=2), encoding='utf-8')
        super().tearDownClass()

    def comprobar(self, c):
        hoy = timezone.localdate()
        history = [PROFILES[c['perfil']](i) for i in range(365)]
        future = [PROFILES[c['perfil']](365+i) for i in range(60)]
        if c.get('variante') == 'sin_demanda': history, future = [0.] * 365, [0.] * 60
        if c.get('variante') == 'horizonte_insuficiente': future = future[:2]
        materia = MateriaPrima.objects.create(codigo=c['id'], nombre=c['id'],
            stock_actual=D(c['stock']), cobertura_dias=c['cobertura'], nivel_servicio=D('.95'),
            gestionar_lotes=bool(c.get('vencido')), unidad_medida='kg')
        prov = Proveedor.objects.create(nombre='Proveedor controlado')
        oferta = MateriaPrimaProveedor.objects.create(materia_prima=materia, proveedor=prov,
            lead_time_dias=c['plazo'], moq=D(c['moq']), multiplo=D(c['multiplo']), precio=D(2))
        user = get_user_model().objects.create_user(username='cp10', rol='ADMINISTRADOR')
        if c.get('reserva'):
            prod = ProductoTerminado.objects.create(codigo='P-CP10', nombre='Producto controlado')
            op = OrdenProduccion.objects.create(producto_terminado=prod, cantidad_producida=1, usuario=user)
            ReservaInventario.objects.create(orden=op, materia_prima=materia, cantidad=D(c['reserva']))
        if c.get('vencido'):
            LoteMateriaPrima.objects.create(materia_prima=materia, numero='VENCIDO',
                cantidad_inicial=D(c['vencido']), cantidad_disponible=D(c['vencido']),
                fecha_recepcion=hoy-timedelta(days=5), fecha_vencimiento=hoy-timedelta(days=1))
        if c.get('entrada'):
            orden = OrdenCompra.objects.create(proveedor=prov, usuario=user,
                fecha_estimada=hoy+timedelta(days=c['llegada']))
            DetalleOrdenCompra.objects.create(orden=orden, oferta=oferta, cantidad=D(c['entrada']), precio=D(2))
        run = Entrenamiento.objects.create(materia_prima=materia, estado='COMPLETADO', modelo='BASELINE')
        forecast = Pronostico.objects.create(materia_prima=materia, entrenamiento=run,
            inicio=hoy, horizonte=len(future), total=D(sum(future)),
            valores=[{'fecha': (hoy+timedelta(days=i)).isoformat(), 'consumo': v} for i,v in enumerate(future)])
        expected = referencia(c, history, future)
        with patch('produccion.services.forecasting.preprocessing.preparar', return_value=(pd.Series(history), {})):
            result = analizar(materia, forecast, oferta)
        actual = {k: float(result[k]) for k in expected if k not in ['dias_hasta_pedido', 'sin_horizonte']}
        actual['dias_hasta_pedido'] = (result['fecha_pedido']-hoy).days if result['fecha_pedido'] else None
        if expected.get('sin_horizonte'):
            actual['sin_horizonte'] = any('Se requieren' in x for x in result['advertencias'])
        for k, v in expected.items():
            if isinstance(v, float): self.assertAlmostEqual(actual[k], v, places=7, msg=f'{c["id"]}: {k}')
            else: self.assertEqual(actual[k], v, f'{c["id"]}: {k}')
        self.records.append({'id': c['id'], 'entradas': c, 'esperado': expected,
                             'observado': actual, 'estado': 'satisfactorio'})


def build(c):
    def test(self): self.comprobar(c)
    test.__doc__ = f'{c["id"]}: {c}'
    return test

for c in CASES:
    setattr(ReposicionEscenariosTest, 'test_' + c['id'].replace('-', '_'), build(c))
