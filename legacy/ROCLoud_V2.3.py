"""
ALGORITMO ROCLOUD Version 2.3
Elaborado por: Adolfo Perez-Estrada, Christian Dominguez-Sarmiento, Felix Nieto
Fecha de modificación: 2 de marzo de 2022

Programa para tener selección con filtros de los cumulos
 Suponer la presencia de la zona de convergencia inter tropical
 (Latitud menor a 15° N). Si tenemos cumulos en esa región que se corten,
 poniendo la siguientes condicionantes:
    - Si la posición del CT se encuentra dentro de esta franja,
        los cúmulos qué sobrepasen los límites del radio de W06,
        se cortan hasta la extensión de este radio asumiendo
        qué pertenecen a la ITCZ.
    - Si la posición del CT se encuentra por encima de los 15°N y
        su circulación sigue abarcando la franja del ITCZ, se cortaran
        los cúmulos qué se encuentren en dicha franja, respetando el límite
         máximo del radio de W06.

La segunda versión presenta mejoras a su antecesora al poder leer
todos los CTs de las cuencas seleccionadas
 - Guarda los resultados en formato de texto separada por tabulaciones (.dat)
 - Calculo de distancias en kilometros
 - Mejoras en los filtros antes expuestos
 - Contornos con mejor definición

Esta tercera versión presenta una serie de mejoras que se resumen en los
siguentes puntos:
 -  Mejor organización de los programas creados para ejecución
 -  Filtro de area de los poligonos calculados para descartar aquellos que
    no contribuyen realmente a areas de precipitación importante, resumidos en
    800km^2 de area
 -  Adición de los parametros de forma para estudios: Asimetria (A),
    Dispersion (D) y Solidez (S)
 -  Cambio de formato de salida, excluyendo valores que se encuentran en la base
    de datos de Perez-Alarcon et al. 2021

 ______________________________________________________________________________
| Estimado interesado en este codigo:                                          |
|       Cuando escribí este codigo, solo dios, felix y yo sabiamos como        |
|       funcionaba esto!                                                       |
|       Estoy seguro que ahora solo Dios sabe como funciona!                   |
|                                                                              |
|       No obstante, si persiste tu idea en tratar de optimizar esta rutina    |
|       y falla (lo cuál es lo más probable), por favor incrementa este        |
|       contador para advertir a la proxima persona:                           |
|                                                                              |
| Total de intentos de optimizarlo: 3                                          |
|______________________________________________________________________________|

"""
#..............................................................................#
#                          LIBRERIAS NECESARIAS                                #
#..............................................................................#
import pandas as pd
import netCDF4 as nc
import numpy as np
import cv2
import os
import errno
import geopandas as gpd
import time
from pyproj import Geod
from shapely.geometry import shape, Polygon, Point, MultiPoint, box

#..............................................................................#
#            DEFINICIÓN DE PROGRAMAS NECESARIOS PARA EL ALGORITMO              #
#..............................................................................#
# 1. Programas esenciales fuera de codigo
def crear_carp(direccion):
    try:
        os.mkdir(direccion)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise

# 2. Rutina para leer datos de entrada de HURDAT2 y Perez-Alarcon et al 2021
def data_lec(direccion,datos):
    names = ['date', 'time', 'lat', 'lon', 'MWS', 'CPSL',
             'ERMWS', 'R34', 'R50', 'R64', 'R100', 'TCOR']
    df1 = pd.read_csv(direccion+'/'+datos, sep=",",
                      skip_blank_lines=True, header = None, names = names)
    fecha = pd.to_datetime(df1['date'],
                            format='%Y%m%d').apply(
                            lambda x: pd.Series([x.year,x.month,x.day],
                            index = ['yy', 'mm', 'dd']))
    dd = fecha['dd']
    mm = fecha['mm']
    yy = fecha['yy']
    hh = (df1['time']/100).astype(int)
    lat = cambiar_sufijos(df1,'lat')
    lon = cambiar_sufijos(df1,'lon')
    R34 = df1['R34']
    ROUT = df1['TCOR']
    d = {'dd':dd,'mm':mm,'yy':yy,'hh':hh,'lat':lat,'lon':lon,'R34':R34,'R':ROUT}
    data = pd.DataFrame(data=d)
    return data
def cambiar_sufijos(df,col):
    lon1 = df[col].to_numpy()
    for i in range(len(lon1)):
        if lon1[i][-1] == 'W':
            lon1[i]  = lon1[i].replace("W","")
            lon1[i] = float(lon1[i]) * -1
        else:
            lon1[i]  = lon1[i].replace("E","").replace("N","")
            lon1[i] = float(lon1[i])
    return lon1

# 3. Rutina para calcular los poligonos para datos de entrada de imagenes IR
def cal_pol(data):
    """
    Función para calcular los poligonos de las imagenes IR de cada ciclón
    tropical, requiere la información de entrada de Perez-Alarcon et al. 2021.
    Retorna la información de los polygonos que tienen una tempertarura
    de brillo mayor a -40°C de umbral.

    Dichos poligonos tienen una mejora en la selección de poligonos con area
    mayor a 10 pixeles, considerando que cada pixel tiene una resolución
    de 4km x 4km, por lo que debe ser mayor a 160 km2
    """
    data_base = gpd.GeoDataFrame(columns = ['geometry', 'ID'],
                                 crs = 'epsg:4326')
    for i in range(len(data)):
        result = process_imagen(data,i,-40)
        data_base = pd.concat([data_base, result],
                              axis=0).reset_index(drop=True)
    data_base['area'] = data_base['geometry'].apply(areapoly)
    polygons = data_base.loc[data_base['area']>= 800].reset_index(drop= True)
    return polygons
## 3.1 Rutina para procesar la Imagen
def process_imagen(data,i,umbral):
    """ Función para el procesamiento final de las imagenes, con información
    de la data y un valor iterativo 'i'. Las respuestas finales
    se guardan en GeoDataBase."""
    imapru = correc(lec_imag(data,i))
    seg40 = bina(imapru,umbral)
    ctpos = [data['lon'][i],data['lat'][i]]
    ar = circulo(ctpos,data['R'][i]/111.1)
    polyar = Polygon(list(zip(ar[0],ar[1])))
    con40 = contornos(seg40)
    selcon = filtcloud(con40,polyar)
    if selcon.empty:
        selcon['geometry'] = None
        selcon['ID']= (np.ones(selcon.shape[0])*i).astype(int)
        return selcon
    else:
        result = rectificacion(selcon,ctpos,data['R'][i]/111.1)
        result['ID']= (np.ones(result.shape[0])*i).astype(int)
        result = gdf_explode(result)
        indx = result['geometry'].apply(lambda nube: nube.intersects(polyar))
        return result[indx]
def lec_imag(data,i):
    """ Función para la lectura de la imagen infrarroja llamandola desde los documentos"""
    NAME = str(data['yy'][i]).zfill(2)+str(data['mm'][i]).zfill(2)+ str(data['dd'][i]).zfill(2)+str(data['hh'][i]).zfill(2)
    filename='D:/IR/merg_'+NAME+'_4km-pixel.nc4.nc4'
    # Archivo con la imagen IR de acuerdo a cada posición del CT
    ss = nc.Dataset(filename)
    Tb = ss.variables['Tb'][0,:,:] - 273.15 #CALCULO DE LAS TEMPERATURAS EN GRADOS CELCIUS
    imagen = np.array(Tb)
    return imagen
def correc(pic1):
    """Corrección de la imagen en lugares donde no se tiene información"""
    correc = np.min(pic1[np.where(pic1!=np.min(pic1))])
    ind = np.where(pic1== np.min(pic1))
    pic1[ind] = correc-1
    return pic1
def bina(imagen,umbral):
    """ Función para binarizar la imagen en función de un umbral determinado"""
    minimo = np.min(imagen)
    indx = np.where(imagen>umbral)
    imagen[indx] = 0
    ind = np.where(imagen == minimo)
    imagen[ind] = 0
    indi = np.where(imagen != 0)
    imagen[indi] = 255
    return imagen
def circulo(c,r):
    """Función para construir un circulo. Los argumentos para la función son:
    C = centro de la circunferencia
    r = medida de la circunferencia
    Ambas medidas deben estar en posición en grados"""
    ang = np.arange(0,np.pi*2,0.01)
    x = r*np.cos(ang)+c[0]
    y = r*np.sin(ang)+c[1]
    return (x,y)
def contornos(seg):
    """Función para obtener los contornos de una imagen. Los parametros
    de entrada solo requieren un arreglo matricial para una figura"""
    (contornos,_) = cv2.findContours(np.uint8(seg),
                                    cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    long = []
    for ii in contornos:
        long.append(len(ii))
    long= np.array(long)
    indx = np.where(long>10)
    contorN = []
    for ij in indx[0]:
        contorN.append(contornos[ij])
    #ARREGLO MATRICIAL DE LOS CONTONRNOS
    nubM = []
    for k in range(len(contorN)):

        N = len(contorN[k])
        L = np.zeros((N,2 ))
        for ik in range(N):
            L[ik,:]= contorN[k][ik][0]
        nubM.append(L)
    if len(nubM) == 1:
        return nubM
    else:
        return np.array(nubM,dtype=object)
def filtcloud(nubes,polyar):
    """ Función para seleccionar las nubes que intersectan el area del ROUT
    calculado con el perfil de viento de W06 en Perez-Alarcon et al (2021)
    Los parametros de entrada son las nubes y el poligono del area del ROUT"""
    if len(nubes) == 1:
        selcon = pd.DataFrame([nubes], columns=['geometry'],dtype=object)
    else:
        selcon = pd.DataFrame(nubes, columns=['geometry'],dtype=object)

    selcon['geometry'] = selcon['geometry'].apply(convcoor).apply(Polygon)
    selcon = gpd.GeoDataFrame(selcon,geometry='geometry',crs='EPSG:4326')
    indx = selcon['geometry'].apply(lambda nube: nube.intersects(polyar))
    return selcon[indx]
def convcoor(nube,dlat= 0.036388397, dlon = 0.036392212):
    """ Función para determinar las coordenadas geograficas de los contornos
    calculados en el programa [contornos]. Los parametros de entrada son:
    nube = la cual representa cada segmento de contornos
    dlat, dlon = son medidas para redefinir los saltos de malla"""
    lonc1 = np.round(np.transpose(((dlon*nube[:,0])-130)),2)
    latc1 = np.round((dlat*nube[:,1]),2)
    coordenadas = list(zip(lonc1,latc1))
    return coordenadas
def rectificacion(selcon,ctpos,r):
    """ Función que aplica un filtro en forma de castillo para poder quitar interacciones
    de los cumulos con la ZCIT (considerada por debajo de los 15°N). Los parametros de
    entrada representan los siguientes datos:
    selcon = contornos seleccionados
    ctpos = posicion del centro de la tormenta tomada de HURDAT
    r = es el radio ROUT en grados

    El resultado de la función representa la selección filtrada si el area del ROUT está
    interactuando con el area designada del ZCIT o deja los contornos intactos si no existe
    interacción teorica con el ZCIT"""
    ar = circulo(ctpos,r)
    polyar = Polygon(list(zip(ar[0],ar[1])))
    rec_inf = Polygon([(-130,0),(-130,15),(-10,15),(-10,0)]) #itcz
    a = rec_inf.intersects(polyar)
    pol_cast = Polygon([(-130,0),(-130,15),(ctpos[0]-r,15),(ctpos[0]-r,ctpos[1]-r),
                        (ctpos[0]+r,ctpos[1]-r),(ctpos[0]+r,15),(-10,15),(-10,0)])
    pol_cast = gpd.GeoDataFrame(index=[0], crs='EPSG:4326', geometry=[pol_cast])
    if a == True:
        filtro2 = gpd.overlay(selcon, pol_cast, how='difference')
        return filtro2
    else:
        if ctpos[1] > 15:
            pol_cast = Polygon([(-130,0),(-130,15.1),(ctpos[0]-r,15.1),(ctpos[0]-r,ctpos[1]-r),
                        (ctpos[0]+r,ctpos[1]-r),(ctpos[0]+r,15.1),(-10,15.1),(-10,0)])
            pol_cast = gpd.GeoDataFrame(index=[0], crs='EPSG:4326', geometry=[pol_cast])
            filtro2 = gpd.overlay(selcon, pol_cast, how='difference')
            return filtro2
        else:
            return selcon
def gdf_explode(gdf):
    """ Separación (explode) de una GeoDataFrame en columnas"""
    return gdf.explode().reset_index(drop=True).rename(columns={0: 'geometry'})
## 3.2 Rutina para calcular las areas de los poligonos calculados
def areapoly(geom):
    """Calculo del area de un poligono con valores en Km^2"""
    geod = Geod(ellps="WGS84")
    area = abs(geod.geometry_area_perimeter(geom)[0])/1e+6
    return area

#4. Rutina para calcular los radios de cada cuadrante
def calculo_radios(data,data_base):
    """ Función para determinar los radios por cuadrantes. La distancia
    desde el centro dela tormenta hasta el punto más lejano de cada cuadrante"""
    ROC_NW,ROC_NE =  np.zeros(len(data)),np.zeros(len(data))
    ROC_SW,ROC_SE =  np.zeros(len(data)),np.zeros(len(data))
    for i in range(len(data)):
        print(i)
        ctpp = [data['lon'][i],data['lat'][i]]
        if ctpp[1] <= 35:
             points2 = data_base[data_base['ID']==i]
             if points2['geometry'].empty:
                 # Si no hay contornos valores en -9999
                 ROC_NW[i],ROC_NE[i],ROC_SW[i],ROC_SE[i] = -9999,-9999,-9999,-9999
             elif points2['geometry'].iloc[0] is None:
                 ROC_NW[i],ROC_NE[i],ROC_SW[i],ROC_SE[i] = -9999,-9999,-9999,-9999
             else:
                 points2 = gdf_explode(points2)
                 points2.geometry = points2.geometry.apply(multipoint, args=(points2,))
                 pne = gdf_explode(inters(points2,gdf_conver(box(ctpp[0],ctpp[1],-10,40))))
                 pnw = gdf_explode(inters(points2,gdf_conver(box(ctpp[0],ctpp[1],-130,40))))
                 psw = gdf_explode(inters(points2,gdf_conver(box(ctpp[0],ctpp[1],-130,0))))
                 pse = gdf_explode(inters(points2,gdf_conver(box(ctpp[0],ctpp[1],-10,0))))
                 ROC_NW[i],ROC_NE[i] = dist(pnw,ctpp),dist(pne,ctpp)
                 ROC_SW[i],ROC_SE[i] = dist(psw,ctpp),dist(pse,ctpp)
        else:
            # Si la posición supera los 35° de latitud, no calcula los radios
            ROC_NW[i],ROC_NE[i],ROC_SW[i],ROC_SE[i] = -9999,-9999,-9999,-9999

    return ROC_NE,ROC_NW,ROC_SW,ROC_SE
def multipoint(x, points2):
    """Conversión de un shape en formato multipoint"""
    y = points2.index[(points2['geometry']) == x][0]
    prueba = type(shape(points2['geometry'].iloc[y])) is Polygon
    if prueba is True:
        pnts = MultiPoint(list(x.exterior.coords))
    else:
        pnts = MultiPoint(list(shape(x).coords))
    return pnts
def inters(data,sec):
    """Calculo de una serie de puntos [data] interseccionando con un poligono [SEC]"""
    if data.empty:
        return data
    else:
        return gpd.overlay(data,sec, how='intersection')
def gdf_conver(gdf):
    """ Función para convertir una serie de datos al crs EPSG:4326, que
    representa una proyección geografica WGS84"""
    return gpd.GeoDataFrame(index=[0], crs='EPSG:4326', geometry=[gdf])
def dist(psel,center):
    """Calculo de la distancia entre dos puntos. Requiere información de:
    psel =  conjunto de punutos en un espacio
    center =  punto de referencia para medir la distancia"""
    if psel.empty:
        radio = 0
    else:
        radio = np.round(psel['geometry'].apply(lambda x: x.distance(Point(center))*111.1).max(), 2)
    return radio

#5. Rutina para calcular el radio promedio conocido como ROCLoud
def radio_prom(df):
    """Calculo del radio promedio dentro de los radios calculados por cuadrante.
    Se tiene la consideración de que si el radio vale 0, entonces no se toma en cuenta."""
    RNE,RNW,RSW,RSE = list(df.rne),list(df.rnw),list(df.rsw),list(df.rse)
    r = np.zeros(np.size(RNE))
    for i in range(len(RNE)):
        pdf = pd.DataFrame(np.array([[RNE[i]],[RNW[i]],[RSE[i]],[RSW[i]]]))
        r[i]=pdf.loc[(pdf[0] > 0)].mean()[0]
    return r

#6. Rutina para calcular los parametros:
## 6.1 Asimetria
def assym(data):
    """Programa para calcular el grado de asimetría del CT usando el calculo,
    propuesto por Zick & Matyas con la consideración de la información de los
     4 radios previamente calculados

    A = $$ \dfrac{R_{max}-R_{min}}{R_{max}} $$

    La asimetria representa describe el desequilibrio de todo el campo de nubes
    y viento a lo largo dela trayectoria del CT"""

    return np.round(data[['rne','rnw','rsw','rse']].apply(
                     lambda x: (x.max()-x.min())/x.max(),axis=1),2)
## 6.2 Dispersion
def disp(ct,poly):
    """Calculo del parametro de Dispersión de una tormenta. Calculo tomado de Zhou & Matyas
     mide la dispersión de los centros de las agrupaciones de precipitación lejos del centro
     de circulación del CT calculando la relación entre el radio del centroide (rcentroid) y
     el radio de búsqueda de los polígonos(rsearch = radio de cada cuadrante)

     D = $$ \sum_{i=1}^{N} {A_i}/{A} ({r_{centroide,i}}/{r_{cuadrante}}) $$

     """
    poly_fit = poly.reset_index(drop=True)
    Ai = poly_fit.groupby(['ID']).sum().loc[:, 'area']
    poly_fit['centroid'] = poly_fit['geometry'].centroid
    poly_fit['ctpos'] = poly_fit['ID'].apply(lambda i: Point(ct['lon'][i], ct['lat'][i]))
    poly_fit['Aid'] = poly_fit['ID'].apply(lambda x: Ai[x])
    r_cent = poly_fit[['centroid','ctpos']].apply(lambda x: distancia(x[0] ,x[1]),axis =1)
    r_cuad = poly_fit[['centroid','ctpos','ID']].apply(lambda x: cuad(ct,x[0],x[1],x[2]), axis=1)
    poly_fit['rc/r'] = r_cent/r_cuad
    poly_fit['Ai/Aid'] = poly_fit[['area','Aid']].apply(lambda x: x[0]/x[1], axis =1)
    poly_fit['A'] = poly_fit['rc/r'] *poly_fit['Ai/Aid']
    return np.round(poly_fit.groupby(['ID']).sum().loc[:, 'A'],2)
def distancia(psel,center):
    """Similar a distancia pero solo de puntos localizados en formato shapely.
    Si se desea usar el calculo con GDF, usar función dist()"""
    d = center.distance(psel)*111.11
    return d
def cuad(df,cent, ctpp,i):
    """Selección de puntos en un cuadrante"""
    cuadrantes = ['rne','rnw','rsw','rse']
    boxes = [box(ctpp.x,ctpp.y,-10,40),box(ctpp.x,ctpp.y,-130,40),
             box(ctpp.x,ctpp.y,-130,0), box(ctpp.x,ctpp.y,-10,0)]
    for ind,b in enumerate(boxes):
        if b.contains(cent) == True:
            radios = cuadrantes[ind]
            return df[cuadrantes[ind]].loc[i]
## 6.3 Solidez
def soli(df,pol):
    """Calculo del parametro de Solidez de un CT. La solidez midela densidad de un objeto
    y se obtiene calculando la relación entre el área de todos los polígonos de nube y el
    área del casco convexo de todo el campo de lluvia (AghaKouchak et al. 2011).

    S = ({A}/{A_{convex}})

    Para el caso de nuestra información usaremos en vez del area convexa el area del poligono
    creado por los radios del CT, es decir figuras asimetricas que engloban todos los contornos
    de los cumulos seleccionados
    """
    Ax = df[['lon','lat','rne','rnw','rsw','rse']].apply(
        lambda x: polyarc(x[0],x[1],x[2],x[3],x[4],x[5]), axis=1)
    Ai = pol.groupby(['ID']).sum().loc[:, 'area']
    return np.round(Ai/Ax,2)
def ctfield(r1,r2,r3,r4,c):
    """Calculo del contorno correspondiente al area del campo del tamaño del CT
    utilizando la información de los radios calculados de ROCL(oud)"""
    ang = [np.arange(0,np.pi/2,0.01), np.arange(np.pi/2,np.pi,0.01),
           np.arange(np.pi,(3/2)*np.pi,0.01),np.arange((3/2)*np.pi,2*np.pi,0.01)]
    grafx, grafy = [], []
    for i,r in enumerate([r1,r2,r3,r4]):
        grafx.append(r*np.cos(ang[i])+c[0])
        grafy.append(r*np.sin(ang[i])+c[1])
    return (np.concatenate(grafx, axis = 0),np.concatenate(grafy, axis = 0))
def polyarc(lon,lat,r1,r2,r3,r4):
    """Calculo de un poligono correspondiente al area del CT en función de los
    cautro radios calculados de ROCL(oud)"""
    ctpos = [lon,lat]
    u=111.1
    arc = ctfield(r1/u,r2/u,r3/u,r4/u,ctpos)
    polyar = Polygon(list(zip(arc[0],arc[1])))
    area = areapoly(polyar)
    return area

#7. Rutina para guardar los archivos de los CTs
def save_df(direccion,D,datos,df):
    pdf = pd.read_csv(direccion+'/'+datos, sep='\n', skip_blank_lines=True, header = None)
    columns = (pdf[0].str.split(r',',expand= True))
    columns[12],columns[13],columns[14],columns[15] = df.rne, df.rnw, df.rsw, df.rse
    columns[16],columns[17],columns[18],columns[19] = df.Rp, df.A, df.D, df.S
    columns = trim_all_columns(columns)
    columns[2] = cambiar_sufijos(columns,2)
    columns[3] = cambiar_sufijos(columns,3)
    columns[12] = columns[12].apply(data_text)
    columns[13] = columns[13].apply(data_text)
    columns[14] = columns[14].apply(data_text)
    columns[15] = columns[15].apply(data_text)
    c = [0,1,2,3,4,5,12,13,14,15,16,17,18,19]
    columns = columns[c]
    crear_carp(direccion+'extend')
    columns.to_csv(D+'/'+datos,sep = '\t', columns = c ,index = False, header = False)
def trim_all_columns(df):
    """
    Trim whitespace from ends of each value across all series in dataframe
    """
    trim_strings = lambda x: x.strip() if isinstance(x, str) else x
    return df.applymap(trim_strings)
def data_text(x):
    """FORMATO TEXTO A DOS DECIMALES"""
    if x == -9999:
        x = str(int(x))
    else:
        x = "{:.2f}".format(x)
    return x

#..............................................................................#
#          ALGORITMO ROCLOUD PARA EL CALCULO DEL RADIO EXTERIOR                #
#..............................................................................#
cuenca = input("Nombre de la cuenca: ")
direccion = 'D:/S7/'+cuenca
crear_carp(direccion)
D = 'D:/'+cuenca
crear_carp(D)
lista = pd.read_csv('D:/listado'+cuenca+'.dat', header =  None)
for i in range(len(lista)):
    datos = lista[0][i]
    print(datos)
    data = data_lec(direccion,datos)
    poly = cal_pol(data)
    data['rne'],data['rnw'],data['rsw'],data['rse'] = calculo_radios(data,poly)
    data['Rp'] = np.round(radio_prom(data),2)
    data['A'] = assym(data)
    data['D'] = disp(data,poly)
    data['S'] = soli(data,poly)
    data = data.fillna(-9999)
    save_df(direccion,D,datos,data)
    print('File '+datos+ ' printed')
