<p align="center">
  <img src="assets/logo.png" alt="TraductDF2 Logo" width="128" />
</p>

# TraductDF2

Traductor de escritorio ligero en tiempo real (**inglés -> español**) mediante **Windows OCR nativo** para **Dungeon Defenders 2** (modo Ventana o Pantalla completa sin bordes).

## Descarga e instalación (Windows 11)

1. Ve a [Releases](https://github.com/snolls/TraductDF2/releases/latest).
2. Descarga **`TraductDF2-Setup.exe`** y ejecútalo (instala acceso directo en el Escritorio y Menú Inicio, sin permisos de administrador).
3. La aplicación busca actualizaciones automáticamente en GitHub al iniciar y permite instalarlas con un clic conservando tu `config.json` y `glossary.json`.

## Características

- **Superposición en pantalla (*In-Place Overlay*):** pinta las traducciones directamente encima del texto original en inglés, *click-through* total y con layout anti-solapamiento para tablas, cuadros y pestañas.
- **Ventana flotante moderna:** tema oscuro, `always on top`, opacidad configurable, arrastrable, redimensionable y modo *click-through*.
- **Glosario editable de DD2 (`glossary.json`):** términos exactos (`Defense Power` -> `Poder de Defensa`, `Shards` -> `Fragmentos`, etc.) protegidos antes de traducir, editables en caliente con limpieza automática de caché.
- **Windows OCR nativo + caché:** captura rápida con `mss` y traducción con cadena de respaldo (`Google GTX` -> `deep-translator` -> `MyMemory`).
- **Actualizador integrado:** comprueba `snolls/TraductDF2` en GitHub Releases y actualiza la instalación automáticamente.

## Atajos globales

| Atajo | Acción |
|---|---|
| `Alt + Q` | Seleccionar y guardar zona fija de OCR |
| `F9` | Traducir zona fija bajo demanda |
| `F8` | Traducir recuadro bajo el cursor (tooltips flotantes) |
| `F10` | Activar / pausar modo en vivo en zona fija |
| `F11` | Capturar pantalla con traducciones visibles (copia al portapapeles y guarda PNG) |
| `Alt + T` | Ocultar / mostrar ventana de control (las traducciones en pantalla siguen activas) |
| `Alt + K` | Activar / desactivar modo *click-through* en la ventana de control |

## Compilar desde código fuente

```powershell
pip install -r requirements.txt
.\build_exe.ps1
```
