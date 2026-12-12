"""Análisis retrospectivo del tamaño de entrenamiento. No usa la prueba para medir rendimiento."""
from pathlib import Path
import entrenar
import numpy as np
import pandas as pd

base = Path(__file__).resolve().parents[1]
dest = base/'output'/'auditoria_singfo'/'grupos'
dest.mkdir(exist_ok=True,parents=True)
meta,f,m = entrenar.load_inputs(base/'simulacion_singfo_sfm85w'/'datos_1200',include_transforms=True,puntos_curva=50)
for part,n in [('entrenamiento',180),('validacion',60),('prueba',60)]:
    df = meta[m[part]]
    assert df.grupo.nunique()==n and df.groupby('grupo').clase.nunique().eq(4).all()
    assert df.loc[df.clase=='sombreado_parcial','subcadena'].value_counts().tolist()==[n//2,n//2]
assert meta.groupby('grupo').particion.nunique().max()==1
grupos = np.sort(meta.loc[m['entrenamiento'],'grupo'].unique())
x = f['curva']
y = meta.clase.to_numpy()
val = m['validacion']
rng = np.random.default_rng(85)
rows=[]
# En cada repetición se amplía la misma muestra de grupos sin separar sus cuatro estados.
for rep in range(20):
    perm = rng.permutation(grupos)
    for n in [15,30,60,90,120,150,180]:
        if n==180 and rep:
            continue
        tr = meta.grupo.isin(perm[:n]).to_numpy()
        assert tr.sum()==4*n and not (tr & val).any()
        clf = entrenar.pipeline('SVM',{'C':30,'gamma':0.03})
        clf.fit(x[tr],y[tr])
        hits = int((clf.predict(x[val])==y[val]).sum())
        rows.append([rep+1,n,4*n,hits,100*hits/val.sum()])
df=pd.DataFrame(rows,columns=['repeticion','grupos','curvas','aciertos','exactitud_pct'])
df.to_csv(dest/'repeticiones.csv',index=False)
stats=df.groupby('grupos').exactitud_pct.agg(['count','mean','min','max'])
stats.to_csv(dest/'aprendizaje.csv')
print(stats)
# Curvas del ejemplo y matrices calculadas por la misma función que usa el entrenamiento.
for ide in [13,14,15,16]:
    k=np.flatnonzero(meta.id==ide)[0]
    v=np.linspace(0,x[k,50],50)
    pd.DataFrame({'V':v,'I':x[k,:50]}).to_csv(dest/f'curva{ide}.csv',index=False)
    if ide in [13,14]:
        for nombre,lado in [('rp',49),('gadf',50)]:
            a=f[nombre][k,:-4].reshape(lado,lado)
            np.savetxt(dest/f'{nombre}{ide}.csv',a,delimiter=',')

