"""Auditoría de solo lectura del modelo congelado y del conjunto Singfo."""
import sys, json, hashlib, subprocess, struct
from pathlib import Path
import entrenar
from comparar_resoluciones import DATOS
import pandas as pd
import numpy as np
from sklearn.metrics import confusion_matrix, f1_score
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'esp32'))
from trazador_ble import paquete
dest=root/'output'/'auditoria_singfo'
dest.mkdir(parents=True,exist_ok=True)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
hashes=json.loads((root/'diagnostico_python/resultados/entradas_singfo_50/entradas.json').read_text(encoding='utf8'))['sha256']
assert all(sha(DATOS/k)==v for k,v in hashes.items())
meta,f,mask=entrenar.load_inputs(DATOS,puntos_curva=50)
assert meta.groupby('grupo').particion.nunique().max()==1 and len(meta.grupo.unique())==300
x=f['curva']
assert x.shape==(1200,53) and np.isfinite(x).all() and (np.diff(x[:,:50],axis=1)<1e-5).all()
m=mask['prueba']
test=meta[m].copy().reset_index(drop=True)
assert len(test)==240 and all(test.clase.value_counts()==60)
js="""
const {diagnosticar}=require('./app_trazador/diagnostico.js');
const {decodificar}=require('./app_trazador/transporte-ble.js');
const entradas=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(entradas.map((s,k)=>{
 const v=new DataView(Uint8Array.from(Buffer.from(s,'hex')).buffer);
 const r=decodificar(v,k+1);
 return [diagnosticar(r).clase||'abstencion',r.pmp_W,r.vmp_V];
})));
"""
datos={'sha256_modelo':sha(root/'app_trazador/modelo-singfo.js'),'sha256_datos':hashes}
clases=['saludable','sombreado_parcial','aumento_Rs','disminucion_Rsh','abstencion']
ruido=np.random.default_rng(85).normal(size=(240,50))
for nivel in [0,0.005,0.01]:
    tramas=[]
    for k,fila in enumerate(x[m]):
        voc,g,t=fila[-3:]
        ii=fila[:50]+nivel*fila[0]*ruido[k]
        tramas.append(paquete(k+1,list(zip(np.linspace(0,voc,50),ii))[::-1],t,g).hex())
    pred=json.loads(subprocess.check_output(['node','-e',js],input=json.dumps(tramas),text=True,cwd=root))
    y=[p[0] for p in pred]
    cm=confusion_matrix(test.clase,y,labels=clases)
    datos[str(nivel)]=dict(matriz=cm.tolist(),aciertos=int(cm.trace()),f1=float(f1_score(test.clase,y,labels=clases[:4],average='macro')),abstenciones=int(cm[:,4].sum()))
    test['pred_'+str(nivel)]=y
    if not nivel:
        test['P50_W']=[p[1] for p in pred]
        test['Vmp50_V']=[p[2] for p in pred]
        for i in range(2):
            pd.DataFrame({'V':np.linspace(0,x[m][i,50],50),'I':x[m][i,:50]}).to_csv(dest/('curva%d.csv'%i),index=False)
print(datos)
print(test.head(4).to_string(index=False))
test.to_csv(dest/'predicciones.csv',index=False)
(dest/'resumen.json').write_text(json.dumps(dict(orden=clases,**datos),indent=2))

