"""Reconstruye el SVM de 50 puntos y verifica la app con validación simulada."""
import json
import subprocess
import entrenar as base
from comparar_resoluciones import DATOS, SALIDA
import numpy as np
import pandas as pd

APP = base.ROOT.parent / "app_trazador"


def exportar():
    meta, entradas, masks = base.load_inputs(DATOS, puntos_curva=50)
    x = entradas["curva"]
    train, val = masks["entrenamiento"], masks["validacion"]
    tabla = pd.read_csv(SALIDA / "resumen_validacion.csv")
    fila = tabla.query("puntos == 50 and representacion == 'curva' and modelo == 'SVM'").iloc[0]
    pipe = base.pipeline("SVM", json.loads(fila.parametros))
    pipe.fit(x[train], meta.clase.to_numpy()[train])
    pred = pipe.predict(x[val])
    ref = pd.read_csv(SALIDA / "predicciones_validacion.csv")
    ref = ref.query("puntos == 50 and representacion == 'curva' and modelo == 'SVM'")
    assert np.array_equal(ref.id, meta.id[val]) and np.array_equal(pred, ref.predicha)
    escala, modelo = pipe.steps[0][1], pipe.steps[1][1]
    assert modelo.kernel == "rbf" and x.shape[1] == 53 and not modelo.break_ties
    datos = dict(clases=modelo.classes_.tolist(), gamma=modelo._gamma,
                 media=escala.mean_.tolist(), escala=escala.scale_.tolist(),
                 vectores=modelo.support_vectors_.tolist(), n=modelo.n_support_.tolist(),
                 coef=modelo.dual_coef_.tolist(), sesgo=modelo.intercept_.tolist())
    archivo = APP / "modelo-singfo.js"
    archivo.write_text("// Generado por exportar_singfo_app.py. Singfo SFM85W simulado.\n"
                       "const MODELO_SINGFO=" + json.dumps(datos, separators=(",", ":")) +
                       ";\nif(typeof module!=='undefined') module.exports=MODELO_SINGFO;\n",
                       encoding="utf8")
    print("SVM", modelo.classes_, modelo.n_support_, archivo.stat().st_size)
    import struct
    caso = x[val][1]  # sombreado parcial de la primera familia de validación
    voc, g, t = caso[50:]
    datos = bytearray(struct.pack("<BIBff", 4, 1, 50, t, g))
    for j in reversed(range(50)):
        datos.extend(struct.pack("<ff", j*voc/49, caso[j]))
    (APP / "ejemplo.js").write_text("// Validación simulada, id %d\nconst EJEMPLO=%s;\n"
                                    % (meta.id[val].iloc[1], json.dumps(list(datos))), encoding="utf8")
    return x[val], pred


def verificar(x, pred):
    codigo = """
    const {diagnosticar} = require('./diagnostico.js');
    const casos = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    const salida = casos.map(x => {
      const [voc_V, irradiancia_Wm2, temperatura_C] = x.slice(50).map(Math.fround);
      const puntos = x.slice(0,50).map((i,k) => ({v:Math.fround(k*voc_V/49),i:Math.fround(i)}));
      return diagnosticar({puntos, voc_V, isc_A:puntos[0].i, temperatura_C, irradiancia_Wm2}).clase;
    });
    console.log(JSON.stringify(salida));
    """
    js = subprocess.check_output(["node", "-e", codigo], cwd=APP,
                                 input=json.dumps(x.tolist()), text=True)
    aciertos = sum(np.array(json.loads(js)) == pred)
    print("App vs sklearn en validación simulada:", aciertos, "/", len(pred))
    assert aciertos == len(pred)


if __name__ == "__main__":
    verificar(*exportar())

