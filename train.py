"""Convert RDD2022 (VOC XML) to YOLO format, train, and evaluate.
Usage: python train.py path\\to\\RDD2022"""
import random, shutil, sys
import xml.etree.ElementTree as ET
from pathlib import Path

CLASSES = ["D00", "D10", "D20", "D40"]

def convert(root, out):
    xmls = sorted(Path(root).glob("**/annotations/xmls/*.xml"))
    if not xmls:
        sys.exit("No annotation XML files found.")
    random.seed(42)
    random.shuffle(xmls)
    for i, x in enumerate(xmls):
        split = "train" if i < 0.8 * len(xmls) else "val" if i < 0.9 * len(xmls) else "test"
        img = x.parents[2] / "images" / (x.stem + ".jpg")
        if not img.exists():
            continue
        tree = ET.parse(x)
        W, H = (float(tree.findtext(f"size/{k}")) for k in ("width", "height"))
        lines = []
        for o in tree.findall("object"):
            name = o.findtext("name")
            if name in CLASSES:
                a, b, c, d = (float(o.findtext(f"bndbox/{k}")) for k in ("xmin", "ymin", "xmax", "ymax"))
                lines.append(f"{CLASSES.index(name)} {(a+c)/2/W} {(b+d)/2/H} {(c-a)/W} {(d-b)/H}")
        for kind in ("images", "labels"):
            (out / kind / split).mkdir(parents=True, exist_ok=True)
        shutil.copy(img, out / "images" / split / img.name)
        (out / "labels" / split / (x.stem + ".txt")).write_text("\n".join(lines))

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    from ultralytics import YOLO
    out = Path("dataset").resolve()
    convert(sys.argv[1], out)
    (out / "data.yaml").write_text(
        f"path: '{out.as_posix()}'\ntrain: images/train\nval: images/val\ntest: images/test\nnames: {CLASSES}\n")
    model = YOLO("yolov8n.pt")
    model.train(data=str(out / "data.yaml"), epochs=50, imgsz=640, batch=8)
    best = Path(model.trainer.best)
    Path("models").mkdir(exist_ok=True)
    shutil.copy(best, "models/best.pt")
    m = YOLO("models/best.pt").val(data=str(out / "data.yaml"), split="test")
    print(f"Precision {m.box.mp:.3f}  Recall {m.box.mr:.3f}  mAP50 {m.box.map50:.3f}  mAP50-95 {m.box.map:.3f}")
