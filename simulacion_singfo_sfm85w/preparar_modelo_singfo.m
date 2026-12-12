function m = preparar_modelo_singfo()
% Crea el modelo del Singfo a partir del circuito de barrido existente.
raiz = fileparts(mfilename('fullpath'));
m = 'Singfo_SFM85W';
destino = fullfile(raiz, [m '.slx']);
if isfile(destino)
    load_system(destino);
    return
end

% La copia de trabajo tiene el nombre del nuevo modelo desde su apertura.
origen = fullfile(fileparts(raiz), 'simulacion_tensite', 'Tensite_EM200PH.slx');
carpetaTemporal = tempname(raiz);
mkdir(carpetaTemporal);
copia = fullfile(carpetaTemporal, [m '.slx']);
limpiar = onCleanup(@() limpiar_copia(m, copia, carpetaTemporal));
copyfile(origen, copia);
load_system(copia);

% Quitar la tercera subcadena y unir el extremo negativo de la segunda
% tanto a su bypass como al retorno común del circuito de medición.
for bloque = ["G3", "EntradaG3", "Celda3", "Bypass3"]
    delete_block(m + "/" + bloque);
end
% Al quitar la tercera subcadena queda un cable entre estos dos
% terminales. Quitar ese cable antes de ramificarlos al retorno común.
puertos = get_param([m '/Celda2'], 'PortHandles');
linea = get_param(puertos.RConn(1), 'Line');
if linea ~= -1
    padre = get_param(linea, 'LineParent');
    while padre ~= -1
        linea = padre;
        padre = get_param(linea, 'LineParent');
    end
    delete_line(linea);
end
simscape.addConnection([m '/Referencia'], 'V', [m '/Celda2'], 'n');
simscape.addConnection([m '/Referencia'], 'V', [m '/Bypass2'], 'p');

[p, bypass] = parametros_singfo();
for j = 1:2
    bloque = sprintf('%s/Celda%d', m, j);
    set_param(bloque, 'N_series', sprintf('p.Nsub(%d)', j), ...
        'Ir0', 'p.Gref', 'Tmeas', 'p.Tref', ...
        'AttributesFormatString', sprintf('Subcadena %d\n%d celdas', j, p.Nsub(j)));
end

w = get_param(m, 'ModelWorkspace');
clear(w);
assignin(w, 'p', p);
assignin(w, 'bypass', bypass);
assignin(w, 'G', [p.Gref p.Gref]);
assignin(w, 'Tmod', p.Tref);
assignin(w, 'kRs', 1);
assignin(w, 'kRsh', 1);
assignin(w, 'Vfin', 25);
assignin(w, 'Tbarrido', 1);
set_param(m, 'StopTime', 'Tbarrido', 'Description', ...
    ['Singfo SFM85W: dos subcadenas de 18 celdas con bypass. ' ...
    'Topologia y comportamiento termico hipoteticos. Barrido I-V simulado.']);
save_system(m, destino);
clear limpiar
load_system(destino);
end

function limpiar_copia(m, copia, carpeta)
if bdIsLoaded(m), close_system(m, 0); end
if isfile(copia), delete(copia); end
if isfolder(carpeta), rmdir(carpeta); end
end
