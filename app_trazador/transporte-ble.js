'use strict';
const uuidIV = n => 'c603070' + n + '-806c-4e25-a8e9-6cf70d958425';
const VERSION = 4;
const dato = x => Number.isFinite(x) ? x : null;

function decodificar(r, id) {
  if (r.byteLength !== 414 || r.getUint8(0)!==VERSION || r.getUint32(1,true)!==id || r.getUint8(5)!==50)
    throw new Error('El barrido cambió, está incompleto o es incompatible.');
  const puntos=[];
  for (let j=0; j<50; j++) {
    const v=r.getFloat32(14+8*j,true), i=r.getFloat32(18+8*j,true);
    if (!Number.isFinite(v) || v<0 || !Number.isFinite(i))
      throw new Error('Punto de medida inválido.');
    const estado = j===0 ? 'Voc' : j===49 ? 'Isc' : 'Carga ' + j;
    puntos.push({estado,v,i,p:v*i});
  }
  const voc=puntos[0].v, isc=puntos[49].i;
  if (!(voc>0 && isc>0)) throw new Error('Revisa Voc e Isc.');
  puntos.reverse();
  const mejor=puntos.reduce((a,b) => a.p>=b.p ? a : b);
  return {id, puntos, voc_V:voc, isc_A:isc, pmp_W:mejor.p, vmp_V:mejor.v, imp_A:mejor.i,
    tension_V:puntos.map(x=>x.v), corriente_A:puntos.map(x=>x.i),
    temperatura_C:dato(r.getFloat32(6,true)), irradiancia_Wm2:dato(r.getFloat32(10,true))};
}

class EnlaceBLE {
  constructor(bluetooth, alDesconectar) {
    this.bluetooth = bluetooth;
    this.alDesconectar = alDesconectar;
    this.dispositivo = null;
    this.caracteristicas = null;
  }
  conectado() {
    return !!(this.caracteristicas && this.dispositivo?.gatt.connected);
  }
  async conectar() {
    if (this.conectado()) return;
    if (!this.bluetooth) throw new Error('Usa Chrome con Web Bluetooth en HTTPS o localhost.');
    const d = await this.bluetooth.requestDevice({
      filters:[{services:[uuidIV(1)]}], optionalServices:['battery_service']
    });
    this.dispositivo = d;
    d.addEventListener('gattserverdisconnected', () => {
      if (this.dispositivo===d) {
        this.caracteristicas=null;
        this.alDesconectar();
      }
    }, {once:true});
    try {
      const servidor = await d.gatt.connect();
      const servicio = await servidor.getPrimaryService(uuidIV(1));
      const chars = {};
      for (const [j,key] of ['orden','estado','datos','telemetria','mensaje'].entries())
        chars[key] = await servicio.getCharacteristic(uuidIV(j+2));
      const bateria = await servidor.getPrimaryService('battery_service');
      chars.nivel = await bateria.getCharacteristic('battery_level');
      this.caracteristicas=chars;
      await this.estado();
    } catch (error) {
      this.caracteristicas=null;
      d.gatt.disconnect();
      throw error;
    }
  }
  exigirConexion() {
    if (!this.conectado()) throw new Error('Conecta el trazador por Bluetooth para continuar.');
    return this.caracteristicas;
  }
  async estado() {
    const c=this.exigirConexion();
    const v=await c.estado.readValue();
    if (v.byteLength!==14 || v.getUint8(0)!==VERSION)
      throw new Error('Se necesita el firmware Singfo BLE v4.');
    const f=v.getUint8(1);
    const msg=(f&12) ? new TextDecoder().decode(await c.mensaje.readValue()) : '';
    return {ocupado:!!(f&1), configurado:!(f&8), baja:!!(f&16),
      error:(f&4) ? msg : null, bloqueo:(f&8) ? msg : null,
      actual:v.getUint32(2,true), ultimo_id:v.getUint32(6,true), revision:v.getUint32(10,true)};
  }
  async solicitar(cmd) {
    const previo=await this.estado();
    if (previo.ocupado) throw new Error('El trazador está ocupado.');
    if (cmd===1 && previo.bloqueo) throw new Error(previo.bloqueo);
    await this.exigirConexion().orden.writeValueWithResponse(Uint8Array.of(cmd));
    const limite=performance.now()+15000;
    while (performance.now()<limite) {
      await new Promise(resolve=>setTimeout(resolve,160));
      const e=await this.estado();
      if (e.ocupado || e.revision===previo.revision) continue;
      if (e.error) throw new Error(e.error);
      if (cmd===1 && (e.actual===previo.actual || e.ultimo_id!==e.actual))
        throw new Error('El ESP32 no confirmó la medición.');
      return e;
    }
    throw new Error('El ESP32 no respondió a tiempo. Consulta el último barrido.');
  }
  async sensores() {
    const c=this.exigirConexion();
    const v=await c.telemetria.readValue();
    const b=await c.nivel.readValue();
    if (v.byteLength!==12 || b.byteLength!==1) throw new Error('Lectura incompleta.');
    return {pack:dato(v.getFloat32(0,true)), t:dato(v.getFloat32(4,true)),
            g:dato(v.getFloat32(8,true)), nivel:b.getUint8(0)<=100 ? b.getUint8(0) : null};
  }
  async ultimo(id) {
    const e=await this.estado();
    if (!e.ultimo_id) throw new Error('Aún no se ha guardado un barrido.');
    return decodificar(await this.exigirConexion().datos.readValue(),id ?? e.ultimo_id);
  }
}
if (typeof module !== 'undefined') module.exports={EnlaceBLE,decodificar};
