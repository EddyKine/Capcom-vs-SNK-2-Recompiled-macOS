# Capcom vs. SNK 2 Recompiled para macOS

[English](README.en.md) · [Análisis y video en Emuportal](https://emuportal.cl/como-hicimos-funcionar-capcom-vs-snk-2-de-dreamcast-en-mac/)

Port comunitario de **Capcom vs. SNK 2: Millionaire Fighting 2001**, edición japonesa de Dreamcast **T-1249M**, para Apple Silicon. Proyecto de **EddyKine** sobre [Dreamcomp](https://github.com/danielgomesvieira2000/dreamcomp) y [dream-recomp](https://github.com/phobos665/dream-recomp).

**Estado:** compilación limpia probada en Mac mini M4: **3.600 fotogramas en 60,064 segundos, salida 0**. La compilación local anterior también se probó en ventana. No se promete compatibilidad con otros modelos ni otras ediciones. El repositorio no incluye binarios precompilados.

## Compilar desde tu disco

Necesitas macOS Apple Silicon, Xcode Command Line Tools, Git, Python 3.11+, CMake 3.24+, Ninja, SDL3, Vulkan Loader, MoltenVK y glslc (Shaderc). Con Homebrew, los paquetes son `cmake ninja sdl3 vulkan-loader molten-vk shaderc`. Usa tu **GDI japonesa T-1249M**, con las pistas junto al archivo GDI. Una ISO genérica no está validada.

```bash
bash Validar_desde_cero.command "/ruta/a/tu/Capcom vs SNK 2.gdi"
```

El script prepara una copia aislada en `~/CVSNK2-work`, obtiene la revisión fijada de Dreamcomp, aplica el parche, verifica la huella del ejecutable del disco y ejecuta la prueba. Puedes elegir otro disco con `CVSNK2_WORK_PARENT`. Para jugar, entra a la carpeta indicada por el mensaje «Prueba aislada en» y ejecuta:

```bash
./build/games/capcomvssnk2/capcomvssnk2_boot \
  --config "$PWD/dreamcomp/engine/games/capcomvssnk2/capcomvssnk2.toml" \
  --window --vmu "$PWD/vmu.bin"
```

La receta fija Dreamcomp en `2f7b7c333e1600ba70c506b86ae1789edf8d5447` y usa `DREAM_WERROR=OFF` para reproducir la compilación con AppleClang 21. El arreglo de continuación se aplica al código que cada usuario genera localmente.

**Créditos y licencia:** port y validación de EddyKine; motor de los autores de Dreamcomp y dream-recomp. El parche del motor conserva la licencia upstream incluida. No se distribuye el disco, BIOS, datos extraídos ni ejecutables del juego. No publiques la carpeta generada.
