function E = escenarios_singfo()
% 300 grupos ambientales, con los cuatro estados presentes en cada grupo.
semilla = 20261129;
rs = RandStream('mt19937ar', 'Seed', semilla);
N = 300;
g = estratificar(rs, N, 400, 1000);
t = estratificar(rs, N, 15, 55);
sombra = estratificar(rs, N, 0.2, 0.8);
factorRs = estratificar(rs, N, 1.25, 3);
factorRsh = estratificar(rs, N, 0.1, 0.8);

orden = randperm(rs, N);
part = repmat("prueba", N, 1);
part(orden(1:180)) = "entrenamiento";
part(orden(181:240)) = "validacion";

% Repartir los casos de sombra entre los dos grupos de celdas, por partición.
ubicacion = zeros(N, 1);
for nombre = ["entrenamiento", "validacion", "prueba"]
    filas = find(part == nombre);
    filas = filas(randperm(rs, numel(filas)));
    ubicacion(filas) = repmat([1; 2], numel(filas)/2, 1);
end

id = (1:4*N)';
grupo = repelem((1:N)', 4);
clase = repmat(["saludable"; "sombreado_parcial"; "aumento_Rs"; ...
    "disminucion_Rsh"], N, 1);
Gref = repelem(g, 4);
G1 = Gref;
G2 = Gref;
Tmod = repelem(t, 4);
kRs = ones(4*N, 1);
kRsh = kRs;
factor_sombra = kRs;
subcadena = zeros(4*N, 1);

filasSombra = (2:4:4*N)';
subcadena(filasSombra) = ubicacion;
factor_sombra(filasSombra) = sombra;
G1(filasSombra(ubicacion == 1)) = g(ubicacion == 1).*sombra(ubicacion == 1);
G2(filasSombra(ubicacion == 2)) = g(ubicacion == 2).*sombra(ubicacion == 2);
kRs(3:4:end) = factorRs;
kRsh(4:4:end) = factorRsh;

% 25 V tiene margen sobre Voc en las condiciones frías del lote.
% La comprobación del cruce I=0 se aplica también a cada curva generada.
Vfin = repmat(25, 4*N, 1);
Tbarrido = ones(4*N, 1);
particion = repelem(part, 4);
E = table(id, grupo, clase, Gref, G1, G2, Tmod, kRs, kRsh, ...
    subcadena, factor_sombra, Vfin, Tbarrido, particion);
end

function valores = estratificar(rs, N, minimo, maximo)
valores = minimo + (maximo - minimo)* ...
    (randperm(rs, N)' - 1 + rand(rs, N, 1))/N;
end
