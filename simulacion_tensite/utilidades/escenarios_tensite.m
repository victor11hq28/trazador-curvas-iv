function E = escenarios_tensite(dest)
% Prepara la tabla de condiciones para un nuevo lote de 2400 simulaciones.
% Cada grupo tiene cuatro casos con la misma irradiancia de referencia
% y la misma temperatura. Devuelve E y guarda sus condiciones en escenarios.csv.
% El lote anterior de 1200 curvas se conserva en datos, sin modificaciones.

if nargin < 1
    raiz = fileparts(fileparts(mfilename('fullpath')));
    dest = fullfile(raiz, 'datos_2400');
end

% 1. Generar 600 combinaciones de irradiancia y temperatura

rs = RandStream('mt19937ar', 'Seed', 20261112);
N = 600;

g = 400 + 600 * ((randperm(rs, N)' - 1 + rand(rs, N, 1)) / N);  
t = 15 + 40 * ((randperm(rs, N)' - 1 + rand(rs, N, 1)) / N);    

% 2. Repartir los grupos: 360 de entrenamiento, 120 de validación y 120 de prueba

orden = randperm(rs, N);
part = repmat("prueba", N, 1);
part(orden(1:360)) = "entrenamiento";
part(orden(361:480)) = "validacion";

% 3. Elegir la severidad de cada anomalía


ratio = 0.2 + 0.6 * ((randperm(rs, N)' - 1 + rand(rs, N, 1)) / N);
kr = 1.25 + 1.75 * ((randperm(rs, N)' - 1 + rand(rs, N, 1)) / N);
kh = 0.1 + 0.7 * ((randperm(rs, N)' - 1 + rand(rs, N, 1)) / N);

% Preparar 200 casos de sombra para cada una de las tres subcadenas.
% Después se mezcla el orden para repartirlos entre los grupos.
gruposSombra = repmat((1:3)', 200, 1);
gruposSombra = gruposSombra(randperm(rs, N));

% 4. Preparar las cuatro filas de cada grupo

clases = ["saludable", "sombreado_parcial", "aumento_Rs", "disminucion_Rsh"];

id = (1:4*N)';                  
grupo = repelem((1:N)', 4);      
clase = repmat(clases', N, 1);   

% Cada grupo empieza con la misma irradiancia en las tres subcadenas.
% Sus cuatro casos también comparten la misma temperatura.
G1 = repelem(g, 4);
G2 = G1;
G3 = G1;
Tmod = repelem(t, 4);

kRs = ones(4*N, 1);
kRsh = kRs;
factor_sombra = kRs;
subcadena = zeros(4*N, 1);

% 5. Aplicar una anomalía por fila

for j = 1:N
    % k es la segunda fila del grupo j, la de sombreado.
   
    k = (j - 1)*4 + 2;

    subcadena(k) = gruposSombra(j);
    factor_sombra(k) = ratio(j);

    % Reducir la irradiancia de la subcadena elegida para ese grupo.
    if gruposSombra(j) == 1
        G1(k) = g(j) * ratio(j);
    elseif gruposSombra(j) == 2
        G2(k) = g(j) * ratio(j);
    else
        G3(k) = g(j) * ratio(j);
    end

    
    kRs(k + 1) = kr(j);     % Tercera fila: aumento de Rs
    kRsh(k + 2) = kh(j);    % Cuarta fila: disminución de Rsh
end

% 6. Añadir los datos del barrido y devolver la tabla

Vfin = ones(4*N, 1) * 50;    
Tbarrido = ones(4*N, 1);      

% Las cuatro filas de un grupo van a la misma partición.
particion = repelem(part, 4);

E = table(id, grupo, clase, G1, G2, G3, Tmod, kRs, kRsh, ...
    subcadena, factor_sombra, Vfin, Tbarrido, particion);

% Guardar las condiciones conservando su correspondencia con las curvas existentes.
archivo = fullfile(dest, 'curvas.mat');
if isfile(archivo)
    previo = load(archivo, 'escenarios');
    assert(isequal(previo.escenarios, E), ...
        'Los escenarios cambiaron. Usa otra carpeta de salida.');
end
if ~isfolder(dest), mkdir(dest); end
writetable(E, fullfile(dest, 'escenarios.csv'));
end
