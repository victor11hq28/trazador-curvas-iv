'use strict';
const modelo = typeof module === 'undefined' ? MODELO_SINGFO : require('./modelo-singfo.js');

// SVC de scikit-learn, kernel RBF y votación por parejas, sin PCA.
function clasificar(x) {
  const m = modelo;
  const z = x.map((v,k) => (v - m.media[k]) / m.escala[k]);
  const kernel = m.vectores.map(sv => {
    let d = 0;
    for (let k=0; k<z.length; k++) d += (sv[k] - z[k]) ** 2;
    return Math.exp(-m.gamma * d);
  });
  const votos = m.n.map(() => 0);
  const inicio = [0];
  for (const n of m.n) inicio.push(inicio.at(-1) + n);
  let par = 0;
  for (let a=0; a<m.n.length; a++) {
    for (let b=a+1; b<m.n.length; b++) {
      let y = m.sesgo[par++];
      for (let k=inicio[a]; k<inicio[a+1]; k++) y += m.coef[b-1][k] * kernel[k];
      for (let k=inicio[b]; k<inicio[b+1]; k++) y += m.coef[a][k] * kernel[k];
      votos[y > 0 ? a : b]++;
    }
  }
  return m.clases[votos.indexOf(Math.max(...votos))];
}

function diagnosticar(r) {
  const {puntos, voc_V:voc, isc_A:isc, irradiancia_Wm2:g, temperatura_C:t} = r;
  const falta = motivo => ({clase:null, titulo:'Sin diagnóstico', motivo});
  if (puntos.length !== 50 || !(voc > 0 && isc > 0))
    return falta('El modelo requiere un barrido de 50 puntos con ambos extremos.');
  // Criterios de calidad provisionales. Los valores medidos se conservan en el CSV.
  if (puntos[0].v > 0.02*voc || Math.abs(puntos[49].i) > 0.05*isc)
    return falta('Revisa las condiciones de cortocircuito y circuito abierto.');
  for (let k=1; k<50; k++) {
    const a = puntos[k-1], b = puntos[k];
    if (b.v - a.v > 0.12*voc)
      return falta('Falta cobertura entre ' + a.v.toFixed(2) + ' y ' + b.v.toFixed(2) + ' V. Revisa el alcance de las ramas.');
    if (b.v < a.v || b.i - a.i > 0.08*isc)
      return falta('Hay retrocesos o saltos de corriente. Revisa el barrido.');
  }
  if (!Number.isFinite(g) || !Number.isFinite(t))
    return falta('Se necesitan irradiancia calibrada y temperatura del módulo.');
  if (g < 400 || g > 1000 || t < 15 || t > 55)
    return falta('Fuera del intervalo simulado de 400–1000 W/m² y 15–55 °C.');
  // Solo la entrada del modelo usa una malla uniforme, con extremos ideales.
  const p = puntos.map(x => ({...x}));
  p[0].v = 0;
  p[49].i = 0;
  const x = [isc];
  let j=1;
  for (let k=1; k<49; k++) {
    const v = voc*k/49;
    while (j<49 && p[j].v < v) j++;
    const a=p[j-1], b=p[j];
    if (b.v <= a.v) return falta('Tensiones repetidas en la interpolación.');
    x.push(a.i + (b.i-a.i)*(v-a.v)/(b.v-a.v));
  }
  const clase = clasificar([...x,0,voc,g,t]);
  const nombres = {saludable:'Saludable', sombreado_parcial:'Sombreado parcial',
    aumento_Rs:'Aumento de Rs', disminucion_Rsh:'Disminución de Rsh'};
  return {clase, titulo:nombres[clase], motivo:'Estimación experimental del SVM entrenado con simulaciones del Singfo. Pendiente de validación física.'};
}
if (typeof module !== 'undefined') module.exports = {diagnosticar, clasificar};

