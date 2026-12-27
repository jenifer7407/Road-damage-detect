"""Real-time detection engine: one background thread reads the camera or video."""
import os, threading, time
import cv2
import config, database as db

NAMES = {"D00": "Longitudinal Crack", "D10": "Transverse Crack",
         "D20": "Alligator Crack", "D40": "Pothole"}

def severity(label, ratio):
    """Estimate: box/frame area <2% Low, <10% Medium, else High. Pothole +1 level."""
    level = 0 if ratio < 0.02 else 1 if ratio < 0.10 else 2
    if label == "Pothole":
        level = min(level + 1, 2)
    return ["Low", "Medium", "High"][level]

def model_available():
    return os.path.isfile(config.MODEL_PATH)

class Engine:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop_flag = threading.Event()
        self.thread = None
        self.model = None
        self.frame, self.seq, self.current, self.error = None, 0, [], ""
        self.owner, self.location, self.fps = None, (None, None), 0

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, source, name, owner, location):
        with self.lock:
            if self.running:
                return False
            self.stop_flag.clear()
            self.frame, self.current, self.error, self.fps = None, [], "", 0
            self.owner, self.location = owner, location
            self.thread = threading.Thread(target=self._loop, args=(source, name), daemon=True)
            self.thread.start()
            return True

    def stop(self):
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=5)

    def _predict(self, img):
        h, w = img.shape[:2]
        if not model_available():  # SIMULATED: fixed box, 3 s on, 7 s off
            if time.time() % 10 > 3:
                return []
            found = [("Pothole", None, (w//3, h//2, 2*w//3, 3*h//4))]
        else:
            found = []
            for b in self.model(img, conf=config.CONF, verbose=False)[0].boxes:
                code = self.model.names[int(b.cls)]
                label = NAMES.get(code, code)
                if label in NAMES.values():
                    found.append((label, float(b.conf), tuple(map(int, b.xyxy[0]))))
        return [{"type": l, "confidence": c, "box": box,
                 "severity": severity(l, (box[2]-box[0]) * (box[3]-box[1]) / (w*h))}
                for l, c, box in found]

    def _loop(self, source, name):
        cap, last = None, {}
        try:
            simulated = not model_available()
            if not simulated and self.model is None:
                from ultralytics import YOLO
                self.model = YOLO(config.MODEL_PATH)
            if isinstance(source, int) and os.name == "nt":
                cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            else:
                cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                raise RuntimeError("Cannot open the source. Close other camera apps or choose a video file.")
            delay = 0 if isinstance(source, int) else 1 / (cap.get(cv2.CAP_PROP_FPS) or 25)
            while not self.stop_flag.is_set():
                t = time.time()
                ok, img = cap.read()
                if not ok:
                    if isinstance(source, int):
                        raise RuntimeError("The camera stopped sending frames.")
                    break  # end of video
                found = self._predict(img)
                for d in found:
                    x1, y1, x2, y2 = d["box"]
                    text = "SIMULATED" if simulated else f"{d['type']} {d['confidence']:.0%} {d['severity']}"
                    cv2.rectangle(img, (x1, y1), (x2, y2), (255, 220, 0), 2)
                    cv2.putText(img, text, (x1, max(y1-8, 20)), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 220, 0), 2)
                    if t - last.get(d["type"], 0) >= config.COOLDOWN:
                        last[d["type"]] = t
                        db.execute("""INSERT INTO events(user_id,damage_type,confidence,severity,source,lat,lon,simulated)
                            VALUES(?,?,?,?,?,?,?,?)""", (self.owner, d["type"], d["confidence"],
                            d["severity"], name, *self.location, int(simulated)))
                self.current = found
                self.frame = cv2.imencode(".jpg", img)[1].tobytes()
                self.seq += 1
                time.sleep(max(0, delay - (time.time() - t)))
                self.fps = round(1 / max(time.time() - t, .001), 1)
        except Exception as e:
            self.error = str(e)
        finally:
            if cap:
                cap.release()
            self.current, self.fps = [], 0

    def stream(self):
        sent = -1
        while self.running:
            if self.seq != sent and self.frame:
                sent = self.seq
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + self.frame + b"\r\n"
            time.sleep(.03)

engine = Engine()
