function [p, bypass, configuracion] = parametros_singfo()
% Carga la etiqueta y el ajuste nominal. Configura la hipótesis térmica.
raiz = fileparts(mfilename('fullpath'));
configuracion = jsondecode(fileread(fullfile(raiz, 'panel_y_protocolo.json')));
ajuste = jsondecode(fileread(fullfile(raiz, 'ajuste_nominal.json')));
nom = configuracion.nominales;
h = configuracion.hipotesis_modelo_preliminar;
x = ajuste.ajuste_base;

for nombre = ["Voc_V", "Isc_A", "Vmp_V", "Imp_A"]
    assert(nom.(nombre) == ajuste.datos_nominales.(nombre), ...
        'El ajuste nominal no corresponde a la etiqueta configurada.');
end
assert(x.Ns_supuesto == h.Ns && x.n_fijado == h.n_diodo_base);
assert(numel(h.celdas_por_subcadena) == 2 && ...
    sum(h.celdas_por_subcadena) == h.Ns && h.numero_diodos_bypass == 2);
assert(h.temperatura_ajuste_nominal_C == ajuste.condiciones.temperatura_C);
assert(h.irradiancia_ajuste_nominal_Wm2 == ajuste.condiciones.irradiancia_Wm2);

p = struct('Ns', h.Ns, 'Nsub', h.celdas_por_subcadena(:)', ...
    'Voc', nom.Voc_V, 'Isc', nom.Isc_A, 'Vmp', nom.Vmp_V, 'Imp', nom.Imp_A, ...
    'Pnom', configuracion.panel.Pnom_W, 'n', x.n_fijado, ...
    'Tref', h.temperatura_ajuste_nominal_C, ...
    'Gref', h.irradiancia_ajuste_nominal_Wm2, ...
    'Iph', x.Iph_A, 'Is', x.I0_A, 'Rs', x.Rs_modulo_ohm, ...
    'Rsh', x.Rsh_modulo_ohm);
p.Rs_cell = p.Rs/p.Ns;
p.Rsh_cell = p.Rsh/p.Ns;

% Pendientes locales en condiciones de referencia. Proceden de otros
% modelos Singfo de 36 celdas y se aplican como hipótesis para el SFM85W.
term = h.termicos_de_referencia;
p.alphaIsc = term.alpha_Isc_pct_C/100;
p.betaVoc = term.beta_Voc_pct_C/100;
p.gammaP = term.gamma_Pmax_pct_C/100;
p.fuente_termica = term.fuente;

% Derivar los coeficientes del bloque Solar Cell igualando las pendientes
% nominales de Isc, Voc y Pmp. El bloque usa Iph lineal, Is exponencial
% y Rs proporcional a una potencia de la temperatura absoluta.
Tk = p.Tref + 273.15;
kq = 1.380649e-23/1.602176634e-19;
a = p.n*p.Ns*kq*Tk;
v = [0; p.Voc; p.Vmp];
i = [p.Isc; 0; p.Imp];
u = v + i*p.Rs;
ex = exp(u/a);
d = p.Is*ex/a + 1/p.Rsh;
objetivo = [p.alphaIsc*p.Isc*(1+p.Rs*d(1)); p.betaVoc*p.Voc*d(2); ...
    p.gammaP*p.Imp*(1+p.Rs*d(3))];
% Incógnitas: dIph/dT, d(log Is)/dT y dRs/dT a la temperatura de referencia.
xT = [ones(3,1), -p.Is*expm1(u/a), -d.*i] \ ...
    (objetivo - p.Is*ex.*u/(a*Tk));
p.alphaI = xT(1)/p.Iph;
p.TXIS = 3;
p.Eg = (xT(2) - p.TXIS/(p.n*Tk))*p.n*kq*Tk^2;
p.TRS1 = xT(3)*Tk/p.Rs;
assert(all(isfinite(xT)) && p.alphaI >= 0 && p.Eg >= 0.1 && p.TRS1 >= 0, ...
    'Coeficientes obtenidos incompatibles con el bloque Solar Cell.');

% Diodo lineal por tramos. Valores de modelado, sin identificación física.
bypass = struct('Vf', 0.5, 'Ron', 0.01, 'Goff', 1e-8);
end
