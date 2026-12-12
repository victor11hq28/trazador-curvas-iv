function generar_dataset_singfo()
% Genera o retoma el lote. Los escenarios y las curvas comparten el mismo id.
raiz = fileparts(mfilename('fullpath'));
dest = fullfile(raiz, 'datos_1200');
if ~isfolder(dest), mkdir(dest); end

% El sistema libera el bloqueo si termina MATLAB, incluso ante un error.
acceso = java.io.RandomAccessFile(fullfile(dest, 'generacion.lock'), 'rw');
limpiar = onCleanup(@() acceso.close());
canal = acceso.getChannel();
bloqueo = canal.tryLock();
assert(~isempty(bloqueo), 'Ya hay otro proceso generando este lote.');

m = preparar_modelo_singfo();
[p, bypass, configuracion] = parametros_singfo();
E = escenarios_singfo();
N = height(E);
nPuntos = configuracion.alcance_inicial.puntos_exportacion_base;
assert(N == configuracion.alcance_inicial.curvas && nPuntos == 256);
archivo = fullfile(dest, 'curvas.mat');
progreso = fullfile(dest, 'progreso.txt');

rutaModelo = fullfile(raiz, [m '.slx']);
fid = fopen(rutaModelo, 'rb');
assert(fid >= 0, 'No se pudo leer el modelo Singfo.');
cierreModelo = onCleanup(@() fclose(fid));
modelo_slx = fread(fid, Inf, '*uint8');
clear cierreModelo

% Guardar el código que define escenarios, parámetros y remuestreo.
fuentes = struct('parametros', fileread(fullfile(raiz, 'parametros_singfo.m')), ...
    'escenarios', fileread(fullfile(raiz, 'escenarios_singfo.m')), ...
    'procesamiento', fileread(fullfile(raiz, 'simular_curva_singfo.m')));
if isfile(archivo)
    previo = load(archivo, 'escenarios', 'modelo_slx', 'metadata');
    assert(isequal(previo.escenarios, E) && ...
        isequal(previo.modelo_slx, modelo_slx) && ...
        isequal(previo.metadata.p, p) && isequal(previo.metadata.bypass, bypass) && ...
        isequal(previo.metadata.fuentes, fuentes) && ...
        isequaln(previo.metadata.configuracion, configuracion), ...
        'Cambió el modelo, la configuración o el código del lote guardado.');
else
    escenarios = E;
    completadas = false(N, 1);
    brutas = cell(N, 1);
    generacion = cell(N, 1);
    V = zeros(N, nPuntos);
    I = V;
    P = V;
    metricas = zeros(N, 5);
    metadata = struct('estado', 'en_proceso', ...
        'fecha_inicio', char(datetime('now')), 'matlab', version, ...
        'p', p, 'bypass', bypass, 'configuracion', configuracion, ...
        'fuentes', fuentes, 'semilla', 20261129, ...
        'entrenamiento', sum(E.particion == "entrenamiento"), ...
        'validacion', sum(E.particion == "validacion"), ...
        'prueba', sum(E.particion == "prueba"));
    temporal = fullfile(dest, 'inicializando.mat');
    save(temporal, 'escenarios', 'completadas', 'brutas', 'generacion', ...
        'V', 'I', 'P', 'metricas', 'metadata', 'modelo_slx', '-v7.3');
    movefile(temporal, archivo, 'f');
end

a = matfile(archivo, 'Writable', true);
completadas = a.completadas;
escribir_csv(E, fullfile(dest, 'escenarios.csv'));
registrar(progreso, sprintf('Curvas guardadas: %d de %d', nnz(completadas), N));

for k = find(~completadas)'
    [raw, gen, v, i, met] = simular_curva_singfo(m, E(k,:), p, bypass);
    a.brutas(k,1) = {raw};
    a.generacion(k,1) = {gen};
    a.V(k,:) = v;
    a.I(k,:) = i;
    a.P(k,:) = v.*i;
    a.metricas(k,:) = met;

    % Marcar la fila solo después de guardar todas sus señales.
    a.completadas(k,1) = true;
    completadas(k) = true;
    cuenta = nnz(completadas);
    if cuenta <= 4 || mod(cuenta,10) == 0 || cuenta == N
        registrar(progreso, sprintf('Curvas guardadas: %d de %d', cuenta, N));
    end
end

% Verificación de integridad y exportación para la siguiente tanda.
assert(all(a.completadas));
V = a.V;
I = a.I;
P = a.P;
metricas = a.metricas;
assert(all(isfinite([V I P metricas]), 'all') && ...
    all(V(:,1) == 0 & V(:,end) > 0 & I(:,end) == 0) && ...
    all(diff(V,1,2) > 0, 'all') && all(I >= 0, 'all') && ...
    all(abs(P - V.*I) < 1e-8, 'all'));
id = repelem(E.id, nPuntos);
punto = repmat((1:nPuntos)',N,1);
curvas = table(id(:), punto, reshape(V',[],1), ...
    reshape(I',[],1), reshape(P',[],1), ...
    'VariableNames', {'id','punto','tension_V','corriente_A','potencia_W'});
escribir_csv(curvas, fullfile(dest, 'curvas_256_puntos.csv'));
resumen = array2table(metricas, ...
    'VariableNames', {'Isc_A','Voc_V','Vmp_V','Imp_A','Pmp_W'});
escribir_csv([E(:,{'id','grupo','clase','particion'}), resumen], ...
    fullfile(dest, 'metricas.csv'));

metadata = a.metadata;
metadata.estado = 'completado';
metadata.fecha_fin = char(datetime('now'));
metadata.curvas = N;
a.metadata = metadata;
registrar(progreso, sprintf('COMPLETADO: %d curvas y CSV exportados.', N));
end

function escribir_csv(datos, ruta)
temporal = [ruta '.tmp.csv'];
writetable(datos, temporal);
movefile(temporal, ruta, 'f');
end

function registrar(ruta, mensaje)
fid = fopen(ruta, 'a', 'n', 'UTF-8');
assert(fid >= 0, 'No se pudo escribir el registro de progreso.');
cierre = onCleanup(@() fclose(fid));
fprintf(fid, '%s  %s\n', char(datetime('now','Format','uuuu-MM-dd HH:mm:ss')), mensaje);
fprintf('%s\n', mensaje);
end
