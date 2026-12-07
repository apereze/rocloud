# Programa 'Separar_textos.py'
# Autores: Adolfo Perez Estrada - Felix Nieto
# Fecha de elaboracion: 09 -10- 2021
#___________________________________________________________________________________________#
""" Programa para separar archivos listados en un solo texto, teniendo como
respuesta diferentes archivos con la información requerida. Sirve para la lista
de los tamaños proporcionados por Perez-Alarcon et al. (2021) """
#___________________________________________________________________________________________#
#                                   LIBRERIAS IMPORTADAS
#___________________________________________________________________________________________#
import pandas as pd
import netCDF4 as nc
import numpy as np
import cv2
import os
import errno
#___________________________________________________________________________________________#
#                               FUNCIONES PARA CALCULO
#___________________________________________________________________________________________#
def separar_text(path,direccion):
    df = pd.read_csv(path, sep="\n", skip_blank_lines=True, names = ['felix'])
    df['longitud'] = df['felix'].apply(len)
    corte = df[df['longitud'] == 37].index
    for i in range(0,len(corte)):
        valor = int(df.loc[corte[i]].str.split(r',',expand= True)[2]['felix'])
        columns = df.loc[corte[i]+1:corte[i]+valor]['felix'].str.split(r',',expand= True)
        nombre = df.loc[corte[i]].str.split(r',',expand= True)[0]['felix']
        columns.to_csv(direccion+'/'+nombre+'.dat',sep = ',', index = False, header = False)

def crear_carp(direccion):
    try:
        os.mkdir(direccion)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise
#___________________________________________________________________________________________#
#                                       CODIGO EVALUATIVO
#___________________________________________________________________________________________#
path = "C:/Users/adolf/Documents/NEPAC_TCSize_2000-2020.dat"
direccion = 'C:/Users/adolf/Documents/S5/ENP'
crear_carp(direccion)
separar_text(path,direccion)
