<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-Hans.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.de.md">Deutsch</a> | <a href="README.ko.md">한국어</a> | <a href="README.fr.md">Français</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <b>Español</b>
</p>

# Bean Network Tester 🫘 - simulador de malas condiciones de red con herramientas de red + MCP
<p align="center">
  <b>Redes del autor:</b>
  &nbsp
  <a href="https://discord.gg/bDTu8HX"><img src="https://cdn.simpleicons.org/discord/5865F2" alt="Discord" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://facebook.com/donislawdev"><img src="https://cdn.simpleicons.org/facebook/0866FF" alt="Facebook" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://x.com/donislawdev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/x/FFFFFF"><img src="https://cdn.simpleicons.org/x/000000" alt="X (Twitter)" height="26" align="absmiddle"></picture></a>
  &nbsp
  <a href="https://bsky.app/profile/donislawdev.bsky.social"><img src="https://cdn.simpleicons.org/bluesky/0285FF" alt="Bluesky" height="26" align="absmiddle"></a>
  &nbsp
 <a href="https://store.steampowered.com/developer/DonislawDev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/steam/FFFFFF"><img src="https://cdn.simpleicons.org/steam/000000" alt="Steam" height="26" align="absmiddle"></picture></a>
</p>

[![CI](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml/badge.svg)](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/donislawdev/BeanNetworkTester?sort=semver)](https://github.com/donislawdev/BeanNetworkTester/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/donislawdev/BeanNetworkTester/total)](https://github.com/donislawdev/BeanNetworkTester/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/donislawdev/BeanNetworkTester/badge)](https://scorecard.dev/viewer/?uri=github.com/donislawdev/BeanNetworkTester)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14154/badge)](https://www.bestpractices.dev/projects/14154)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624)

**Bean Network Tester** es una herramienta para testers y desarrolladores: permite comprobar cómo se
comporta una aplicación con una mala conexión. Igual que Clumsy o NetLimiter, sirve para degradar la
red a propósito: añadir ping, descartar paquetes, limitar la velocidad, cortar conexiones y más.
Funciona interceptando el tráfico con el controlador
**[WinDivert](https://www.reqrypt.org/windivert.html)** (a través de
**[PyDivert](https://github.com/ffalcinelli/pydivert)**), y ofrece tanto una interfaz de ventanas
clara con tooltips como un modo de línea de comandos para CI.

⭐ **Si le ha ahorrado tiempo, deje una estrella.** Así es como se entera de que existe el próximo
tester que lo necesite.

**Qué puede hacer**

- **Añadir lag y jitter** - retardo fijo o aleatorio, más picos ocasionales.
- **Descartar, corromper o duplicar paquetes** - la pérdida puede llegar en ráfagas, como falla un
  enlace inalámbrico real.
- **Limitar la velocidad de descarga y de subida** - restringir a un número fijo de KB/s, con un
  búfer que añade retardo de cola antes de empezar a descartar.
- **Cortar conexiones** - restablecimientos TCP, un enlace caído o conexiones nuevas que nunca se
  establecen.
- **Hacer que el enlace vaya y venga** - cortes que aparecen y desaparecen.
- **Romper la ruta, no solo los paquetes** - un agujero negro de MTU, tiempos de inactividad al
  estilo NAT y un NAT que solo deja entrar respuestas.
- **Bloquear puertos o IP** - un pequeño cortafuegos integrado, además del modo LAN (sin internet)
  y de solo internet (sin red local).
- **Elegir a qué afecta** - una aplicación o varias (por nombre de proceso o PID), IP y puertos
  remotos, o una sola familia de direcciones. Si no eliges nada, afecta a todo el equipo.
- **Redes listas, y las suyas** - Módem de 56k, Cafetería, Satélite, Wi-Fi en el avión y más.
- **Ejecutar escenarios** - pasos temporizados que cambian la red por sí solos.
- **Programar el límite de velocidad** - una línea de tiempo repetida de velocidades, sin escribir
  un escenario.
- **Reproducible mediante semilla** - repite exactamente la misma pérdida y el mismo jitter
  aleatorios.
- **Pasar un error a otra persona** - un informe con todos los ajustes, los contadores y la
  línea de comandos que repite la ejecución.
- **Verlo en directo** - gráfico, contadores, una tabla de conexiones con búsqueda y una lista de
  eventos.
- **Exportar a CSV** - los contadores, la velocidad a lo largo del tiempo, los eventos y la tabla de
  conexiones.
- **Modo de línea de comandos** - automatizable para CI, con códigos de salida y salida JSON.
- **En las pruebas** - un fixture de pytest y un fixture de Playwright Test ralentizan la red
  real durante una prueba, apuntando a un servidor.
- **Con su asistente de IA** - Claude, Codex, Copilot en VS Code y otras aplicaciones de
  asistente pueden planificar una prueba con usted y ejecutarla, una vez activado en Ajustes.
- **Herramientas de red en la misma ventana** - un ping continuo con gráfico, jitter y pérdida
  de paquetes, un escáner de puertos TCP y UDP, una comprobación de NAT y TURN para llamadas, cada
  socket de este equipo con el programa que lo usa, una comprobación de qué puertos locales están
  libres, el estado de cada conexión TCP y los adaptadores de red.
- **Para la red de casa y los juegos** - los dispositivos de su red, dónde se corta una conexión que
  falla (este equipo, el router, el proveedor o el servidor), cuánto más lento responde todo
  mientras alguien descarga, y cuál de varios servidores de juego responde mejor desde aquí.
- **Sin telemetría** - el programa no envía nada por su cuenta.

<p align="center">
  <img src="docs/demo.gif" alt="Bean Network Tester adding lag and packet loss to a live ping" width="820">
</p>

<p align="center">
  <a href="https://github.com/donislawdev/BeanNetworkTester"><img src="docs/star.gif" alt="Like it? Star Bean Network Tester on GitHub" width="820"></a>
</p>

**Tabla de contenidos**

- [Inicio rápido (3 pasos)](#inicio-rápido-3-pasos)
- [Idioma](#idioma)
- [Requisitos](#requisitos)
- [La ventana](#la-ventana)
- [Todas las opciones explicadas](#todas-las-opciones-explicadas)
- [Sintaxis de filtros (proceso / IP / puerto)](#sintaxis-de-filtros-proceso--ip--puerto)
- [Estadísticas (qué significan los contadores)](#estadísticas-qué-significan-los-contadores)
- [Archivo de configuración](#archivo-de-configuración)
- [Modo de línea de comandos (CLI)](#modo-de-línea-de-comandos-cli)
- [Asistentes de IA (MCP)](#asistentes-de-ia-mcp)
- [Columnas de Conexiones](#columnas-de-conexiones)
- [Exportaciones a CSV](#exportaciones-a-csv)
- [Formato del archivo de escenario](#formato-del-archivo-de-escenario)
- [Recetas de CI/CD](#recetas-de-cicd)
- [Cómo crear un .exe](#cómo-crear-un-exe)
- [Trampas habituales (leer antes de abrir un informe de
  error)](#trampas-habituales-leer-antes-de-abrir-un-informe-de-error)
- [Pruebas](#pruebas)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Cómo funciona (en resumen)](#cómo-funciona-en-resumen)
- [Notas y limitaciones](#notas-y-limitaciones)
- [Artículos sobre Bean Network Tester](#artículos-sobre-bean-network-tester)
- [Cómo contribuir](#cómo-contribuir)
- [Apoyar el proyecto](#apoyar-el-proyecto)
- [Autor](#autor)
- [Licencia](#licencia)
- [Componentes de terceros](#componentes-de-terceros)
- [Privacidad: sin telemetría](#privacidad-sin-telemetría)
- [Una nota sobre SmartScreen y el antivirus](#una-nota-sobre-smartscreen-y-el-antivirus)

## Inicio rápido (3 pasos)

1. Descargue `BeanNetworkTester`: el **zip** funciona sin instalar nada, el **`.msi`** lo instala
   para todos los usuarios del equipo, en el `PATH` y en el menú Inicio (requiere derechos de
   administrador). O compílelo: `pyinstaller --noconfirm BeanNetworkTester.spec`.
2. Ejecute `BeanNetworkTester.exe` - el programa **solicita por sí mismo los derechos de
   administrador** (WinDivert los necesita). Desde el repositorio: `python bean_network_tester.py`.
3. Pulse una red, como *Red 3G*, y después **Empezar sesión**. **Detener sesión** devuelve su red
   normal.

El **mismo archivo** ejecuta el modo de texto:
`BeanNetworkTester.exe --simulate --loss 10 --duration 5`.

Mientras no se elija un programa en la pestaña **Objetivo**, una sesión afecta a todos los programas de
este equipo. La barra de arriba dice siempre qué hace la sesión y a quién. Señale un campo para leer qué
hace, o pulse `F1` para la ayuda de la página.

> Elegir una red solo rellena los valores. Nada cambia hasta pulsar **Empezar sesión**. Sin derechos de administrador, el controlador WinDivert no se carga.

¿Se busca una tarea concreta y no el manual completo que sigue? Las
[guías del sitio web](https://beannetworktester.donislawdev.com/es/) explican la pérdida de paquetes,
la latencia, los límites de velocidad, cómo apuntar a una sola aplicación y cómo probar sin internet,
cada una con los valores que conviene probar y el comando que lo hace. Otras dos tratan de cómo
averiguar qué programa ocupa un puerto y qué usar en lugar de `tc netem` o Network Link Conditioner.
Las guías están escritas en 22 idiomas, desde inglés y polaco hasta árabe y vietnamita.

## Idioma

La ventana habla **19 idiomas**: inglés, alemán, checo, chino (simplificado y tradicional), coreano,
español, francés, indonesio, italiano, japonés, neerlandés, polaco, portugués de Brasil, rumano,
ruso, turco, ucraniano y vietnamita. Mientras no elija uno, el programa arranca en el idioma del
sistema si lo tiene, y en inglés si no. La lista **Idioma** de los
**Ajustes** lo cambia al instante, también durante una sesión, y el programa recuerda su elección.

Cada idioma es un archivo, **`lang/<code>.json`**. Al arrancar, la aplicación **examina el
directorio `lang/`** y ofrece todos los idiomas que encuentra en él.

**Todo** en la ventana está traducido, hasta el registro y los mensajes de error. El código
usa solo **claves** (p. ej. `win.bar.start`) y el texto sale del archivo de idioma. Cuando
falta una clave en el idioma elegido se usa el inglés y, como último recurso, la propia clave. (La
línea de comandos - CLI - está **siempre en inglés**, con independencia del idioma del sistema y de
la interfaz.)

**Añadir un idioma nuevo** no requiere cambios en el código: copie `lang/en.json` a, por ejemplo,
`lang/sv.json`, traduzca los valores y complete el encabezado
`"_meta": {"code": "sv", "name": "Svenska"}`. El idioma aparece en la lista tras reiniciar. Un
archivo de idioma dañado no se usa ni hace que la aplicación se cierre con un error: al elegir ese
idioma, la ventana lo indica y conserva el que tiene.

## Requisitos

- Windows 10/11 (64 bits)
- Derechos de administrador
- Desde el código fuente: Python 3.10+ con `pydivert` (captura de tráfico) y `psutil` (una alternativa,
  véase más abajo), y `PySide6-Essentials` (Qt) para la ventana. Las descargas incluyen todo.

```bash
pip install --require-hashes -r requirements.txt -r requirements-gui.txt
python bean_network_tester.py
```

La línea de comandos no necesita Qt: sin la ventana basta con `requirements.txt`.

La instalación desde el código fuente funciona con Python 3.10 y posteriores. CI prueba y compila
**solo con 3.15**, la versión con la que se congela el `.exe` publicado, de modo que las anteriores
son compatibles, pero no se vuelven a comprobar en cada commit.

En Windows, Python 3.10 a 3.12 miden el tiempo en pasos de 15,6 ms. Cada paquete se cronometra con
ese reloj, así que la latencia, el jitter y los límites de velocidad más finos que un paso salen en
pasos enteros, y `--doctor` avisa de ello. Python 3.13 y posteriores, y el `.exe`, miden en
microsegundos.

`psutil` se instala con la herramienta, pero no es lo que hace posible apuntar a procesos en
Windows. Allí la tabla de sockets y los nombres de los procesos proceden directamente del sistema
operativo, y apuntar a procesos sigue funcionando aunque se elimine `psutil` por completo (medido:
310 puertos asignados, 37 de 37 nombres resueltos). Es la alternativa para todo lo demás, y por eso
las pruebas del motor se ejecutan en Linux sin ningún controlador.

### Imagen de Docker

Desde la 1.1.0, cada versión estable es también una imagen de contenedor,
`ghcr.io/donislawdev/beannetworktester`, etiquetada con su versión y `latest`. Las versiones
candidatas no tienen. Es el paquete de Linux, sin cambios, sobre Ubuntu 24.04, para x86_64.
Solo trae la línea de comandos: la ventana no está, y sin argumentos la
imagen muestra `--help`.

Una captura necesita tres capacidades además de las predeterminadas de Docker, y no `--privileged`.
Para ralentizar el tráfico de un contenedor llamado `api` hacia una dirección:

```bash
docker run --rm --network container:api --cap-add BPF --cap-add PERFMON --cap-add NET_ADMIN \
  ghcr.io/donislawdev/beannetworktester:1.3.0 --dst-ip 203.0.113.10 --latency 100 --duration 60
```

Lo mismo en Docker Compose, junto al servicio que ralentiza. Sin `--dst-ip` ni `--dst-port`,
como aquí, se ralentiza todo el tráfico de ese servicio:

```yaml
services:
  api:
    image: your-api-image
  slow-network:
    image: ghcr.io/donislawdev/beannetworktester:1.3.0
    network_mode: "service:api"
    cap_add: [BPF, PERFMON, NET_ADMIN]
    command: ["--latency", "200", "--loss", "2", "--duration", "300"]
```

- **Qué tráfico alcanza.** `--network container:<nombre>` (en Compose `network_mode:
  "service:<nombre>"`) mete el programa en la red de ese contenedor. Alcanza a todos los programas
  de esa red, también a otro contenedor iniciado en ella de la misma forma, y nunca al host ni a
  los contenedores con red propia. `--dst-ip`, `--dst-port` y `--target` lo acotan.
- **Un programa de ese contenedor.** `--target <nombre>` necesita además `--pid
  container:<nombre>`. Sin eso, el programa no ve ningún proceso del otro contenedor y dice que no
  ralentiza nada.
- **Un programa del propio host Linux.** Con `--network host --pid host` y además
  `--cap-add SYS_PTRACE --security-opt apparmor=unconfined`: sin ambas se rechaza la lectura de las
  conexiones de un programa de fuera del contenedor (medido en Ubuntu 26.04). Con `--network host`
  la sesión cambia el tráfico del propio host, así que mantenla acotada (`--target`, `--dst-ip`,
  `--dst-port`) y corta (`--duration`).
- **Docker Desktop en Windows y macOS.** Los contenedores corren en la máquina virtual propia de
  Docker. La imagen cambia el tráfico de los contenedores, nunca el de los programas de Windows o
  macOS. Para un programa de Windows, usa la versión de Windows.
- **Apple silicon y otras máquinas arm64.** La imagen es x86_64, así que Docker la ejecuta allí con
  emulación, y puede que una captura no funcione. Medido en un Mac M2 con la emulación QEMU de
  Colima: la imagen arranca y `--simulate` funciona, pero una captura se detiene al instante con
  `Function not implemented`.
- **Archivos.** Monta una carpeta en `/work` (`-v "$PWD:/work"`) para `--log-conns`,
  `--repro-out`, archivos CSV o un archivo de `--scenario`. Pertenecen a root.
- **Parada.** `docker stop` termina la sesión limpiamente (código de salida 143) y el tráfico
  vuelve a la normalidad al instante. Tras `docker kill`, vuelve a fluir en unos 3 segundos.

La guía con todas las mediciones: [Simular latencia de red en
Docker](https://beannetworktester.donislawdev.com/es/latencia-de-red-en-docker/). Para comprobar una
imagen descargada:

```bash
gh attestation verify oci://ghcr.io/donislawdev/beannetworktester:1.3.0 --owner donislawdev --predicate-type https://slsa.dev/provenance/v1
```

### En las pruebas: pytest y Playwright

Desde 1.1.0, cada versión estable es también un paquete de Python y un paquete de npm, ambos
llamados `beannetworktester`, para pruebas que necesitan una red lenta, con pérdidas o rota. Cada
uno lleva el programa de la propia versión para Windows x64 y Linux x64, y lo ejecuta durante una
prueba: apuntando a un servidor o al propio proceso de la prueba, nunca a toda la máquina, y se
detiene cuando la prueba termina.

```python
# pip install beannetworktester
def test_checkout_survives_a_slow_api(bad_network):
    bad_network(server="http://localhost:8000", latency=300, loss=2)
    ...
```

```js
// npm install --save-dev beannetworktester
import { test, expect } from 'beannetworktester/playwright';

test('the spinner shows on a slow network', async ({ page, badNetwork }) => {
  await badNetwork({ server: 'http://localhost:3000', latency: 800 });
  await page.goto('http://localhost:3000');
});
```

- Los ajustes son los flags de este programa por su nombre, como `latency`, `jitter`, `loss`
  y `preset`.
- Cambiar la red requiere derechos de administrador en Windows, y root o `sudo` sin
  contraseña en Linux. Los runners de Windows y de Ubuntu de GitHub los tienen.
- Playwright por sí solo puede dejar una página sin conexión o ralentizar Chromium. Esto
  actúa sobre la propia red, así que Chromium, Firefox y WebKit se ralentizan igual, WebSockets
  incluidos.
- En una máquina se ejecuta una sesión a la vez, así que los workers de pruebas en paralelo
  se esperan entre sí.

La página de cada paquete explica el resto: [PyPI](https://pypi.org/project/beannetworktester/) y
[npm](https://www.npmjs.com/package/beannetworktester).

## La ventana

<p align="center">
  <img src="docs/window-simulation.png" alt="La página Simulación: redes listas, los valores del enlace y una lista de lo que hará la sesión" width="820">
</p>

Las imágenes muestran la ventana en inglés. El panel de la izquierda lleva a las páginas. La barra de
arriba es la misma en todas: dice si hay una sesión en marcha, qué hace y con qué programas, y tiene
**Empezar sesión**, **Detener sesión** y **Aplicar cambios**.

| Página | Para qué sirve |
|---|---|
| **Simulación** | Elegir la red que se imita y a qué se aplica |
| **En vivo** | Qué pasa ahora con su tráfico, los eventos y los detalles de la sesión |
| **Conexiones** | Cada conexión que pasó por el programa, con lo que perdió |
| **Herramientas** | Ping, escaneo de puertos, sockets abiertos y diez más, también sin sesión |
| **Ajustes** | Tema, tamaños, idioma, atajos de teclado y asistentes de IA |
| **Acerca de** | Versión, licencias y la carpeta con sus archivos |

`F1` explica la página en la que se está, y al señalar un campo se lee para qué sirve. La flecha de la
parte superior del panel, o `Ctrl+B`, lo pliega hasta dejar solo los iconos cuando se quiere más
espacio.

### Simulación

1. **Red** - pulse una tarjeta, como *LTE / 4G* o *Wi-Fi débil*, y rellena debajo la velocidad, la
   latencia, la pérdida y lo demás. Cambie cualquiera de ellos para hacer la suya. **Todas las
   redes** abre la lista completa con una búsqueda. La estrella de una red la mantiene arriba.
2. **Objetivo** - elija los programas, los servidores o las clases de tráfico a los que se aplica.
   Mientras esta pestaña está vacía, una sesión afecta a **todos los programas de este equipo**.
3. **Bloqueo y NAT** - corte internet, la red local, direcciones o puertos, y elija cómo trata el
   router las conexiones.
4. **Sesión** - cuánto dura la sesión, la semilla que repite las mismas pérdidas al azar y un
   archivo de escenario que cambia la red paso a paso.

El panel de la derecha enumera con palabras todo lo que se ha definido. La cruz junto a una línea
deshace ese ajuste, y **Borrar todo** los deshace todos (se puede recuperar). En una ventana estrecha la
lista es una pestaña llamada **Resumen**.

**Guardar red...** conserva los valores del enlace con un nombre propio. **Archivo de ajustes** guarda
o carga *todos* los ajustes, de todas las pestañas. El cuadro de búsqueda de arriba encuentra una red o
un ajuste por su nombre o por su opción de la línea de comandos, como `--loss`.

### Cuándo surten efecto los cambios

**Nada se aplica solo.** Una red, un archivo cargado y un campo cambiado solo rellenan el formulario.
Antes de una sesión esperan a **Empezar sesión**. Durante una, esperan a **Aplicar cambios**, y hasta
entonces:

- el campo y su pestaña llevan una marca ámbar, y la ayuda del campo dice qué tiene aún la sesión,
- la barra de arriba nombra lo que todavía no se ha aplicado,
- la lista de la derecha muestra el valor antiguo junto al nuevo.

**Descartar cambios** vuelve a lo que la sesión tiene ahora.

Algunos ajustes, como la clase de tráfico, solo valen desde el inicio de una sesión. Quedan bloqueados
mientras hay una en marcha. Un ajuste que en ese momento no hace nada está gris, junto con su nombre:
"Un corte dura", por ejemplo, despierta al definir "Conexiones cortadas".

Un valor que no puede ser correcto se marca en rojo mientras se escribe, con el motivo debajo (la
pérdida va de 0 a 100 %, la latencia de 0 a 600000 ms), y el inicio espera a la corrección. La línea de
comandos tiene los mismos límites: `--loss 250` es un error.

### En vivo

<p align="center">
  <img src="docs/window-live.png" alt="La página En vivo durante una sesión: velocidad, paquetes en espera, la parte no entregada y un gráfico" width="820">
</p>

- **Resumen** - la velocidad de este momento, los paquetes que esperan, la parte que no se entregó y por
  qué, un gráfico de la velocidad y todos los contadores.
  [Qué significan los contadores](#estadísticas-qué-significan-los-contadores).
- **Eventos** - cuándo empezó la sesión, se detuvo, cambió o llegó al paso siguiente de un escenario, y
  los momentos de fallo que se marcaron. **Escribir una nota** añade sus palabras a un momento de fallo.
- **Detalles de la sesión** - la red imitada con sus valores, los fallos marcados con sus notas, la
  semilla, la duración, la cantidad de datos, y el nombre y las direcciones de este equipo. Cada valor
  se puede copiar por separado. **Copiar comando de CLI** da el comando que repite la sesión, y
  **Guardar informe de reproducción...** escribe un archivo para quien vaya a corregir el error.

**Marcar fallo** está arriba en todas las páginas mientras hay una sesión. Anota la hora a la que se
vio un error y permite añadir unas palabras. **Copiar para el informe del fallo** copia un texto para
pegarlo en el gestor de incidencias. **Cortar conexiones TCP** termina las conexiones TCP abiertas, para ver si un programa se reconecta solo. **Exportar CSV**
guarda los contadores, la velocidad a lo largo del tiempo o los eventos.

### Conexiones

Cada conexión que pasó por el programa durante la sesión tiene una fila, y la fila se queda cuando la
conexión termina. El ping (ICMP) no tiene puertos, así que ocupa una fila por dirección con esas celdas
vacías. Señale el nombre de una columna para leer qué significa, o consulte
[Columnas de Conexiones](#columnas-de-conexiones).

- **Busque** cualquier texto, o en una sola columna: `port:443`, `ip:10.0.0.0/8`, `proc:chrome`. El
  signo de interrogación junto al cuadro muestra más.
- **Congelar la tabla** deja las filas quietas mientras se leen. La sesión sigue.
- **Haga clic derecho en una fila** para copiar de ella, para mostrar solo las que se le parecen u
  ocultarlas, o para usarla en la página Simulación: **Poner este proceso como objetivo**, **Dejar
  en paz este proceso**, **Limitar a esta IP:puerto** o **Bloquear esta dirección IP**.
- **Reiniciar esta conexión**, en el mismo menú, corta al instante esa única conexión, con sesión o
  sin ella: el programa que la usa recibe un error y el otro extremo recibe un TCP reset. Durante
  una sesión el reset pasa por los deterioros como cualquier otro paquete, así que una pérdida alta
  puede descartarlo. En Windows funciona con TCP sobre IPv4 (Windows no tiene forma de reiniciar una
  conexión IPv6) y necesita derechos de administrador. En Linux funciona también con IPv6.
- **Mostrar la salud TCP** y **Hacer ping a esta dirección** abren esas herramientas para la fila.

"Descargado" y "Subido" son lo que el programa recibió y envió de verdad. Las columnas "Bajada,
capturada" y "Subida, capturada", ocultas al principio, son lo que había antes de los deterioros. La
diferencia es el daño causado a esa conexión.

Una sesión nueva empieza con la tabla vacía, así que exporte antes la última si aún la necesita. Cuántas
filas muestra la tabla se define en Ajustes (50 000 al principio, 0 para no poner límite). Sigue siendo
rápida con cientos de miles.

**Cada tabla se puede ordenar a su manera**, aquí y en las herramientas. Arrastre el nombre de una
columna para moverla, y la línea que tiene al lado para cambiar su ancho. El botón **Columnas**, o
un clic derecho en el nombre de una columna, lleva a la lista donde se elige qué columnas se ven.
`Ctrl+A` selecciona todas las filas y `Ctrl+C` copia las seleccionadas, con las columnas visibles y
en su orden. Todo se conserva para la próxima vez.

### Ajustes

- **Aspecto** - siete temas (claro, oscuro, alto contraste, terminal y más) o el del sistema, el
  tamaño de la interfaz (80-200 %) y el tamaño del texto (90-150 %). `Ctrl` con `+`, `-` y `0` cambia el
  tamaño al instante.
- **General** - el idioma, la unidad de velocidad, hasta dónde llega el gráfico, los sonidos y una
  ventana pequeña con el tiempo de la sesión que se queda por encima de los demás programas.
- **Atajos de teclado** - véase [Atajos de teclado](#atajos-de-teclado).
- **Asistentes de IA** - qué puede hacer un asistente con este programa. Nada hasta que usted lo
  permita. Véase [Asistentes de IA (MCP)](#asistentes-de-ia-mcp).

La ventana se abre donde se dejó, también en un segundo monitor. Si ese monitor ya no está, se abre
en el que hay. La nitidez sigue la escala de cada monitor. Lo elegido se guarda en
`bean_network_tester_ui.json`, junto a las redes guardadas, y **Acerca de** tiene un botón que abre
la carpeta.

El día número 14 en que se usa el programa, después de terminar algo en él (una sesión, el trabajo
de una herramienta, una exportación), una ventana pregunta una vez, y solo una, si se quiere apoyar
su desarrollo. Nunca pregunta al arrancar. Los días se cuentan solo en este equipo y no se envían a
ninguna parte.

### Atajos de teclado

| Atajo | Qué hace |
|---|---|
| `Ctrl+E` | Empezar o detener una sesión |
| `Ctrl+Enter` | Aplicar los cambios |
| `Ctrl+S` / `Ctrl+O` | Guardar los ajustes en un archivo / abrir un archivo con ajustes |
| `Ctrl+1` ... `Ctrl+4` | Abrir Simulación, En vivo, Conexiones o Herramientas |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Página siguiente / anterior |
| `Ctrl+,` | Abrir los Ajustes |
| `Ctrl+F` | Buscar en esta página |
| `Ctrl+L` | Mostrar u ocultar el registro |
| `Ctrl+B` | Plegar o desplegar el panel de la izquierda |
| `Ctrl+M` | Marcar un fallo mientras hay una sesión en marcha |
| `Ctrl+T` | Mostrar u ocultar la ventana pequeña de la sesión (aparece mientras hay una en marcha) |
| `Ctrl++` / `Ctrl+-` / `Ctrl+0` | Más grande, más pequeño, tamaño normal |
| `F1` | Ayuda de esta página |
| `Shift+F10` | En una tabla: el menú de la fila |

**Cambiarlos.** Pulse el cuadro junto a una acción en Ajustes > Atajos de teclado y después las teclas.
`Backspace` quita un atajo. Los que pertenecen a la propia ventana, como `F1` y `Ctrl+F`, se quedan como
están.

**Desde un juego u otro programa.** La misma página activa atajos que funcionan mientras otro
programa está delante: empezar o detener una sesión, la ventana pequeña de la sesión, marcar un
momento de fallo (`Alt+Shift+M` en Windows, `Ctrl+Alt+M` en Linux) y tres redes. Cada uno necesita
dos de `Ctrl`, `Alt` y `Shift` (`Alt+Shift+S` empieza y detiene en Windows, `Ctrl+Alt+S` en Linux).
Están desactivados hasta que se activan, porque mientras Bean Network Tester está en marcha los
demás programas no reciben esas teclas.

En Linux con Wayland decide el escritorio: al activarlos puede abrir una ventana propia para
añadirlos y asignar una combinación distinta de la suya. Los Ajustes muestran la que asignó. El
escritorio los asigna solo a los programas de su menú de aplicaciones, así que activarlos también
añade allí Bean Network Tester, y al desactivarlos se ofrece quitarlo. Ubuntu 24.04 no puede
asignarlos en Wayland.

### Herramientas

<p align="center">
  <img src="docs/window-tools.png" alt="La página Herramientas: trece herramientas en cuatro grupos" width="820">
</p>

Ayudas para las preguntas que surgen antes o durante una prueba. No hace falta una sesión. Una
herramienta sigue trabajando mientras se mira otra página, y sus últimos resultados se quedan hasta
cerrar el programa. La estrella de una herramienta la mantiene arriba en la lista.

**Red**

- **Ping** - Comprueba si una dirección responde y cuánto tarda.
- **NAT y STUN** - Muestra cómo cambia su dirección el router y si otros pueden llegar hasta usted.
- **Escaneo de puertos** - Comprueba qué puertos están abiertos en la dirección que escriba.
- **Dispositivos** - Encuentra los dispositivos de su red local.

**Casa y juegos**

- **¿Dónde está el problema?** - Dice si falla el router, el proveedor, el DNS o el servidor.
- **Lag con carga** - Mide cuánto sube el ping mientras alguien descarga archivos.
- **Comparar servidores** - Hace ping a varios servidores a la vez y señala el más rápido.

**Este equipo**

- **Sockets abiertos** - Muestra los puertos abiertos y los programas que los usan.
- **Salud TCP** - Muestra el retardo de las conexiones que elija y cuántos datos hubo que reenviar.
- **¿Está libre un puerto?** - Dice si un puerto de este equipo está libre para que lo use un programa.
- **Adaptadores** - Muestra las direcciones, puertas de enlace, servidores DNS y velocidad de cada
  adaptador de red, y el proxy.

**Este programa**

- **Probador de filtros** - Muestra qué captura un filtro antes de usarlo.
- **Diagnóstico** - Datos del programa y del sistema para un informe de error.

<details>
<summary><b>Más sobre cada herramienta</b></summary>

- **Dispositivos** - ¿qué más hay en su red? Elija la red y pulse **Escanear**. En unos diez
  segundos, cada dispositivo encendido y conectado es una fila, también el que no responde a los
  pings: su nombre, dirección, fabricante, tiempo de respuesta y dirección MAC. El programa
  recuerda los dispositivos encontrados solo en este equipo, en
  `bean_network_tester_devices.json`, junto a sus ajustes. Un dispositivo visto por primera vez en
  esta red en las últimas 24 horas aparece marcado como **nuevo**. Haga clic derecho en una fila
  para dar un nombre propio al dispositivo, hacerle ping o escanear sus puertos. **Olvidar
  dispositivos...** borra todo de una vez. Una red con más de 1022 direcciones se escanea solo
  alrededor de este equipo (254 direcciones). **Guardar CSV** escribe las filas en un archivo:
  contiene las direcciones MAC y los nombres que usted ha dado, así que revíselo antes de pasarlo
  a alguien.
- **¿Dónde está el problema?** - ¿es este equipo, el router, el proveedor o la propia página?
  Pulse **Comprobar** y lea la frase en negrita: dice dónde se corta la conexión y qué hacer. Un
  punto que calla mientras responden los que están detrás no se considera un fallo. La
  comprobación sigue hasta **Detener**, también mientras se mira otra página, y anota cada corte de
  dos rondas seguidas o más (normalmente unos cuatro segundos) con su inicio, su fin y su
  duración. **Copiar resultados** da la lista para el proveedor.
- **Lag con carga** - ¿el juego va a tirones en cuanto alguien de la casa ve una película? Pulse
  **Medir**: primero se mide la línea tranquila, luego la herramienta le pide que inicie una
  descarga grande y mide la línea ocupada. El resultado dice cuánto más tardan entonces las
  respuestas. La herramienta no descarga nada.
- **Comparar servidores** - ¿Fráncfort, Varsovia o Estocolmo? Escriba hasta 20 servidores y pulse
  **Comparar**. Se pregunta a todos en el mismo instante, dos veces por segundo, y el mejor queda
  arriba. La puntuación es el tiempo medio en ms, más el jitter, más 10 por cada uno por ciento de
  respuestas perdidas. A un servidor que no responde a los pings se le pregunta con una conexión
  TCP.
- **Sockets abiertos** - todos los sockets TCP y UDP de este equipo, como `netstat -ano`, sin
  necesidad de sesión: qué está escuchando, qué está conectado, su estado (LISTEN, ESTABLISHED,
  TIME_WAIT...) y el programa que lo posee. Sirve para ver en qué puerto escucha la aplicación antes
  de deteriorarla, o qué programa ocupa un puerto. La tabla se lee al abrir la herramienta y al
  pulsar **Actualizar**, y con **Actualizar automáticamente** cada 1, 2 o 5 segundos mientras está a
  la vista. Se puede buscar igual que en la tabla de conexiones (`lport:8080`, `state:listen`,
  `proc:chrome`), y con el botón derecho sobre una fila se puede apuntar a su programa, dejarlo en
  paz, o limitar o bloquear su dirección remota. Los nombres de programa se muestran sin derechos de
  administrador.
- **¿Está libre un puerto?** - ¿puede su programa usar un puerto? Escriba un puerto, una lista o
  un rango, como se escriben los puertos en la página Simulación (`8080`, `80, 443`, `9000-9100`), y
  pulse **Comprobar** (o Enter), o **Todos los puertos** para comprobar todos los puertos del 1 al
  65535 (**Detener** lo termina antes). Cada puerto se comprueba para los protocolos y versiones
  de IP marcados (TCP y UDP, IPv4 e IPv6), y se marca como **Libre**, **En uso** (con el programa
  que lo ocupa y su PID) o **Reservado por Windows**: un rango que Windows apartó, la razón
  habitual por la que un servidor no arranca en un puerto que parece no usar nadie. Los rangos son
  por protocolo, así que un puerto puede estar libre para UDP y no para TCP. Para cada puerto, la
  herramienta lo solicita al sistema en la dirección de loopback de este mismo equipo y lo
  devuelve al instante. Quién ocupa un puerto sale de la misma tabla que en **Sockets abiertos**. Con el
  botón derecho sobre una fila se puede apuntar al programa que ocupa el puerto o dejarlo en paz.
- **Adaptadores** - todos los adaptadores de red de este equipo y los ajustes de los que depende
  una prueba, del tipo que imprime `ipconfig /all` (solo Windows). El adaptador por el que sale el
  tráfico de internet aparece arriba, y después los que están activos. Al elegir uno se ven sus
  direcciones con sus prefijos, la puerta de enlace, los servidores DNS, DHCP, la dirección MAC, la
  MTU y la velocidad del enlace. Una nota avisa cuando otro dispositivo usa la misma dirección. La
  lista se lee al abrir la herramienta y al pulsar **Actualizar**. Con el botón derecho sobre una
  puerta de enlace o un servidor DNS se pone su dirección en **Direcciones de servidores** de la
  página Simulación (los puertos de allí se conservan). La primera fila, **Proxy**, muestra si los
  programas pasan por un proxy: los ajustes de esta cuenta (detección automática, un script de
  configuración, un servidor proxy y lo que se salta), el proxy que usan los servicios de Windows
  (WinHTTP) y las variables `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` y `NO_PROXY`. Un programa que
  usa un proxy se conecta al proxy, no a su objetivo: con el botón derecho sobre el servidor proxy
  se limitan los deterioros a su dirección. Un proxy indicado por nombre no se resuelve, y las
  contraseñas que haya en una dirección se ocultan. **"Copiar informe"** copia todos los
  adaptadores y los ajustes de proxy en inglés: el texto contiene las direcciones y las
  direcciones MAC de este equipo.
- **Probador de filtros** - elija un campo de la página Simulación (programas, direcciones o puertos de
  servidores, direcciones o puertos bloqueados), escriba una expresión y un valor, y vea de inmediato si
  coinciden. También muestra qué parte de la expresión seleccionó el valor, qué parte con `!` lo
  excluyó y cómo interpreta el programa lo que se escribió. Un valor que no es una dirección, un
  puerto ni un PID se indica como tal, no como "no coincide". **"Usar en la página Simulación"**
  pone la expresión en ese campo, sustituyendo lo que haya. Lo que se escribe se conserva hasta
  cerrar el programa, incluso si se cambia el idioma.
- **Diagnóstico** - por qué no empieza una sesión, sin consola. Ejecuta las mismas comprobaciones
  que `--doctor` (derechos de administrador, el controlador WinDivert, restos en la carpeta
  temporal...) y marca cada una como OK, Aviso o Problema. **"Limpiar el controlador"** descarga
  un controlador WinDivert que se quedó cargado (solo administrador, nunca durante una sesión).
  **"Copiar informe del entorno"** copia la línea de `--version` y la salida de `--doctor`, lista
  para pegar en un informe de error. El informe incluye rutas de carpetas, y una ruta puede
  contener el nombre de usuario de Windows. Marque **"Añadir adaptadores de red"** o **"Añadir
  ajustes de proxy"** para incluir también en el informe los adaptadores o el proxy: ambas
  opciones están desactivadas hasta que se marquen, porque las direcciones dicen en qué red está
  este equipo.

</details>

**Qué envían las herramientas.** Solo **Ping**, **NAT y STUN**, **Escaneo de puertos**,
**Dispositivos**, **¿Dónde está el problema?**, **Lag con carga** y **Comparar servidores** envían algo
por la red, cada una solo después de pulsar su botón y como mucho hasta "Detener". **Ping** envía
solicitudes de eco a la dirección que se escribe. **NAT y STUN** envía unas pocas solicitudes a los dos
servidores que se escriben y pequeños paquetes de prueba a la propia dirección pública de esta red.
**Escaneo de puertos** se conecta a los puertos que se eligen en la dirección que se escribe.
**Dispositivos** pregunta a cada dirección de la red elegida si hay allí un dispositivo, luego hace ping
a los que encuentra y busca sus nombres. **¿Dónde está el problema?** pregunta al router, a la red del
proveedor, a 1.1.1.1 (Cloudflare), a 8.8.8.8 (Google), al servidor DNS y al servidor que se escribe.
**Lag con carga** hace ping a 1.1.1.1 o a 8.8.8.8. **Comparar servidores** pregunta a los servidores que
se escriben. Solo se deben escanear equipos y redes que se tenga permiso para probar.

## Todas las opciones explicadas

Los nombres son los de la ventana. La opción de la línea de comandos de cada uno está en
[Todos los parámetros de la CLI](#todos-los-parámetros-de-la-cli).

**Tráfico** (pestaña Objetivo) - qué tráfico capturar. Opciones: ambos sentidos (TCP+UDP+ICMP), solo
saliente, solo entrante, solo TCP, solo UDP, solo ICMP (ping), solo loopback (127.0.0.1/::1, para
probar la comunicación entre procesos locales). Cada filtro abarca **IPv4 e IPv6**. (Si el ping "no
reacciona", casi siempre es porque el filtro elegido no incluye ICMP.)

**El tráfico de loopback cuenta como subida.** Windows entrega ambos sentidos de una conversación
entre dos programas de este equipo como salientes, sea cual sea el filtro elegido. Para ese tráfico,
**Descarga**, la columna de descarga del plan y **El router olvida tras** no tienen
ningún efecto, y tampoco los valores principales cuando la subida tiene valores propios. El límite
de **Subida** se aplica a ambos sentidos en conjunto, y un programa elegido se ve afectado solo en
lo que envía. Con el filtro de loopback, el programa lo indica cuando se aplican esos ajustes.

Para acotar por puerto, use **Puertos de servidores**, que entiende listas, rangos y exclusiones
(`80,443,8000-8100`, `!53`).

La clase de tráfico se aplica al inicio de una sesión, así que mientras hay una en marcha queda
**bloqueada**: detenga la sesión, elija otra y empiece de nuevo.

**Cortar: Internet** (pestaña Bloqueo y NAT, modo LAN en la línea de comandos) - rechaza el tráfico
desde y hacia direcciones públicas (de internet) y deja pasar la red local: 10.0.0.0/8, 172.16-31.x,
192.168.x, loopback, enlace local y CGNAT. Simula "la LAN funciona, internet no": una prueba de cómo
se comporta la aplicación sin acceso a internet (p. ej. sin puerta de enlace/WAN, con un portal
cautivo).

**Cortar: La red local** - su reverso, en la misma lista. Descarta el tráfico desde y hacia esas
mismas direcciones locales y deja funcionar internet, de modo que se puede probar una aplicación que
habla con un servidor de intranet, un NAS o una impresora mientras la WAN va bien. Hay dos cosas que
no hace, y ambas importan:

- **El loopback sigue funcionando.** 127.x y `::1` pasan en ambos casos, así que un servidor de
  desarrollo local, una base de datos en la propia máquina y cualquier cosa que use el loopback para
  hablar consigo misma quedan intactos. Es deliberado: que la propia máquina hable consigo misma no
  es "la red local".
- **El router está en la red local.** Si el PC pregunta al router por el DNS, la resolución de
  nombres deja de funcionar con él, y entonces internet parece roto aunque el tráfico de internet
  esté pasando. Si eso molesta, use un resolvedor público mientras prueba esto.

Un archivo de ajustes o la línea de comandos pueden definir las dos cosas a la vez. Está permitido y
corta todo salvo el loopback: el programa lo indica en el registro, y cada uno de los dos contadores
informa de su propia mitad.

**Programas** - limita el efecto a las aplicaciones elegidas: nombre de proceso (p. ej.
`chrome.exe`), PID, una lista separada por comas, rango de PID, comodín o expresión regular. Véase la
[sintaxis de filtros](#sintaxis-de-filtros-proceso--ip--puerto). El resto del tráfico de la máquina
queda intacto. Campo vacío = todo el tráfico.

**Límite de velocidad** - rendimiento máximo por separado para la descarga (entrante) y la subida
(saliente), en KB/s. 0 = sin límite. El ping son paquetes pequeños, así que un límite de velocidad
apenas lo cambia: para probar el límite, use una descarga de archivo. Un valor positivo siempre
limita algo: un límite extremadamente pequeño (por debajo de 1 B/s) se sube a 1 B/s, no se convierte
silenciosamente en "sin límite".

**Unidad de velocidad** (Ajustes) - si la página En vivo, el gráfico y el
indicador junto a estos dos campos muestran la velocidad en `KB/s`, `Mbit/s` o `MB/s`. Cambia lo
que se LEE, nunca lo que se escribe: los propios límites siguen en KB/s, porque es el número que
llevan un archivo de configuración guardado, el programador de rendimiento, los escenarios
incluidos, `--down`/`--up` y la salida NDJSON. Al elegir una unidad aparece un `(= 8.39 Mbit/s)` en
gris junto al campo, de modo que se puede escribir el número que quiere la herramienta mientras se
lee el número con el que se vende el enlace.

> **`K` aquí es 1024, y un megabit es un millón decimal**: las dos convenciones no se compensan, así
> que 1024 KB/s son **8,39 Mbit/s**, no 8. Es la conversión honesta, no un error de redondeo: un
> byte son 8 bits, `1024 x 1024 x 8 = 8 388 608` bits por segundo, y megabit significa 10^6 bits en
> todos los sitios donde se vende un enlace. Divida entre 8,39, no entre 8, cuando quiera que un
> límite coincida con una velocidad anunciada.

**Búfer del enlace** - la capacidad del búfer del enlace para un límite de velocidad, en
milisegundos (0 = búfer ilimitado). Fija cuánto retardo de cola puede acumularse en un enlace con la
velocidad limitada antes de que empiece a descartar el exceso (bufferbloat). Sin este búfer, el
token bucket podía "desbocarse" decenas de segundos hacia el futuro: los paquetes llevaban un
retardo extremo, y subir el límite en mitad de una sesión (p. ej. un paso de programación de "el
enlace se recupera") no tenía efecto, porque la acumulación se tragaba todos los pasos más rápidos.
Con un búfer de `N` ms, el retardo queda acotado a ~`N` ms, el exceso se contabiliza como "Por
encima del límite de velocidad" (un contador aparte, que no es "Perdidos al azar" ni "Desbordamiento
de cola"), y tras subir el límite el rendimiento se recupera en ~`N` ms. Por defecto 1000 ms. Solo
está activo si hay un límite de descarga/subida o una programación definidos. El tiempo en el búfer
se suma a *Latencia*, como en un enlace real: con 200 ms de latencia y un búfer lleno de 150 ms, un
paquete llega al cabo de unos 350 ms.

**Latencia y orden de los paquetes** - *Latencia*: cuántos ms añadir a cada paquete.
*Jitter*: variación aleatoria del retardo (+/- ms), que hace que el ping salte y que los paquetes se
reordenen. Hay tres cosas que conviene saber:

(0) **El ping sube aproximadamente el doble de la latencia fijada.** El retardo se añade a cada
paquete, y con el filtro de tráfico bidireccional predeterminado eso afecta tanto a la petición como
a la respuesta, de modo que `--latency 100` se manifiesta como unos +200 ms de ping (medido:
`--latency 200` llevó un ping de loopback de menos de 1 ms a ~408 ms). Elija la mitad del ping que
quiera. El jitter **no** se duplica del mismo modo: cada paquete saca su propio valor, así que la
oscilación crece unas 1,4 veces, y llega a 2 solo en los extremos. Los perfiles integrados están
ajustados así: `Satellite (geostationary)` lleva 340 ms y entrega el ping de ~680 ms que tiene un
enlace geoestacionario real.

(1) el jitter añade un retardo aleatorio independiente a cada paquete, de modo que los paquetes
pueden adelantarse unos a otros en la cola: el jitter **reordena paquetes** por naturaleza (una red
real hace lo mismo).
(2) Las oscilaciones negativas se recortan a cero, así que cuando el jitter es **mayor que la
latencia**, el retardo medio añadido sube por encima de la propia latencia (p. ej. con latencia 0 y
jitter 50 ms, aproximadamente la mitad de los paquetes no tiene retardo y la media es de ~12 ms, no
0). Cuando la latencia es mayor que el jitter, el efecto es despreciable.

*Probabilidad del pico* y *Tamaño del pico*: un pico también es latencia, una ocasional
grande. Con la probabilidad dada, añade un retardo extra (ms) a **un solo paquete**, que es como
llega en realidad el "lag" momentáneo. La probabilidad es por paquete y se aplica **en cada
sentido**, de modo que un viaje de ida y vuelta la sufre aproximadamente el doble de veces de lo que
sugiere el número.

**Probar la entrega fuera de orden** - para esto sirve la pareja de picos. Un paquete con pico llega
después de paquetes que se enviaron más tarde que él, así que *Probabilidad del pico* y *Tamaño del
pico* reordenan el tráfico **sin** emborronar el retardo de todos los demás paquetes como hace el
jitter, lo cual importa cuando lo que se prueba es un protocolo UDP que debe sobrevivir por sí mismo
al reordenamiento: un juego, QUIC, telemetría, voz. Fije un tamaño de pico mayor que el intervalo
entre sus paquetes, o nada adelantará a nada.

Si eso ha ocurrido de verdad es una cuestión distinta de si se configuró, así que la herramienta lo
cuenta: **Desordenados** en la página En vivo (y `packets_reordered` en el CSV de
estadísticas). Un 0 con un pico definido significa que el tráfico era demasiado escaso para que
algún paquete adelantara a otro, no que el ajuste se ignorara. El recuento es por sentido, de modo
que dos conexiones ocupadas pueden adelantarse mutuamente sin que ninguno de los extremos vea nada
fuera de orden.

**Degradaciones** - *Pérdida*: porcentaje de paquetes que desaparecen sin dejar rastro (un 5 % ya es
una red claramente defectuosa). *Corrupción*: porcentaje de paquetes con un bit de datos invertido,
que afecta **solo a los paquetes que llevan carga útil**. Los paquetes sin datos (p. ej. un ACK
puro, un SYN) no tienen nada que invertir, así que pasan intactos y **no se cuentan como
corrompidos**. *Duplicación*: porcentaje de paquetes enviados dos veces.

**Pérdidas seguidas** - los enlaces reales rara vez pierden paquetes de uno en uno. Un
horno de microondas, un ascensor o un cambio entre transmisores se llevan la conexión por un
instante, y todo lo que se envía en ese instante se pierde. Este campo indica cuántos paquetes se
pierden seguidos **de media**, mientras que *Pérdida* sigue decidiendo cuánto se pierde en total.
Importa más de lo que parece: un 5 % repartido es algo que la mayoría de las conexiones absorbe,
mientras que ese mismo 5 % en tandas de veinte detiene una transferencia, rompe una conexión activa
y manda a la aplicación por su camino de reconexión. Con 0 la pérdida se reparte de manera uniforme,
que es lo que hacía la herramienta antes de que existiera este ajuste.

Hay dos límites que conviene conocer, y el registro indica ambos al aplicar los ajustes. Una pérdida
muy alta no puede llegar en tandas muy cortas, porque tandas tan cortas dejan muy poco espacio entre
ellas, así que la ejecución indica lo que realmente entregará. Y una tanda larga separa mucho las
tandas, de modo que una sesión corta puede no ver ninguna. Cada sentido tiene sus propias tandas,
así que una tanda de veinte significa veinte seguidos en ese sentido, y con valores propios para la
subida el registro indica ambos límites también para la subida. Con 100 % de pérdida se pierden
todos los paquetes, así que la longitud de la tanda no cambia nada.

**Cortes del enlace (flapping)** - pérdida total cíclica del tráfico: *Un corte cada* tantos
segundos, el enlace está caído durante el porcentaje de tiempo indicado (*Porcentaje de caída*).
Simula una conexión intermitente. Esto **no** es lo mismo que las pérdidas seguidas: el flapping es
un ciclo fijo que se puede predecir, mientras que las tandas anteriores son aleatorias y cortas, en
medio de un tráfico por lo demás normal.

**¿Qué servidores?** - *Direcciones de servidores* y *Puertos de servidores*: afecta solo al tráfico
desde y hacia los servidores elegidos. Ambos campos aceptan listas, rangos, CIDR, comodines,
comparaciones, exclusiones y expresiones regulares. Véase la [sintaxis de
filtros](#sintaxis-de-filtros-proceso--ip--puerto). P. ej. direcciones
`10.0.0.1-10.0.0.50,!10.0.0.7`, puertos `80,443,8000-8100`. Vacío = cualquiera.

**Router y conexiones** (pestaña Bloqueo y NAT):
- *Intentos de conexión perdidos* - porcentaje de paquetes de apertura de conexión descartados.
  Simula una conexión que no llega a establecerse (pruebas de reintento), útil para pruebas desde
  detrás de un NAT.
- *Paquete más grande* - descarta los paquetes mayores de N bytes. Reproduce un "agujero negro de
  MTU" de túneles/VPN/detrás de un NAT (los pequeños pasan, los grandes desaparecen). 0 =
  desactivado.
- *El router olvida tras* - si una conexión permanece en silencio más de N segundos, se descarta el
  siguiente paquete entrante (la asignación "desaparece"). Una prueba de keep-alive. 0 =
  desactivado.
- *Dejar entrar solo respuestas a lo que envió este equipo* - descarta lo que entra sin invitación,
  como hace un router doméstico: el UDP solo entra desde una dirección y un puerto a los que este
  equipo envió primero, desde el mismo puerto, y una conexión TCP solo si este equipo intentó
  abrirla. Las respuestas y las conexiones ya abiertas pasan, igual que loopback y DHCP. Sirve para
  comprobar si una llamada entre pares o un juego multijugador sigue conectando cuando el otro lado
  no puede iniciar la conversación. *Dejar entrar respuestas de cualquier puerto de una dirección*
  deja responder a cualquier puerto de esa dirección, como hacen algunos routers. Apúntelo al equipo
  con el que prueba (*Direcciones de servidores*): sin destino también detiene a cualquier otro
  equipo que intente llegar primero a este. Se cuenta como "Rechazados por el router".
- *Conexiones cortadas* - la probabilidad de que un paquete corte su conexión TCP (RST). Fuerza
  reconexiones. **Solo TCP** (RST es un concepto de TCP, UDP no se puede "cortar": use pérdida o
  link flapping). *Un corte dura* tantos segundos: ese tiempo queda bloqueada la conexión cortada.
  El botón **Cortar conexiones TCP** de la página En vivo corta de una vez todas las abiertas.

**Plan de velocidad** (pestaña Red):
- *Plan* - un límite de velocidad que cambia con el tiempo: `time:download:upload` en KB/s, separado por
  comas. P. ej. `2:100:0, 2:500:0` = 2 s a 100 KB/s, luego 2 s a 500, en bucle. Cuando el Plan no
  está vacío, **anula** los valores fijos "Descarga" y "Subida", y la ventana los atenúa y lo
  dice. El tiempo de un paso es mayor que 0 y de como máximo 86400 s, y cada velocidad va
  de 0 (sin límite) a 10000000 KB/s, igual que los campos fijos. Un paso fuera de eso se rechaza y se
  nombra.

**Sesión:**
- *Tiempo de ejecución* - pasado este tiempo (segundos o, por ejemplo, `30m`, `1h30m` o `1:30:00`),
  **la sesión se detiene**: vuelve su red normal y el controlador se libera. `0` = sigue hasta que
  se detenga. El equivalente en la CLI es `--duration`. Como la clase de tráfico, se tiene en cuenta
  **solo al inicio** (**Aplicar cambios** no lo toca). El valor se guarda en el archivo de
  configuración y en el comando de reproducción.

**Prueba repetible y escenario:**
- *Semilla* - fije cualquier número para que cada ejecución se aleatorice del mismo modo (un error
  se vuelve reproducible). Vacío = distinto cada vez. Se toma **solo al inicio**, así que queda
  bloqueado mientras una sesión está en marcha.
- *Escenario* - un archivo JSON que cambia ajustes en tiempo real (p. ej. a los 10 s añadir ping, a
  los 20 s cortar). **Volver a empezar tras el último paso** lo repite sin fin. Hay ejemplos en
  `scenarios/` (Wi-Fi de cafetería, móvil LTE->3G, VPN congestionada, DNS que falla, servidor de
  juego sobrecargado, subida interrumpida a medias, backend/API bloqueado). El archivo se elige
  antes de una sesión, así que queda bloqueado mientras hay una en marcha. **Aplicar cambios**
  durante un escenario funciona: véase [Formato del archivo de
  escenario](#formato-del-archivo-de-escenario).
- *Escalera de rutas...* - escribe un escenario para probar llamadas: bloquea uno a uno los caminos
  que toma una llamada por la red y luego los vuelve a abrir. Véase
  [Una escalera de rutas para llamadas](#una-escalera-de-rutas-para-llamadas).

**Redes** - las hay listas, llamadas presets en la línea de comandos, **de la mejor a la peor**: Red
perfecta, Wi-Fi bueno, Red 5G, DSL doméstico (VDSL), LTE / 4G, Satélite (órbita baja), Servidor
lejano (otro continente), Wi-Fi débil, Cafetería (Wi-Fi saturado), Línea doméstica saturada
(bufferbloat), Tren / metro (túneles), Red 3G, Itinerancia en el extranjero, Satélite
(geoestacionario), Wi-Fi en el avión, Módem de 56k, Red pésima, más las propias, guardadas con un
nombre. El programa **arranca en "Red perfecta"**, que no cambia nada, salvo que se active **Abrir
con la última red** en los Ajustes. El menú de una red propia permite cambiarle el nombre,
reemplazarla o eliminarla.

Las inalámbricas también pierden **en tandas** en lugar de un paquete cada vez, porque eso es lo que
hace un enlace de radio: el desvanecimiento, las interferencias y los traspasos se llevan el canal
durante un rato. Las de cable (DSL, módem de 56k) mantienen su pérdida repartida de manera
uniforme, porque allí la pérdida es una cola llena y no una radio que se va.

Sus cifras proceden de mediciones publicadas siempre que existen (medianas de Ookla® Speedtest® para
satélite y móvil, estudios revisados por pares para la reconfiguración de 15 segundos de Starlink,
para el Wi-Fi en vuelo y para cuántos paquetes Wi-Fi se pierden seguidos). Cada cifra está atribuida
en el bloque de comentarios al principio de `beantester/presets.py`, con los autores, el foro y un
DOI, para poder comprobarla en lugar de fiarse. Donde no existe una cifra así (el "Wi-Fi débil" no
es una magnitud medible), el comentario junto al valor lo dice en lugar de inventar una fuente.
Algunos merecen una frase:

- **Satélite (órbita baja)** - modelado sobre Starlink. Su régimen estable es bueno (unos 40 ms de
  ping, 100 Mbit/s). Lo que lo hace distintivo es la reconfiguración cada 15 segundos, que detiene
  brevemente la transmisión y se manifiesta como un pico de latencia ocasional y no como pérdida.
- **Servidor lejano (otro continente)** - un enlace rápido en el que no hay nada roto, solo lejano
  (~120 ms de ping). Es el que deja al descubierto los protocolos charlatanes y el código que da por
  hecho que el servidor está en la puerta de al lado.
- **Línea doméstica saturada (bufferbloat)** - en reposo parece estar bien (20 ms de ping). El
  deterioro es la cola. ⚠️ **Solo muerde cuando la aplicación satura realmente el enlace**, porque
  el búfer forma parte del limitador de velocidad: con un hilo de tráfico de prueba se verá un
  simple enlace de 8 Mbit/s de bajada y 1 Mbit/s de subida, y nada más. Sature la subida de 1 Mbit/s
  y observe cómo el ping sube hacia los dos segundos: el caso de "la videollamada se cae cuando
  alguien empieza una copia de seguridad".
- **Tren / metro (túneles)** - el único preajuste que deja el enlace totalmente caído durante
  segundos seguidos (3 s de cada 30), de modo que la aplicación tiene que **reconectarse**, no
  limitarse a ir más lenta.
- **Wi-Fi en el avión** - el clásico tipo satelital: ~750 ms de ping y 7 % de pérdida, que es la
  mediana medida, no un peor caso. Las aeronaves con equipos de órbita baja más nuevos se comportan
  como "Satélite (órbita baja)".

Una red guardada conserva **cómo es el enlace**: la pérdida, cuánta llega seguida, la corrupción, la
duplicación, la latencia, el jitter, los picos de latencia, los cortes del enlace (flapping), los
límites de velocidad y el búfer. Todo lo demás (los programas, los servidores, el bloqueo, el
router, el plan, la semilla) queda fuera, y al guardar una red se dice qué se deja fuera. **Archivo
de ajustes** > **Guardar todos los ajustes en un archivo...** lo conserva todo. Elegir una red fija
**todos** los valores del enlace a la vez, incluidos los que esa red no menciona: esos vuelven a su
valor por defecto, de modo que "Red perfecta" significa de verdad perfecta. Si reemplazó valores que
se habían escrito, **Recuperar mis valores** los devuelve. Los perfiles guardados por una versión
anterior también están aquí, entre sus propias redes.

En la CLI (`--preset`) se puede indicar una red por su **id canónico** o por un **nombre en
cualquier idioma de la interfaz** (sin distinguir mayúsculas ni diacríticos del polaco:
`"Perfect network"` también funciona). Ids:
`presets.perfect`, `presets.good_wifi`, `presets.5g`, `presets.dsl`, `presets.lte`, `presets.leo`,
`presets.distant`, `presets.weak_wifi`, `presets.cafe`, `presets.bufferbloat`, `presets.metro`,
`presets.3g`, `presets.roaming`, `presets.satellite`, `presets.inflight`, `presets.modem56k`,
`presets.terrible`.

## Sintaxis de filtros (proceso / IP / puerto)

Tres campos, **Programas**, **Direcciones de servidores** y **Puertos de servidores**, hablan el mismo
minilenguaje. La misma sintaxis se usará en cada campo de filtrado que la herramienta incorpore en el
futuro. Funciona de manera idéntica en la GUI y en la CLI (`--target`, `--dst-ip`, `--dst-port`).

### Elementos básicos

| Notación | Significado | Ejemplo |
|---|---|---|
| `a,b,c` | **lista**: coincide cualquiera de los valores | `80,443` |
| `a-b` | **rango**, con ambos extremos **incluidos** | `8000-8100`, `10.0.0.1-10.0.0.50` |
| `>` `<` `>=` `<=` | **comparación** (numérica, en el caso de las IP por el valor de la dirección) | `>1024`, `<=80`, `>10.0.0.5` |
| `!` | **exclusión**: "distinto de" | `!53` |
| `*` `?` | **comodín** (`*` = cualquier secuencia, `?` = un carácter) | `chrome*`, `192.168.1.*` |
| `re:` | **expresión regular** (`re` de Python, sin distinguir mayúsculas) | `re:^chrome\.exe$` |
| `x.x.x.x/n` | **CIDR** (solo en el campo IP) | `192.168.1.0/24`, `2001:db8::/32` |

Un campo vacío = **todo** (sin filtrado). Los espacios alrededor de las comas y de los términos se
ignoran.

### Cómo se combinan los términos

```
matches = (no positive terms OR any positive term matches) AND no "!" term matches
```

Dicho de otro modo: **los positivos suman (OR), las exclusiones restan (AND NOT)**. El orden de los
términos no importa: `80,!53` significa exactamente lo mismo que `!53,80`.

| Entrada | Significa |
|---|---|
| *(vacío)* | todo |
| `443` | solo el puerto 443 |
| `80,443` | solo 80 **o** 443 |
| `!53` | **todo excepto** 53 (no hay ningún término positivo) |
| `!53,!443` | todo excepto 53 y 443 |
| `1000-2000,!1500` | 1000-2000 pero sin 1500 |
| `>1024,!3389` | todo lo que sea mayor que 1024 pero no 3389 |
| `80,443,8000-8100,>9000,!8080` | 80, 443, 8000-8100 y todo lo que sea mayor que 9000, excepto 8080 |

### El campo "Programas"

Un término puede ser un **nombre** o un **PID**, y se pueden mezclar en un mismo campo.

* Un **nombre** (sin `*` y sin `re:`) funciona como una **subcadena sin distinguir mayúsculas**:
  `chrome` encuentra `chrome.exe` **y** `chromedriver.exe`. (Siempre ha funcionado así, y se mantiene
  a propósito para que las configuraciones y los perfiles antiguos sigan funcionando.)
* Un **PID**: un número solo (`12345`), un rango (`1000-2000`) o una comparación (`>1000`).
* Un **comodín** y **`re:`** coinciden con el **nombre** del proceso.
* Las comparaciones `>` `<` `>=` `<=` solo tienen sentido para un **PID** (números). `>chrome` es un
  **error**: la herramienta lo dice explícitamente en lugar de no coincidir en silencio con nada.

```
chrome.exe                     all processes with "chrome.exe" in the name
chrome, !chromedriver          chrome but NOT chromedriver
chrome.exe, firefox.exe        two apps at once
12345                          a specific PID
12345, 6789                    two PIDs
1000-2000                      all processes with a PID in that range
>1000                          all processes with a PID > 1000
firefox*                       a name starting with "firefox"
re:^(chrome|firefox)\.exe$      exactly chrome.exe or firefox.exe
firefox, 12345                 a name and a PID in one field
```

Todos los procesos que coinciden aportan sus puertos locales: el objetivo abarca la **unión** de sus
puertos. El conjunto de puertos se mantiene actualizado durante la sesión a partir de los eventos de
sockets del sistema, de modo que las conexiones nuevas del proceso se detectan en cuanto se abren
(en Linux y en una simulación, la herramienta vuelve a examinar la tabla de sockets varias veces por
segundo).

**Qué significa "sus puertos locales" en la práctica.** Un paquete lleva direcciones y puertos, nunca
el nombre de un programa, así que la herramienta no puede coincidir directamente con "Chrome". Busca
qué puertos **locales** posee el proceso y hace coincidir cada paquete con su puerto local.

Por eso aquí nunca aparece el `443`. Cuando Chrome carga una página, `443` es el puerto del
**servidor**: el extremo de Chrome en esa conexión es un puerto temporal como `15597`, y ese número
pertenece a un solo proceso a la vez, de modo que su tráfico se detecta con exactitud.

Unos pocos puertos funcionan de otra manera. mDNS (5353), SSDP (1900) y DHCP (67/68) los mantienen
varios programas a la vez, porque así es como los programas encuentran dispositivos en la red. Allí
el número de puerto ya no dice de quién es el tráfico, así que es todo o nada: o se deteriora todo lo
que pasa por ese puerto o no se deteriora nada. El registro lo indica cuando ocurre y nombra cuál de
las dos situaciones se aplica. El tráfico ordinario no se ve afectado.

### El campo "Direcciones de servidores"

Se admiten **IPv4 e IPv6**. Una regla nunca coincide con una dirección de la otra familia: una regla
IPv4 no detectará una dirección IPv6 y viceversa (se pueden mezclar sin problema en un mismo campo).

```
1.2.3.4                        one address
1.2.3.4, 8.8.8.8               two addresses
10.0.0.1-10.0.0.50             a range (both ends inclusive)
10.0.0.1-10.0.0.50, !10.0.0.7  a range with a hole
192.168.1.0/24                 a whole subnet (CIDR)
192.168.1.*                    the same via wildcard
!8.8.8.8                       everything except 8.8.8.8
>10.0.0.5                      addresses "greater" than 10.0.0.5
2001:db8::/32                  an IPv6 subnet
2001:db8::1-2001:db8::ff       an IPv6 range
10.0.0.0/8, 2001:db8::/32      IPv4 and IPv6 in one field
re:^10\.                        anything starting with 10.
```

La notación de la dirección no importa: `2001:0db8:0000:0000:0000:0000:0000:0001` y `2001:db8::1` son la
misma dirección para la herramienta.

### El campo "Puertos de servidores"

```
443                            one port
80,443                         a list
8000-8100                      a range (both ends inclusive)
>1024                          high ports
<=1024                         privileged ports
!53                            everything except DNS
80,443,8000-8100,!8080         a mix
```

El rango permitido es **0-65535**. `99999` es un error, no se omite en silencio.

### Expresiones regulares (`re:`)

El prefijo `re:` es **obligatorio**: sin él, un término es un valor simple. De ese modo `chrome.exe` es
un nombre de archivo (un punto es un punto), no un patrón de expresión regular.

| Patrón | Encuentra |
|---|---|
| `re:^chrome` | nombres que empiezan por `chrome` |
| `re:^chrome\.exe$` | **exactamente** `chrome.exe` (no `chromedriver.exe`) |
| `re:^(chrome\|firefox)\.exe$` | exactamente `chrome.exe` o `firefox.exe` |
| `re:(node\|python)` | nombres que contienen `node` o `python` |
| `re:^\d+$` | (en un campo de puerto/PID) un número solo |
| `re:^10\.` | (en un campo de IP) direcciones que empiezan por `10.` |
| `!re:^chrome` | **todo excepto** los nombres que empiezan por `chrome` |

Los patrones **no distinguen mayúsculas** y buscan una coincidencia en cualquier posición
(`re.search`): para una coincidencia de principio a fin, use `^` y `$`.

**Una coma dentro de una expresión regular debe escaparse con una barra invertida** (`\,`), porque la
coma separa términos:

```
re:^ch.{1\,8}e\.exe$          correct - {1,8} with a backslash before the comma
re:^ch.{1,8}e\.exe$           WRONG - it is split into "re:^ch.{1" and "8}e\.exe$"
```

Las dos mitades son patrones válidos, así que no aparece ningún aviso: el campo coincide en
silencio con otra cosa.

### Casos que hacen tropezar

* **`chrome` también encuentra `chromedriver`, pero `chrome.exe` no.** Un nombre simple es una
  *subcadena*: el texto "chrome" aparece en `chromedriver.exe`, pero el texto "chrome.exe" no (allí
  es `chrome` + `driver.exe`). Así que `chrome.exe` -> solo `chrome.exe`. `chrome` -> `chrome.exe`
  **y** `chromedriver.exe`.
* **`chrome*` es más amplio de lo que parece.** El asterisco es "cualquier secuencia", así que
  `chrome*` encuentra `chromedriver.exe` exactamente igual que `chrome`. ¿Se quiere exactamente una
  aplicación? Use `re:^chrome\.exe$` o añada una exclusión: `chrome, !chromedriver`.
* **`8*` en un campo de puerto es un comodín sobre el texto del número**, así que encuentra `8`, `80`,
  `8080` y `8443`, pero **no** `443`. Casi siempre se quería un rango: `8000-8999`. Use los comodines
  de puerto con intención.
* **`80,443,!8080` es simplemente `80,443`.** Una exclusión que no recorta nada no es un error, solo
  es inútil.
* **`!53` también abarca el tráfico sin puerto** (p. ej. ICMP/ping). "Todo excepto 53" significa
  literalmente "todo lo que no es el puerto 53", y un paquete ICMP no es el puerto 53. Si solo se
  quiere TCP/UDP, elija otra clase en **Tráfico**.
* **`80,!` es un error**: un `!` necesita algo detrás. Un hueco vacío entre dos comas se omite,
  así que `80,,443` se lee como `80,443`. Un **campo entero** vacío significa "todo".
* **IP y puerto se combinan con AND.** `IP=10.0.0.0/8` + `port=443` significa "tráfico hacia la red
  10.x **y al mismo tiempo** por el puerto 443". ¿Se quiere "uno u otro"? Deje vacío el otro campo y
  haga dos ejecuciones.
* **`>chrome` es un error.** Las comparaciones funcionan con números (PID), no con nombres.
* **`2000-1000` es un error** (rango invertido), no un conjunto vacío.
* **Un comodín no es una expresión regular.** En `chrome*` el asterisco significa "cualquier
  secuencia". En `re:chrome*` significa "la letra `e` repetida 0 o más veces". Si se escribe `re:`,
  se escribe una expresión regular.
* **Una repetición dentro de una repetición se rechaza por demasiado lenta**, por ejemplo
  `re:^(\w+)+$` o `re:^([0-9:]+)+$`. Un patrón así puede tardar segundos con un solo nombre o una sola
  dirección que casi coincide, y una dirección se comprueba en cada paquete. Escriba la repetición una
  sola vez: `re:^\w+$`.

Cada error de sintaxis se notifica **de inmediato**: en la GUI el campo se pone en rojo con el motivo
debajo (en el idioma de la interfaz), y la CLI termina con un `error: ...` legible, nunca con un
silencioso "nada funciona".

## Estadísticas (qué significan los contadores)

La página En vivo cuenta en tres grupos. Todos los números son sumas desde el inicio de la sesión.

| Daños aleatorios | qué cuenta |
|---|---|
| Perdidos al azar | descartados por **Pérdida** |
| Series de paquetes perdidos | en cuántas series llegó esa pérdida (véase "Pérdidas seguidas") |
| Corrompidos, Duplicados | paquetes con un bit cambiado, paquetes enviados dos veces |
| Desordenados | paquetes que salieron en otro orden del que llegaron |
| Corte del enlace, Retrasados por un corte | descartados por un corte, o retenidos por él y entregados más tarde |

| Límites y bloqueos | qué cuenta |
|---|---|
| Por encima del límite de velocidad | descartados por el búfer lleno de un límite de velocidad. Es normal cuando un programa envía más de lo que el límite deja pasar |
| Bloqueados, Internet cortado, Red local cortada | descartados por lo que se bloqueó o se cortó |
| Olvidados por el router, Rechazados por el router | llegaron tarde (**El router olvida tras**), o llegaron sin invitación (**Dejar entrar solo respuestas a lo que envió este equipo**) |
| Demasiado grandes, Intentos de conexión perdidos | descartados por **Paquete más grande** y por **Intentos de conexión perdidos** |
| De conexiones cortadas, Conexiones cortadas | paquetes de una conexión cortada, y cuántas se cortaron |

| Perdidos por este programa | qué cuenta |
|---|---|
| Desbordamiento de cola | este programa no dio abasto |
| Envío fallido | capturados, pero la conexión se cayó o el controlador los rechazó |
| Descartados al detener | seguían esperando cuando la sesión se detuvo |

El último grupo es este programa perdiendo sus paquetes, no la red que se imita. **No** forma parte de
"No entregados". Cuando uno de estos contadores no es cero, parte de la pérdida que se mide es nuestra.

**Copiar.** Al señalar un contador aparece a su lado un botón para copiarlo. La pestaña
Detalles de la sesión tiene uno junto a cada valor, y **Copiar todo** copia los detalles y todos los
contadores como texto. Contiene el nombre y las direcciones de este equipo, así que revíselo antes de
pasarlo a alguien.

### Reproducir un error (la pestaña "Detalles de la sesión")

Diseñado para que, tras un error, se puedan recrear exactamente las mismas condiciones:

- **Semilla** - aunque se deje vacío el campo Semilla, el programa sortea y recuerda una
  semilla concreta. Escríbala más tarde en el campo Semilla y vuelva a ejecutar para obtener los
  mismos sorteos.
- **Cortes repetibles** - el patrón de cortes del enlace se mide desde el inicio de la sesión, de
  modo que con los mismos ajustes se repite de forma idéntica entre ejecuciones (no depende del reloj
  del sistema).
- **Qué reproduce la semilla** - la semilla reproduce las **decisiones** del motor (qué paquetes se
  descartan, se corrompen, se duplican, cuánto se retrasan), no el **número de paquetes**. El tráfico
  que cruza el enlace depende de lo que hagan las aplicaciones y el sistema en ese momento, así que
  dos ejecuciones con la misma semilla dan las mismas *proporciones* (p. ej. 15,8 % de pérdida en
  ambas), pero no contadores idénticos al paquete. Para comparaciones en CI, use tasas (%), no
  recuentos brutos de paquetes.
- **Inicio, Duración, No entregados, Máximo de paquetes en espera, Máximo de bajada/subida** - una
  imagen rápida de la ejecución.
- **Qué cuenta "No entregados"** - la proporción del tráfico al que se apuntó que **esta
  herramienta** descartó, por **cualquier** motivo que se definió: la pérdida al azar, el límite de
  velocidad, el bloqueo, lo que se cortó, los cortes del enlace, las conexiones cortadas y el
  router. Con programas o servidores elegidos, solo cuenta su tráfico, de modo que otras
  aplicaciones no pueden diluirlo. Los paquetes que descartó la **herramienta** quedan excluidos a
  propósito: "Desbordamiento de cola", "Descartados al detener" y "Envío fallido" son fallos suyos,
  no del enlace, y tienen sus propios contadores. El `effective_loss_pct` del informe es el mismo
  número, junto a `packets_in_scope`.
- **Espera más larga en el controlador** - lo más que un paquete llevaba **ya** esperando dentro de
  WinDivert cuando esta herramienta lo recibió. Se mide, no se estima: el controlador marca cada
  paquete con una hora de captura, y la herramienta lo muestrea 20 veces por segundo. En una máquina
  ociosa es una fracción de milisegundo (medido aquí: 0,05-0,16 ms). Si crece, la herramienta está
  añadiendo retardo que no aparece en ningún otro contador, porque ocurre en la cola del
  controlador, antes de la suya, y cuando llega a 50 ms lo dice encima de la página, en el registro
  y en la lista de eventos. En blanco con `--simulate`, que no tiene controlador.
- **Mide este equipo, no internet.** La herramienta ve los paquetes que cruzan la pila de
  red de este equipo, así que un paquete perdido fuera, en la red (la respuesta que nunca volvió),
  nunca llega aquí y nada aquí puede contarlo. Un ping limpio de 30 paquetes que pierde una respuesta
  muestra **59** paquetes en la fila de la conexión y **cero** descartes, y ambos números son
  correctos: salieron 30 peticiones, volvieron 29 respuestas y la herramienta no rompió ninguna. La
  pérdida de extremo a extremo es para lo que sirven las cifras de la propia aplicación (o el "Lost"
  de `ping`).
- **Descargado, Subido, Datos transferidos** - cuántos datos recibió y envió el programa desde el
  inicio, con la velocidad media. (El informe
  también tiene "attempted MB": cuánto quería enviar la aplicación antes de restar las pérdidas y
  los límites.)
- **Eventos** - con la hora de cada uno: inicio, ajustes cambiados, pasos del escenario, conexiones
  cortadas y sus momentos de fallo con sus notas.
- **Marcar fallo** - púlselo justo cuando vea el error. Anota la hora, y se pueden añadir unas
  palabras.
- **Copiar para el informe del fallo** - un texto para el gestor de incidencias: la red con sus valores,
  cada cambio con su hora, los fallos con sus notas y un comando para cada red en la que se vio un
  fallo. No incluye el nombre ni las direcciones de este equipo.
- **Guardar informe de reproducción...** - un único archivo JSON con todo: semilla, todos los ajustes,
  contadores, métricas, registro de eventos, conexiones y un **comando de CLI listo** que recrea las
  condiciones. También registra **la cola de WinDivert detrás de la que se ejecutó la sesión**
  (`session.driver_queue`: longitud, tiempo y tamaño). Es el búfer propio del controlador, anterior
  al de esta herramienta, y los tres valores son techos, no un retardo fijo: mientras la herramienta
  va al ritmo, los paquetes apenas esperan en ella (véase **Espera más larga en el controlador**
  más arriba). Solo se llena cuando la herramienta se queda atrás. Entonces los paquetes
  esperan más, y cuando se llena del todo el controlador los descarta antes de que esta herramienta
  los vea. Una cola menor no eliminaría esa espera, la convertiría en paquetes perdidos que ningún
  contador puede mostrar, así que la herramienta deja en paz los ajustes propios del controlador. Un
  informe de una máquina que no se tiene delante dice qué cola produjo sus números. Los mismos tres
  valores van al registro al inicio.
- **Copiar comando de CLI** - directamente al portapapeles: `BeanNetworkTester.exe --seed ... --loss ...
  --duration ...` (el comando se adapta a la compilación: desde el repositorio se obtiene
  `python bean_network_tester.py ...`).
- **Qué describen el informe y el comando** - la última sesión, no el formulario: los ajustes con
  los que empezó, actualizados por cada **Aplicar cambios**, con su semilla y su escenario
  (`--scenario`, más `--loop` si se repitió en bucle). Un cambio que se escribió pero no se aplicó
  queda fuera, y lo mismo ocurre con una red elegida después de la sesión. Durante un escenario,
  **Aplicar cambios** pasa a ser la base sobre la que se construyen sus pasos posteriores, así que
  el comando también recoge esos ajustes. Un escenario que viene con el programa se nombra a partir
  de la carpeta del programa (`scenarios\...` desde el código fuente, `_internal\scenarios\...`
  junto al `.exe`), y el comando lo encuentra desde cualquier carpeta en la que se ejecute.
  Cualquier otro archivo se nombra con la ruta elegida. Antes de la primera sesión, **Copiar comando
  de CLI** copia los ajustes del formulario.

## Archivo de configuración

**Archivo de ajustes**, en la página Simulación, guarda todos los ajustes en JSON y los vuelve a
cargar. El mismo archivo funciona en la CLI mediante `--config`. Orden de precedencia: valores por
defecto < archivo
< preajuste < indicadores.

Cada valor se comprueba según su tipo al leer el archivo, y un paso de escenario se comprueba del
mismo modo. Un interruptor (`lan_mode`, `internet_only`, `narrow_filter`...) es `true` o `false`, o
bien `1` o `0`. El texto `"false"` se rechaza, no se lee como "activado". `filter` es una de las
opciones de `--filter`, y `seed` es un número entero (`-1` para uno aleatorio). Un valor de tipo
incorrecto detiene la CLI con el código `3` y nombra el ajuste. La ventana muestra el mismo mensaje
y deja el formulario como estaba.

## Modo de línea de comandos (CLI)

La CLI se ejecuta **desde el mismo `BeanNetworkTester.exe`** que la GUI: al iniciarlo con cualquier
argumento arranca el modo de texto (sin ventana), y sin argumentos se abre la ventana. Los
mensajes y `--help` están siempre en inglés.

```bat
:: GUI
BeanNetworkTester.exe

:: CLI (from the same exe)
BeanNetworkTester.exe --loss 5 --latency 100 --down 1024 --target chrome.exe
BeanNetworkTester.exe --preset "3G network" --duration 60
```

> ¿Se trabaja desde el repositorio (sin compilar)? Sustituya en todas partes `BeanNetworkTester.exe`
> por `python bean_network_tester.py`: todos los indicadores y códigos de salida son idénticos.

### Códigos de salida (el contrato de CI/CD)

Cada forma de terminar tiene su propio código, así que un pipeline no necesita analizar texto:

| Código | Nombre | Cuándo |
|---|---|---|
| `0` | ok | la sesión se ejecutó y todas las comprobaciones se superaron |
| `1` | runtime | no se pudo iniciar (falta `pydivert`, el controlador, fallo del motor) |
| `2` | usage | línea de comandos incorrecta (indicador desconocido, tipo erróneo): el código de argparse |
| `3` | config | ajustes no válidos: expresión, programación, rango, preajuste, archivo de configuración |
| `4` | scenario | el archivo de escenario no existe o está mal formado |
| `5` | io | no se pudo escribir un artefacto (informe de reproducción, configuración guardada) |
| `6` | assertion | la ejecución tuvo éxito, pero `--min-packets` / `--fail-on-no-traffic` no se cumplió |
| `7` | permission | se necesitan derechos de administrador (Windows), o root o CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN y CAP_NET_RAW (Linux), y faltan |
| `130` | interrupted | Ctrl+C (SIGINT) |
| `143` | terminated | SIGTERM (cancelación de un job, `docker stop`), Ctrl+Break o cierre de la ventana de la consola |

`BeanNetworkTester.exe --help` imprime los mismos códigos.

### Salida: registros en stderr, datos en stdout

- **stderr** - el registro para personas, con el prefijo `[bean]` (inicio, semilla, errores, motivo
  de la parada),
- **stdout** - datos: líneas de informe y, con `--format json`, **NDJSON** (un objeto JSON por línea:
  un objeto `start` en cuanto la captura está en marcha, sucesivos objetos `sample` y un `summary`
  final con el código de salida, la semilla y el comando de reproducción). Un programa que inicia este
  puede esperar a `start` antes de enviar el tráfico que quiere ralentizar.

```bat
BeanNetworkTester.exe --simulate --duration 30 --format json > run.ndjson
```

### Todos los parámetros de la CLI

**Deterioro del enlace**

| Opción | Unidad | Descripción |
|---|---|---|
| `--loss` | % | porcentaje de paquetes descartados |
| `--loss-burst` | paquetes | número medio de paquetes perdidos seguidos (0 = pérdida repartida uniformemente). Da forma a `--loss`, no se suma a él |
| `--corrupt` | % | porcentaje de paquetes con un bit invertido |
| `--dup` | % | porcentaje de paquetes enviados dos veces |
| `--latency` | ms | retardo fijo añadido a cada paquete |
| `--jitter` | ms | variación aleatoria del retardo (+/-) |
| `--down` `--up` | KB/s | límite de rendimiento (0 = sin límite) |
| `--buffer` | ms | búfer del enlace para el límite de velocidad (0 = sin límite). Acota el retardo de cola, el exceso se contabiliza como "Por encima del límite de velocidad" |
| `--spike-prob` `--spike-ms` | % / ms | con la probabilidad dada, añade un retardo extra |
| `--syn-drop` | % | porcentaje de paquetes TCP SYN descartados |
| `--max-size` | B | "agujero negro de MTU": descarta los paquetes mayores de N bytes (0 = desactivado) |
| `--nat-timeout` | s | tras N s de silencio, la asignación de NAT "desaparece" (0 = desactivado) |
| `--nat-filter` `--nat-filter-any-port` | - | dejar entrar solo respuestas, como un router doméstico: se descarta el UDP de donde este equipo no envió primero y las conexiones TCP que no abrió él (se cuentan como "Rechazados por el router"). Si se añade `--nat-filter-any-port` (por sí solo no cambia nada), puede responder cualquier puerto de una dirección a la que este equipo envió. Apúntelo con `--dst-ip` |
| `--rst-prob` `--rst-cooldown` | % / s | porcentaje de conexiones cortadas con RST y durante cuánto tiempo se mantiene el corte |
| `--flap-period` `--flap-down` | s / % | corte cíclico del enlace: con qué frecuencia y durante qué fracción del periodo |
| `--rate-schedule` | - | rendimiento cambiante: `"time:download:upload,..."` en KB/s, en bucle. Tiempo mayor que 0 y de como máximo 86400 s, velocidades de 0 (sin límite) a 10000000 |
| `--asym` | - | da a las subidas sus propios valores. Sin él, un único conjunto de números se aplica en ambos sentidos, que es lo predeterminado |
| `--loss-up` `--corrupt-up` `--dup-up` | % | los mismos tres deterioros, para los paquetes que este equipo ENVÍA. Se usan solo con `--asym` |
| `--latency-up` `--jitter-up` | ms | el retardo y su variación, para los paquetes que este equipo ENVÍA. Se usan solo con `--asym` |
| `--spike-prob-up` `--spike-ms-up` | % / ms | el retardo ocasional más largo, para los paquetes que este equipo ENVÍA. Se usan solo con `--asym` |
| `--ipv4-only` `--ipv6-only` | - | deteriora solo una familia de direcciones. La otra sigue circulando sin tocar: esto apunta la herramienta, no bloquea un protocolo. También funciona con `--dst-ip` vacío, que significa todas las direcciones. Si se usan ambos indicadores a la vez se excluyen mutuamente, no se deteriora nada, y el registro lo dice |
| `--lan-mode` | - | modo LAN: corta internet (direcciones públicas) y conserva la red local |
| `--internet-only` | - | el reverso: corta la red local (10.x, 172.16-31.x, 192.168.x, enlace local, CGNAT) y conserva internet. El loopback sigue funcionando. Cuidado: el DNS que se pregunta al router es tráfico local, así que internet puede dejar de funcionar con él |
| `--narrow-filter` | - | introduce `--dst-ip`/`--dst-port` en el filtro de WinDivert para que el controlador nunca entregue tráfico que no podría deteriorarse (mucho más rápido con tasas altas de paquetes). Solo al inicio. Mientras está activado, En vivo y Conexiones cubren solo el tráfico acotado. Con `--nat-filter-any-port` acota por dirección, no por puerto |

**Selección del objetivo** (los tres aceptan la [sintaxis de
filtros](#sintaxis-de-filtros-proceso--ip--puerto) completa: listas, rangos, `!`, `>`, `<`, `>=`,
`<=`, comodines, `re:`, y `--dst-ip` además CIDR)

| Opción | Descripción | Ejemplos |
|---|---|---|
| `--target` | procesos: nombre, PID, rango de PID, comodín, expresión regular | `--target chrome.exe`<br>`--target "chrome,!chromedriver"`<br>`--target ">1000"` |
| `--dst-ip` | direcciones IP remotas (IPv4 e IPv6) | `--dst-ip 1.2.3.4`<br>`--dst-ip "10.0.0.1-10.0.0.50,!10.0.0.7"`<br>`--dst-ip "192.168.1.0/24"`<br>`--dst-ip "2001:db8::/32"` |
| `--dst-port` | puertos remotos (0-65535) | `--dst-port 443`<br>`--dst-port "80,443,8000-8100"`<br>`--dst-port "!53"`<br>`--dst-port ">1024"` |
| `--filter` | qué tráfico capturar (IPv4 + IPv6): `both,no-loopback,out,in,tcp,udp,ping,loopback` | `--filter tcp` |

**Bloqueo (cortafuegos)** - descarta todo el tráfico hacia los destinos elegidos. El bloqueo se
activa por **IP O puerto** (un campo vacío se ignora, así que `--block-port 443` por sí solo bloquea
el 443 hacia cualquier dirección). La misma [sintaxis de
filtros](#sintaxis-de-filtros-proceso--ip--puerto) de arriba. Respeta la selección de procesos
(bloquea solo el tráfico del objetivo).

| Opción | Descripción | Ejemplos |
|---|---|---|
| `--block-ip` | bloquea direcciones IP remotas (IPv4 e IPv6) | `--block-ip 1.2.3.4`<br>`--block-ip "10.0.0.0/8,!10.0.0.1"` |
| `--block-port` | bloquea puertos remotos (0-65535) | `--block-port 443`<br>`--block-port "80,443,8000-8100"` |
| `--block-reject` | rechaza las conexiones TCP bloqueadas en lugar de descartarlas en silencio | `--block-port 443 --block-reject` |

**Rechazado o ignorado** - por defecto, una conexión bloqueada no recibe ninguna respuesta, y el
programa que se está probando espera hasta que se rinde por sí solo. Con `--block-reject` se rechaza
en su lugar, de modo que el programa informa de "connection refused" en unos dos segundos, igual que
lo haría con un puerto realmente cerrado. Son dos caminos de código distintos en la mayoría de las
aplicaciones, y un conjunto de pruebas que solo vio uno de ellos solo ha probado uno de ellos. El
rechazo abarca las **conexiones que inicia este equipo, por TCP**: el tráfico por UDP y las
conexiones que llegan desde fuera se siguen bloqueando en silencio.

> En `cmd.exe`/PowerShell, **ponga la expresión entre comillas** si contiene una coma, `!`, `>`, `<`,
> `*` o `^`: de lo contrario, el intérprete la interpreta a su manera (`cmd.exe` elimina un `^`
> suelto, así que `re:^edge` llegaría como `re:edge`). El comando que recrea la sesión
> (`Copy CLI command` y la línea `Reproduce:`) los pone entre comillas automáticamente.

**Ejecución e informes**

| Opción | Descripción |
|---|---|
| `--preset NAME` | preajuste por id canónico o por un nombre en cualquier idioma de la interfaz |
| `--config FILE` / `--save-config FILE` | cargar / guardar ajustes (JSON, compartido con la GUI) |
| `--scenario FILE` `--loop` | un escenario de línea de tiempo (JSON) y su repetición en bucle |
| `--seed N` | semilla de aleatoriedad: la misma ejecución se puede repetir |
| `--duration TIME` | **tiempo de ejecución**: segundos o, por ejemplo, `30m`, `1h30m` o `1:30:00` (0 = hasta Ctrl+C, o hasta que se agota la línea de tiempo de un `--scenario`). El mismo campo está en la GUI ("Sesión") |
| `--row-limit N` | un ajuste **solo de la GUI**: máximo de filas en las tablas (0 = sin límite, 50 000 por defecto). En la CLI sin ventana no hace nada: solo se guarda en el archivo de configuración y surte efecto cuando esa configuración se abre en la GUI. Equivale a "Filas de la tabla de conexiones" en Ajustes |
| `--interval N` | cada cuánto informar, en segundos (mayor que 0, como máximo 86 400: el mismo tope que tiene `--duration`, así que un intervalo que nunca podría activarse se rechaza en lugar de aceptarse) |
| `--log-conns` | imprime las conexiones observadas al final |
| `--repro-out FILE` | guarda un informe de reproducción (JSON) |
| `--simulate` | tráfico sintético en lugar de una captura real (sin controlador de captura, sin derechos de administrador ni de root) |
| `--gui` | abre la GUI. Válido **solo por sí mismo**: la GUI tiene sus propios controles, así que combinarlo con indicadores de ajustes es un error de uso (exit 2) y no una ejecución silenciosa sin ventana |
| `--mcp` | permite que una aplicación de asistente de IA (Claude Desktop, Claude Code, VS Code y otras) inicie el programa y hable con él por la entrada y la salida estándar. Válido **solo por sí mismo**: así inicia la aplicación el programa, así que combinarlo con otras opciones es un error de uso (exit 2). Cada petición se rechaza mientras los interruptores de **Ajustes > Asistentes de IA** estén apagados |
| `--version` | imprime la versión y termina |

**Salida y diagnóstico**

| Opción | Descripción |
|---|---|
| `-v`, `--verbose` | registra lo que hace el programa: ajustes efectivos, filtros compilados, puertos de procesos resueltos, pasos del escenario, apertura/cierre del controlador |
| `-q`, `--quiet` | solo errores: sin registro ni informes periódicos |
| `--log-level {error,warn,info,debug}` | nivel de registro explícito (anula `-v`/`-q`) |
| `--log-file FILE` | añade también el registro (y los informes) a un archivo: un artefacto listo para CI |
| `--format {text,json}` | formato de stdout: texto para personas o NDJSON para un pipeline |

**Para CI/CD**

| Opción | Descripción |
|---|---|
| `--dry-run` | comprueba la configuración y termina (no toca el controlador, no deja pasar tráfico): ideal para validar archivos de configuración en un pipeline. Un `--scenario` también se lee y se valida, de modo que la ejecución en seco y la real coinciden |
| `--print-config` | imprime los ajustes efectivos (tras `defaults < file < preset < flags`) como JSON y termina |
| `--min-packets N` | termina con el código `6` si se capturaron menos de N paquetes |
| `--fail-on-no-traffic` | atajo de `--min-packets 1`: **detecta un filtro que no capturó nada** |
| `--stop-on-stdin-close` | termina la sesión cuando se cierra la entrada estándar, como un final normal: se escribe el resumen y su `stop_reason` es `stdin`. Un programa que inicia este lo detiene cerrando la tubería, y si ese programa muere, la sesión termina al instante en lugar de seguir hasta `--duration` |
| `--doctor` | comprueba el entorno (administrador, `pydivert`, estado del controlador WinDivert, restos en `%TEMP%`, si se puede escribir en la carpeta del programa sin derechos de administrador, con qué finura mide el tiempo el reloj) y termina |
| `--cleanup-driver` | descarga un controlador WinDivert atascado (libera el archivo `.sys` bloqueado **sin reiniciar el sistema**) y termina. Cada línea dice qué ocurrió con un servicio. El código de salida es `0` incluso cuando un servicio no se pudo detener |

Orden de precedencia: **defaults < `--config` < `--preset` < flags**. Lista completa:
`BeanNetworkTester.exe --help`.

### Ejemplos de selección del objetivo

```bat
:: only the browser, but not its test driver
BeanNetworkTester.exe --loss 10 --target "chrome,!chromedriver"

:: only HTTPS traffic to a test server and its backup address
BeanNetworkTester.exe --latency 300 --dst-ip "10.0.0.5,10.0.0.9" --dst-port 443

:: the whole test subnet except one host, on application ports
BeanNetworkTester.exe --down 128 --dst-ip "10.0.0.0/24,!10.0.0.1" --dst-port "8000-8100"

:: everything EXCEPT DNS (so name resolution works while the rest breaks)
BeanNetworkTester.exe --loss 20 --dst-port "!53"

:: high-PID processes, traffic to IPv6
BeanNetworkTester.exe --jitter 80 --target ">1000" --dst-ip "2001:db8::/32"
```

### Ejemplos de bloqueo (cortafuegos)

```bat
:: cut the app off from an external API (the server is "down")
BeanNetworkTester.exe --block-ip 203.0.113.10

:: block all HTTPS - see how the app copes with no connection
BeanNetworkTester.exe --block-port 443

:: block several ports OR the whole backend subnet (blocking is IP OR port)
BeanNetworkTester.exe --block-port "8080,9090" --block-ip 203.0.113.0/24

:: impair only your app's traffic, and cut its link to the payment server entirely
BeanNetworkTester.exe --latency 200 --target myapp.exe --block-ip 198.51.100.7
```

### El modo `--simulate` (prueba sin Windows y sin administrador)

Una vista previa con tráfico sintético: no necesita ni WinDivert ni privilegios:

```bat
BeanNetworkTester.exe --simulate --down 500 --loss 10 --duration 4 --interval 1
```

### Repetibilidad y escenarios desde la CLI

```bat
BeanNetworkTester.exe --simulate --seed 42 --loss 20 --duration 10
BeanNetworkTester.exe --simulate --scenario scenarios/cafe-wifi.json
```

`scenarios/<name>.json` (o `_internal\scenarios\<name>.json`) abre desde cualquier carpeta un
escenario que viene con el programa. Si la carpeta actual tiene un archivo en esa ruta, se usa ese
archivo.

La semilla garantiza **decisiones por paquete** idénticas para la misma secuencia de paquetes. Los
pasos del escenario son acumulativos (cada uno modifica el estado), y `action: reset_tcp` corta las
conexiones TCP en ese momento. El archivo de escenario se **valida al abrirlo**: un JSON cualquiera
termina con un error legible, no con un "escenario con 0 pasos", y los ajustes de un paso se
comprueban con las mismas reglas que usa el formulario, de modo que un valor que el programa no puede
usar se nombra con su número de paso en lugar de detener la ejecución a medias.

Cada ejecución de la CLI termina imprimiendo la **semilla efectiva** y un comando listo para
reproducirla (con el archivo de `--scenario` tal como se escribió, y `--loop` y `--simulate` cuando
la ejecución los tenía), y `--repro-out file.json` guarda el informe de reproducción completo con el
mismo comando.

## Asistentes de IA (MCP)

Una aplicación de asistente de IA en este equipo puede planificar una prueba con usted, comprobar
qué programas usan la red, ejecutar una prueba sobre un programa y leer lo que cambió. Funciona con
Claude Desktop, Claude Code, Codex y la aplicación de escritorio de ChatGPT, Copilot en VS Code,
Gemini CLI, Grok Build, Kimi Code, Qwen Code y otras aplicaciones compatibles con MCP. Está
**desactivado hasta que lo active**, y nada escucha en la red: la propia aplicación del asistente
inicia el programa (`--mcp`) y habla con él por la entrada y la salida estándar.

**Configuración.** Abra **Ajustes > Asistentes de IA**, elija su aplicación en **App de asistente de
IA** y copie el texto de configuración que aparece debajo. El texto dice dónde va - para Claude Code
es un comando que se ejecuta en una terminal, para la mayoría de las demás aplicaciones son unas
líneas que se añaden a un archivo de configuración. Después active los interruptores:

- **Permitir que los asistentes de IA lean y planifiquen** - el asistente ve el estado y la
  configuración del programa, qué programas usan la red con sus direcciones y puertos, cómo van sus
  conexiones, sus adaptadores de red y la configuración del proxy (sin contraseñas) y si un puerto
  está libre. Puede planificar una prueba con usted, pero no iniciarla.
- **Permitir también que hagan pruebas y comprobaciones de red** - el asistente también puede
  iniciar y detener pruebas que ralentizan o bloquean el tráfico de un programa, una dirección o un
  puerto que nombre, y ejecutar las comprobaciones de red de la página Herramientas: Ping, Escaneo
  de puertos, NAT y STUN, Dispositivos, ¿Dónde está el problema?, Lag con carga y Comparar
  servidores. Una prueba siempre necesita un objetivo. Una prueba que también ralentizaría la propia
  aplicación del asistente no se inicia a menos que usted le diga al asistente que puede. Este
  interruptor solo funciona mientras el primero está activado.

**Dónde se ejecutan sus pruebas.** Mientras la ventana está abierta, las pruebas del asistente se
ejecutan en ella: se ve cada una, y **Detener sesión** la termina. Si cambia una de esas pruebas y pulsa
**Aplicar cambios**, pasa a ser su prueba, y el asistente ya no puede cambiarla ni detenerla. Una prueba
simulada, y una que el asistente pide ejecutar en segundo plano, se ejecuta en cambio como un
programa aparte: la ventana no la muestra ni la termina. Con la ventana cerrada, una
prueba real en Windows necesita que la aplicación del asistente se ejecute como administrador, y
en Linux el sistema puede pedir su contraseña antes de cada prueba. Una prueba simulada no
necesita ninguna de las dos cosas.

**Sin derechos de administrador (o root en Linux)** algunas comprobaciones ven menos. Los programas
de otras cuentas aparecen sin nombre. En Windows, Escaneo de puertos muestra un puerto UDP cerrado
como sin respuesta, y Salud TCP no funciona. Algunos sistemas Linux no dejan que una persona envíe
un ping. Al asistente se le dice cuáles de estas limitaciones se aplican en su equipo, para que
pueda planificar teniéndolas en cuenta o decirle qué cambiar.

**Detener.** Desactivar un interruptor, o cerrar la aplicación del asistente, detiene en menos de
un segundo las pruebas que inició. Sus comprobaciones ya no envían nada más, aunque una solicitud
ya enviada sigue esperando su respuesta. Una comprobación larga, como un escaneo de muchos
puertos, sigue en segundo plano pasados los primeros 20 segundos: el asistente pide su resultado
más tarde o la detiene.

**Qué sale de su equipo.** Lo que el programa le dice al asistente (resultados de pruebas, nombres
de programas, direcciones) va al servicio de IA que usa la aplicación del asistente. **NAT y STUN**
y **¿Dónde está el problema?** no le pasan al asistente las direcciones públicas de esta red.
**Dispositivos** le da las direcciones, los fabricantes y los nombres de red de los dispositivos,
pero no sus direcciones de hardware (MAC), ni direcciones públicas, ni los nombres que usted les
puso. Mientras los dos interruptores están activados, cualquier programa que se ejecute con su
cuenta de usuario puede pedir una prueba a la ventana abierta de la misma manera, así que
desactívelos cuando no use un asistente.

## Columnas de Conexiones

Veintitrés columnas. Pulse el nombre de una columna para ordenar por ella, y señálelo para leer la misma
explicación que aquí. Al principio se ven once. Las demás esperan detrás del botón **Columnas**.

| columna | qué contiene |
|---|---|
| Programa | El programa que abrió la conexión. `Desconocido` significa que el sistema no dio el nombre: ejecute como administrador. |
| PID (oculta al principio) | Id del proceso que posee el puerto local, resuelto en el momento en que se capturó el paquete. |
| Protocolo | Protocolo de transporte: TCP / UDP / ICMP / IP. |
| ICE (oculta al principio) | Para una llamada u otra conexión ICE (WebRTC y similares): qué camino es esta conexión, leído de sus mensajes STUN. `LAN` - comprobaciones a una dirección de esta red. `NAT` - comprobaciones a la propia dirección pública de esta red, que el router devuelve hacia dentro. `WAN` - comprobaciones a la dirección pública de otra persona. `TURN` - la conexión con un relé TURN. `STUN` - una pregunta a un servidor STUN sobre la dirección pública de esta red. Vacío cuando la conexión no llevó STUN. Un relé TURN sobre TCP o TLS no se reconoce. |
| Dirección remota | La dirección con la que habla este equipo. Con el botón derecho sobre una fila se puede afectar solo a esa dirección. |
| Red (oculta al principio) | Dónde está la dirección remota. `LAN`: una dirección privada, es decir, esta red o una VPN. `multicast`: un grupo de dispositivos de esta red, con el que se encuentran entre sí impresoras, televisores y similares. `este PC`: un programa de aquí que habla con otro de aquí. `internet`: todo lo demás, incluido un dispositivo de casa al que se llega por su dirección IPv6 pública, porque solo se mira la dirección. Busque `net:lan` (o `net:internet`...) para ver un solo tipo. |
| Puerto remoto | Puerto del lado remoto (443 = HTTPS, 53 = DNS, 80 = HTTP). Vacío en el tráfico sin puertos, como el ping. |
| Puerto local | Puerto de este equipo: lo que enlaza la conexión con un proceso. Vacío en ping/ICMP, que es también la razón por la que esas filas no suelen tener nombre de proceso. |
| Paquetes | Paquetes vistos en esta conexión desde que apareció. |
| Afectada | Cuánto de la conexión **afectó** la sesión, en lugar de solo observarla: `sí` si fueron todos sus paquetes, `no` si ninguno, y una parte como `97%` (o `<1%`) cuando lo elegido dejó fuera algunos. El valor se queda después de que la conexión se cierre. Sin nada elegido, todo se ve afectado. |
| No entregados | Paquetes descartados en esta conexión por lo que se definió (pérdida, límite de velocidad, un corte, bloqueo, conexiones cortadas...). |
| No entregados, % | La parte de los paquetes de esta conexión que se descartó. Por debajo del 0,1 por ciento muestra `<0.1`, así que `0` siempre significa que no se descartó nada. |
| Descargado | Datos que realmente **llegaron** al programa. |
| Subido | Datos que realmente **salieron** de este equipo. |
| En total (oculta al principio) | Lo descargado y lo subido, juntos. |
| Bajada, capturada (oculta al principio) | Datos que la herramienta **capturó** al entrar, antes de cualquier deterioro: lo que ofrecía la conexión. |
| Subida, capturada (oculta al principio) | Datos que la herramienta **capturó** al salir: lo que la aplicación intentó enviar. |
| Paquete medio (oculta al principio) | Tamaño medio de paquete en esta conexión (bytes totales / paquetes). |
| Velocidad media (oculta al principio) | Datos que pasaron por segundo, de media, desde el primer paquete de esta conexión hasta el último; no es la velocidad de este momento. Vacío en una conexión de menos de medio segundo. La unidad es la elegida en los ajustes. |
| Duró (oculta al principio) | El tiempo entre el primer y el último paquete de esta conexión en esta sesión. |
| En silencio (oculta al principio) | El tiempo desde el último paquete. Deja de contar cuando la sesión se detiene. |
| Primer paquete (oculta al principio) | Hora a la que esta sesión vio el primer paquete de la conexión, según el reloj de este equipo, para compararla con el registro de un servidor. Una conexión abierta antes de iniciar la sesión es más antigua. Si es de otro día, se muestra también la fecha. |
| Último paquete (oculta al principio) | Hora del último paquete de la conexión hasta ahora, según el reloj de este equipo. Si es de otro día, se muestra también la fecha. |

**Las cinco columnas de tráfico llevan su propia unidad.** Cada celda se muestra en la unidad que le
corresponda entre B, KB, MB o GB, de modo que un flujo de 5 GB se lee `5.00 GB` en lugar de
`5242880.0` y una respuesta DNS de noventa bytes se lee `90 B` en lugar de `0.0`. La línea bajo la tabla
hace lo mismo con sus totales. **Paquete medio** se queda en bytes. La ordenación y la
exportación a CSV no se ven afectadas: ambas trabajan con los recuentos de bytes en bruto, nunca con
el texto de la celda.

**"Descargado" y "Bajada, capturada" son una pareja.** Sin nada cambiado, son iguales. Con pérdida o
un límite de velocidad se separan, y **la diferencia entre ambos es el daño causado a esa conexión**.

**Qué camino tomó una llamada.** Un agente ICE prueba a la vez varios caminos hacia el otro extremo
y se queda con uno, así que una llamada puede mostrar cuatro o cinco filas con una etiqueta en la
columna **ICE**. Una llamada que ya estaba en curso cuando empezó la sesión recibe sus etiquetas
unos segundos después, en la siguiente comprobación que envía para mantener la conexión, y lo mismo
su relé. Una vez por segundo el programa mira las conexiones etiquetadas que llevaron medios y
cuánto entregó cada una en los últimos tres segundos (1500 bytes o más cuentan como datos, y las
comprobaciones que mantienen viva una llamada son mucho menos). Una conexión se nombra cuando va
delante dos segundos seguidos, y la nombrada conserva su lugar mientras siga llevando datos, salvo
que otra lleve más del doble. Cada cambio pone una entrada `RUTA` en la lista de eventos, por
ejemplo `ICE path: LAN 192.168.0.20:50000 -> TURN 203.0.113.10:3478`, y en el informe de
reproducción. Cuando ningún camino ha llevado datos durante cinco segundos, la entrada dice
`ICE path: no data (was ...)`. Un camino que esta sesión bloquea no entrega nada, así que nunca es
el nombrado. Busque con `ice:turn` (o `ice:lan`, `ice:nat`...) para ver un solo tipo de camino.

## Exportaciones a CSV

**Exportar CSV** en la página En vivo pregunta qué se quiere: **Contadores y detalles de la
sesión...**, **Velocidad en el tiempo (la última hora como máximo)...** o **Eventos...** van cada
uno al archivo que se elija. **Añadir una línea con los contadores a bean_network_tester_stats.csv**
es otra cosa: cada vez añade una fila a ese mismo archivo de la carpeta propia del usuario,
`%LOCALAPPDATA%\BeanNetworkTester`, junto con las redes y el estado de la ventana (o en la raíz del
proyecto cuando se ejecuta desde el código fuente), para poder comparar sesiones. **Exportar CSV**
en la página Conexiones pregunta dónde guardar y propone un nombre con la fecha y la hora, en la
última carpeta usada (la carpeta propia la primera vez). El programa escribe la ruta completa en el
registro cada vez que guarda un archivo. La carpeta propia se mantiene fuera de la carpeta del
programa para que actualizarlo, a mano o mediante un gestor de paquetes que reemplaza esa carpeta,
no pueda llevarse los archivos consigo. Defina `BEAN_DATA_DIR` con una carpeta a su elección para
guardarlo todo en otro sitio, por ejemplo en el mismo pendrive que una copia portátil.

La carpeta pertenece a la cuenta de Windows con la que se ejecuta el programa. En una cuenta sin
derechos de administrador, aceptar el aviso de elevación ejecuta el programa como la cuenta de
administrador cuya contraseña se introdujo, y entonces usa la carpeta de ESA cuenta, así que las
redes guardadas sin elevación no son las que se ven con ella. "Acerca de" y `--doctor` imprimen
ambos la carpeta en uso, de modo que siempre se puede saber cuál se está mirando. Para dar a todas
las cuentas del equipo una única carpeta compartida, un administrador puede definir `BEAN_DATA_DIR`
como variable de entorno de todo el sistema.

| | **Una línea con los contadores** (En vivo) | **Exportar CSV** (Conexiones) |
|---|---|---|
| archivo | `bean_network_tester_stats.csv` | el que usted elija: se propone `bean_network_tester_connections_<fecha>_<hora>.csv` |
| modo | **Añade** una fila cada vez: un registro con el que se puede construir un gráfico a lo largo de varias ejecuciones | **Un archivo por exportación**: una instantánea de la tabla tal como está ahora (elegir un archivo existente lo reemplaza) |
| escritura | atómica (archivo temporal + renombrado), así que un fallo a mitad de la escritura no puede truncarlo | igual |
| su búsqueda / ordenación | no se aplica | **se respeta**: el archivo coincide con lo que se estaba viendo |
| "Contar solo el tráfico elegido" | **se ignora a propósito**: véase más abajo | **se respeta** |
| "Filas de la tabla de conexiones" (Ajustes) | no se aplica | **se ignora**: se exportan todas las filas filtradas, no solo las dibujadas |
| las columnas cambian entre versiones | el archivo antiguo se renombra con una marca de tiempo y se empieza uno nuevo, para que las filas nunca queden desalineadas bajo un encabezado obsoleto | no se aplica |
| codificación | UTF-8 sin marca de orden de bytes. Al abrirlo con doble clic, Excel lee un archivo así en la página de códigos de Windows y estropea las letras que quedan fuera de ella (nombres de procesos en polaco o chino). Ábralo mediante **Data > Get Data > From File > From Text/CSV** y establezca **File Origin** en **65001: Unicode (UTF-8)** | igual |

El archivo que crece no respeta el interruptor "Contar solo el tráfico elegido": un archivo cuyas
columnas significan una cosa en unas filas y otra en el resto es peor que inútil para la hoja de
cálculo para la que existe. En su lugar lleva **ambos** totales (`bytes_in`/`bytes_out` y
`delivered_in_scope_bytes_*`), de modo que se puede acotar por cuenta propia y seguir viendo cuál es
cuál. **"Capturar solo los servidores elegidos" no se puede deshacer así**, porque cambia lo que
contó `packets_seen` en primer lugar, y por eso cada fila lo registra en `capture_narrowed`.

### Columnas del CSV de contadores

`time`, el alcance de captura de la sesión, y después todos los contadores, en este orden:

| columna | significado |
|---|---|
| `time` | hora del reloj en ese momento |
| `capture_narrowed` | `yes` cuando "Capturar solo los servidores elegidos" estaba activo en esa sesión, de modo que todos los recuentos de la fila cubren **solo** el tráfico de su destino. `no` significa que la fila cubre todo el tráfico de la clase elegida. Sin esta columna, dos filas con el mismo `packets_seen` podrían describir un tráfico completamente distinto |
| `packets_seen` | paquetes capturados |
| `packets_in_scope` | de ellos, los que el objetivo seleccionó para deteriorar |
| `dropped_loss` | descartados por el ajuste Pérdida |
| `loss_runs` | en cuántas TANDAS llegó esa pérdida (véase "Pérdidas seguidas"). 0 con una longitud de tanda definida significa que la sesión fue demasiado corta para ver una, o que la pérdida es del 100 % y no hay tandas separadas |
| `dropped_overflow` | descartados porque la cola propia de la herramienta estaba llena (véase la nota sobre ello más abajo) |
| `corrupted` | paquetes cuya carga útil se invirtió |
| `duplicated` | copias extra puestas en cola |
| `packets_reordered` | paquetes que salieron de la herramienta en un orden distinto al de entrada. 0 con jitter o un pico configurados significa que los paquetes estaban demasiado separados para que alguno adelantara a otro. Se cuenta por sentido, así que dos conexiones ocupadas pueden adelantarse mutuamente sin que ninguno de los extremos vea nada fuera de orden |
| `dropped_syn` | TCP SYN descartados ("conexiones que nunca se abren") |
| `dropped_mtu` | descartados por superar el tamaño máximo (agujero negro de MTU) |
| `dropped_nat` | descartados porque la asignación de NAT había caducado |
| `dropped_nat_filter` | llegaron desde donde este equipo no había enviado primero, así que el filtrado de NAT los descartó |
| `dropped_rst` | tráfico absorbido mientras una conexión se mantenía caída tras un reset |
| `dropped_lan` | descartados porque internet estaba cortado |
| `dropped_local_network` | descartados porque la red local estaba cortada |
| `dropped_block` | descartados por los campos de bloqueo (cortafuegos) |
| `dropped_link_outage` | descartados durante un corte de flapping |
| `dropped_rate_limit` | descartados por un búfer de límite de velocidad lleno |
| `dropped_at_stop` | paquetes en cola descartados al detenerse la sesión |
| `dropped_send_failed` | el controlador se negó a reinyectarlos |
| `connections_reset` | conexiones realmente cortadas |
| `connections_refused` | conexiones bloqueadas que se rechazaron en lugar de ignorarse (`--block-reject`) |
| `rst_sent` | paquetes RST que llegaron a la pila |
| `bytes_in` / `bytes_out` | bytes entregados, todo el tráfico capturado |
| `bytes_in_total` / `bytes_out_total` | bytes capturados, antes del deterioro |
| `delivered_in_scope_bytes_down` / `delivered_in_scope_bytes_up` | bytes entregados, solo el tráfico del objetivo |
| `queue_len` / `queue_peak` | paquetes esperando en la cola de retardo, ahora y en el pico |
| `driver_wait_peak_ms` | lo máximo que el controlador hizo esperar a un paquete antes de que la herramienta lo viera, contado una vez que la herramienta está leyendo (los paquetes capturados mientras la sesión aún estaba empezando quedan fuera) |

Los tres últimos contadores de descartes (`dropped_overflow`, `dropped_at_stop`,
`dropped_send_failed`) son pérdidas de la **propia herramienta** y no un deterioro que se pidió, y por
eso se cuentan aparte.

### Columnas del CSV de conexiones

Las mismas filas que la tabla, pero **los encabezados no son las etiquetas de la tabla**: escriben
completo lo que la tabla abrevia. El archivo tiene siempre las mismas columnas en el mismo orden, sea
cual sea la disposición de la tabla, y Red, "No entregados, %", Velocidad media, Primer paquete y
Último paquete no están en él:

| columna CSV | columna de la tabla |
|---|---|
| `process`, `pid`, `proto`, `remote_ip`, `remote_port`, `local_port`, `packets` | las mismas |
| `impaired` | Afectada (`yes` / `no`) |
| `dropped` | No entregados |
| `delivered_down_bytes`, `delivered_up_bytes`, `delivered_total_bytes` | Descargado, Subido, En total - **aquí siempre son bytes en bruto**, nunca la unidad que eligió la pantalla |
| `captured_down_bytes`, `captured_up_bytes`, `captured_total_bytes` | Bajada, capturada y Subida, capturada (más su total) |
| `avg_bytes` | Paquete medio |
| `duration_s`, `idle_s` | Duró, En silencio |
| `ice` | ICE (`LAN`, `NAT`, `WAN`, `TURN`, `STUN` o vacío) - la **última** columna, para que un lector que toma las columnas por su posición no se desplace |

## Formato del archivo de escenario

Un escenario es una línea de tiempo: una lista de pasos, cada uno con un tiempo en segundos y lo que
hay que hacer en ese momento. El archivo es JSON, ya sea un objeto o una lista simple de pasos:

```json
{
  "loop": true,
  "steps": [
    { "at": 0,  "settings": { "latency": 20, "jitter": 15, "loss": 1, "down": 1024, "up": 256 } },
    { "at": 20, "settings": { "loss": 3, "down": 512 } },
    { "at": 45, "action": "reset_tcp", "duration": 5 },
    { "at": 60, "settings": { "loss": 0, "flap_period": 0 } }
  ]
}
```

**Nivel de archivo**

| clave | significado |
|---|---|
| `steps` | obligatoria: la lista de pasos. Un simple `[ ... ]` en el nivel superior también funciona, y significa `loop: false`. |
| `loop` | opcional, por defecto `false`. Repite la línea de tiempo sin fin, reiniciándose tras el `at` del ÚLTIMO paso. Los ajustes y la acción del último paso se aplican justo antes de cada reinicio, de modo que en un bucle dura solo un instante: para mantener una fase final, añada un paso posterior. |

**Aplicar cambios mientras se ejecuta un escenario**: se aplica de inmediato, y cada paso
posterior se construye sobre él en lugar de sobre los ajustes con los que empezó la sesión. Un ajuste
que ningún paso toca (los programas, los servidores) conserva su nuevo valor hasta
el final. Un ajuste que los pasos definen conserva el nuevo valor solo hasta el paso siguiente, que
restablece el valor del escenario.

**Nivel de paso**: un paso necesita `settings`, `action` o ambos. Uno que no tenga ninguno es un
error, no una pausa.

| clave | significado |
|---|---|
| `at` | obligatoria: segundos desde el inicio de la sesión (`>= 0`). Los pasos se ordenan por ella, así que su orden en el archivo no importa. |
| `settings` | un objeto de ajustes **parcial**. **Acumulativo**: cada paso modifica el estado que dejaron los anteriores, de modo que un valor se mantiene hasta que algún paso posterior lo cambia de nuevo. |
| `action` | `reset_tcp`: corta las conexiones TCP dentro del alcance en ese momento. **Es la única acción.** La grafía `reset_now`, anterior a la 1.3, se ha eliminado, así que un archivo que aún la use no se carga y muestra un mensaje que nombra el paso. |
| `duration` | segundos que el reset mantiene caídas las conexiones (por defecto `3`), más de 0 y como máximo 3600. Solo es válido junto con una `action`. |

**Qué nombres van en `settings`**: cualquier ajuste que tenga la herramienta, con el **mismo nombre que
en el archivo de configuración** (es decir, su indicador de línea de comandos con los guiones
convertidos en guiones bajos): `loss`, `latency`, `jitter`, `down`, `up`, `buffer`, `spike_prob`,
`flap_period`, `dst_ip`, `block_port`, `target`, `rate_schedule`, `max_size`, `nat_timeout`,
`rst_prob`, `lan_mode`, `internet_only` y el resto. Ejecute `--print-config` para volcar el conjunto
completo de nombres con sus valores actuales. Un paso no puede cambiar `filter`, `duration`,
`narrow_filter`, `row_limit` ni `seed`: una sesión toma los tres primeros y `seed` solo al inicio,
y solo las tablas de la ventana leen `row_limit`, nunca el motor. Un paso que defina uno de ellos no
cambia nada: el archivo se carga igualmente y lo dice.

**Todo se valida al cargar el archivo, y un error se identifica por sí mismo.** Un ajuste
desconocido, una acción desconocida, una clave desconocida, un `duration` que no es un número, un paso
que no hace nada, una lista de pasos vacía o de más de **1000** pasos: cada uno falla con un mensaje
que señala el número de paso. Esto importa más de lo que parece: una clave mal escrita solía ser
**silenciosa**, de modo que `"duraton"` dejaba tranquilamente el reset en su valor por defecto de
3 segundos y `"lop"` desactivaba tranquilamente el bucle, y en ambos casos la herramienta parecía
ignorar el archivo.

Los pasos los aplica un temporizador que marca **cada 0,1 s**, así que los tiempos inferiores al
segundo se respetan con ese margen aproximado. `--dry-run` valida un `--scenario` sin tocar el
controlador, lo que lo convierte en una comprobación barata en un pipeline.

### Los escenarios que vienen en `scenarios/`

Todos se repiten en bucle salvo `upload-drop-midway.json`, así que se puede iniciar uno y dejarlo
funcionando.

| archivo | qué reproduce |
|---|---|
| `cafe-wifi.json` | Una cafetería que se llena a lo largo de 85 s: un enlace decente se degrada hasta ~240 ms de ping, 6 % de pérdida y 2 Mbit/s, con la conexión cortándose por completo cada 12 s en el peor momento, y luego se recupera. |
| `mobile-lte-to-3g.json` | Un teléfono que sale de la cobertura LTE: de 33 Mbit/s de bajada a los 0,8 de 3G, luego una **caída total con un TCP reset** a los 60 s, después una recuperación parcial y de vuelta a LTE. Sirve para probar qué hace la aplicación cuando la red muere en mitad de una petición. |
| `congested-vpn.json` | Una VPN cuya **subida** se desploma mientras la bajada sigue bien (de 512 a 160 KB/s), con picos de latencia, una MTU de 1400 y restablecimientos ocasionales. |
| `failing-dns.json` | Dirigido **solo al puerto 53** (DNS: para dejar en paz el DNS sobre TCP, ponga Tráfico en "Solo UDP" antes de empezar): la resolución de nombres se degrada hasta 60 % de pérdida y 1,5 s de ping, se queda **100 % muerta durante 13 s** y luego vuelve. Todo lo demás de la máquina sigue funcionando, y eso es lo que lo convierte en una prueba de DNS y no de una caída. |
| `overloaded-game-server.json` | Un servidor que se hunde bajo la carga: ping, jitter, pérdida y duplicación suben a la vez, con picos de latencia de hasta 800 ms en el 45 % de los paquetes. |
| `same-loss-in-runs.json` | La misma pérdida del 5 % durante toda la ejecución, llegando de cuatro maneras distintas: repartida uniformemente, y luego en tandas de 5, 15 y 40 paquetes. Nada más cambia, así que lo que se rompe es la FORMA de la pérdida y no cuánta hay. Sirve para averiguar si funciona el camino de reconexión. |
| `upload-drop-midway.json` | **No se repite en bucle**, es de una sola vez: una subida que empieza sana, se degrada, se **corta a cero a mitad de la transferencia** con un TCP reset y luego se recupera parcialmente. Para probar subidas reanudables y barras de progreso que mienten. |
| `blocked-endpoint.json` | Un backend (`203.0.113.0/24`) queda **bloqueado** a los 20 s mientras todo lo demás sigue funcionando, y luego se desbloquea. Para probar timeouts, reintentos y alternativas ante una sola dependencia. |

### Una escalera de rutas para llamadas

*Escalera de rutas...*, junto a **Abrir un escenario...** en la pestaña Sesión de la página
Simulación, escribe un escenario para probar una llamada entre este equipo y otro. Una llamada tiene
varios caminos por la red: directamente por la red local, a través del router (STUN) y a través de
un relé (TURN). El escenario los bloquea uno a uno - primero las direcciones del otro equipo, luego
la dirección pública de esta red y luego el servidor TURN -, después vuelve a abrir esas direcciones
y termina un paso más tarde, para que tenga tiempo de ver si la llamada regresa. Solo la dirección
del otro equipo es obligatoria, y cada paso dura 60 segundos salvo que elija otro tiempo (de 5 a
3600). La ventana rellena lo que ya vieron la página Conexiones y la herramienta NAT y STUN, y avisa
cuando una dirección es el router de este equipo, porque bloquear el router también bloquea lo que
este equipo le pide, como los nombres (DNS). Inicie la llamada, inicie la sesión y observe si la
llamada pasa al siguiente camino o falla. Los pasos solo cambian **Direcciones bloqueadas**, así que
los puertos bloqueados siguen bloqueados. El archivo guardado es un escenario normal:
`--scenario path-ladder.json` lo ejecuta desde la línea de comandos, y un asistente de IA crea el
mismo con la herramienta MCP `path_ladder`.

## Recetas de CI/CD

### 1. Degradación del enlace en segundo plano durante pruebas E2E (GitHub Actions, Windows)

Las pruebas se ejecutan con 300 ms de retardo y 5 % de pérdida. El modelador se detiene solo a los
120 s, de modo que ningún paso "atascado" deja una red rota en el agente.

```yaml
- name: Start the network shaper (background, self-stopping)
  shell: pwsh
  run: |
    $p = Start-Process -FilePath dist\BeanNetworkTester\BeanNetworkTester.exe `
      -ArgumentList '--latency','300','--loss','5','--duration','120',
                    '--dst-port','443','--fail-on-no-traffic',
                    '--format','json','--log-file','shaper.log' `
      -RedirectStandardOutput shaper.ndjson -PassThru
    "SHAPER_PID=$($p.Id)" >> $env:GITHUB_ENV

- name: Run the E2E suite under bad network
  run: npm run test:e2e

- name: Stop the shaper and check it actually impaired something
  if: always()
  shell: pwsh
  run: |
    Stop-Process -Id $env:SHAPER_PID -ErrorAction SilentlyContinue
    Get-Content shaper.ndjson | Select-Object -Last 1
```

> **Nota:** ejecute el proceso en segundo plano con `--duration`: es la red de seguridad. Aunque el
> paso "Stop" no llegue a ejecutarse (cancelación del job, timeout), la sesión se cierra sola, el
> controlador se libera y el agente recupera su red normal.

### 2. Validación de la configuración en pre-commit / PR (sin controlador, sin administrador)

```bat
BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```
Código `0` = el archivo es válido. `3` = hay un error (con un mensaje legible en stderr). Un ajuste
mal escrito cuenta como error y dice de qué clave se trata: antes se descartaba en silencio, de modo
que la comprobación pasaba y la ejecución salía después sin ese ajuste.

`--dry-run` comprueba los **ajustes**, no la máquina: nunca pregunta por los derechos de administrador
ni por el controlador, así que responde `0` en un agente de compilación que en realidad no podría
ejecutar una captura. Es deliberado: validar una configuración en un sitio y ejecutarla en otro es lo
normal. Cuando se quieran responder ambas mitades, ejecute la pareja:

```bat
BeanNetworkTester.exe --doctor && BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```

### 3. Una ejecución corta y repetible con un artefacto

```bat
BeanNetworkTester.exe --preset presets.3g --seed 42 --duration 60 ^
  --repro-out repro.json --format json --fail-on-no-traffic > run.ndjson
```
Los artefactos (`run.ndjson`, `repro.json`) bastan para recrear las condiciones 1:1. `repro.json`
contiene un `cli_command` listo.

### 4. Limpieza del entorno del agente

```bat
BeanNetworkTester.exe --doctor
BeanNetworkTester.exe --cleanup-driver
```

## Cómo crear un .exe

En Windows:

```bat
pip install --require-hashes -r requirements.txt -r requirements-gui.txt -r requirements-build.txt
pyinstaller --noconfirm BeanNetworkTester.spec
```

Resultado: **`dist\BeanNetworkTester\BeanNetworkTester.exe`** (un directorio con el exe, el
controlador WinDivert, las traducciones y el icono). Ese único archivo ejecuta **tanto la GUI como la
CLI**.

Tres decisiones de compilación deliberadas (no las cambie sin necesidad: cada una corrige un error
real):

- **subsistema de consola** (no `--noconsole`): de lo contrario, el exe no tiene `stdout`/`stderr`, y
  `cmd.exe` y PowerShell **no esperan** a un proceso de GUI: CI no vería ni la salida ni el código de
  salida. Al iniciar la GUI, el programa se desvincula por sí mismo de la consola, así que un doble
  clic no deja ninguna ventana negra.
- **onedir** (no `--onefile`): `pydivert` incluye `WinDivert64.sys`, y onefile lo descomprimía en
  `%TEMP%\_MEIxxxx`. El kernel mantiene abierto un identificador sobre el `.sys` cargado, así que el
  directorio **no se podía borrar** hasta reiniciar. En la compilación en directorio, el controlador
  está junto al exe, en una ruta estable.
- **`asInvoker`** (no `--uac-admin`): `requireAdministrator` siempre crea un proceso **nuevo** al
  elevar, con lo que se pierden las tuberías y el código de salida de quien llama. Ahora la propia GUI
  pide la elevación, y la CLI termina con el código `7` y un mensaje claro cuando faltan los derechos
  (`--simulate` no los necesita).

El icono se puede regenerar con un script de Pillow (`pip install pillow`), pero Pillow no hace falta
para el funcionamiento normal.

## Trampas habituales (leer antes de abrir un informe de error)

- **`--duration` es una red de seguridad, no solo una comodidad.** Sin él, una sesión dura hasta
  `Ctrl+C`. En CI pase **siempre** `--duration`. La única excepción es un escenario con
  línea de tiempo: `--scenario` con un archivo que no se repite en bucle y tiene más de un paso
  ahora termina la ejecución cuando termina el escenario, y lo dice al principio. Un escenario en
  bucle o de un solo paso no tiene un final en el que detenerse, así que avisa y sigue hasta que se
  lo detenga.
- **Cerrar la ventana de la consola detiene una ejecución limpiamente, cerrar sesión no.** Cerrar la
  ventana de la consola termina la ejecución igual que Ctrl+Break: la captura se detiene, se imprime
  el resumen, se escriben el informe de `--repro-out` y el `--log-file` si se pidieron, se descarga el
  controlador WinDivert, el registro dice `Terminated (console window closed).` y el código de salida
  es `143`. Windows espera solo unos 5 segundos para esta limpieza. Cerrar sesión o apagar termina el
  programa de inmediato. Windows sigue cerrando su captura, así que ningún tráfico queda deteriorado,
  pero tras cerrar sesión el controlador puede quedar cargado hasta `--cleanup-driver` o un reinicio.
- **Sin tráfico = una ejecución en verde.** Si el filtro no captura ni un solo paquete, el programa
  funciona correctamente y termina con el código `0`. ¿Se quiere que eso sea un error? Use
  `--fail-on-no-traffic`.
- **El filtro de tráfico y la duración solo valen desde el inicio** (como en la ventana): **Aplicar
  cambios** no los toca.
- **Al terminar una sesión se descartan los paquetes que esperan en la cola de retardo.** Con
  `--latency 5000` pueden ser bastantes paquetes de golpe: no es una fuga, es el final de la sesión.
- **El límite de velocidad tiene un búfer (`--buffer`, por defecto 1000 ms).** Con una carga
  ofrecida superior al límite, una vez que el búfer se llena el exceso se contabiliza como "Por
  encima del límite de velocidad" (un contador aparte): es el comportamiento de un enlace atascado,
  no un error. Subir el límite a mitad de una sesión surte efecto solo después de que el búfer se
  vacíe (hasta ~`--buffer` ms). ¿Se quiere el antiguo búfer ilimitado (paquetes en lugar de
  descartes, a costa de un retardo creciente)? Defina `--buffer 0`.
- **`--dst-port "!53"` también captura el tráfico sin puerto** (p. ej. ICMP): un paquete sin puerto
  "no es el puerto 53".
- **Un nombre de proceso simple es una subcadena**: `--target chrome` también captura
  `chromedriver.exe`. Con precisión: `--target "re:^chrome\.exe$"`.
- **Los rangos son inclusivos en ambos extremos** (`80-80` = un puerto), como en nmap/iptables.
- **La CLI está siempre en inglés**, con independencia del idioma de la GUI y del sistema.
- **`-q` es silencioso de verdad**: si todo va bien, no imprime nada. Lea el resultado del código de
  salida (o añada `--format json`).
- **Ejecutar sin administrador** (y sin `--simulate`) termina con el código `7`, no con "silencio".
- **¿El controlador bloqueó un archivo en `%TEMP%`?** Es una reliquia de las antiguas compilaciones
  onefile: `BeanNetworkTester.exe --cleanup-driver` lo libera sin reiniciar el sistema.

## Pruebas

El motor está separado de WinDivert, así que las pruebas se ejecutan en cualquier sistema (no
necesitan ni Windows, ni administrador, ni pantalla). El conjunto se basa en **pytest**:

```bat
pip install --require-hashes -r requirements.txt -r requirements-gui.txt
pip install -r requirements-dev.txt
python -m pytest tests
```

Cubren todos los mecanismos: pérdida, latencia, jitter, limitación de velocidad por sentido,
corrupción, duplicación, expresiones de filtro (listas, rangos, `!`, `>`, `<`, comodines, `re:`,
CIDR, IPv6), selección de procesos y destinos, descarte de SYN, MTU, flapping, caducidad de NAT,
inyección de RST, picos de latencia, la programación, el registro de conexiones, la repetibilidad
(semilla), los escenarios, el archivo de configuración, el resumen (PL/EN), las traducciones de la
interfaz y la reproducción (semilla efectiva, registro de eventos, informe y comando de CLI). La
ventana se dibuja en memoria con su biblioteca real y se maneja: todas las páginas, en todos los
tamaños e idiomas. Las convenciones del repositorio (nombres, ninguna biblioteca gráfica en el
paquete central, capas permitidas) están protegidas por pruebas.

El **contrato de la CLI para CI/CD** se protege por separado:
- `tests/test_cli_runtime.py` - códigos de salida (0/1/3/4/5/6/130/143), precisión de `--duration` (no
  "hasta el informe más cercano"), separación de stdout/stderr, NDJSON, `-q`/`-v`, `--dry-run`,
  `--print-config`, `--min-packets`, precedencia de `--duration` sobre el archivo de configuración. Al
  bucle de informes se le inyecta un reloj, de modo que las pruebas de duración se ejecutan en
  microsegundos.
- `tests/test_failsafe.py` - la sesión se detiene sola tras `duration`, un hilo de captura muerto
  provoca un *fail-open* (liberar el controlador = la red vuelve), la ventana sobrevive a
  una excepción en su reloj, el hilo de selección de objetivos nunca toca la ventana, cerrarla siempre
  libera el motor.

**GitHub Actions** ejecuta las mismas pruebas en cada push (`.github/workflows/ci.yml`), en una
matriz de Linux + **Windows**: el conjunto de pruebas tras una **barrera de cobertura** (incluida la
ventana dibujada en memoria), aserciones de códigos de salida, una comprobación de NDJSON,
`--doctor` y `--license`, y después **una compilación del `.exe` con una prueba de humo del archivo
compilado** (`--version`, `--simulate`, una configuración incorrecta -> código 3) más una
comprobación de que el controlador WinDivert realmente se incluyó junto al exe, con un artefacto
descargable.

<!-- ci-jobs:start -->
Todos los jobs de ese workflow, y qué significa que uno esté en rojo:

| job | qué hace |
|---|---|
| `quick-checks` | tres comprobaciones cortas en una sola máquina, cada una con su propio resultado. **ruff**: el código muerto, las formas típicas de error, el techo de complejidad y el techo de argumentos hacen fallar la ejecución, y la familia de seguridad se informa y nunca bloquea. **mypy** sobre el paquete. En un pull request, también sus mensajes de commit y su descripción: en inglés, con guiones simples, sin nada privado de una máquina |
| `semgrep` | el conjunto de reglas por defecto del registro. ERROR, HIGH y CRITICAL hacen fallar la ejecución, el resto se imprime |
| `mutations` | rompe cada comportamiento protegido y demuestra que su prueba se pone en rojo. Un pull request ejecuta las entradas que tocó, la ejecución semanal las hace todas |
| `fuzz` | las pruebas que alimentan el programa con ajustes, paquetes, archivos y clics aleatorios, con 15 veces más entradas que en un pull request y nuevas cada vez. Semanal, y cuando se inicia a mano |
| `audit` | **pip-audit** contra el conjunto fijado. Semanal, para preguntar si el mundo se movió bajo versiones que no lo hicieron, y en un pull request que edita un archivo de requisitos, para preguntar si el conjunto se movió. La ejecución semanal abre un issue, y un pull request que fija algo vulnerable simplemente falla |
| `tests` | el conjunto de pruebas con la ventana dibujada en memoria, las comprobaciones de la ventana anterior y las aserciones de la CLI, en Linux y Windows |
| `linux-capture` | la captura en Linux sobre un kernel real: la línea de comandos como root, dentro de un espacio de nombres de red propio. La latencia y la pérdida deben llegar al objetivo y a nada más. No es obligatorio para fusionar |
| `build` | el ejecutable de Windows: su ventana abierta, su línea de comandos con prueba de humo, la comprobación del controlador y el análisis del registro de licencias |
| `cron-issue` | abre un issue cuando la ejecución semanal se pone en rojo, sin duplicados según qué jobs fallaron. Un cron es fácil de pasar por alto y nada más lo anuncia. También responde a una ejecución lanzada a mano, que es la única forma de ejercitarlo sin esperar a un lunes en rojo. Nunca se ejecuta en un pull request, y nunca cierra un issue por sí mismo |
<!-- ci-jobs:end -->

**Tres comprobaciones estáticas se ejecutan junto a las pruebas**, solo en Linux, porque leen el
código fuente en lugar de ejecutarlo. **ruff** hace fallar un pull request ante un hallazgo de código
muerto o de forma típica de error (`F` y `B`) e informa de la familia de seguridad (`S`, `ASYNC`)
como anotaciones que nunca bloquean. Dos de sus reglas son techos y no opiniones: `C90` para cuántos
caminos hay a través de una función y `PLR0913` para cuántos argumentos admite, ambos fijados en lo
más ancho que existe hoy, de modo que permanecen en silencio hasta que algo crezca más allá. **mypy**
comprueba los tipos del paquete. **semgrep** analiza con su conjunto de reglas por defecto del
registro, y un hallazgo en ERROR, HIGH o CRITICAL hace fallar la ejecución, mientras que todo lo que
queda por debajo se imprime íntegro. Las versiones de las tres herramientas están fijadas, de modo que
una versión nueva de un linter no puede poner en rojo un pull request que no cambió nada: ruff y mypy
en `requirements-lint.txt`, que CI instala por hashes exactos de archivo, y semgrep en
`requirements-scan.txt`, fijado solo a una versión. Semgrep es el único lugar donde una fijación no
puede prometer una respuesta estable de todos modos, porque descarga sus reglas al ejecutarse.

**Las dependencias se comprueban desde tres lados.** El job `audit` ejecuta pip-audit sobre el
conjunto de ejecución y de compilación tal como está instalado. `review new dependencies`
(`.github/workflows/dependency-review.yml`) hace fallar un pull request que añade una dependencia con
un aviso conocido o con una licencia que el proyecto no puede distribuir. **OSV-Scanner**
(`.github/workflows/osv-scanner.yml`) lee todos los archivos de requisitos fijados contra la base de
datos OSV: en `master` y cada semana informa a la pestaña Security, y en un pull request solo falla
cuando ese pull request incorpora un aviso nuevo.

**La ventana se mide, no solo se abre.** Las pruebas dibujan la ventana real en memoria, en todos
los idiomas y en los tamaños menor y mayor, y fallan cuando una palabra queda cortada, cuando dos
cosas se superponen o cuando una página es más ancha que la ventana. Las palabras alemanas y
ucranianas son más largas que las inglesas, ahí es donde se rompen las disposiciones, y así se han
detectado fallos invisibles en inglés. A cada una de esas reglas se le muestra primero un error
puesto a propósito, así que una que no ve nada también falla.

Las versiones se publican mediante un segundo workflow (`.github/workflows/release.yml`) con una
etiqueta `v*`. Comprueba la etiqueta contra `VERSION.txt`, se niega a publicar mientras los registros
de cambios sigan abiertos, compila y prueba el exe, y abre un **borrador** que lleva el SBOM SPDX.
Deliberadamente no publica ningún archivo: la clave de firma vive en una tarjeta de hardware a la que
ningún runner puede llegar, así que el archivo se firma en la máquina del mantenedor
(`tools/sign_release.py`) y se sube desde allí, y un tercer workflow certifica después los bytes que
realmente se distribuyen.

Una versión publicada lleva, por tanto, el zip, el `SHA256SUMS.txt` que este README indica verificar,
el SBOM y el paquete de atestación. Una versión completa lleva un quinto archivo, el instalador
`.msi`. Un candidato a versión no lo lleva, porque Windows Installer ignora el `-rc.1` y trataría a un
candidato y a su versión final como la misma versión.

## Estructura del proyecto

El código se divide en el paquete `beantester/`. Un lanzador delgado `bean_network_tester.py` queda en
la raíz, de modo que todos los comandos existentes (README, informes de reproducción, PyInstaller)
funcionan sin cambios.

```
bean_network_tester.py   lanzador + fachada de compatibilidad (reexporta la API pública)
beantester/              el paquete de la implementación
  core.py                núcleo puro de decisión por paquete (BeanCore)
  flow_table.py          registro de flujos con límite fijo de tamaño, para NAT y reinicios (puro)
  damage.py              cuánto dañó una sesión: motivos de descarte, proporciones de pérdida/corrupción
  engine.py              hilos de captura/inyección, estadísticas (BeanEngine)
  connlog.py             el registro de conexiones de la sesión: una fila por flujo, y su tope
  eventlog.py           la lista de eventos de la sesión: qué cambió, y los momentos que marcó
  wallclock.py           la hora del día de un momento que midió el reloj propio de la sesión
  ice.py                 la columna ICE: qué flujos UDP llevan STUN, y el camino que toman los datos
  driverwait.py          cuánto esperaron los paquetes en la cola del controlador antes de que la herramienta los recibiera
  matchers.py            expresiones de filtro (lista/rango/!/>/</comodín/re:), compartidas
                         por los campos de proceso, IP y puerto: una única fuente de verdad
  settings.py            modelo de ajustes, archivo de configuración, apply_settings
  scenario.py  presets.py  filters.py  summary.py  repro.py  views.py
  cli.py                 analizador de argumentos, modo CLI y despachador GUI/CLI
  exitcodes.py           CÓDIGOS DE SALIDA: el contrato de CLI/CI-CD (única fuente de verdad)
  clilog.py              salida de la CLI: registro en stderr ([bean]), datos en stdout (texto/NDJSON)
  winenv.py              Windows: administrador, elevación (UAC), desvinculación de la consola, DPI
  driver.py              ciclo de vida del controlador WinDivert + --doctor / --cleanup-driver
  fields.py              REGISTRO DE CAMPOS, única fuente de verdad: tipo, etiqueta, unidad,
                         rango, sección del formulario, ámbito del perfil, indicador de CLI
  validators.py          validación de números y rangos (compartida por GUI, CLI y archivo de configuración)
  portmap.py             tabla de sockets: puerto local -> PID (iphlpapi/ctypes, alternativa psutil),
                         y cada socket con su estado para las herramientas
  adapters.py            adaptadores de red y la ruta de salida (iphlpapi/ctypes), para las herramientas
  proxy.py               el proxy que usan esta cuenta y esta máquina (winhttp/ctypes y el
                         registro), solo lectura, para las herramientas
  tcpreset.py            restablecer una conexión TCP (iphlpapi/ctypes), para el menú de fila de la
                         página Connections
  targeting.py           conjunto vivo de puertos objetivo: árbol de procesos, pide reconstruirse ante un fallo
  target_resolver.py     reconstruye ese conjunto de puertos en su propio hilo, fuera del camino del paquete
  socketwatch.py         puerto local -> PID en vivo a partir de eventos SOCKET de WinDivert (fuente dirigida por eventos)
  jsonfile.py            escritura atómica + cuarentena de archivos de usuario corruptos
  ladder.py              la escalera de rutas: qué direcciones bloquea, paso a paso, el escenario de una llamada (puro)
  crashlog.py            registrador de fallos: quiet/note/once, cuarentena, informe en segundo plano
  appinfo.py             identidad de la aplicación y lector de versión (una sola fuente: VERSION.txt)
  i18n.py  paths.py  utils.py  processes.py  synthetic.py  legal.py  scenario_runner.py
  nettools/              la lógica detrás de las herramientas, un módulo por herramienta - sin ventana,
                         así que se prueba sin ella
  window/                la ventana, en PySide6
    start.py             la abre: el programa, el aspecto, la ventana y después lo que puede esperar
    core/                todo lo que hay detrás de la ventana, sin biblioteca gráfica: el formulario, la
                         sesión, las muestras, las tablas, los archivos, los atajos, la ayuda. Sigue vivo
                         cuando la ventana se construye de nuevo con otro idioma o tamaño
      toolbox/           qué pregunta, hace y dice cada herramienta, un archivo por herramienta
    look/                los temas, los tamaños y los iconos: el único lugar con valores en bruto
    widgets/             las piezas de las que se hace cada página. No saben nada del programa
    pages/               las páginas, y una oculta que muestra cada pieza en cada estado
      toolbox/           la página de una herramienta: una para todas, y las pocas que son distintas
    shell/               el marco alrededor de una página: el panel, la barra de la sesión, el registro
  gui/                   la ventana anterior a esta, en tkinter. Ya no se abre, pero la ventana aún usa
                         algunos de sus módulos
    app.py               composición de la ventana, estado, inicio/parada, estado modificado
    logview.py           el cuadro del registro: su cola, su búfer de líneas y su widget
    form.py              formulario generado a partir de fields.FIELD_DEFS
    form_search.py       emparejar una consulta escrita con el registro de campos (puro)
    scaling.py           DPI, píxeles escalados, geometría de ventana/gráfico/tooltip
    wheel.py             normalización de la rueda del ratón (una función pura)
    scrollable.py        ScrollableFrame + UN despachador global de rueda
    accordion.py         secciones plegables
    ui_state.py          persistencia del estado de la ventana (bean_network_tester_ui.json)
    prefs.py             preferencias de la GUI (idioma, gráfico, registro) guardadas en ui.json
    pages/               registro de páginas: control, stats (3 subpestañas), conns, toolbox (Tools)
    toolbox/             su pestaña Tools: el registro de herramientas y un panel por herramienta
    field_actions.py     rellenar un campo de la página Control desde otro lugar (menús de fila de tablas, pestaña Tools)
    clipboard.py         copiar un texto entero, confirmado releyendo el portapapeles
    links.py             los botones Donate y GitHub: el único código que abre una página web
    configure.py         configurar un widget solo con las opciones que realmente cambian
    panels/              ventanas secundarias: "About", "Settings" y el registro de eventos desacoplado
    widgets/             SortableTree (ordenación, diferencia de filas, menú de fila), su encabezado (orden, ocultación
                         y anchos de las columnas, arrastre) y la copia de filas
    table_layouts.py     la disposición de columnas de cada tabla, guardada en ui.json entre ejecuciones
    table_menu.py        las entradas de copia del menú de una fila, iguales en todas las tablas
    columns_dialog.py    la ventana "Columns": qué columnas muestra una tabla y en qué orden
    model_worker.py      reconstruye el modelo de una tabla en un hilo de trabajo (la UI nunca se bloquea)
    windows.py           clase base y registro de ventanas secundarias
    dialogs.py           sustitutos oscuros, dentro de la aplicación, de messagebox/simpledialog
    ladder_dialog.py     la ventana "Path ladder" y lo que rellena
    rates.py             promedio de rendimiento y el pico de cada vista (puro, comprobable)
    scope.py             qué cubren los números en pantalla (un único veredicto puro)
    crash.py             lo que la GUI le dice al registrador de fallos: contexto del informe, rastro
    csv_export.py        las dos exportaciones a CSV y los nombres de columna que escriben
    session_repro.py     con qué se ejecutó la sesión: el informe de reproducción y "Copy CLI command"
    applied.py           con qué compara el formulario "Apply changes" (un auxiliar puro)
    theme.py  chart.py  tooltip.py  profiles.py  icon.py  labels.py
lang/                    traducciones, un archivo por idioma
python/                  el ayudante para pytest publicado en PyPI (beannetworktester)
npm/                     el ayudante para Playwright Test publicado en npm (beannetworktester)
tests/                   pruebas de pytest
smoke_gui.py             smoke de la ventana anterior a esta, sobre un tkinter simulado
BeanNetworkTester.spec   la receta de compilación (onedir, console, asInvoker)
```

## Cómo funciona (en resumen)

El núcleo `BeanCore.decide()` es una función pura que decide el destino de un paquete por orden:
selección de objetivos -> modo LAN -> bloqueo (cortafuegos) -> NAT -> RST -> flapping -> MTU -> SYN
-> pérdida -> corrupción -> retardo/jitter/pico -> límite de rendimiento (un token bucket con un
búfer acotado, opcionalmente a partir de la programación) -> duplicación. El hilo de captura lee los
paquetes y ejecuta la decisión. El hilo de reinyección los envía en el momento elegido. Toda la
aleatoriedad pasa por un único generador (opcionalmente con semilla).

## Notas y limitaciones

- Modifica todo el tráfico de la clase elegida. Para pruebas más acotadas, elija **Programas** o
  **Direcciones de servidores**.
- Ping = ICMP: para afectarlo, elija un filtro que incluya ICMP.
- Un límite de velocidad es difícil de ver en el ping (paquetes pequeños): pruébelo con una descarga
  de archivo.
- Cortar una conexión real (RST) necesita un controlador de captura: WinDivert en Windows,
  eBPFDivert en Linux. La lógica está confirmada por pruebas que se ejecutan en todas partes.
- Una herramienta para probar sus propias aplicaciones y redes.

### Comportamientos que conviene conocer

- **La programación se repite en bucle**: tras el último paso vuelve al primero (`2:100:0, 2:500:0`
  alterna 2 s a 100 KB/s y 2 s a 500 KB/s, sin fin). Aplicar una programación modificada a mitad de
  sesión reinicia el ciclo desde el primer paso. Aplicar la misma de nuevo, o cambiar cualquier otro
  ajuste, deja el ciclo donde está.
- **La programación tiene prioridad sobre un límite fijo**: cuando el campo "Plan" no está vacío,
  los valores de "Descarga/Subida" (KB/s) se ignoran, porque el rendimiento procede de los pasos de
  la programación.
- **La programación es opcional, pero debe ser válida**: un campo vacío = sin programación, mientras
  que una entrada incorrecta (p. ej. `1:100`, `2:abc:0`) se notifica como error: la ventana no inicia la
  sesión y la CLI termina con un mensaje. Nada se omite en silencio.
- **Las expresiones de filtro se validan**: una entrada no válida en el campo de proceso/IP/puerto
  (p. ej. `999.1.1.1`, `2000-1000`, `>chrome`, `re:[`) se notifica como error en lugar de no hacer
  nada en silencio: en la GUI el campo se pone en rojo con el motivo debajo, y la CLI termina con un
  mensaje `error: ...`. La comparación de direcciones no depende de la notación (una forma IPv6 corta
  y una completa son la misma dirección).
- **Los positivos suman, las exclusiones restan**: `80,443,!8080` significa "80 o 443 pero no 8080", y
  `!53` solo significa "todo excepto 53". El orden de los términos no importa. Detalles y casos
  límite: [Sintaxis de filtros](#sintaxis-de-filtros-proceso--ip--puerto).
- **Los rangos son inclusivos en ambos extremos**: `8000-8100` abarca 8000 y 8100 (como en
  nmap/iptables), y `80-80` es exactamente un puerto.
- **Direcciones de servidores y Puertos de servidores se combinan con AND**: definir ambos campos
  acota al tráfico que cumple **las dos** condiciones a la vez.
- **Un límite de velocidad muy bajo = pérdida real**: con el búfer por defecto (1000 ms), el exceso
  por encima del límite se descarta una vez que el búfer se llena y se contabiliza como **"Por
  encima del límite de velocidad"** (un contador aparte, no "Perdidos al azar"). Así se comporta un
  enlace congestionado, de modo que "No entregados" puede ser entonces mayor que la pérdida
  definida. Solo con `--buffer 0` (un búfer sin límite) la cola de la herramienta crece hasta su
  tope máximo de **20 000** paquetes o **512 MB**, y entonces el exceso se contabiliza como
  **"Desbordamiento de cola"**. El tráfico ajeno al objetivo tiene otro tanto de espacio, así que
  sigue pasando.
- **Un campo Semilla vacío = una semilla aleatoria**: el programa sortea igualmente un valor
  concreto y lo muestra en los detalles de la sesión. En los archivos de configuración el valor `-1`
  significa "aleatorizar", por lo que `-1` no se puede usar como semilla normal (cualquier otro
  número, incluso uno negativo, funciona con normalidad).
- **La selección de procesos incluye los procesos hijo**: un socket pertenece al objetivo si el
  proceso **que lo abrió, o cualquiera de sus ancestros**, coincide. Por eso `chrome.exe` (o el PID de
  la ventana del navegador) también captura su proceso de red, que es el que mantiene todas las
  conexiones. Una exclusión explícita gana: `chrome, !chromedriver` no incluirá `chromedriver` a
  través de un padre.
- **La selección de procesos se rige por eventos de socket, no por un sondeo lento.** WinDivert nos
  entrega un paquete, no un PID, así que asociamos un paquete con su proceso por el **puerto local**.
  En Windows la herramienta observa los eventos de socket del sistema (connect / bind / accept /
  close) a medida que ocurren, de modo que una conexión nueva **o un flujo UDP** de un programa que
  **ya** está dentro del alcance se deteriora desde su mismísimo primer paquete: eso cubre las
  consultas DNS y QUIC, cada una de las cuales toma un puerto nuevo. La excepción es la *primera*
  conexión del programa: hasta que posee al menos un socket no hay nada por lo que reconocerlo, así
  que esa conexión pasa sin tocar. En Linux y en una simulación, la herramienta examina
  en su lugar la tabla de sockets varias veces por segundo: los primeros paquetes de cualquier
  conexión completamente nueva pueden colarse, y un intercambio muy corto (una consulta DNS) puede
  pasar entero. En ambos casos la vigilancia se ejecuta en su propio hilo, nunca
  en el que maneja los paquetes, así que nunca puede convertirse en tráfico perdido.
- **Si el programa probado se reinicia, apunte por NOMBRE, no por id de proceso.** Medido: un objetivo
  que sale y vuelve con un id de proceso nuevo se vuelve a detectar solo, y el reinicio cuesta
  exactamente una conexión: la que abre antes de poseer ningún socket. Apuntar a un **id de proceso**
  nunca se recupera, porque ese id nombraba al proceso que terminó: todo lo que ocurre tras el
  reinicio queda intacto. Un programa al que Windows asigne más tarde el mismo número también queda
  intacto: un id de proceso solo significa siempre el proceso que lo tenía cuando se fijó el objetivo.
  Desde la línea de comandos, la ejecución lo dice cuando ocurre y termina indicando qué parte del
  tráfico capturado estuvo realmente dentro del alcance. En la ventana, es un aviso encima de la página.
- **Una exclusión por sí sola también abarca todo lo que la herramienta no puede identificar.**
  `!chrome` en el campo de proceso significa "deteriorar todo excepto chrome", y "todo" incluye
  cualquier conexión cuyo proceso propietario no se pudo determinar: procesos protegidos del sistema
  que la herramienta no puede abrir y, con la alternativa de sondeo, los primeros paquetes de un
  socket completamente nuevo.
  **Por eso no use una exclusión para proteger una aplicación.** Si se quiere dejar en paz una
  aplicación, nombre la que SÍ se quiere romper (`--target thatapp`): entonces todo lo que no se
  identifique pasa sin tocar, que es la dirección segura. Esto es el reflejo de `!53` en los puertos,
  más abajo.
- **Una selección que no captura nada no rompe nada**: si ningún proceso que coincida tiene una
  conexión abierta, el tráfico pasa sin tocar. Eso cubre un programa que no se está ejecutando y otro
  que se ejecuta pero está inactivo. Cuando un programa así abre una conexión, la herramienta lo añade
  en milisegundos, de modo que los primeros paquetes de esa conexión pueden pasar sin tocar y el resto
  se deteriora. El programa lo dice explícitamente (un aviso encima de la página y una entrada de
  registro), porque "una ejecución en la que nada se rompió" se ve idéntica a "la aplicación aguantó".
- **Un nombre de proceso simple es una subcadena**: `chrome` también captura `chromedriver.exe`. Se
  mantiene a propósito (compatibilidad con configuraciones antiguas). Para mayor precisión, recurra a
  `re:^chrome\.exe$` o a la exclusión `chrome, !chromedriver`.
- **Un objetivo que nombra todos los programas no acota nada**: `*.exe`, `exe` o `*` coinciden con casi
  todos los procesos que tienen una conexión, así que una ejecución así recibe la misma advertencia al
  iniciar que una ejecución sin ningún objetivo.
- **En vivo y Conexiones muestran TODO el tráfico capturado por defecto**: todo el de la clase
  elegida. La selección (programas, servidores, puertos) decide solo **qué se rompe**, no lo que se
  ve en las tablas y los contadores. Dos interruptores de Ajustes, en la tarjeta **"Qué se
  cuenta"**, lo cambian, y no son lo mismo:
  - **"Contar solo el tráfico elegido"** acota los contadores, el gráfico, la tabla de Conexiones y
    su CSV a los programas y servidores elegidos. Cambia lo que VE, nunca lo que se captura, nunca
    lo que se deteriora, y se puede alternar en cualquier momento.
  - **"Capturar solo los servidores elegidos"** acota la *propia captura*: el controlador deja de
    entregar cualquier cosa que no sea el tráfico de su destino, así que las páginas cubren ese
    tráfico porque no hay nada más que cubrir. Se fija al iniciar la sesión, y solo funciona para un
    destino que el lenguaje de filtros del controlador pueda expresar: una dirección simple, una
    lista, un rango o un CIDR. Un comodín, un patrón `re:` o apuntar solo a un proceso no se pueden
    trasladar al controlador, y entonces la opción no hace nada. Los Ajustes indican cuál de las dos
    se obtiene **antes** de la sesión, el registro lo repite al inicio, y **"Tráfico capturado"** en
    los detalles de la sesión lo registra para la ejecución.

  Cualquiera que esté activada, **una línea en las páginas En vivo y Conexiones dice qué cubren los
  números**, incluido el caso en que la captura está acotada *y* hay un objetivo de proceso
  definido: la herramienta captura entonces el tráfico de su destino de todos los procesos y
  deteriora la parte de uno solo, así que los contadores cubren más que el deterioro. **Tres
  contadores se mantienen sobre todo el tráfico incluso con "Contar solo el tráfico elegido"
  activado**: "Desbordamiento de cola", "Descartados al detener" y "Envío fallido" cuentan paquetes
  que perdió *esta herramienta*, incluido el tráfico que nunca se seleccionó, y ocultarlos ocultaría
  el daño propio de la herramienta. El archivo al que se añaden líneas tampoco respeta ese
  interruptor: lleva ambos totales en columnas separadas. Una captura acotada sí se registra en cada
  fila en `capture_narrowed`, porque eso cambia lo que se contó en absoluto. El informe de
  reproducción y `--format json` llevan siempre ambos números.
- **El límite de velocidad da forma al PROMEDIO**: el token bucket deja pasar ráfagas cortas, de modo
  que "Máximo de bajada/subida" (promediado en una ventana de 1 s) puede ser algo superior al
  límite definido. Los duplicados cuentan para el límite (la segunda copia también viaja por el
  enlace).
- **El tiempo de ejecución cuenta desde el inicio**: queda bloqueado durante una sesión. Cuando se
  acaba, la sesión se detiene y deja los resultados en pantalla.
- **Detener una sesión descarta los paquetes que esperan en la cola de retardo**: el final es
  inmediato. Con una `latency` grande esto se nota como un "hueco" puntual. No es un error.
- **Un fallo a mitad de sesión siempre termina con la red restaurada**: si el hilo de captura o el de
  inyección muere, o deja de avanzar durante 10 segundos, el motor detiene la sesión por sí mismo y
  libera el controlador (*fail-open*), en lugar de mantener abierto un identificador al que nadie
  llega (esto era un camino real hacia "el usuario se queda de repente sin internet"). El motivo va
  al registro y a la lista de eventos. Un hilo que después sigue atascado se deja atrás en
  lugar de esperarlo, y la siguiente sesión lo dice en el registro.
- **Cerrar el programa libera el controlador WinDivert**: no tras cada sesión (reiniciar una sesión
  debe ser instantáneo), sino **una vez, al salir**. Mientras el controlador está cargado, el kernel
  mantiene abierto el `WinDivert64.sys` que está junto al exe, y entonces **el directorio del
  programa no se puede eliminar, aunque parezca vacío** (Windows deja borrar un archivo con un
  identificador abierto: desaparece de la lista, pero queda en *pending delete* y bloquea el
  directorio). Si algo queda atrás, el rescate sin reiniciar es
  `BeanNetworkTester.exe --cleanup-driver` (o `sc stop WinDivert` + `sc delete WinDivert`). Al
  salir, el programa toca solo el servicio `WinDivert` que carga, y lo deja cargado mientras otra
  copia de este programa lo esté usando. `--cleanup-driver` también detiene `WinDivert1.4` y
  `WinDivert1.1`, que instalan otros programas.

## Artículos sobre Bean Network Tester

- [How to Test Applications Under Poor Network Conditions with Bean Network
  Tester](https://www.softwaretestingmagazine.com/knowledge/how-to-test-applications-under-poor-network-conditions-with-bean-network-tester/) -
  Software Testing Magazine (en inglés)
- [Symulacja niekorzystnych warunków sieciowych podczas testowania aplikacji z Bean Network
  Tester](https://testerzy.pl/baza-wiedzy/narzedzia/symulacja-niekorzystnych-warunkow-sieciowych-podczas-testowania-aplikacji-z-bean-network-tester) -
  testerzy.pl (en polaco)

## Cómo contribuir

Las contribuciones son bienvenidas. [CONTRIBUTING.md](CONTRIBUTING.md) explica cómo preparar las
pruebas y las convenciones que sigue el proyecto. Lea también el
[Código de conducta](CODE_OF_CONDUCT.md). Los informes de errores y las solicitudes de funciones
pasan por las plantillas de issues, y los problemas de seguridad se tratan en privado mediante la
[política de seguridad](SECURITY.md).

## Apoyar el proyecto

El proyecto lo desarrolla **DonislawDev** y es gratuito. Si la herramienta ahorra tiempo y se desea
que aparezcan más funciones, se puede apoyar su desarrollo **de forma voluntaria**:

**https://donislawdev.com/support/**

El apoyo es totalmente opcional: toda la funcionalidad funciona sin él. En el programa, el botón
**Donar** del panel de la izquierda lleva allí. El botón **GitHub** que
hay junto a él abre la página de este proyecto.

## Autor

**DonislawDev** - https://donislawdev.com/

Bean Network Tester está creado con un flujo de trabajo asistido por IA.

## Licencia

Bean Network Tester es **software libre y de código abierto**, con licencia **GNU General Public
License, versión 3 (GPLv3)**: véase el archivo [LICENSE](LICENSE).

En resumen: es libre de usarlo para cualquier fin (privado o comercial), de estudiar cómo funciona y
modificarlo, y de redistribuir copias, incluidas las modificadas, siempre que se transmita el
programa bajo los mismos términos de la GPLv3 y se ponga a disposición el código fuente
correspondiente. El programa se proporciona "TAL CUAL", sin garantía y sin responsabilidad por parte
del autor. El autor es **DonislawDev**.

### Marcas comerciales y las cifras de las redes

Ookla, Speedtest, Starlink, HughesNet y Viasat son marcas comerciales de sus respectivos titulares.
Se nombran en este proyecto por una única razón: indicar de **quién son las mediciones publicadas**
de las que proceden las cifras de una red. Bean Network Tester no está afiliado a ninguno de
ellos, ni cuenta con su respaldo o patrocinio, y aquí no se redistribuye ninguno de sus datos: solo
cifras individuales, citadas con su fuente, como lo hace cualquier documento técnico.

### Lo que se crea con él es suyo

**La GPL cubre el programa, no lo que este produce.** Los archivos de escenario que se escriban, las
redes y los archivos de ajustes guardados, los informes de reproducción, los CSV exportados, los
archivos de registro y las capturas de pantalla son obra propia. Usar Bean Network Tester no los
somete a la GPL ni obliga a publicar nada. Manténgalos en privado, distribúyalos con un producto de
código cerrado, véndalos: es decisión suya.

Lo único que hay que mantener aparte: los escenarios de ejemplo que vienen **con** el programa, en el
directorio `scenarios/`, forman parte del proyecto y son GPLv3 como el resto. Un escenario escrito por
uno mismo no lo es, aunque se haya partido de uno de ellos y se hayan cambiado los números.

### Los paquetes para pruebas: MPL-2.0

El código de los paquetes `beannetworktester` para pruebas (pip y npm, la parte que importan las
pruebas, aquí en `python/beannetworktester` y `npm/beannetworktester`) está bajo la Mozilla Public
License 2.0 (MPL-2.0), no bajo la GPL. Puede usarse en las pruebas de cualquier proyecto, incluidos
los de código cerrado, y las pruebas siguen siendo suyas. Si se modifica uno de esos archivos y se
distribuye, ese archivo sigue bajo la MPL-2.0. El programa que llevan los paquetes es el mismo
programa GPLv3 que en el resto del proyecto y se ejecuta como un programa aparte.

## Componentes de terceros

El programa usa bibliotecas de otros autores, con sus propias licencias, entre ellas
**[WinDivert](https://www.reqrypt.org/windivert.html)** y
**[PyDivert](https://github.com/ffalcinelli/pydivert)** con **LGPLv3**,
**[psutil](https://github.com/giampaolo/psutil)** (BSD), **[CPython](https://www.python.org/)**
(PSF), **[Qt](https://www.qt.io/)** y **[Qt for Python](https://doc.qt.io/qtforpython-6/)**
(LGPLv3), **[OpenSSL](https://www.openssl.org/)** (Apache 2.0, en el zip de Windows, para el TLS de
la herramienta NAT y STUN - el paquete de Linux usa el del sistema) y el cargador de arranque de
**[PyInstaller](https://pyinstaller.org/)**. La lista completa, las versiones y las direcciones del
código fuente están en [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md), y los textos completos de
las licencias están en el directorio `licenses/`. Desde el propio programa: `--license` (CLI) o el
botón **Acerca de** de la interfaz.

Las bibliotecas LGPL se pueden sustituir por versiones propias compatibles con la interfaz, y las dos
se sustituyen de manera distinta. **WinDivert** es una DLL y un controlador que se cargan desde el
disco en tiempo de ejecución, así que se cambian los archivos en `_internal\pydivert\windivert_dll\`,
y por eso el programa se compila como **onedir** y no como un solo archivo. **PyDivert** es Python
puro y está compilado dentro del .exe, así que se sustituye volviendo a compilar el programa contra
su versión, o ejecutándolo desde el código fuente. Dejar una copia modificada junto al .exe no
funciona, y [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) lo dice en lugar de dejar que se
descubra por cuenta propia. La GPLv3 es compatible con las licencias de estos componentes, y nada en
la licencia del proyecto restringe los derechos que se derivan de ellas.

## Privacidad: sin telemetría

Bean Network Tester **no envía nada por su cuenta**. No tiene telemetría, ni comprobación de
actualizaciones, ni servicios externos. La herramienta captura tráfico de red en su equipo, y esos
datos **nunca salen de él**. Algo sale solo cuando se pide, de tres maneras.

**Una página en el navegador** - la página de apoyo o la página del proyecto en GitHub, cuando se
hace clic en el botón correspondiente.

**Las herramientas de la página Herramientas que envían algo**, cada una solo después de pulsar su
botón:

- **Ping** envía solicitudes de eco a la dirección que se escribe, de Ping a "Detener".
- **NAT y STUN** envía, al pulsar "Comprobar", unas pocas solicitudes a los dos servidores que se
  escriben y pequeños paquetes de prueba a la propia dirección pública de esta red.
- **Escaneo de puertos** envía una conexión TCP o un datagrama UDP a cada puerto que se elige en la
  dirección que se escribe, y otra vez a un puerto que no respondió y se vuelve a preguntar, de
  "Escanear" hasta el final o "Detener".
- **Dispositivos** envía un datagrama UDP vacío a cada dirección de la red elegida, dos pings a cada
  dispositivo que encuentra y una pregunta por su nombre, de "Escanear" hasta el final o "Detener".
  Los nombres se buscan como en cualquier programa: normalmente responde el router, y un servidor
  DNS de fuera de la red puede recibir la pregunta si este equipo usa uno. Los dispositivos
  encontrados y los nombres que se les dan se quedan en un archivo de este equipo.
- **¿Dónde está el problema?** pregunta cada dos segundos (dos veces por segundo en las diez
  primeras rondas), de "Comprobar" a "Detener", al router, al primer dispositivo de la red del
  proveedor, a 1.1.1.1 (Cloudflare) y a 8.8.8.8 (Google), al servidor DNS (por el nombre de uno de
  esos dos) y al servidor que se escribe.
- **Lag con carga** hace ping a 1.1.1.1 (Cloudflare), o a 8.8.8.8 (Google) si el primero no
  responde, cuatro veces por segundo, de "Medir" hasta el final o "Detener". No descarga nada.
- **Comparar servidores** pregunta a los servidores que se escriben, dos veces por segundo, de
  "Comparar" hasta el final o "Detener".

Si un sitio no responde a los pings, las tres últimas abren en su lugar una conexión TCP a su puerto
443 u 80, o al puerto que se escribe, y la cierran enseguida. En una red sin IPv4 se pregunta a las
direcciones IPv6 de Cloudflare y Google.

Si se escribe un nombre en lugar de una dirección, el sistema lo busca primero, como para cualquier
programa.

**Una aplicación de asistente de IA**, si se añade una y se activa **Permitir que los asistentes de
IA lean y planifiquen** en **Ajustes > Asistentes de IA**: lo que Bean Network Tester le dice
(resultados de pruebas, nombres de programas, direcciones) va al servicio de IA que usa esa
aplicación. Con el segundo interruptor también activado, las comprobaciones de red que pide van
adonde pide. **NAT y STUN** y **¿Dónde está el problema?** no transmiten las direcciones públicas de
esta red, y **Dispositivos** no transmite direcciones de hardware (MAC), ni direcciones públicas, ni
los nombres que se les dieron. Más en [Asistentes de IA (MCP)](#asistentes-de-ia-mcp).

## Una nota sobre SmartScreen y el antivirus

**Desde la 0.5.0 el .exe está firmado**, con un certificado cuya clave privada vive en una tarjeta de
hardware que nunca sale del escritorio del mantenedor, así que Windows nombra al editor en lugar de
decir "Editor desconocido". Conviene tener claro lo que eso aporta y lo que no: un certificado nuevo
aún no tiene reputación en SmartScreen, por lo que todavía puede aparecer una advertencia durante un
tiempo, y algunos antivirus pueden seguir dando una falsa alarma sobre un programa que pide derechos
de administrador y carga un controlador de red. Lo que cambia es que la advertencia ahora dice quién
lo firmó. El **propio controlador WinDivert está firmado digitalmente por su autor**. Aún se puede
comparar la suma de comprobación SHA-256 de la versión (`SHA256SUMS.txt`) para confirmar que el
archivo llegó sin cambios.

**También se puede comprobar lo que contiene la descarga, no solo que no ha cambiado.** Cada archivo
de versión lleva una declaración firmada que enumera todo lo que hay dentro, hecha por el propio
workflow de este repositorio sobre los bytes exactos que se descargaron:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip -R donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Una suma de comprobación demuestra que el archivo coincide con lo que dice la página de la versión.
Esto demuestra que la lista de materiales que lo acompaña describe esos mismos bytes, y que la
declaración la hizo un workflow de este repositorio y no quien le entregó el archivo.

`--predicate-type` no es opcional. Sin él, `gh` busca una declaración de procedencia de compilación y
responde `HTTP 404`, porque el archivo que se descarga se **firmó en la máquina del mantenedor**, no
se compiló en un runner: la clave de firma está en una tarjeta a la que ningún runner puede llegar. La
procedencia se atestigua para la compilación sin firmar dentro del workflow. Lo que viaja con la
versión es la lista de materiales sobre el archivo firmado.

Ese comando pregunta a GitHub qué atestaciones existen. La prueba también se distribuye **como
archivo**, `BeanNetworkTester-vX.Y.Z.sigstore.json`, de modo que se puede comprobar el archivo
comprimido con una evidencia que viajó con él:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip --bundle BeanNetworkTester-v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Hacen falta ambos indicadores adicionales y ninguno es decoración. `--repo` nombra el repositorio con
el que tiene que coincidir la identidad de la firma. `--predicate-type` está ahí porque este paquete
es la atestación del **SBOM**, y `gh` busca una de procedencia de compilación a menos que se indique
otra cosa: sin él se obtiene "no attestations found with predicate type", que es la herramienta siendo
precisa y no estando rota. Cuando el archivo es bueno, no imprime nada y termina con 0. Si se cambia
un solo byte, termina con 1.

Son tres declaraciones, y conviene saber que responden a preguntas distintas. La **firma** dice quién
respalda el archivo. El **paquete de arriba** vincula este archivo exacto con su lista de materiales,
y se hace después de firmar, sobre los bytes que se descargaron. La **procedencia de compilación**
dice qué commit y qué workflow produjeron la compilación que luego se firmó: describe
necesariamente la compilación sin firmar, porque firmar cambia los bytes, y vive en el almacén de
atestaciones de este repositorio y no en la descarga.

### Qué hay dentro de la descarga y cómo comprobarlo

Cada versión lleva un **SBOM**: una lista, en el formato estándar SPDX, de cada componente de
terceros de la compilación con su versión, su licencia y el lugar donde está su código fuente. Es la
misma lista que imprime `BeanNetworkTester.exe --license`, en una forma que una herramienta puede
leer.

El SBOM está **firmado contra el archivo que describe**, de modo que ambos no se pueden separar:

```bash
gh attestation verify BeanNetworkTester-vX.Y.Z-windows-x64.zip --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Una suma de comprobación dice que el archivo llegó sin cambios. La atestación dice que *esta* lista
de materiales pertenece a *este* archivo, y que la declaración la hizo el workflow de publicación de
este repositorio. Si se omite `--predicate-type`, `gh` busca en su lugar una declaración de
procedencia de compilación y responde `HTTP 404`.
