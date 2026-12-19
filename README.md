# Menú del comedor

Cada mañana, GitHub Actions descarga el PDF mensual del comedor de Auzolagun (Axular), lo lee con `leer_menu.py` y, si ha cambiado, guarda `menu.json`.
Un widget del móvil lee `menu.json` una vez al día.

Para ejecutarlo a mano: pestaña Actions → «Menú del comedor» → Run workflow.
