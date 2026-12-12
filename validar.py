import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import portable as p

if sys.platform != "darwin" or os.uname().machine != "arm64":
    sys.exit("Esta prueba debe hacerse en un Mac con Apple Silicon.")
if len(sys.argv) != 2:
    sys.exit("Uso: bash Validar_desde_cero.command /ruta/a/tu/imagen.gdi")
os.environ["PATH"] = "/opt/homebrew/bin:" + os.environ["PATH"]
for name in ("git", "cmake", "ninja", "xcrun", "glslc"):
    if not shutil.which(name):
        sys.exit(f"Falta {name}. Consulta README.md.")
disc = Path(sys.argv[1]).expanduser().resolve()
if not disc.is_file():
    sys.exit("No encontré la imagen del juego. Pasa la ruta a tu GDI como argumento.")
parent = Path(os.environ.get("CVSNK2_WORK_PARENT", str(p.ROOT))).expanduser().resolve()
parent.mkdir(parents=True, exist_ok=True)
root = Path(tempfile.mkdtemp(prefix="Validacion-CVSNK2-", dir=parent))
print(f"Prueba aislada en: {root}", flush=True)
meta = json.loads((p.KIT / "build-recipe.json").read_text())
commit = meta["dreamcomp_commit"]
origin = "https://github.com/danielgomesvieira2000/dreamcomp.git"
tree = root / "dreamcomp"
p.run("git", "init", "-q", tree)
p.run("git", "-C", tree, "remote", "add", "origin", origin)
p.run("git", "-C", tree, "fetch", "--depth=1", "origin", commit)
p.run("git", "-C", tree, "checkout", "--detach", "FETCH_HEAD")
p.run("git", "-C", tree, "submodule", "update", "--init", "--recursive")
patch = p.KIT / "CVSNK2-Apple-Silicon.patch"
p.run("git", "-C", tree, "apply", "--check", patch)
p.run("git", "-C", tree, "apply", patch)
p.build_from_disc(SimpleNamespace(engine=tree / "engine",build=root / "build",
                                  disc=disc,recipe=p.KIT,dest=root / "portable",verify_only=True))
