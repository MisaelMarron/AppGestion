"""CP-12: historial de 365 días, tres cortes temporales y cuatro condiciones.

Solo lee OPERA_DB_PATH; no crea compras, entrenamientos ni movimientos.
Cada modelo se selecciona con una validación interior al pasado disponible.
Las ventanas externas 40–60 %, 60–80 % y 80–100 % no se solapan por insumo.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if not os.environ.get('OPERA_DB_PATH'):
    raise SystemExit('Defina OPERA_DB_PATH con una copia aislada del historial de 365 días.')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fecha-fin', type=date.fromisoformat, default=date(2026, 11, 4))
parser.add_argument('--output', type=Path, default=ROOT/'evidencia_tesis/resultados/cp12_politicas_365.json')
args = parser.parse_args()
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from inventario.models import MateriaPrima
from inventario.procurement import elegir_oferta, seguridad
from produccion.services.forecasting.preprocessing import preparar
from produccion.services.forecasting.models import PARAMETROS, ajustar, predecir
from produccion.services.forecasting.evaluation import metricas, seleccionar
from evidencia_tesis.politicas import simular


def resumen(rows):
    out = {'comparaciones': len(rows), 'insumos': len({x['codigo'] for x in rows}),
           'dias_prueba_por_insumo': sorted({x['dias_prueba'] for x in rows})}
    for key in ['dias_quiebre', 'costo_simulado', 'faltante', 'compras', 'ordenes']:
        for policy in ['sistema', 'promedio_movil']:
            out[policy+'_'+key] = sum(x[policy][key] for x in rows)
    for key in ['nivel_atencion_pct', 'inventario_medio']:
        for policy in ['sistema', 'promedio_movil']:
            out[policy+'_'+key] = mean(x[policy][key] for x in rows)
    a, b = out['sistema_costo_simulado'], out['promedio_movil_costo_simulado']
    out['reduccion_costo_pct'] = (b-a)/b*100 if b else None
    out['costo_menor'] = sum(x['sistema']['costo_simulado'] < x['promedio_movil']['costo_simulado']-1e-8 for x in rows)
    out['costo_mayor'] = sum(x['sistema']['costo_simulado'] > x['promedio_movil']['costo_simulado']+1e-8 for x in rows)
    out['costo_igual'] = len(rows)-out['costo_menor']-out['costo_mayor']
    return out


def main():
    records, excluded, source = [], [], []
    for mp in MateriaPrima.objects.filter(activo=True).order_by('codigo'):
        s, _ = preparar(mp, args.fecha_fin+timedelta(days=1))
        s = s.loc[str(args.fecha_fin-timedelta(days=364)):str(args.fecha_fin)]
        offer = elegir_oferta(mp)
        if len(s)<90 or int((s>0).sum())<30 or not offer:
            excluded.append({'codigo': mp.codigo, 'dias': len(s), 'motivo': 'sin historial o proveedor evaluable'})
            continue
        source.append({'codigo': mp.codigo, 'dias': len(s), 'valores': s.tolist()})
        for fraction in [.4, .6, .8]:
            start = int(len(s)*fraction)
            end = int(len(s)*(fraction+.2)) if fraction<.8 else len(s)
            train, test = s.iloc[:start], s.iloc[start:end]
            inner = int(len(train)*.8)
            candidates = []
            for name in PARAMETROS:
                try:
                    model, _ = ajustar(name, train.iloc[:inner])
                    pred = predecir(name, model, train.iloc[:inner], len(train)-inner)
                    candidates.append({'modelo': name, 'metricas': metricas(train.iloc[inner:], pred)})
                except Exception as exc: candidates.append({'modelo': name, 'error': str(exc)})
            best = seleccionar(candidates)
            if not best: raise RuntimeError(f'{mp.codigo}: ningún candidato en corte {fraction}')
            lead = max(1, offer.lead_time_dias)
            coverage = min(mp.cobertura_dias, 30)
            horizon = len(test)+lead*2+coverage+1
            model, _ = ajustar(best['modelo'], train)
            pred = predecir(best['modelo'], model, train, horizon)
            baseline, _ = ajustar('Promedio móvil', train)
            ref = predecir('Promedio móvil', baseline, train, horizon)
            for name, stock_factor, lead_factor in [('base',1,1), ('stock_bajo',.5,1),
                    ('stock_alto',2,1), ('plazo_doble',1,2)]:
                lt = lead*lead_factor
                stock = max(1, float(train.tail(14).mean())*lead)*stock_factor
                ss = float(seguridad(float(train.std(ddof=0)), lt, mp.nivel_servicio))
                common = dict(plazo=lt, cobertura=coverage, inventario_inicial=stock,
                    precio=float(offer.precio), moq=float(offer.moq), multiplo=float(offer.multiplo),
                    stock_seguridad=ss, costo_pedido=0, costo_mantenimiento=.02, costo_faltante=5)
                system = simular(test.tolist(), pred, **common)
                reference = simular(test.tolist(), ref, **common)
                for outcome in [system, reference]:
                    assert abs(outcome['atendida']+outcome['faltante']-outcome['demanda_total'])<1e-6
                    assert outcome['inventario_medio']>=0
                records.append({'codigo': mp.codigo, 'insumo': mp.nombre, 'dias_historial': len(s),
                    'corte': int(fraction*100), 'escenario': name, 'dias_entrenamiento': len(train),
                    'dias_prueba': len(test), 'inicio_prueba': test.index[0].date().isoformat(),
                    'fin_prueba': test.index[-1].date().isoformat(), 'modelo': best['modelo'],
                    'seleccion_interior': candidates, 'supuestos_iguales': common,
                    'rmse_sistema': metricas(test,pred[:len(test)])['rmse'],
                    'rmse_promedio_movil': metricas(test,ref[:len(test)])['rmse'],
                    'sistema': system, 'promedio_movil': reference})
            print(f'{mp.codigo}: corte {int(fraction*100)} %, {len(test)} días externos, {best["modelo"]}', flush=True)
    if not records: raise RuntimeError('Sin insumos evaluables')
    main_rows = [r for r in records if r['corte']==80 and r['escenario']=='base']
    result = {'fecha_fin': args.fecha_fin.isoformat(), 'dias_ventana':365,
        'fuente':'historial generado, semilla 42; sin registros de empresa',
        'sha256_series':hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),
        'metodo':'tres ventanas externas sucesivas; selección anidada anterior a cada ventana; cuatro condiciones pareadas; seguridad calculada solo con el pasado',
        'limite':'Costos supuestos y compras simuladas; no se modifica la base. El costo principal corresponde al último tramo externo, no a 365 días de operación. Las comparaciones de sensibilidad no son ensayos independientes.',
        'resumen_principal':resumen(main_rows),
        'robustez':{f'{cut}_{scenario}':resumen([r for r in records if r['corte']==cut and r['escenario']==scenario])
            for cut in [40,60,80] for scenario in ['base','stock_bajo','stock_alto','plazo_doble']},
        'comparaciones_totales':len(records), 'excluidos':excluded, 'por_insumo':records}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result['resumen_principal'],ensure_ascii=False,indent=2))


if __name__=='__main__': main()
