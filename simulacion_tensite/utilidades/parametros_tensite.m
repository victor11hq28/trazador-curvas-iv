function p = parametros_tensite(n)
% n es el factor de idealidad supuesto. Si se omite, se utiliza n = 1.
if nargin<1,n=1;end
validateattributes(n,{'numeric'},{'scalar','finite','>=',1,'<=',2});

% Datos de referencia del panel. Los coeficientes térmicos se convierten de % a fracción.
p=struct('Ns',72,'Voc',45.40,'Isc',5.81,'Vmp',36.70,'Imp',5.45,...
    'Pnom',200,'Tref',25,'Gref',1000,'alphaI',0.08558/100,...
    'betaVoc',-0.29506/100,'gammaP',-0.38001/100,'n',n);

% Configurar las tolerancias y el máximo de iteraciones del ajuste.
opts=optimset('Display','off','TolX',1e-11,'TolFun',1e-12,'MaxIter',5000,'MaxFunEvals',20000);

% Buscar Iph, Is, Rs y Rsh minimizando los errores respecto a la ficha.
% El vector inicial es una estimación. exp(z) mantiene positivos los parámetros.
[z,err,flag]=fminsearch(@(z) sum(residuos(exp(z),p).^2),log([5.82 1e-10 .6 1000]),opts);
x=exp(z);

% Aceptar el ajuste si convergió y su error es suficientemente pequeño.
assert(flag>0 && all(isfinite(x)) && err<1e-10,...
    'No hay ajuste positivo convergente para n=%g. No se aplicaron parametros alternativos.',n);

% Guardar los parámetros calculados y las resistencias equivalentes por celda.
p.Iph=x(1);p.Is=x(2);p.Rs=x(3);p.Rsh=x(4);
p.Rs_cell=p.Rs/p.Ns;p.Rsh_cell=p.Rsh/p.Ns;

% Registrar el error final y el método empleado.
p.fitResidual=err;p.metodo='Un diodo; n fijado; Isc, Voc, MPP y dP/dV=0';

% Convertir la temperatura a kelvin y calcular la escala térmica del módulo.
Tk=p.Tref+273.15;kev=1.380649e-23/1.602176634e-19;a=p.n*p.Ns*kev*Tk;

% Calcular términos auxiliares en circuito abierto.
ex=exp(p.Voc/a);d=p.Is*ex/a+1/p.Rsh;

% Ajustar Eg para reproducir localmente el coeficiente térmico de Voc.
% TXIS se fija en 3. Eg es un parámetro efectivo del ajuste.
L=(p.Iph*p.alphaI+p.Is*ex*p.Voc/(a*Tk)-p.betaVoc*p.Voc*d)/(p.Is*(ex-1));
p.TXIS=3;p.Eg=(L-p.TXIS/(p.n*Tk))*p.n*kev*Tk^2;

% Calcular términos auxiliares en el punto de máxima potencia.
u=p.Vmp+p.Imp*p.Rs;ex=exp(u/a);d=p.Is*ex/a+1/p.Rsh;
A=p.Iph*p.alphaI-p.Is*L*(ex-1)+p.Is*ex*u/(a*Tk);

% Ajustar cómo varía Rs con la temperatura para reproducir gammaP en Tref.
p.TRS1=(A-p.gammaP*p.Imp*(1+p.Rs*d))/(d*p.Imp)*Tk/p.Rs;
assert(p.Eg>=.1 && p.TRS1>=0 && all(isfinite([p.Eg p.TRS1])), 'Ajuste termico inadmisible');
end

function r=residuos(x,p)
% Evaluar cuánto se alejan los parámetros propuestos de los puntos de referencia.

% Calcular la escala térmica y extraer los cuatro parámetros candidatos.
a=p.n*p.Ns*1.380649e-23*(p.Tref+273.15)/1.602176634e-19;
ph=x(1);io=x(2);rs=x(3);rp=x(4);

% Ecuación del modelo de un diodo. F debe valer cero en cada punto de la curva.
F=@(v,i)ph-io*expm1((v+i*rs)/a)-(v+i*rs)/rp-i;

% Término auxiliar para calcular la pendiente de la curva en el MPP.
d=io/a*exp((p.Vmp+p.Imp*rs)/a)+1/rp;

% Errores en Isc, Voc, MPP y en la condición de máxima potencia dP/dV = 0.
r=[F(0,p.Isc),F(p.Voc,0),F(p.Vmp,p.Imp),p.Imp-p.Vmp*d/(1+rs*d)];

% Penalizar los candidatos que produzcan resultados numéricos no finitos.
if any(~isfinite(r)),r=ones(1,4)*1e100;end
end