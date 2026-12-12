function generar_dataset_tensite(E, parametros, diodos, dest)
% Sin argumentos prepara 2400 curvas nuevas en datos_2400.
% Las 1200 curvas anteriores permanecen en datos; no se reutilizan en este lote.

raiz = fileparts(fileparts(mfilename('fullpath')));
addpath(raiz, fullfile(raiz, 'utilidades'));
m = 'Tensite_EM200PH';
load_system(fullfile(raiz, [m '.slx']));

w = get_param(m, 'ModelWorkspace');
if nargin < 4, dest = fullfile(raiz, 'datos_2400'); end
if nargin < 1, E = escenarios_tensite(dest); end
if nargin < 2, parametros = {evalin(w, 'p')}; end
if nargin < 3, diodos = {evalin(w, 'bypass')}; end
N = height(E);
nPuntos = 256;

% Robustez entrega sus escenarios y parámetros al mismo generador.
robustez = ismember('variante', E.Properties.VariableNames);
if robustez
    variantes = unique(string(E.variante), 'stable');
    [~, variantePorFila] = ismember(string(E.variante), variantes);
    nombreArchivo = 'simulaciones_parametros.mat';
    assert(numel(parametros) == numel(variantes) && ...
        numel(diodos) == numel(variantes), 'Faltan parametros de las variantes');
else
    variantePorFila = ones(N, 1);
    nombreArchivo = 'curvas.mat';
    assert(numel(parametros) == 1 && numel(diodos) == 1, ...
        'El lote normal utiliza una configuracion base');
end
if ~isfolder(dest), mkdir(dest); end
archivo = fullfile(dest, nombreArchivo);

fid = fopen(fullfile(raiz, [m '.slx']), 'r');
modelo_slx = fread(fid, Inf, '*uint8');
fclose(fid);

% Retomar un lote existente o crear el archivo de resultados.
if isfile(archivo)
    previo = load(archivo, 'escenarios', 'modelo_slx', 'metadata');
    assert(isequal(previo.escenarios, E) && ...
        isequal(previo.modelo_slx, modelo_slx), ...
        'El modelo o los escenarios cambiaron. Usa otra carpeta de salida.');
    if robustez
        coinciden = isequal(previo.metadata.parametros, parametros) && ...
            isequal(previo.metadata.diodos, diodos);
    else
        coinciden = isequal(previo.metadata.p, parametros{1}) && ...
            isequal(previo.metadata.bypass, diodos{1});
    end
    assert(coinciden, 'Los parametros cambiaron. Usa otra carpeta de salida.');

    if strcmp(previo.metadata.estado, 'completado')
        fprintf('El dataset ya esta completo.\n');
        return;
    end
else
    escenarios = E;
    completadas = false(N, 1);
    V = zeros(N, nPuntos);
    I = V;
    metricas = zeros(N, 5);

    metadata = struct('estado', 'en_proceso', ...
        'fecha_inicio', char(datetime('now')), ...
        'matlab', version);
    if robustez
        metadata.semilla = 20261103;
        metadata.parametros = parametros;
        metadata.diodos = diodos;
        metadata.limites = '20 grupos nuevos, 80 casos por variante; exploratorio; no tolerancias reales';
        save(archivo, 'escenarios', 'completadas', 'V', 'I', ...
            'metricas', 'metadata', 'modelo_slx', '-v7.3');
    else
        brutas = cell(N, 1);
        generacion = cell(N, 1);
        P = V;
        metadata.semilla = 20261112;
        metadata.p = parametros{1};
        metadata.bypass = diodos{1};
        save(archivo, 'escenarios', 'completadas', 'brutas', 'generacion', ...
            'V', 'I', 'P', 'metricas', 'metadata', 'modelo_slx', '-v7.3');
    end
end

a = matfile(archivo, 'Writable', true);
completadas = a.completadas;

for k = find(~completadas)'
    e = E(k,:);
    s = Simulink.SimulationInput(m);

    % Aplicar las condiciones del escenario k.
    variante = variantePorFila(k);
    condiciones = struct('G', [e.G1 e.G2 e.G3], 'Tmod', e.Tmod, ...
        'kRs', e.kRs, 'kRsh', e.kRsh, 'Vfin', 50, 'Tbarrido', 1, ...
        'p', parametros{variante}, 'bypass', diodos{variante});
    if ~robustez
        condiciones.Vfin = e.Vfin;
        condiciones.Tbarrido = e.Tbarrido;
    end

    for nombre = fieldnames(condiciones)'
        s = s.setVariable(nombre{1}, condiciones.(nombre{1}), 'Workspace', m);
    end

    % Simular y reunir las señales del barrido.
    out = sim(s);
    t = out.datosV.Time(:);
    v = out.datosV.Data(:);
    i = out.datosI.Data(:);
    pot = out.datosP.Data(:);

    assert(isequal(t, out.datosI.Time(:), out.datosP.Time(:)), ...
        'Tiempos de sensores diferentes');
    assert(all(isfinite([t; v; i; pot])), 'Datos no finitos');
    assert(max(abs(pot-v.*i)) < 1e-5, 'P no coincide con V*I');
    assert(abs(v(1)) < 1e-7 && all(diff(v) >= -1e-8), ...
        'Barrido debe comenzar en V=0 y ser creciente');

    raw = table(t, v, i, pot, ...
        'VariableNames', {'tiempo_s','tension_V','corriente_A','potencia_W'});

    % Interpolar el cruce I=0 para encontrar Voc.
    q = find(i <= 0, 1);
    assert(~isempty(q) && q > 1, 'El barrido no alcanza Voc');

    f = i(q-1)/(i(q-1)-i(q));
    voc = v(q-1) + f*(v(q)-v(q-1));
    tc = t(q-1) + f*(t(q)-t(q-1));

    gen = raw(1:q-1,:);
    gen.interpolado = false(height(gen), 1);
    gen(end+1,:) = {tc, voc, 0, 0, i(q) ~= 0};

    % Extraer las características de la curva hasta Voc.
    [pm, indice] = max(gen.potencia_W);
    met = struct('Isc_A', i(1), 'Voc_V', voc, 'Pmp_W', pm, ...
        'Vmp_V', gen.tension_V(indice), ...
        'Imp_A', gen.corriente_A(indice), ...
        'Voc_interpolado', i(q) ~= 0);

    % Remuestrear a 256 puntos y guardar el escenario.
    [voltajes, indices] = unique(gen.tension_V);
    v = linspace(0, met.Voc_V, nPuntos);
    i = interp1(voltajes, gen.corriente_A(indices), v);
    assert(all(isfinite(i)) && min(i) >= 0 && i(end) == 0, ...
        'Curva remuestreada invalida');

    if ~robustez
        a.brutas(k, 1) = {table2array(raw)};
        a.generacion(k, 1) = {table2array(gen)};
        a.P(k, :) = v .* i;
    end
    a.V(k, :) = v;
    a.I(k, :) = i;
    a.metricas(k, :) = [met.Isc_A met.Voc_V met.Vmp_V met.Imp_A met.Pmp_W];

    a.completadas(k, 1) = true;
    completadas(k) = true;
    fprintf('Curvas guardadas: %d de %d\n', sum(completadas), N);
end

% Mantener los archivos que utiliza Python para cada lote.
if robustez
    writetable(E, fullfile(dest, 'escenarios_parametros.csv'));
else
    V = a.V;
    I = a.I;
    P = a.P;
    id = repelem(E.id, nPuntos);
    id = id(:);
    punto = repmat((1:nPuntos)', N, 1);
    curvas = table(id, punto, reshape(V', [], 1), ...
        reshape(I', [], 1), reshape(P', [], 1), ...
        'VariableNames', {'id','punto','tension_V','corriente_A','potencia_W'});
    writetable(curvas, fullfile(dest, 'curvas_256_puntos.csv'));
end

metadata = a.metadata;
metadata.estado = 'completado';
metadata.fecha_fin = char(datetime('now'));
metadata.curvas = N;
if ~robustez
    metadata.entrenamiento = sum(E.particion == "entrenamiento");
    metadata.validacion = sum(E.particion == "validacion");
    metadata.prueba = sum(E.particion == "prueba");
end
a.metadata = metadata;

fprintf('Dataset guardado en: %s\n', dest);
close_system(m, 0);
end
