@echo off
cd /d "%~dp0"
title Sistema de Gestion AIP - Python
where py >nul 2>nul
if errorlevel 1 (
  echo No se encontro Python. Instala Python 3.10 o superior desde https://www.python.org/downloads/
  echo Marca la casilla "Add Python to PATH" durante la instalacion.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo Preparando entorno de Python...
  py -3 -m venv .venv
)
echo Instalando o verificando dependencias...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo No se pudieron instalar las dependencias. Revisa la conexion a Internet.
  pause
  exit /b 1
)
echo.
echo Sistema AIP iniciado. En esta computadora abre: http://localhost:5000
echo Para tabletas usa la direccion IPv4 de esta computadora y el puerto 5000.
echo Mantén esta ventana abierta mientras se utiliza el sistema.
echo.
.venv\Scripts\python.exe app.py
pause
