"""Pruebas en PC con dobles del ESP32, del panel y de la radio."""
import importlib
import json
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz / 'esp32' if (raiz / 'esp32').is_dir() else raiz))
import config_trazador as cfg
import iv_curve as iv
import solar
import trazador_ble as ble

machine = SimpleNamespace(Pin=Mock(), I2C=Mock(), PWM=Mock(), ADC=Mock())
with patch.dict(sys.modules, {"machine": machine}):
    hw = importlib.import_module("hardware")
    acs = importlib.import_module("acs712_30A")


class Banco(unittest.TestCase):
    def setUp(self):
        modulos = patch.dict(sys.modules, {"hardware": hw, "acs712_30A": acs, "machine": machine})
        modulos.start()
        self.addCleanup(modulos.stop)
        self.ms = 0
        reloj = patch.multiple(time, ticks_ms=lambda: self.ms, ticks_us=lambda: self.ms*1000,
                               sleep_ms=self.esperar, sleep_us=lambda n: self.esperar(1),
                               ticks_diff=lambda a,b:a-b, create=True)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.c = SimpleNamespace(**{k:v for k,v in vars(cfg).items() if k.isupper()})
        self.c.HABILITAR_CARGA = True
        self.c.DIVISOR_ACS, self.c.CERO_ACS_V = 2, 2.5
        self.h = Mock()
        self.h.acs.read_current.return_value = 0
        self.h.panel.bus_voltage.return_value = 21.5
        self.t = iv.IVCurveTracer(self.h, self.c)
        self.curva = [(21.5,0),(0.08,5.33)] + [(21.5-k*0.08,k*0.055) for k in range(1,49)]
        self.h.par.side_effect = self.curva

    def esperar(self, n):
        self.ms += n

    def test_mapa_y_bloqueo(self):
        self.assertTrue(iv.bloqueo(cfg))
        self.assertEqual(len(set(cfg.PINES.values())),len(cfg.PINES))
        self.c.HABILITAR_CARGA=False
        with self.assertRaises(ValueError):
            self.t.medir(8)
        self.h.salida.assert_not_called()

    def test_medicion_y_enfriamiento(self):
        datos=self.t.medir(7.9)
        self.assertEqual(len(datos),50)
        self.assertEqual(datos[0],self.curva[0])
        self.assertEqual(datos[-1],self.curva[1])
        self.assertEqual(self.h.par.call_count,50)
        mandos=[m.args for m in self.h.ramas.call_args_list]
        self.assertEqual(len(mandos),48)
        self.assertTrue(all(0<=x<=3 and 0<=y<=3 for x,y in mandos))
        self.assertGreater(mandos[-1][1],0)
        self.assertEqual([m.args for m in self.h.salida.call_args_list],
                         [('power',True),('short',True),('short',False)])
        self.h.safe_off.assert_called()
        with self.assertRaisesRegex(ValueError,'Enfriando'):
            self.t.medir(8)

    def test_paper_y_pendiente(self):
        self.c.PAPER_ESTRICTO=True
        previo=[(20,0)]
        a,b=iv.siguiente(previo,(0,0),5,20,self.c,0)
        self.assertAlmostEqual(a,5/25*1.2)
        self.assertEqual(b,0)
        self.assertEqual(iv.siguiente(previo+[(15,0.2)],(a,b),5,20,self.c,0),(a,0.8))
        with self.assertRaisesRegex(ValueError,'Vext'):
            self.t.medir(8)
        self.h.safe_off.assert_called()

    def test_error_durante_isc(self):
        self.h.par.side_effect=[(20,0),OSError('I2C')]
        with self.assertRaises(OSError):
            self.t.medir(8)
        self.h.salida.assert_called_with('short',False)
        self.assertEqual(self.h.safe_off.call_count,2)
        self.h.ramas.assert_not_called()

    def test_cancelacion(self):
        self.h.ramas.side_effect=lambda a,b:setattr(self.t,'cancelado',True)
        with self.assertRaisesRegex(ValueError,'Bluetooth'):
            self.t.medir(8)
        self.assertEqual(self.h.safe_off.call_count,2)

    def test_corto_con_tension_residual(self):
        self.h.par.side_effect=[(20,0),(11.3,3)]
        with self.assertRaisesRegex(ValueError,'residual'):
            self.t.medir(8)
        self.h.ramas.assert_not_called()
        self.h.salida.assert_called_with("short",False)

    def test_timeout(self):
        self.c.MAX_TOTAL_MS=70
        with self.assertRaisesRegex(ValueError,'Tiempo'):
            self.t.medir(8)
        self.assertEqual(self.h.safe_off.call_count,2)

    def test_bateria(self):
        bus=Mock()
        bus.readfrom_mem.side_effect=[b'\x39\x9f',struct.pack('>H',1950<<3)]
        v,n,baja=hw.leer_bateria(bus,self.c)
        self.assertAlmostEqual(v,7.8)
        self.assertEqual((n,baja),(57,False))
        for valor in [None,0,6.9,9]:
            with self.assertRaises(ValueError):
                self.t.medir(valor)
        self.h.salida.assert_not_called()

    def test_ina226_solo_bus(self):
        bus=Mock()
        bus.readfrom_mem.side_effect=[struct.pack('>H',n) for n in [0x5449,0x2260,0,8,17200]]
        self.assertEqual(hw.INA226(bus,0x41).bus_voltage(),21.5)
        bus.writeto_mem.assert_called_once_with(0x41,0,b'\x41\x22')
        self.assertEqual([m.args[1] for m in bus.readfrom_mem.call_args_list],[254,255,6,6,2])

    def test_ina226_identidad_y_timeout(self):
        bus=Mock()
        bus.readfrom_mem.return_value=b'\x00\x00'
        with self.assertRaises(ValueError):
            hw.INA226(bus,0x40)
        bus.writeto_mem.assert_not_called()
        bus.readfrom_mem.side_effect=[struct.pack('>H',n) for n in [0x5449,0x2260]+[0]*10]
        with self.assertRaises(OSError):
            hw.INA226(bus,0x41).bus_voltage()

    def test_adc(self):
        sensor=acs.ACS712(36,0.066,2,12,2.5)
        sensor.adc.read_uv.return_value=1415000
        self.assertAlmostEqual(sensor.read_current(),5)
        sensor.adc.read_uv.return_value=3100000
        with self.assertRaises(ValueError):
            sensor.read_current()

    def test_celda(self):
        p=dict(n=1.2,I0=1e-9,Rs=0.015,Rsh=120,Iph_ref=0.6,alpha_I=0.0003)
        for g in (100,600,1000):
            for t in (10,25,45):
                for v in (0,0.1,0.4):
                    i=solar.diode_current(v,g,t,p)
                    self.assertAlmostEqual(solar.irradiance_from_point(v,i,t,p),g,places=4)

    def radio(self):
        vals={}
        radio=Mock()
        radio.gatts_register_services.return_value=((1,2,3,4,5),(6,))
        radio.gatts_write.side_effect=vals.__setitem__
        radio.gatts_read.side_effect=vals.__getitem__
        bt=SimpleNamespace(UUID=lambda x:bytes(16),FLAG_READ=2,FLAG_WRITE=8)
        servidor=ble.Servidor(radio,bt,self.h,self.c)
        servidor.evento(1,())
        vals[1]=b'\x01'
        return servidor,vals

    @patch.object(hw,'leer_bateria',return_value=(7.8,57,False))
    @patch.object(hw,'ambiente',return_value=(31,810))
    def test_ble_hasta_visor(self,*_):
        s,vals=self.radio()
        s.evento(3,(0,1))
        s.evento(3,(0,1))
        s.atender()
        self.assertEqual(struct.unpack('<BBIII',vals[2]),(4,2,1,1,1))
        self.assertEqual(len(vals[3]),414)
        primero=vals[3]
        js="""
        const {decodificar}=require('./app_trazador/transporte-ble.js');
        const {diagnosticar}=require('./app_trazador/diagnostico.js');
        const v=new DataView(Uint8Array.from(Buffer.from(process.argv[1],'hex')).buffer);
        const r=decodificar(v,1);
        require('assert').throws(()=>decodificar(v,2));
        require('assert').throws(()=>decodificar(new DataView(v.buffer,0,200),1));
        console.log(JSON.stringify([r,diagnosticar(r)]));
        """
        r,d=json.loads(subprocess.check_output(['node','-e',js,primero.hex()]))
        self.assertAlmostEqual(r['puntos'][0]['v'],0.08)
        self.assertEqual(r['temperatura_C'],31)
        self.assertEqual(r['irradiancia_Wm2'],810)
        self.assertIn('cobertura',d['motivo'])
        s.evento(3,(0,1))
        s.atender()
        self.assertEqual(struct.unpack('<BBIII',vals[2]),(4,6,2,1,2))
        self.assertEqual(primero,vals[3])
        s.evento(2,())
        s.atender()
        self.assertEqual(s.radio.gap_advertise.call_count,2)

    @patch.object(hw,'leer_bateria',side_effect=OSError())
    @patch.object(hw,'ambiente',return_value=(31,None))
    def test_sensores_con_cargas_bloqueadas(self,*_):
        self.c.HABILITAR_CARGA=False
        s,vals=self.radio()
        vals[1]=b'\x02'
        s.evento(3,(0,1))
        s.atender()
        self.assertEqual(struct.unpack('<BBIII',vals[2]),(4,8,0,0,1))
        self.assertEqual(vals[6],b'\xff')
        self.assertEqual(struct.unpack('<fff',vals[4])[1],31)
        self.h.salida.assert_not_called()



    def test_luces(self):
        with patch.object(hw,'leer_bateria',return_value=(7.8,57,False)):
            s,_=self.radio()
        s.leds()
        self.h.luces.assert_called_with(True,False)
        s.midiendo=True
        s.leds()
        self.h.luces.assert_called_with(True,True)
        s.midiendo=False
        s.error="Error"
        s.leds()
        self.h.luces.assert_called_with(False,True)
        s.error=""
        s.baja=True
        self.ms=400
        s.leds()
        self.h.luces.assert_called_with(True,1)

    def test_apagado_ante_fallo_de_un_pin(self):
        h=hw.SolarHardware(self.c)
        h.pin["short"]=Mock()
        h.pin["short"].value.side_effect=OSError()
        h.pwm=[Mock(),Mock()]
        with self.assertRaises(RuntimeError):
            h.safe_off()
        h.pin["power"].value.assert_called_with(0)
        for salida in h.pwm:
            salida.duty_u16.assert_called_with(0)

    def test_pwm_no_excede_potencia_nominal(self):
        self.c.VEXT_MAX=(6.0,3.0)
        with self.assertRaisesRegex(ValueError,"potencia"):
            self.t.medir(8)
        self.h.salida.assert_not_called()

    def test_fz_y_ausencia_de_calibracion(self):
        ds=Mock()
        ds.DS18B20.return_value.read_temperature.return_value=29
        with patch.dict(sys.modules,{"DS18B20_T":ds}):
            self.assertEqual(hw.ambiente(Mock(),self.c),(29,None))
            self.c.CAL_FZ=(5000,10)
            machine.ADC.return_value.read_uv.return_value=125000
            self.assertEqual(hw.ambiente(Mock(),self.c),(29,635))
            machine.ADC.return_value.read_uv.return_value=99000
            self.assertEqual(hw.ambiente(Mock(),self.c),(29,None))

    def test_pwm_sin_respuesta(self):
        self.h.par.side_effect=[(21.5,0),(0.05,5.33)]+[(21.5,0)]*48
        with self.assertRaisesRegex(ValueError,"Sin respuesta"):
            self.t.medir(8)
        self.assertEqual(self.h.ramas.call_count,8)
        self.assertEqual(self.h.safe_off.call_count,2)
