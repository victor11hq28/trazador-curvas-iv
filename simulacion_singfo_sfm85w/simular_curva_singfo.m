function [raw, gen, v, i, met] = simular_curva_singfo(m, e, p, bypass)
% Ejecuta un escenario y conserva el barrido original y el tramo 0-Voc.
s = Simulink.SimulationInput(m);
condiciones = struct('G', [e.G1 e.G2], 'Tmod', e.Tmod, ...
    'kRs', e.kRs, 'kRsh', e.kRsh, 'Vfin', e.Vfin, ...
    'Tbarrido', e.Tbarrido, 'p', p, 'bypass', bypass);
for nombre = fieldnames(condiciones)'
    s = s.setVariable(nombre{1}, condiciones.(nombre{1}), 'Workspace', m);
end

out = sim(s);
t0 = out.datosV.Time(:);
v0 = out.datosV.Data(:);
i0 = out.datosI.Data(:);
pot = out.datosP.Data(:);
assert(isequal(t0, out.datosI.Time(:), out.datosP.Time(:)), ...
    'Escenario %d: tiempos de sensores diferentes.', e.id);
assert(all(isfinite([t0; v0; i0; pot])) && max(abs(pot-v0.*i0)) < 1e-5, ...
    'Escenario %d: señales no finitas o potencia inconsistente.', e.id);
assert(abs(v0(1)) < 1e-7 && all(diff(v0) >= -1e-8), ...
    'Escenario %d: el barrido no empieza en 0 V o retrocede.', e.id);
raw = [t0 v0 i0 pot];

q = find(i0 <= 0, 1);
assert(~isempty(q) && q > 1, 'Escenario %d: el barrido no alcanza Voc.', e.id);
f = i0(q-1)/(i0(q-1)-i0(q));
voc = v0(q-1) + f*(v0(q)-v0(q-1));
tc = t0(q-1) + f*(t0(q)-t0(q-1));
gen = [raw(1:q-1,:) zeros(q-1,1); tc voc 0 0 double(i0(q) ~= 0)];
[voltajes, indices] = unique(gen(:,2));
voltajes(1) = 0;  % Referencia a 0 V: se tolera redondeo del sensor inicial.
v = linspace(0, voc, 256);
i = interp1(voltajes, gen(indices,3), v);
assert(all(isfinite(i)) && min(i) >= 0 && i(end) == 0 && ...
    all(diff(i) < 1e-5), 'Escenario %d: curva inválida.', e.id);

[pm, indice] = max(gen(:,4));
met = [i0(1) voc gen(indice,2) gen(indice,3) pm];
assert(pm > 0 && indice > 1 && indice < size(gen,1), ...
    'Escenario %d: MPP fuera del tramo de generación.', e.id);
end
