function verificar_singfo()
% Pruebas cortas del circuito, antes de generar las 1200 curvas.
m = preparar_modelo_singfo();
[p, bypass] = parametros_singfo();
E = escenarios_singfo();
assert(isequal(E.id, (1:1200)') && numel(unique(E.grupo)) == 300);
grupos = reshape(E.grupo, 4, []);
assert(all(grupos == grupos(1,:), 'all'));
for campo = ["particion", "Gref", "Tmod"]
    valores = reshape(E.(campo), 4, []);
    assert(all(valores == valores(1,:), 'all'));
end
partes = ["entrenamiento", "validacion", "prueba"];
porClase = [180, 60, 60];
for j = 1:numel(partes)
    parte = E(E.particion == partes(j), :);
    for clase = unique(E.clase)'
        assert(sum(parte.clase == clase) == porClase(j));
    end
    assert(sum(parte.subcadena == 1) == sum(parte.subcadena == 2));
end

base = struct('id', 0, 'Gref', p.Gref, 'G1', p.Gref, 'G2', p.Gref, ...
    'Tmod', p.Tref, 'kRs', 1, 'kRsh', 1, 'Vfin', 25, 'Tbarrido', 1);
caso = ["nominal"; "sombra_1"; "sombra_2"; "aumento_Rs"; "disminucion_Rsh"; ...
    "Tref_menos_1"; "Tref_mas_1"; "G400_T15"; "G400_T55"; ...
    "G1000_T15"; "G1000_T55"];
piloto = repmat(base, numel(caso), 1);
piloto(2).G1 = 350;
piloto(3).G2 = 350;
piloto(4).kRs = 2.5;
piloto(5).kRsh = 0.25;
piloto(6).Tmod = p.Tref - 1;
piloto(7).Tmod = p.Tref + 1;
for j = 8:11
    pilotG = [400 400 1000 1000];
    pilotT = [15 55 15 55];
    piloto(j).G1 = pilotG(j-7);
    piloto(j).G2 = pilotG(j-7);
    piloto(j).Gref = pilotG(j-7);
    piloto(j).Tmod = pilotT(j-7);
end

metricas = zeros(numel(caso),5);
I = zeros(numel(caso),256);
for j = 1:numel(caso)
    piloto(j).id = j;
    [~, ~, v, i, met] = simular_curva_singfo(m, piloto(j), p, bypass);
    I(j,:) = i;
    metricas(j,:) = met;
    if j == 2 || j == 3
        potencia = v.*i;
        picos = potencia(2:end-1) > potencia(1:end-2) & ...
            potencia(2:end-1) > potencia(3:end);
        assert(nnz(picos) == 2, 'Caso de sombra: faltan los dos máximos esperados.');
    end
    fprintf('Piloto %-15s Isc=%.4f A  Voc=%.4f V  Pmp=%.4f W\n', ...
        caso(j), met(1), met(2), met(5));
end

objetivo = [p.Isc p.Voc p.Vmp p.Imp p.Vmp*p.Imp];
tolerancia = [0.002 0.005 0.04 0.015 0.02];
assert(all(abs(metricas(1,:)-objetivo) < tolerancia), ...
    'La simulación nominal quedó fuera de las tolerancias de la etiqueta.');
assert(max(abs(I(2,:)-I(3,:))) < 5e-4, ...
    'Las dos subcadenas deberían responder de forma simétrica a la sombra.');
assert(all(metricas(2:5,5) < metricas(1,5)), ...
    'Se esperaba que los cuatro casos de falla redujeran Pmp.');
assert(abs(metricas(4,2)-metricas(1,2)) < 0.005, ...
    'Un aumento de Rs no debe cambiar apreciablemente Voc.');
assert((I(5,1)-I(5,30)) > 2*(I(1,1)-I(1,30)), ...
    'Una reducción de Rsh debe aumentar la pendiente cerca de Isc.');

% Derivada central aproximada de los resultados del circuito completo.
termicas = (metricas(7,[1,2,5])-metricas(6,[1,2,5]))./ ...
    (2*metricas(1,[1,2,5]));
objetivoTermico = [p.alphaIsc p.betaVoc p.gammaP];
assert(all(abs(termicas-objetivoTermico) < [5e-6 4e-5 1.2e-4]), ...
    'Las pendientes simuladas no reproducen la hipótesis térmica.');
assert(all(metricas(8:11,2) < 24) && ...
    all(metricas([9,11],2) < metricas([8,10],2)) && ...
    all(metricas([8,9],1) < metricas([10,11],1)), ...
    'Los extremos de temperatura e irradiancia no cumplen lo esperado.');

raiz = fileparts(mfilename('fullpath'));
resultado = [table(caso), struct2table(piloto), array2table(metricas, ...
    'VariableNames', {'Isc_A','Voc_V','Vmp_V','Imp_A','Pmp_W'})];
writetable(resultado, fullfile(raiz, 'verificacion_piloto.csv'));
fprintf('Pendientes simuladas [Isc, Voc, Pmp] en %%/C: %.5f %.5f %.5f\n', 100*termicas);
fprintf('VERIFICACION_SINGFO_OK: %d casos y reparto de %d escenarios.\n', ...
    numel(caso), height(E));
end
