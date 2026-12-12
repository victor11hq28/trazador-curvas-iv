"""Prueba opcional en Chrome con Playwright y GATT simulado, sin tocar una placa."""
from pathlib import Path
from playwright.sync_api import sync_playwright

FAKE = """
(() => {
  const vista = bytes => new DataView(Uint8Array.from(bytes).buffer);
  let revision=0, id=0;
  const servicios = {
    getCharacteristic: async key => {
      const n = key==='battery_level' ? 7 : Number(key[7]);
      if (n===2) return {writeValueWithResponse:async op=>{revision++; if (op[0]===1) id++;}};
      return {readValue:async ()=>{
        if(n===3) return vista([4,id?2:0,id,0,0,0,id,0,0,0,revision,0,0,0]);
        if(n===4) return vista(EJEMPLO);
        if(n===5) return new DataView(new Float32Array([7.8,52.63,446.02]).buffer);
        if(n===7) return vista([57]);
        throw new Error(key);
      }};
    }
  };
  const gatt={connected:true,connect:async()=>({getPrimaryService:async()=>servicios})};
  Object.defineProperty(navigator,'bluetooth',{value:{
    requestDevice:async()=>({gatt,addEventListener:()=>{}})
  }});
})();
"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 360, "height": 800})
    page.add_init_script(FAKE)
    errores = []
    page.on("pageerror", lambda error: errores.append(str(error)))
    page.goto(Path("app_trazador/index.html").resolve().as_uri())
    page.click("#conectar")
    page.wait_for_selector("#nuevo:enabled", timeout=4000)
    assert "57 %" in page.inner_text("#nivel-bateria")
    page.click("#nuevo")
    page.wait_for_selector("#curva:visible", timeout=4000)
    assert page.inner_text("#diagnostico") == "Sombreado parcial", errores
    assert "50 puntos medidos" in page.inner_text("#registro")
    page.click("#ultimo")
    page.wait_for_selector("#csv:enabled", timeout=4000)
    with page.expect_download() as dl:
        page.click("#csv")
    assert len(dl.value.path().read_text().splitlines()) == 51
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    assert not errores, errores
    b.close()
    print("Conexión, sensores, orden, curva, último barrido y CSV con GATT simulado correctos.")
