[English](README.md) · [Українська](README.uk.md) · **Español** · [Français](README.fr.md)

# Sunshine Store

Una tienda de aplicaciones para Linux basado en **Arch, Debian, Fedora y openSUSE** (y para Windows), construida sobre el
[gestor de paquetes UNI](https://github.com/tak0dan/UNI-pkg-manager). Una sola búsqueda abarca **los repositorios de tu distribución**
(pacman, apt, dnf o zypper), el **AUR** en Arch, **Flatpak**, **AppImage** y **Snap**, y la misma aplicación disponible en varios sitios se muestra como una sola tarjeta.
Creada para [SunshineOS](https://github.com/tak0dan/SunshineOS), donde la Store es el lugar gráfico para explorar y gestionar aplicaciones en los distintos Sun. También funciona por separado en las distribuciones Linux compatibles y en Windows.

**Versión actual:** Sunshine Store 0.12.18, con UNI 0.8.9. Hay paquetes para Arch como `uni-pkg-git` y `sunshine-store-git`.

![Home](screenshots/store-home.png)

**Sitio web:** [tak0dan.github.io/sunshine-store](https://tak0dan.github.io/sunshine-store/): prueba las disposiciones y los temas
y consigue los comandos de instalación.

## Un frontal para UNI
Sunshine Store dibuja; [**UNI**](https://github.com/tak0dan/UNI-pkg-manager) hace el trabajo. Su motor se ocupa del catálogo y la
búsqueda, todas las fuentes de paquetes, los comandos de la cola, el ayudante con privilegios, los complementos, los widgets, los perfiles, las noticias, los iconos y
la tienda en terminal. La tienda en sí es la ventana: disposiciones, temas y las páginas que muestran lo que ofrece el motor (y
el lugar donde se conectarán los futuros complementos). Instalar la tienda instala primero UNI: en Arch la compilación produce dos
paquetes, `uni-pkg-git` y `sunshine-store-git`; en Windows el instalador configura UNI y después añade la ventana.

## Widgets
La página **Widgets** lista lo que ofrece tu escritorio y lo activa:

| Escritorio | Qué puedes hacer |
|---|---|
| KDE Plasma | añadir widgets instalados al escritorio, quitarlos, conseguir más en KDE Store |
| Xfce | añadir plugins al panel, instalar más desde los repositorios (quítalos desde el menú del propio panel) |
| GNOME | activar y desactivar extensiones de Shell |
| Windows | instalar programas de widgets (Rainmeter, TrafficMonitor, PowerToys, ModernFlyouts) e iniciarlos con Windows |

![Widgets](screenshots/store-widgets.png)

## Disposiciones
Elige una en *Ajustes → Disposición*; cada disposición funciona con cada tema. Hay ocho: Modern (predeterminada), Classic, Sleek,
Minimalistic, Gaming (acceso rápido y un rincón con noticias, tendencias y controles), Magazine, Compact y Dock. Las capturas están en el
[README en inglés](README.md#layouts).

## Mundos
Dieciocho temas con arte de fondo, formas de tarjetas, botones y tipografías de títulos propios, en *Ajustes → Mundos*. Funcionan
con cualquier disposición. Doce usan ilustraciones suministradas (`src/art/`); los otros seis dibujan sus fondos con código (`src/skins.py`). Los fondos de los temas de juegos
muestran personajes, vehículos o escenas de esos juegos; parte de las ilustraciones está generada con IA. Los temas de juegos no son oficiales, solo son estilos de aficionados; todas las marcas pertenecen a sus propietarios. Se usan tipografías
más bonitas si están instaladas (por ejemplo Rajdhani, Cinzel, Monocraft, Oswald, IM Fell English); si no, se usa una
tipografía instalada parecida. Todas las capturas de los temas están en el [README en inglés](README.md#worlds).

## En el terminal
`sunshine-store-tui` (también `sunshine-store --tui` o `uni store`) es toda la tienda sin ventana: categorías,
búsqueda, instaladas, actualizaciones, cola, complementos, noticias, favoritos, perfiles y ajustes. Teclas: `/` buscar, `a` cola,
`i` instalar, `f` favorito, `u` actualizar todo, `q` salir. Los comandos se ejecutan en tu terminal, así que las peticiones de contraseña funcionan como siempre.
En Arch el paquete trae consigo `python-textual`.

![Terminal: categories](screenshots/tui-explore.png)

## Novedades de la 0.12.18
- **Botón de deshacer.** Tras una ejecución que escribió un script de deshacer, el panel del terminal lo ofrece como botón.

## Novedades de la 0.12.17
- **Compatibilidad con UNI 0.8.9.** El paquete actual de la Store requiere UNI 0.8.9 o posterior: los pasos de la cola se comprueban dos veces y reciben un script de deshacer, y la fila de Microsoft Store explica por qué no está disponible.

## Novedades de la 0.12.16
- **Compatibilidad con UNI 0.8.8.** El paquete actual de la Store requiere UNI 0.8.8 o posterior.
- **Intereses en el primer inicio** (juegos, música, diseño, estudio, programación…) deciden qué estantes muestra la página de inicio.
- **El comando de instalación siempre es visible** y se puede copiar, y cambia según la fuente que elijas.
- **Terminal enlazado.** Un terminal en la parte inferior (se alterna con Ctrl+`) ejecuta cada instalación y eliminación, con salida
  en color completa y progreso en vivo, y responde a lo que escribas en él. Arrastra su borde superior para cambiar el tamaño; la altura se recuerda.
- **Cambio de temas.** 20 temas de color básicos en *Ajustes → Apariencia*, aplicados al instante.
  *Crear un tema a partir de un fondo de pantalla…* genera una paleta desde cualquier imagen. Se comprueba el contraste del texto para que cada tema siga siendo legible.
- **Botón «Actualizar todo»** en la barra de título: paquetes nativos, fuentes de escritorio y paquetes de lenguajes gestionados de una vez, en el terminal de abajo.
- **Elige tus fuentes.** En la búsqueda, activa cualquier combinación de fuentes disponibles; la elección se recuerda.
- **Aplicaciones y juegos de Windows.** Una página *Windows* con una zona para arrastrar y soltar ejecuta un instalador con Wine (o Proton mediante umu-launcher) en el terminal, un prefijo por programa, y crea la entrada del menú.
- Versiones relacionadas (`-bin`, `-git`, …) del AUR en cada página de producto.

El historial completo de cambios hasta la 0.12.15 y anteriores está en el [README en inglés](README.md).

## Instalación

**Windows 10 / 11** (PowerShell, sin derechos de administrador):

```powershell
irm https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.ps1 | iex
```

**Arch Linux y derivadas**: `yay -S sunshine-store` (el paquete de AUR se actualiza con cada versión)

**Debian, Ubuntu, Fedora, openSUSE y derivadas** (ejecútalo de nuevo para actualizar):

```sh
curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh
```

La instalación y las actualizaciones salen solo de etiquetas de versión, nunca vuelven por sí solas a una versión anterior y
cambian a la nueva solo cuando está lista.

**Comprobación de actualizaciones.** Fuera de Arch (donde lo hace tu ayudante de AUR) la tienda busca una vez al día una etiqueta de
versión más reciente y te avisa; actualizas con el botón de la tienda. Es un temporizador de usuario de systemd
(`sunshine-store-update.timer`), una entrada de autoinicio XDG donde no hay systemd y una tarea programada
en Windows. Nunca instala nada por sí mismo. Desactívalo con el ajuste «Buscar actualizaciones» o ejecuta
el instalador con `SUNSTORE_NO_UPDATE_CHECK=1` (se recuerda para próximas actualizaciones; `=0` lo devuelve).
En Linux, quítalo a mano con `systemctl --user disable --now sunshine-store-update.timer` o borrando
`~/.config/autostart/sunshine-store-update.desktop`.

**El instalador de Windows como programa.** `SunshineStoreSetup.exe` instala y actualiza: ejecútalo de nuevo para actualizar,
`--check` solo comprueba, `--repair` reinstala. Pregunta antes de cambiar
nada (`--yes --quiet` para uso desatendido). Descarga el `install.ps1` de la versión más reciente, que instala
Python si falta. El programa **no está firmado**, así que Windows SmartScreen avisará. Compílalo
tú mismo con `sh windows/updater/build.sh` (Docker o Podman).

Después de cambiar temas, disposiciones o capturas, reconstruye el sitio web con `python3 tools/build-site.py`.
Desde el código fuente: instala primero [UNI](https://github.com/tak0dan/UNI-pkg-manager) y luego `sudo make install` aquí.
Desarrollo: clona UNI junto a este repositorio (o define `UNI_PATH`); la ventana usa esa copia. Pruebas: `make test`.

Probado en contenedores limpios de Debian 13, Fedora y openSUSE Tumbleweed (instalación, catálogo, instalar y quitar
un paquete mediante el ayudante, y la ventana arrancando sin pantalla).

En Arch necesita `python-pyqt6`, `polkit`; recomendados: `libjxl` (iconos de aplicaciones de repositorios), `paru` o `yay` (instalaciones de AUR), `flatpak`, `wine` (aplicaciones de Windows), `pacman-contrib` (recuento de actualizaciones),
`archlinux-appstream-data`, `inter-font`, `ttf-cormorant`. Los resultados de Snap aparecen solo si `snapd` está instalado.
Activa la actualización del catálogo en segundo plano: `systemctl --user enable --now uni-catalog.timer` (o usa Ajustes).

## Idioma
La tienda (ventana y terminal) está disponible en inglés, ucraniano, español y francés. El idioma se toma de la configuración regional del sistema;
cámbialo en *Ajustes → Comportamiento → Idioma* o con la variable `SUNSHINE_STORE_LANG=es` (`en`, `uk`, `es`, `fr`).
El texto sin traducir se muestra en inglés.

## Cómo funciona el catálogo
- **Generaciones.** Los datos de los paquetes se escriben por fuente en instantáneas que los lectores no ven. Publicar una generación del catálogo es
  una pequeña transacción de base de datos, de modo que una actualización interrumpida o fallida nunca puede dañar el catálogo que estás usando. La
  generación anterior se conserva para volver atrás y luego se limpia.
- **Una fuente fallida nunca es una fuente vacía.** Si falla una descarga, o una instantánea es sospechosamente pequeña, esa fuente conserva
  sus últimos datos buenos y se marca como *obsoleta*; las fuentes sanas se publican. Las fuentes sin cambios (ETag / Last-Modified / huella de la base de datos de
  pacman) no cuestan nada y no reconstruyen nada. Hay un coordinador de actualización por usuario: la aplicación y el servicio de systemd
  comparten un bloqueo, así que nunca indexan a la vez.
- **Identidades y relaciones.** Cada paquete pertenece a una identidad de software; las identidades se enlazan con relaciones tipadas
  (`client_for`, `integration_for`, `fork_of`) halladas a partir de nombres de paquetes, descripciones y, opcionalmente, datos de bifurcaciones de GitHub
  (en caché, como máximo 25 peticiones a la API por actualización; define `GITHUB_TOKEN` para subir el límite). Cada enlace tiene una confianza y su
  evidencia, visibles como información emergente. El catálogo principal nunca depende de este enriquecimiento.
- **Tus correcciones.** Añade `~/.config/sunshine-store/identities.json` para añadir alias o relaciones, o para ocultar una errónea:
  `{"aliases": {"discord": ["my-discord-build"]}, "relations": [{"src": "oxycode", "dst": "discord", "kind": "client_for"}], "deny": [{"src": "x", "dst": "y"}]}`.
  El grafo de identidades se reconstruye automáticamente al cambiarlo.
- **Actualizar** conserva tu catálogo existente: se migra en su sitio y sigue siendo buscable mientras se construye el índice nuevo.

## Línea de comandos
La línea de comandos es la de UNI: `uni catalog refresh | status | search`, `uni addons`, `uni widgets`, `uni profile`, `uni news`,
`uni update`, `uni queue` (`sunstore`, `uni cli` y `uni-cli` son el mismo programa). Consulta el [README de UNI](https://github.com/tak0dan/UNI-pkg-manager).

## «Cannot read ... (permissions)»
Un paquete compilado en una carpeta cuyos permisos predeterminados (ACL) dejan fuera a otros usuarios puede instalar archivos que solo root
puede leer. La tienda nombra esos archivos al iniciar, con el paquete al que pertenecen y el comando que los abre; nunca
cambia nada por sí misma. Nuestros propios paquetes e instaladores establecen permisos legibles.

## Licencia
GPL-3.0-or-later. Consulta [LICENSE](LICENSE). Eso cubre el código. **Las imágenes y gráficos incluidos no están cubiertos por la GPL**
([SunshineOS Image License](src/art/NOTICE)): uso personal sin ánimo de lucro, plataformas de software libre que no ganan dinero
y bifurcaciones con licencia GPL-3.0 o AGPL-3.0; lee la licencia para conocer las condiciones. El material de terceros conserva los derechos de sus propietarios.

La interfaz es código original de este proyecto. Su disposición toma las ideas generales comunes a tiendas de aplicaciones como GNOME
Software y KDE Discover (un selector de vistas, mosaicos de categorías, tarjetas de aplicaciones), y los nombres de las categorías proceden de la
especificación de menús de escritorio de freedesktop.org. No se incluye código fuente ni arte de esos programas.
