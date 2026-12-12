# Capcom vs. SNK 2 Recompiled for macOS

[Español](README.md) · [Emuportal article and gameplay](https://emuportal.cl/como-hicimos-funcionar-capcom-vs-snk-2-de-dreamcast-en-mac/)

Unofficial Apple Silicon recompilation by EddyKine, based on Dreamcomp and dream-recomp. Targets the Japanese Dreamcast release **T-1249M**. A clean build on an M4 Mac mini completed **3,600 frames in 60.064 seconds**, exit code 0. Other hardware and disc revisions are not validated.

Install Xcode Command Line Tools, Git, Python 3.11+, CMake 3.24+, Ninja, SDL3, Vulkan Loader, MoltenVK and glslc (Shaderc). Keep the tracks next to your own Japanese GDI. Run:

```bash
bash Validar_desde_cero.command "/path/to/your/Capcom vs SNK 2.gdi"
```

The script fetches pinned Dreamcomp, applies the patch, verifies the disc executable, builds and runs a smoke test in a fresh directory. From the printed workspace, launch the game:

```bash
./build/games/capcomvssnk2/capcomvssnk2_boot \
  --config "$PWD/dreamcomp/engine/games/capcomvssnk2/capcomvssnk2.toml" \
  --window --vmu "$PWD/vmu.bin"
```

The engine patch follows the included upstream license. The repository does not distribute disc images, BIOS, extracted assets or game executables. Do not share the generated build workspace.
