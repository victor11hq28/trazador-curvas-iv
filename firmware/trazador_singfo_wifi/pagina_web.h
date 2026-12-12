#pragma once
#include <Arduino.h>
// Generado desde web/index.html.
static const char PAGINA_WEB[] PROGMEM = R"TRAZADOR_HTML(<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>Trazador I–V · Singfo</title>
<style>
  :root {
    --ink: #142b43;
    --muted: #46627c;
    --blue: #076d9c;
    --edge: #d1dce8;
    --paper: #f4f8fc;
    --white: #fff;
    --navy: #132e45;
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  body { margin: 0; background: var(--paper); color: var(--ink); font: 1rem/1.5 system-ui, sans-serif; }
  .top { background: var(--navy); color: var(--white); }
  .shell { width: min(1120px, 100% - 36px); margin-inline: auto; }
  .top .shell { padding-block: 24px; display: flex; gap: 16px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
  h1, h2, p { margin: 0; }
  h1 { font-size: clamp(1.65rem, 4vw, 2.3rem); letter-spacing: -.05em; line-height: 1.1; }
  h2 { font-size: 1.06rem; }
  .model { color: #bfdbed; margin-top: 5px; }
  .mode { color: #bce9ff; border: 1px solid #4a7896; padding: 5px 12px; border-radius: 6px; font-size: .875rem; }
  main { padding-block: 22px 40px; }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; }
  button, .download { min-height: 44px; padding: 10px 16px; border-radius: 7px; border: 1px solid var(--edge); background: var(--white); color: var(--ink); font: inherit; font-weight: 650; cursor: pointer; }
  button.primary { background: var(--blue); border-color: var(--blue); color: var(--white); }
  button:hover:not(:disabled), .download:hover { box-shadow: 0 0 0 2px #acd3e7; }
  :focus-visible { outline: 3px solid #008cc8; outline-offset: 3px; }
  button:disabled, .download[aria-disabled="true"] { opacity: .54; cursor: default; }
  #status { min-height: 1.6em; margin: 12px 0 18px; color: var(--muted); }
  #status.error { color: #941f38; }
  .content { display: grid; align-items: start; gap: 16px; grid-template-columns: minmax(0, 2fr) minmax(245px, 1fr); }
  .card { background: var(--white); border: 1px solid var(--edge); border-radius: 10px; overflow: hidden; }
  .card-head { padding: 15px 18px; border-bottom: 1px solid var(--edge); display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .reading { padding: 17px 18px; }
  .result { font-size: clamp(1.4rem, 3vw, 1.8rem); font-weight: 760; letter-spacing: -.04em; line-height: 1.2; }
  .result.falla { color: #8e4b0c; }
  .result.sano { color: #177444; }
  .record { color: var(--muted); margin-top: 9px; font-size: .9rem; }
  dl { margin: 16px 0 0; }
  dl > div { display: flex; justify-content: space-between; gap: 8px; padding-block: 8px; border-top: 1px solid #e4ebf2; }
  dt { color: var(--muted); font-size: .92rem; }
  dd { margin: 0; text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .download { display: block; width: 100%; margin-top: 13px; }
  .graph { position: relative; min-height: 300px; }
  canvas { display: block; width: 100%; height: clamp(300px, 44vw, 410px); }
  .empty { display: grid; place-items: center; min-height: 300px; color: var(--muted); text-align: center; padding: 20px; }
  .legend { min-height: 42px; padding: 8px 18px 12px; color: var(--muted); font-size: .875rem; }
  @media (max-width: 640px) {
    .shell { width: calc(100% - 24px); }
    .top .shell { padding-block: 18px; }
    main { padding-top: 16px; }
    .actions > * { flex: 1 1 155px; }
    .content { grid-template-columns: minmax(0, 1fr); }
    .diagnosis { grid-row: 1; }
  }
</style>
</head>
<body>
  <header class="top">
    <div class="shell">
      <div><h1>Trazador I–V</h1><p class="model">Singfo SFM85W</p></div>
      <span class="mode">Barridos simulados</span>
    </div>
  </header>
  <main class="shell">
    <div class="actions">
      <button class="primary" id="nuevo" type="button">Realizar nuevo barrido</button>
      <button id="ultimo" type="button">Ver último barrido</button>
    </div>
    <p id="status" role="status" aria-live="polite">Consultando al trazador…</p>
    <div class="content">
      <section class="card" aria-labelledby="titulo-curva">
        <div class="card-head"><h2 id="titulo-curva">Curva I–V</h2></div>
        <div class="graph">
          <p class="empty" id="sin-curva">La gráfica aparecerá al completar un barrido.</p>
          <canvas id="curva" aria-label="Gráfica de corriente frente a tensión" role="img" hidden></canvas>
        </div>
        <div class="legend" id="punto" hidden>Pasa el dedo o el cursor por la gráfica para consultar un punto.</div>
      </section>
      <section class="card diagnosis" aria-labelledby="titulo-diagnostico">
        <div class="card-head"><h2 id="titulo-diagnostico">Diagnóstico</h2></div>
        <div class="reading">
          <p class="result" id="diagnostico">Sin resultado</p>
          <p class="record" id="registro" hidden></p>
          <dl id="medidas" hidden>
            <div><dt>Tensión en circuito abierto</dt><dd id="voc"></dd></div>
            <div><dt>Corriente de cortocircuito</dt><dd id="isc"></dd></div>
            <div><dt>Potencia máxima</dt><dd id="pmp"></dd></div>
            <div><dt>Irradiancia</dt><dd id="irradiancia"></dd></div>
            <div><dt>Temperatura</dt><dd id="temperatura"></dd></div>
          </dl>
          <button class="download" id="csv" type="button" disabled>Descargar CSV</button>
        </div>
      </section>
    </div>
  </main>
  <script>
    'use strict';
    const $ = (id) => document.getElementById(id);
    const canvas = $('curva');
    const ui = { ocupado: false, barrido: null, punto: -1 };
    const clases = {
      saludable: 'Saludable', sombreado_parcial: 'Sombreado parcial',
      aumento_Rs: 'Aumento de resistencia serie',
      disminucion_Rsh: 'Disminución de resistencia en paralelo'
    };
    const n = (v) => Number(v).toFixed(2).replace('.', ',');
    const espera = (ms) => new Promise(resolve => setTimeout(resolve, ms));

    function estado(msg, error = false) {
      $('status').textContent = msg;
      $('status').classList.toggle('error', error);
    }
    function controles(ocupado) {
      ui.ocupado = ocupado;
      $('nuevo').disabled = ocupado;
      $('ultimo').disabled = ocupado;
      $('csv').disabled = ocupado || !ui.barrido;
    }
    async function pedir(ruta, opciones = {}) {
      const abort = new AbortController();
      const timer = setTimeout(() => abort.abort(), 4500);
      try {
        const r = await fetch(ruta, { cache: 'no-store', signal: abort.signal, ...opciones });
        return { codigo: r.status, datos: await r.json() };
      } finally {
        clearTimeout(timer);
      }
    }
    function presentar(r) {
      if (!clases[r.diagnostico] || !Array.isArray(r.tension_V) || !Array.isArray(r.corriente_A)
          || r.tension_V.length < 2 || r.tension_V.length !== r.corriente_A.length) {
        throw new Error('El trazador envió un resultado incompleto.');
      }
      ui.barrido = r;
      ui.punto = -1;
      $('diagnostico').textContent = clases[r.diagnostico];
      $('diagnostico').className = 'result ' + (r.diagnostico === 'saludable' ? 'sano' : 'falla');
      $('registro').textContent = 'Barrido ' + r.id + ' · Caso simulado ' + r.caso;
      $('voc').textContent = n(r.voc_V) + ' V';
      $('isc').textContent = n(r.isc_A) + ' A';
      $('pmp').textContent = n(r.pmp_W) + ' W';
      $('irradiancia').textContent = n(r.irradiancia_Wm2) + ' W/m²';
      $('temperatura').textContent = n(r.temperatura_C) + ' °C';
      for (const id of ['registro', 'medidas', 'curva', 'punto']) $(id).hidden = false;
      $('sin-curva').hidden = true;
      dibujar();
    }
    async function consultarUltimo() {
      const r = await pedir('/api/ultimo');
      if (r.codigo === 404 && r.datos.codigo === 'sin_barrido') {
        estado('Aún no hay un barrido guardado. Realiza uno para ver la curva.');
        return;
      }
      if (r.codigo !== 200) throw new Error(r.datos.mensaje || 'No se pudo consultar el último barrido.');
      presentar(r.datos);
      estado('Mostrando el último barrido guardado.');
    }
    async function nuevoBarrido() {
      const r = await pedir('/api/barrido', { method: 'POST', headers: { 'X-Trazador-UI': '1' } });
      if (![202, 409].includes(r.codigo)) throw new Error(r.datos.mensaje || 'No se pudo iniciar el barrido.');
      const id = r.datos.barrido_id;
      estado('Simulando barrido…');
      const limite = performance.now() + 15000;
      while (performance.now() < limite) {
        await espera(160);
        const e = await pedir('/api/estado');
        if (e.codigo !== 200) throw new Error('No se pudo consultar el estado del trazador.');
        if (e.datos.ocupado) continue;
        if (e.datos.error) throw new Error(e.datos.error);
        if (e.datos.ultimo_id >= id) {
          await consultarUltimo();
          estado('Barrido completado. El resultado ya está guardado.');
          return;
        }
      }
      throw new Error('El trazador tardó en responder. Puedes volver a consultar el último barrido.');
    }
    async function ejecutar(accion, mensaje) {
      if (ui.ocupado) return;
      controles(true);
      estado(mensaje);
      try {
        await accion();
      } catch (error) {
        const esRed = error instanceof TypeError || error.name === 'AbortError';
        estado(esRed ? 'Comprueba que el celular siga conectado a la red del trazador.'
                    : error.message, true);
      } finally {
        controles(false);
      }
    }
    function dibujar() {
      const r = ui.barrido;
      if (!r || canvas.hidden) return;
      const box = canvas.getBoundingClientRect();
      if (!box.width) return;
      const escala = window.devicePixelRatio || 1;
      canvas.width = Math.round(box.width * escala);
      canvas.height = Math.round(box.height * escala);
      const ctx = canvas.getContext('2d');
      ctx.scale(escala, escala);
      const margen = { x: 58, y: 19, d: 20, b: 54 };
      const ancho = box.width - margen.x - margen.d, alto = box.height - margen.y - margen.b;
      const v = r.tension_V, i = r.corriente_A;
      const maxV = Math.ceil(Math.max(...v) / 5) * 5;
      const maxI = Math.ceil(Math.max(...i));
      const x = (t) => margen.x + t / maxV * ancho;
      const y = (a) => margen.y + alto - a / maxI * alto;
      ctx.lineWidth = 1;
      ctx.font = '13px system-ui, sans-serif';
      ctx.fillStyle = '#46627c';
      const marcasV = Math.max(1, Math.round(maxV / 5));
      for (let j = 0; j <= marcasV; j++) {
        const valor = maxV * j / marcasV, px = x(valor);
        ctx.strokeStyle = '#e0e8f1';
        ctx.beginPath(); ctx.moveTo(px, margen.y); ctx.lineTo(px, y(0)); ctx.stroke();
        ctx.textAlign = 'center'; ctx.fillText(valor, px, y(0) + 20);
      }
      const marcasI = Math.min(5, maxI);
      for (let j = 0; j <= marcasI; j++) {
        const valor = maxI * j / marcasI, py = y(valor);
        ctx.strokeStyle = '#e0e8f1';
        ctx.beginPath(); ctx.moveTo(x(0), py); ctx.lineTo(x(maxV), py); ctx.stroke();
        ctx.textAlign = 'right';
        const etiqueta = Number.isInteger(valor) ? valor : valor.toFixed(1).replace('.', ',');
        ctx.fillText(etiqueta, x(0) - 7, py + 4);
      }
      ctx.strokeStyle = '#647e94';
      ctx.beginPath(); ctx.moveTo(x(0), y(maxI)); ctx.lineTo(x(0), y(0)); ctx.lineTo(x(maxV), y(0)); ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillText('Tensión (V)', x(maxV / 2), box.height - 10);
      ctx.save(); ctx.translate(16, y(maxI / 2)); ctx.rotate(-Math.PI / 2);
      ctx.fillText('Corriente (A)', 0, 0); ctx.restore();
      ctx.lineWidth = 2.75; ctx.lineJoin = 'round'; ctx.strokeStyle = '#076d9c';
      ctx.beginPath();
      v.forEach((value, j) => j ? ctx.lineTo(x(value), y(i[j])) : ctx.moveTo(x(value), y(i[j])));
      ctx.stroke();
      ctx.fillStyle = '#076d9c';
      ctx.beginPath(); ctx.arc(x(r.vmp_V), y(r.imp_A), 5, 0, 2 * Math.PI); ctx.fill();
      if (ui.punto >= 0) {
        const j = ui.punto, xx = x(v[j]), yy = y(i[j]);
        ctx.strokeStyle = '#607c96'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(xx, margen.y); ctx.lineTo(xx, y(0)); ctx.stroke();
        ctx.beginPath(); ctx.arc(xx, yy, 4, 0, 2 * Math.PI); ctx.fill();
        $('punto').textContent = n(v[j]) + ' V · ' + n(i[j]) + ' A';
      } else {
        $('punto').textContent = 'Punto marcado: máxima potencia (' + n(r.pmp_W) + ' W).';
      }
      canvas.plot = { left: margen.x, width: ancho, maxV };
    }
    canvas.addEventListener('pointermove', (ev) => {
      if (!canvas.plot || !ui.barrido) return;
      const { left, width, maxV } = canvas.plot;
      const v = ui.barrido.tension_V;
      const objetivo = (ev.clientX - canvas.getBoundingClientRect().left - left) / width * maxV;
      ui.punto = Math.max(0, Math.min(v.length - 1, Math.round(objetivo / v[v.length - 1] * (v.length - 1))));
      dibujar();
    });
    canvas.addEventListener('pointerleave', () => { ui.punto = -1; dibujar(); });
    window.addEventListener('resize', dibujar);
    $('nuevo').addEventListener('click', () => ejecutar(nuevoBarrido, 'Iniciando barrido…'));
    $('ultimo').addEventListener('click', () => ejecutar(consultarUltimo, 'Consultando el último barrido…'));
    $('csv').addEventListener('click', () => {
      const r = ui.barrido;
      if (!r) return;
      const lineas = ['tension_V,corriente_A'];
      r.tension_V.forEach((v, j) => lineas.push(v + ',' + r.corriente_A[j]));
      const url = URL.createObjectURL(new Blob([lineas.join('\n') + '\n'], { type: 'text/csv' }));
      const enlace = document.createElement('a');
      enlace.href = url; enlace.download = 'barrido-' + r.id + '.csv';
      document.body.appendChild(enlace); enlace.click(); enlace.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    ejecutar(consultarUltimo, 'Consultando al trazador…');
  </script>
</body>
</html>
)TRAZADOR_HTML";
