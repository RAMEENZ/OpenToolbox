"""Vrai démarrage de la version compilée (chemin normal, pas --selftest) : réussi si l'application tourne encore
après 20 s. python packaging/launch_test.py <exécutable>"""
import os
import subprocess
import sys

env = dict(os.environ, QT_QPA_PLATFORM=os.environ.get("QT_QPA_PLATFORM", "offscreen"))
p = subprocess.Popen([sys.argv[1]], env=env)
try:
    code = p.wait(20)
except subprocess.TimeoutExpired:
    p.kill()
    p.wait()
    print("✔ l'application démarre et reste ouverte")
    sys.exit(0)
print(f"✖ l'application s'est arrêtée au démarrage (code {code})")
sys.exit(1)
