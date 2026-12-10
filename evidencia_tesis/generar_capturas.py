"""Genera la evidencia vigente de la ampliación a 365 días."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).with_name("generar_evidencia_365.py")), run_name="__main__")
