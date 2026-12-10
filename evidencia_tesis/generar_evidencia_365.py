"""Láminas derivadas de la suite y de las nuevas pruebas CP-10/CP-12."""
from collections import Counter
from datetime import date
from pathlib import Path
import json,re
from PIL import Image,ImageDraw,ImageFont
OUT=Path(__file__).resolve().parent/'resultados'
log=(OUT/'ejecucion.txt').read_text(encoding='utf-8-sig')
rows=re.findall(r'(test_\S+)[\s\S]*?\.\.\. (ok|FAIL|ERROR)',log)
total=int(re.search(r'Ran (\d+) tests?',log).group(1))
assert len(rows)==total and all(s=='ok'for _,s in rows) and '\nOK\n'in log
counts=Counter(int(m.group(1))for name,_ in rows if(m:=re.search(r'_cp(\d+)',name,re.I)))
def font(n,b=False):
    paths=[Path('C:/Windows/Fonts/'+('arialbd.ttf'if b else'arial.ttf')),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold'if b else'')+'.ttf')]
    return ImageFont.truetype(str(next(p for p in paths if p.exists())),n)
def canvas(title,h):
    im=Image.new('RGB',(1650,h),'white');d=ImageDraw.Draw(im);d.rectangle((0,0,1650,112),fill='#17324d')
    d.text((45,23),title,font=font(30,True),fill='white')
    d.text((45,77),'OperaStock | evidencia de resultados ejecutados | '+str(date.today()),font=font(18),fill='white')
    return im,d
im,d=canvas('Resultado de la suite: CP-01 a CP-12',760)
d.text((45,138),f'{total} pruebas satisfactorias; cero fallos y cero errores.',font=font(28,True),fill='#166534')
for n in range(1,13):
    x=45+(n-1)//6*795;y=210+(n-1)%6*75
    d.rounded_rectangle((x,y,x+755,y+58),radius=8,fill='#f1f5f9')
    d.text((x+15,y+12),f'CP-{n:02}: {counts[n]} pruebas satisfactorias',font=font(24),fill='#17324d')
d.text((45,705),'Una prueba adicional de catálogo. Fuente: ejecucion.txt; comando: python manage.py test --verbosity 2.',font=font(18),fill='#475569')
im.save(OUT/'captura_01_resumen.png')
labels={1:'Registro, roles, catálogos y datos iniciales',2:'Producción, stock y rechazo de duplicados',3:'Movimientos, reservas, lotes y trazabilidad',4:'Preparación, exclusiones y métricas',5:'Historial, entrenamiento y pronóstico',6:'Estados de riesgo y exportación',7:'Sugerencias, aprobación y recepción única',8:'Paneles y restricciones por rol',9:'Corte temporal y cambio futuro',10:'40 escenarios nuevos y 3 comprobaciones previas',11:'Cierre de sesiones y permisos',12:'5 controles y 156 comparaciones sobre el historial de 365 días'}
for start,end,name,h in [(1,4,'captura_02_cp01_cp04.png',972),(5,8,'captura_03_cp05_cp08.png',925),(9,12,'captura_04_cp09_cp12.png',643)]:
    im,d=canvas(f'Evidencia CP-{start:02} a CP-{end:02}',h)
    for j,n in enumerate(range(start,end+1)):
        y=int(145+j*(h-220)/4)
        d.text((45,y),f'CP-{n:02}: {counts[n]} pruebas satisfactorias',font=font(27,True),fill='#166534')
        d.text((45,y+41),labels[n],font=font(23),fill='#17324d')
    d.text((45,h-42),'Fuentes: ejecucion.txt, cp10_escenarios.json y cp12_politicas_365.json.',font=font(18),fill='#475569')
    im.save(OUT/name)
p=json.loads((OUT/'cp12_politicas_365.json').read_text());r=p['resumen_principal']
items=[x for x in p['por_insumo']if x['corte']==80 and x['escenario']=='base']
im,d=canvas('CP-12: costos por insumo, último corte externo del historial de 365 días',925)
largest=max(abs(x['sistema']['costo_simulado']-x['promedio_movil']['costo_simulado'])for x in items)
mid=850;d.line((mid,140,mid,735),fill='#64748b',width=2)
for i,x in enumerate(items):
    y=145+i*43;delta=x['sistema']['costo_simulado']-x['promedio_movil']['costo_simulado'];width=int(abs(delta)/largest*450)if largest else 0
    left,right=(mid-width,mid)if delta<0 else(mid,mid+width)
    d.text((45,y),x['codigo'],font=font(23),fill='#17324d');d.rectangle((left,y,right,y+23),fill='#166534'if delta<0 else'#b45309')
    d.text((1350,y),f'{delta:+.2f} S/',font=font(22),fill='#17324d')
d.text((45,748),f"Sistema: S/ {r['sistema_costo_simulado']:.2f}; PM: S/ {r['promedio_movil_costo_simulado']:.2f}. Sistema: 0,39 % más costoso.",font=font(22,True),fill='#17324d')
d.text((45,790),'3 días con quiebre acumulados por insumo en ambas políticas; atención media: 99,31 %.',font=font(21),fill='#17324d')
d.text((45,829),'Tres cortes y cuatro condiciones: 156 comparaciones. Resultado no uniforme según periodo.',font=font(21),fill='#17324d')
d.text((45,873),'Fuente: cp12_politicas_365.json. Costos supuestos; el tramo externo no equivale a un año de compras.',font=font(18),fill='#475569')
im.save(OUT/'captura_05_cp12_comparacion.png')
print(f'Cinco láminas actualizadas: {total} pruebas y {p["comparaciones_totales"]} comparaciones.')
