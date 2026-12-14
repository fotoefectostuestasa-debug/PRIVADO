SISTEMA DE GESTIÓN AIP - VERSIÓN PYTHON
========================================

TECNOLOGÍA
- Python 3.10 o superior
- Flask (servidor web)
- SQLite (base de datos local, creada automáticamente)
- HTML y CSS adaptable a computadora, tableta y celular

FUNCIONES
- Acceso separado para administrador y docentes.
- Registro de docentes con DNI, nombres y apellidos y área.
- Activar o desactivar cuentas docentes.
- Restablecer contraseña de un docente.
- Cambio obligatorio de contraseña temporal en el primer ingreso.
- Registro diario de asistencia: Presente, Tardanza o Justificado.
- La asistencia registra automáticamente la fecha y hora y evita duplicados del mismo día.
- Registro de datos de la clase: fecha, nivel, grado, sección, área, título, competencia,
  propósito, actividades, duración y observaciones.
- Envío obligatorio de un documento PDF, DOC o DOCX de hasta 15 MB.
- Bandeja del administrador con filtro por estado, detalle, descarga y revisión de clases.
- Historial de clases enviadas por cada docente.
- Los documentos se guardan fuera de la carpeta pública y se descargan con validación de permisos.
- Base de datos central SQLite: todos los dispositivos conectados al servidor ven los mismos datos.
- Preparado para alojamiento web con HTTPS y acceso desde cualquier conexión a Internet.
- Fecha y hora configuradas para America/Lima.

INSTALACIÓN EN WINDOWS 10/11
1. Instala Python 3.10 o superior desde https://www.python.org/downloads/.
   Durante la instalación marca "Add Python to PATH".
2. Descomprime el archivo ZIP en una carpeta, por ejemplo C:\SistemaAIP.
3. Abre la carpeta y haz doble clic en run_windows.bat.
4. La primera vez el archivo crea un entorno virtual e instala Flask. Necesita Internet durante
   esta primera instalación.
5. Cuando aparezca el mensaje de inicio, abre en el navegador:
      http://localhost:5000
6. Ingresa con los datos iniciales indicados abajo.

PRIMER INGRESO DEL ADMINISTRADOR
   Usuario: admin
   Contraseña temporal: AIP2027*
   El sistema exigirá cambiar esta contraseña antes de usar el panel.

REGISTRAR DOCENTES
1. Entra al panel del administrador.
2. Abre "Docentes" y registra DNI (8 dígitos), nombres y apellidos y área.
3. La contraseña inicial predeterminada es Docente2027* (se puede cambiar al registrar).
4. Comunica al docente su usuario (DNI) y contraseña temporal. El docente tendrá que cambiarla
   al iniciar sesión por primera vez.

USAR DESDE TABLETAS O COMPUTADORAS DE LA ESCUELA
1. Conecta la computadora servidor y todas las tabletas a la misma red Wi-Fi o LAN.
2. En la computadora servidor presiona Windows + R, escribe CMD y pulsa Enter.
3. Ejecuta: ipconfig
4. Busca la dirección IPv4 del adaptador Wi-Fi o Ethernet, por ejemplo 192.168.1.20.
5. Desde cada tableta abre en Chrome:
      http://192.168.1.20:5000
   Sustituye la IP de ejemplo por la dirección IPv4 real de la computadora servidor.
6. Si Windows Defender Firewall pregunta, permite el acceso de Python en redes privadas.
   Si no pregunta, crea una regla de entrada TCP para el puerto 5000 en redes privadas.
7. La computadora servidor debe permanecer encendida y run_windows.bat debe seguir ejecutándose.

SEGURIDAD Y RECOMENDACIONES
- No cierres la ventana de ejecución mientras haya docentes usando el sistema.
- Cambia la contraseña inicial del administrador al ingresar por primera vez.
- Comparte las contraseñas docentes de forma privada.
- Haz copias de seguridad periódicas de las carpetas "instance" y "uploads".
- Para publicarlo en Internet sigue DEPLOYAR_EN_INTERNET.txt y usa render.yaml.
- No publiques directamente el servidor de desarrollo de Flask en Internet.
- En el alojamiento se necesita el disco persistente incluido en render.yaml para conservar
  la base de datos y los archivos PDF/DOC/DOCX entre reinicios y despliegues.
- Los documentos PDF/DOC/DOCX se almacenan en "uploads" y no son públicos.

ARCHIVOS PRINCIPALES
  app.py              Aplicación web Python/Flask y lógica del sistema.
  requirements.txt    Dependencias para ejecución local en Windows.
  requirements-cloud.txt Dependencias para alojamiento Linux (incluye Gunicorn).
  render.yaml         Configuración de despliegue web con disco persistente.
  DEPLOYAR_EN_INTERNET.txt Guía para publicar el sistema y compartir la URL.
  run_windows.bat     Instalación inicial y arranque con doble clic.
  templates/         Pantallas HTML del sistema.
  static/            Diseño CSS.
  instance/          Base de datos SQLite y clave secreta generadas al iniciar.
  uploads/            Documentos enviados por los docentes.

SOLUCIÓN DE PROBLEMAS
- Si Python no se reconoce: reinstálalo marcando "Add Python to PATH".
- Si el puerto 5000 está ocupado: cierra la otra aplicación que lo usa o cambia AIP_PORT en
  las variables de entorno antes de ejecutar app.py.
- Si una tableta no conecta: verifica que esté en la misma red, que la IP sea correcta y que
  el Firewall permita TCP 5000 en redes privadas.
