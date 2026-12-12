'use strict';

const tensiteUuid = (n) => 'c603070' + n + '-806c-4e25-a8e9-6cf70d958425';
const tensiteClases = ['aumento_Rs', 'disminucion_Rsh', 'saludable', 'sombreado_parcial'];

const PUNTOS_CURVA = 256;
const CABECERA_RESULTADO = 39;
const VERSION = 2;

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
    if (!this.bluetooth) throw new Error('Abre esta página HTTPS en Chrome para Android.');
    const dispositivo = await this.bluetooth.requestDevice({
      filters: [{ services: [tensiteUuid(1)] }],
      optionalServices: ['battery_service'],
    });
    this.dispositivo = dispositivo;
    dispositivo.addEventListener('gattserverdisconnected', () => {
      if (this.dispositivo === dispositivo) {
        this.caracteristicas = null;
        this.alDesconectar();
      }
    }, { once: true });
    try {
      const servidor = await dispositivo.gatt.connect();
      const servicio = await servidor.getPrimaryService(tensiteUuid(1));
      const orden = await servicio.getCharacteristic(tensiteUuid(2));
      const estado = await servicio.getCharacteristic(tensiteUuid(3));
      const datos = await servicio.getCharacteristic(tensiteUuid(4));
      this.caracteristicas = { orden, estado, datos };
      await this.estado();
    } catch (error) {
      this.caracteristicas = null;
      dispositivo.gatt.disconnect();
      throw error;
    }
  }
  exigirConexion() {
    if (!this.conectado()) throw new Error('Conecta el trazador por Bluetooth para continuar.');
    return this.caracteristicas;
  }
  async leerBateria() {
    this.exigirConexion();
    try {
      const servicio = await this.dispositivo.gatt.getPrimaryService('battery_service');
      const nivel = await servicio.getCharacteristic('battery_level');
      const valor = await nivel.readValue();
      if (valor.byteLength !== 1 || valor.getUint8(0) > 100) {
        throw new Error('El ESP32 envió un nivel de batería inválido.');
      }
      return valor.getUint8(0);
    } catch (error) {
      if (error.name === 'NotFoundError') return null;
      throw error;
    }
  }
  async estado() {
    const v = await this.exigirConexion().estado.readValue();
    if (v.byteLength !== 10 || v.getUint8(0) !== VERSION) {
      throw new Error('El firmware Bluetooth no es compatible con esta página.');
    }
    const flags = v.getUint8(1);
    return {
      ocupado: !!(flags & 1),
      error: (flags & 4) ? 'El ESP32 no pudo procesar el barrido.' : null,
      actual: v.getUint32(2, true), ultimo_id: v.getUint32(6, true),
    };
  }
  async iniciar() {
    const anterior = await this.estado();
    if (anterior.ocupado) return { codigo: 409, datos: { barrido_id: anterior.actual } };
    await this.exigirConexion().orden.writeValueWithResponse(Uint8Array.of(1));
    for (let k = 0; k < 5; k++) {
      const actual = await this.estado();
      if (actual.actual !== anterior.actual) {
        return { codigo: 202, datos: { barrido_id: actual.actual } };
      }
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    throw new Error('El ESP32 no confirmó el inicio del barrido.');
  }
  async ultimo() {
    const antes = await this.estado();
    if (!antes.ultimo_id) return { codigo: 404, datos: { codigo: 'sin_barrido' } };
    const paquete = new Uint8Array(CABECERA_RESULTADO + 4 * PUNTOS_CURVA);
    for (let offset = 0; offset < paquete.length; offset += 16) {
      const { orden, datos } = this.exigirConexion();
      const bloque = offset / 16;
      await orden.writeValueWithResponse(Uint8Array.of(2, bloque));
      const fragmento = await datos.readValue();
      const n = Math.min(16, paquete.length - offset);
      if (fragmento.byteLength !== n + 4 || fragmento.getUint8(0) !== bloque
          || fragmento.getUint8(1) !== n || fragmento.getUint16(2, true) !== (antes.ultimo_id & 65535)) {
        throw new Error('El registro cambió durante la lectura. Vuelve a consultar el último barrido.');
      }
      for (let j = 0; j < n; j++) paquete[offset + j] = fragmento.getUint8(j + 4);
    }
    const r = new DataView(paquete.buffer);
    const id = r.getUint32(5, true);
    const clase = tensiteClases[r.getUint8(1)];
    if (r.getUint8(0) !== VERSION || r.getUint16(2, true) !== PUNTOS_CURVA || id !== antes.ultimo_id || !clase) {
      throw new Error('El ESP32 envió un registro incompatible.');
    }
    const [voc, isc, pmp, vmp, imp, g, t] = Array.from(
      { length: 7 }, (_, j) => r.getFloat32(11 + 4*j, true)
    );
    const i = Array.from({ length: PUNTOS_CURVA }, (_, j) => r.getFloat32(CABECERA_RESULTADO + 4*j, true));
    if (voc <= 0 || g <= 0 || ![voc, isc, pmp, vmp, imp, g, t, ...i].every(Number.isFinite)) {
      throw new Error('El ESP32 envió valores inválidos.');
    }
    return {
      codigo: 200, datos: {
        id, caso: r.getUint16(9, true), diagnostico: clase, simulado: !!(r.getUint8(4) & 1),
        voc_V: voc, isc_A: isc, pmp_W: pmp, vmp_V: vmp, imp_A: imp,
        irradiancia_Wm2: g, temperatura_C: t,
        tension_V: i.map((_, j) => voc * j / (i.length - 1)), corriente_A: i,
      },
    };
  }
}

if (typeof module !== 'undefined') module.exports = { EnlaceBLE, tensiteUuid };
