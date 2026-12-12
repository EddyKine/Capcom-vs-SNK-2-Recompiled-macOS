#!/usr/bin/env python3
"""Build a movable macOS ARM64 bundle from the owner's local disc."""
import argparse
import hashlib
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import tomllib
except ImportError:
    sys.exit("Se necesita Python 3.11 o posterior.")

KIT = Path(__file__).resolve().parent
ROOT = Path.home() / "CVSNK2-work"
DEFAULT_ENGINE = ROOT / "CVSNK/Herramientas/dreamcomp/engine"
DEFAULT_BUILD = ROOT / "CVSNK2/Compilacion_ARM64/Engine"
TITLE = "Capcom vs. SNK 2"
GAME = "capcomvssnk2"
SEED = 0x0c188fba

def run(*args, cwd=None, env=None, capture=False):
    result = subprocess.run([str(a) for a in args], cwd=cwd, env=env,
                            check=True, text=True, stdout=subprocess.PIPE if capture else None)
    return result.stdout if capture else None

def read_config(path):
    return tomllib.loads(path.read_text())

def config_image(cfg):
    return read_config(cfg)["disc"]["image"]

def resolve_image(cfg, engine):
    value = Path(config_image(cfg))
    candidates = [cfg.parent / value, engine / value]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise ValueError(f"No se encuentra la imagen indicada en {cfg}: {value}")

def replace_image(text, value):
    pattern = r"(?m)^([ \t]*image[ \t]*=[ \t]*).*$"
    updated, count = re.subn(pattern, lambda m: m[1] + json.dumps(str(value), ensure_ascii=False), text, count=1)
    if count != 1:
        raise ValueError("No se encontró disc.image en el TOML.")
    return updated

def validate_config(cfg):
    config = read_config(cfg)
    if SEED not in config.get("functions", {}).get("extra", []):
        raise ValueError("Falta la entrada de descubrimiento 0x0c188fba de la versión corregida.")
    if not any(r.get("source") == 0x0c25100c and r.get("dest") == 0x8c00f25c
               and r.get("size") == 0x30 for r in config.get("relocations", [])):
        raise ValueError("Falta la reubicación de la configuración probada.")
    return config

def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()

def copy_disc(image, dest):
    dest.mkdir()
    suffix = image.suffix.lower()
    names = []
    if suffix == ".gdi":
        rows = image.read_text(encoding="utf-8-sig").splitlines()
        for row in rows[1:]:
            if row.strip():
                columns = shlex.split(row)
                if len(columns) < 6:
                    raise ValueError(f"Fila GDI no reconocida: {row}")
                names.append(" ".join(columns[4:-1]))
    elif suffix == ".cue":
        for row in image.read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))\s+', row, re.I)
            if match:
                names.append(match[1] or match[2])
    elif suffix != ".chd":
        raise ValueError("Formato sin validar para Dreamcomp. Usa GDI, CUE o CHD.")
    for name in names + [image.name]:
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"Ruta de pista fuera del disco: {name}")
        source = image.parent / rel
        if not source.is_file():
            raise FileNotFoundError(source)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return dest / image.name

def generated_path(build):
    return build / "games" / GAME / "gen" / (GAME + ".cpp")

def patch_generated(cpp):
    original = cpp.read_bytes()
    if not re.search(rb"\{\s*0x0c188fbau,", original):
        raise ValueError("La entrada 0x0c188fba no figura en el código generado.")
    pattern = rb"(?m)^L_0c188fb6_skip:;([ \t]*\r?\n)(?=})"
    fix = rb"L_0c188fb6_skip:;\g<1>    ::dream::sh4::resume_at(c, m, 0x0c188fbau);\g<1>"
    patched, count = re.subn(pattern, fix, original)
    if count not in (0, 2):
        raise ValueError(f"Número inesperado de continuaciones: {count}")
    if count:
        cpp.write_bytes(patched)
    elif b"resume_at(c, m, 0x0c188fbau);" not in original:
        raise ValueError("Emisor distinto al probado. Revisar la continuación antes de compilar.")
    print(f"Continuación verificada. Parches aplicados: {count}", flush=True)

def export_recipe(engine, build, cfg, dest):
    config = validate_config(cfg)
    binary = cfg.parent / config["binary"]["path"]
    if not binary.is_file():
        raise FileNotFoundError(binary)
    template = replace_image(cfg.read_text(), "__DISC__")
    if re.search(r"(?:/Volumes/|/Users/|/private/|/opt/homebrew/)", template):
        raise ValueError("La plantilla contiene otras rutas locales; deben parametrizarse antes de exportar.")
    dest.mkdir()
    (dest / "capcomvssnk2.template.toml").write_text(template)
    flags = {}
    for line in (build / "CMakeCache.txt").read_text().splitlines():
        match = re.match(r"^(DREAM_[A-Za-z0-9_]+|CMAKE_BUILD_TYPE|CMAKE_OSX_ARCHITECTURES|CMAKE_OSX_DEPLOYMENT_TARGET):(BOOL|STRING)=(.*)$", line)
        if match and "/" not in match[3] and "\\" not in match[3]:
            flags[match[1]] = match[3]
    info = {"title": TITLE, "product": "T1249M",
            "binary_sha256": sha256(binary), "cmake_flags": flags}
    try:
        info["dreamcomp_commit"] = run("git", "-C", engine, "rev-parse", "HEAD", capture=True).strip()
        info["engine_changes"] = run("git", "-C", engine, "status", "--porcelain",
                                     "--untracked-files=normal", "--",
                                     "runtime", "translator", "tools", "cmake", "CMakeLists.txt",
                                     capture=True).splitlines()
        try:
            remote = run("git", "-C", engine, "remote", "get-url", "origin", capture=True).strip()
            public = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", remote)
            if public:
                info["dreamcomp_origin"] = "https://github.com/" + public[1]
        except subprocess.CalledProcessError:
            pass
    except (subprocess.CalledProcessError, FileNotFoundError):
        info["dreamcomp_commit"] = None
    (dest / "build-recipe.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n")
    for name in ("portable.py", "Crear_Portable.command", "Compilar_desde_disco.command", "Icono.png", "LEEME.md", ".gitignore"):
        shutil.copy2(KIT / name, dest / name)

def mach_deps(path):
    return [line.strip().split(" (compatibility version", 1)[0]
            for line in run("otool", "-L", path, capture=True).splitlines()[1:] if line.strip()]

def rpaths(path):
    return re.findall(r"cmd LC_RPATH\s+cmdsize \d+\s+path (.*?) \(offset",
                      run("otool", "-l", path, capture=True))

def bundle_libs(source_exe, exe, frameworks, resources):
    roots = [Path("/opt/homebrew/lib"), Path("/opt/homebrew/opt/molten-vk/lib"),
             Path("/opt/homebrew/opt/vulkan-loader/lib"), Path("/opt/homebrew/opt/sdl3/lib")]
    queue = [(source_exe, exe)]
    by_name = {}
    processed = []

    def add(source):
        source = source.resolve()
        name = source.name
        target = frameworks / name
        if name in by_name:
            if by_name[name] != source:
                raise ValueError(f"Dos bibliotecas distintas comparten nombre: {name}")
            return target
        if not source.is_file():
            raise FileNotFoundError(source)
        by_name[name] = source
        shutil.copy2(source, target)
        target.chmod(0o755)
        queue.append((source, target))
        return target

    def locate(name):
        for root in roots:
            if (root / name).is_file():
                return root / name
        raise FileNotFoundError(f"Biblioteca de Homebrew requerida: {name}")

    molten = add(locate("libMoltenVK.dylib"))
    vulkan = add(locate("libvulkan.1.dylib"))
    while queue:
        source, target = queue.pop(0)
        processed.append(target)
        if target != exe:
            ids = run("otool", "-D", source, capture=True).splitlines()[1:]
            run("install_name_tool", "-id", "@rpath/" + target.name, target)
        else:
            ids = []
        def expand(value):
            return Path(value.replace("@loader_path", str(source.parent))
                        .replace("@executable_path", str(source_exe.parent)))
        for dep in mach_deps(source):
            if dep in ids or dep.startswith(("/usr/lib/", "/System/Library/")):
                continue
            if dep.startswith("@rpath/"):
                rel = dep[len("@rpath/"):]
                candidates = [expand(rp) / rel for rp in rpaths(source) + rpaths(source_exe)]
                candidates += [root / rel for root in roots]
            else:
                candidates = [expand(dep)]
            found = next((p for p in candidates if p.is_file()), None)
            if found is None:
                raise FileNotFoundError(f"Dependencia no resuelta: {dep} ({source})")
            local = add(found)
            prefix = "@executable_path/../Frameworks/" if target == exe else "@loader_path/"
            run("install_name_tool", "-change", dep, prefix + local.name, target)
        for rp in set(rpaths(target)):
            if rp.startswith("/") and not rp.startswith(("/usr/lib/", "/System/Library/")):
                run("install_name_tool", "-delete_rpath", rp, target)
        if "arm64" not in run("lipo", "-archs", target, capture=True).split():
            raise ValueError(f"No contiene arquitectura ARM64: {target}")

    for name in ("libvulkan.1.dylib", "libvulkan.dylib"):
        alias = frameworks / name
        if not alias.exists():
            alias.symlink_to(vulkan.name)
    icd_path = Path("/opt/homebrew/opt/molten-vk/etc/vulkan/icd.d/MoltenVK_icd.json")
    icd = json.loads(icd_path.read_text())
    icd["ICD"]["library_path"] = "../Frameworks/" + molten.name
    (resources / "MoltenVK_icd.json").write_text(json.dumps(icd))
    for path in processed:
        run("codesign", "--force", "--sign", "-", path)
        for dep in mach_deps(path):
            if dep.startswith("/") and not dep.startswith(("/usr/lib/", "/System/Library/")):
                raise ValueError(f"Dependencia absoluta residual: {dep}")

LAUNCH = r'''#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd -P)"
CONTENTS="$(cd "$HERE/.." && pwd -P)"
DATA="$(cd "$CONTENTS/../.." && pwd -P)/CVSNK2_Data"
cd "$DATA"
unset DREAM_INTERP_FUNCS DREAM_INTERP_RANGE DREAM_TRACE_RETURNS DREAM_TRACE_NONLOCAL DREAM_WATCH_WRITE DREAM_DEVINTERP_TRACE
unset VK_ICD_FILENAMES DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH
export VK_DRIVER_FILES="$CONTENTS/Resources/MoltenVK_icd.json"
export VK_ICD_FILENAMES="$VK_DRIVER_FILES"
export SDL_VULKAN_LIBRARY="$CONTENTS/Frameworks/libvulkan.1.dylib"
export PATH=/usr/bin:/bin
if [[ "${1:-}" == "--verificar" ]]; then
  shift
  exec "$HERE/capcomvssnk2_boot" --config "$DATA/capcomvssnk2.toml" --max-frames 3600 --rtc-seed 1000000 --vmu "$DATA/verificacion-vmu.bin" "$@"
fi
exec "$HERE/capcomvssnk2_boot" --config "$DATA/capcomvssnk2.toml" --window --rtc-seed 1000000 --vmu "$DATA/vmu.bin" "$@"
'''

SWIFT = r'''
import AppKit
import Foundation

let base = Bundle.main.bundleURL.deletingLastPathComponent()
let data = base.appendingPathComponent("CVSNK2_Data")
let executable = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/run-game")
let log = data.appendingPathComponent("Ultima_Ejecucion.txt")
func display(_ message: String) {
    let alert = NSAlert()
    alert.messageText = "Capcom vs. SNK 2"
    alert.informativeText = message
    alert.runModal()
}
let app = NSApplication.shared
app.setActivationPolicy(.regular)
app.activate(ignoringOtherApps: true)
let process = Process()
process.executableURL = executable
process.currentDirectoryURL = data
do {
    try Data().write(to: log)
    let handle = try FileHandle(forWritingTo: log)
    process.standardOutput = handle
    process.standardError = handle
    try process.run()
    process.waitUntilExit()
    try handle.close()
    if process.terminationStatus != 0 {
        display("El juego terminó con código \(process.terminationStatus). Revisa Ultima_Ejecucion.txt en CVSNK2_Data.")
    }
} catch {
    display(error.localizedDescription)
}
'''

def create_icon(resources, stage):
    icons = stage / "CVSNK2.iconset"
    icons.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            tag = "@2x" if scale == 2 else ""
            run("sips", "-s", "format", "png", "-z", size * scale, size * scale,
                KIT / "Icono.png", "--out", icons / f"icon_{size}x{size}{tag}.png", capture=True)
    run("iconutil", "-c", "icns", icons, "-o", resources / "CVSNK2.icns")
    shutil.rmtree(icons)

def package(engine, build, destination, export):
    cfg = engine / "games" / GAME / (GAME + ".toml")
    validate_config(cfg)
    source_exe = build / "games" / GAME / (GAME + "_boot")
    if not source_exe.is_file():
        raise FileNotFoundError(source_exe)
    if destination.exists():
        raise FileExistsError(f"Ya existe {destination}; elige otro destino con --dest.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".CVSNK2-", dir=destination.parent))
    try:
        app = stage / (TITLE + ".app")
        contents = app / "Contents"
        macos = contents / "MacOS"
        frameworks = contents / "Frameworks"
        resources = contents / "Resources"
        data = stage / "CVSNK2_Data"
        for folder in (macos, frameworks, resources, data):
            folder.mkdir(parents=True)
        print("Copiando disco y datos locales...", flush=True)
        image = copy_disc(resolve_image(cfg, engine), data / "Disco")
        shutil.copytree(cfg.parent / "extracted", data / "extracted")
        new_cfg = data / (GAME + ".toml")
        text = replace_image(cfg.read_text(), image.relative_to(data))
        if re.search(r"(?:/Volumes/|/Users/|/private/|/opt/homebrew/)", text):
            raise ValueError("El TOML contiene otras rutas locales que no se pueden trasladar automáticamente.")
        new_cfg.write_text(text)
        if (engine / "vmu.bin").is_file():
            shutil.copy2(engine / "vmu.bin", data / "vmu.bin")
        exe = macos / source_exe.name
        shutil.copy2(source_exe, exe)
        exe.chmod(0o755)
        bundle_libs(source_exe, exe, frameworks, resources)
        wrapper = macos / "run-game"
        wrapper.write_text(LAUNCH)
        wrapper.chmod(0o755)
        swift_file = stage / "Launcher.swift"
        swift_file.write_text(SWIFT)
        run("xcrun", "swiftc", "-O", "-target", "arm64-apple-macosx13.0",
            swift_file, "-o", macos / "CVSNK2", "-framework", "AppKit")
        swift_file.unlink()
        create_icon(resources, stage)
        with (contents / "Info.plist").open("wb") as handle:
            plistlib.dump({"CFBundleExecutable": "CVSNK2", "CFBundleIdentifier": "local.cvsnk2.port",
                           "CFBundleName": TITLE, "CFBundleDisplayName": TITLE,
                           "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
                           "CFBundleShortVersionString": "1.0", "CFBundleIconFile": "CVSNK2.icns",
                           "LSMinimumSystemVersion": "13.0", "NSHighResolutionCapable": True}, handle)
        run("codesign", "--force", "--sign", "-", macos / "CVSNK2")
        run("codesign", "--force", "--sign", "-", app)
        run("codesign", "--verify", "--deep", "--strict", app)
        report = stage / "Verificacion.txt"
        print("Probando el paquete aislado durante 3600 fotogramas...", flush=True)
        with report.open("w") as log:
            status = subprocess.run([str(wrapper), "--verificar"], stdout=log, stderr=subprocess.STDOUT,
                                    cwd=stage).returncode
        output = report.read_text(errors="replace")
        if status or not re.search(r"guest:.*\b3600 frames\b", output):
            print(output[-5000:])
            raise RuntimeError(f"La prueba portable no pasó (salida {status}).")
        (data / "verificacion-vmu.bin").unlink(missing_ok=True)
        (stage / "LEEME.txt").write_text(
            "Capcom vs. SNK 2 — Portable 1.0 / Apple Silicon\n"
            "Mueve esta carpeta completa. Abre la aplicación desde Finder.\n"
            "CVSNK2_Data contiene el disco local, archivos extraídos, VMU y registro.\n"
            "El paquete se firma localmente y no está notarizado.\n"
            "Para GitHub, utiliza exclusivamente la carpeta Receta_Compilacion.\n")
        if export:
            export_recipe(engine, build, cfg, stage / "Receta_Compilacion")
        stage.rename(destination)
        print(f"Portable validado: {destination}", flush=True)
        if export:
            print(f"Receta sin datos del disco: {destination / 'Receta_Compilacion'}")
        print(f"Verificación: {destination / 'Verificacion.txt'}")
    except Exception:
        print(f"Trabajo conservado para diagnóstico: {stage}", file=sys.stderr)
        raise

def build_from_disc(args):
    engine = args.engine.resolve()
    build = args.build.resolve()
    disc = args.disc.resolve()
    recipe = args.recipe.resolve()
    info = json.loads((recipe / "build-recipe.json").read_text())
    template = (recipe / "capcomvssnk2.template.toml").read_text()
    if build.exists() and any(build.iterdir()):
        raise FileExistsError(f"Usa un directorio de compilación vacío: {build}")
    if disc.suffix.lower() not in (".gdi", ".cue", ".chd"):
        raise ValueError("Dreamcomp usa GDI/CUE/CHD. ISO genérica no está validada.")
    if not disc.is_file():
        raise FileNotFoundError(disc)
    game = engine / "games" / GAME
    if game.exists():
        raise FileExistsError(f"Usa una copia de Dreamcomp sin {game}; no se sobrescribe.")
    if info.get("dreamcomp_commit"):
        current = run("git", "-C", engine, "rev-parse", "HEAD", capture=True).strip()
        if current != info["dreamcomp_commit"]:
            raise ValueError(f"Se requiere la revisión Dreamcomp {info['dreamcomp_commit']}.")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(engine / "tools/dcdisc")
    run(sys.executable, "-m", "dcdisc", "new-game", "--dir", engine / "games",
        "--title", "CAPCOM VS SNK 2", disc, GAME, cwd=engine, env=env)
    cfg = game / (GAME + ".toml")
    image = config_image(cfg)
    cfg.write_text(replace_image(template, image))
    config = validate_config(cfg)
    if sha256(game / config["binary"]["path"]) != info["binary_sha256"]:
        raise ValueError("El ejecutable del disco no coincide con la revisión japonesa validada.")
    run("cmake", "-S", engine, "-B", build, "-G", "Ninja",
        *[f"-D{k}={v}" for k, v in info["cmake_flags"].items()])
    run("ninja", "-C", build, f"games/{GAME}/gen/{GAME}.cpp")
    patch_generated(generated_path(build))
    run("cmake", "--build", build, "--target", GAME + "_boot", "-j", "4")
    if getattr(args, "verify_only", False):
        exe = build / "games" / GAME / f"{GAME}_boot"
        report = build.parent / "Verificacion-CVSNK2.txt"
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("DREAM_TRACE", "DREAM_INTERP"))}
        with report.open("w") as log:
            check = subprocess.run([str(exe), "--config", str(cfg),
                                    "--max-frames", "3600", "--rtc-seed", "1000000",
                                    "--vmu", str(build.parent / "vmu-validacion.bin")],
                                   cwd=build.parent, env=env, stdout=log,
                                   stderr=subprocess.STDOUT)
        summary = report.read_text(errors="replace")
        print(f"Registro: {report}")
        print("\n".join(line for line in summary.splitlines()
                        if line.startswith(("stop:", "guest:", "fault:"))))
        if check.returncode or not re.search(r"guest:.*\b3600 frames\b", summary) \
                or re.search(r"(?m)^fault:|^resume:.*0x0c188fba.*untranslated", summary):
            raise RuntimeError(f"La compilación limpia no superó la prueba (salida {check.returncode}).")
        print("VALIDADO: compilación limpia y 3600 fotogramas.")
    else:
        package(engine, build, args.dest.resolve(), export=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("local")
    local.add_argument("--engine", type=Path, default=DEFAULT_ENGINE)
    local.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    local.add_argument("--dest", type=Path, default=ROOT / "CVSNK2/Portable_CVSNK2_v1.0")
    build = commands.add_parser("build")
    build.add_argument("--engine", type=Path, required=True)
    build.add_argument("--build", type=Path, required=True)
    build.add_argument("--disc", type=Path, required=True)
    build.add_argument("--recipe", type=Path, default=KIT)
    build.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "darwin" or os.uname().machine != "arm64":
        raise ValueError("Ejecuta este instalador en un Mac Apple Silicon.")
    os.environ["PATH"] = "/opt/homebrew/bin:" + os.environ["PATH"]
    for name in ("xcrun", "otool", "install_name_tool", "lipo", "codesign", "iconutil", "sips"):
        if not shutil.which(name):
            raise FileNotFoundError(f"Falta la herramienta {name}.")
    if args.command == "local":
        package(args.engine.resolve(), args.build.resolve(), args.dest.resolve(), export=True)
    else:
        build_from_disc(args)

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Error: {exc}")
