<p align="center">
  <img src="assets/logo.png" alt="LootLingo Logo" width="140" />
</p>

<h1 align="center">LootLingo</h1>

<p align="center">
  <strong>Traductor OCR en tiempo real (Inglés -> Español) para cualquier juego de Windows en modo Ventana o Pantalla completa sin bordes.</strong>
</p>

<p align="center">
  <a href="https://github.com/snolls/LootLingo/releases/latest">
    <img src="https://img.shields.io/github/v/release/snolls/LootLingo?style=for-the-badge&color=0284C7" alt="Última versión" />
  </a>
  <img src="https://img.shields.io/badge/Windows-11-0F172A?style=for-the-badge&logo=windows11&logoColor=38BDF8" alt="Windows 11" />
  <img src="https://img.shields.io/badge/OCR-Windows%20Nativo-10B981?style=for-the-badge" alt="Windows OCR" />
</p>

---

## Capturas reales de la aplicación

<p align="center">
  <img src="assets/screenshot_overlay.png" alt="Ventana flotante de LootLingo" width="54%" />
  &nbsp;
  <img src="assets/screenshot_settings.png" alt="Panel de ajustes de LootLingo" width="42%" />
</p>

### Ejemplo de traducción en pantalla sobre juego

<p align="center">
  <img src="assets/preview_overlay.png" alt="Ejemplo de LootLingo traduciendo tooltips e interfaz en tiempo real" width="100%" />
</p>

---

## Descarga e instalación (Windows 11)

1. Ve a **[Releases](https://github.com/snolls/LootLingo/releases/latest)**.
2. Descarga **`LootLingo-Setup.exe`** y ejecútalo (instala acceso directo en el Escritorio y Menú Inicio en `%LOCALAPPDATA%\Programs\LootLingo`, sin pedir permisos de administrador).
3. **Actualizaciones automáticas:** LootLingo comprueba nuevas versiones en GitHub al iniciar (y desde **Ajustes -> Buscar actualizaciones**) e instala la actualización conservando tu `config.json`.

---

## Características principales

- **Compatible con cualquier juego de Windows:** funciona en cualquier RPG, ARPG, MMO, roguelike o estrategia que corra en modo **Ventana** o **Pantalla completa sin bordes**.
- **Superposición directa en pantalla (*In-Place Overlay*):** dibuja las traducciones justo encima del texto original en inglés, 100% *click-through* y con detección de tablas, columnas y pestañas para evitar solapamientos.
- **Traducción bajo el cursor (`F8`):** traduce tooltips flotantes de objetos, habilidades o estadísticas en cualquier punto del monitor (con recorte automático en bordes y multimonitor).
- **Modo en vivo inteligente (`F10`):** escanea una zona fija guardada solo cuando detecta cambios visuales reales y se pausa automáticamente al girar la cámara 3D.
- **Windows OCR nativo + caché en memoria:** lectura ultra rápida sin instalar Tesseract y sin necesidad de API keys.
- **Captura directa con traducciones (`F11`):** guarda un PNG con el juego y las etiquetas traducidas visibles y lo copia al portapapeles (`Ctrl + V`).

---

## Atajos globales

| Atajo | Acción |
|---|---|
| `Alt + Q` | Seleccionar y guardar zona fija de OCR |
| `F9` | Traducir zona fija bajo demanda |
| `F8` | Traducir recuadro bajo el cursor (tooltips flotantes) |
| `F10` | Activar / pausar modo en vivo en zona fija |
| `F11` | Capturar pantalla con traducciones visibles (portapapeles + `capturas/`) |
| `Alt + T` | Ocultar / mostrar ventana de control (las traducciones en pantalla siguen activas) |
| `Alt + K` | Activar / desactivar modo *click-through* en la ventana de control |

---

## Compilar desde código fuente

```powershell
pip install -r requirements.txt
.\build_exe.ps1
```

Genera `dist\LootLingo.exe` y el instalador `dist\LootLingo-Setup.exe` (requiere Inno Setup 6).
