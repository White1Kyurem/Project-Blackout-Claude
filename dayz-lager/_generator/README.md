# Generator-Skripte

Damit wurden Modelle und Texturen erzeugt (Python 3.13, `pip install bpy==5.2.3 numpy scipy pillow`).

```bash
python run.py model_a out   # Bretterlager
python run.py model_b out   # Blechlager
python run.py model_c out   # Baumstammlager
```

`model_a.py` / `model_b.py` enthalten die Geometrie, `mat_*.py` die prozeduralen Materialien,
`framework.py` den Mesh-Builder und den Textur-Atlas-Packer.
