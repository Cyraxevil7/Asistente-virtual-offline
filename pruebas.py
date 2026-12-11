"""Entrenamiento experimental; limpia runs/ y datasets/ antes de comenzar."""

import os
import shutil
from ultralytics import YOLO
path = "https://cdn.pixabay.com/photo/2023/06/16/00/09/car-model-8066718_1280.jpg"
def detectarobjetos(imagen):

    yolo = YOLO("yolo11n.pt")
    prediccion =  yolo.predict(source=imagen,show=True,count=True)
    
    

detectarobjetos(path)