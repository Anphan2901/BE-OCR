import cv2

def draw_boxes(image, results):
    for box in results[0].boxes:
        cls_id = int(box.cls)
        label = results[0].names[cls_id]
        conf = float(box.conf)
        x1, y1, x2, y2 = map(int, box.xyxy[0])

        color = (0, 255, 0)  # xanh lá
        cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            image,
            f"{label} {conf:.2f}",
            (x1, y1 - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1
        )
    return image

def normalize_label(label: str) -> str:
    return label.strip().lower()

def is_inside(inner, outer):
    ix1, iy1, ix2, iy2 = inner
    ox1, oy1, ox2, oy2 = outer
    return ix1 >= ox1 and iy1 >= oy1 and ix2 <= ox2 and iy2 <= oy2

def is_overlap(boxA, boxB):
    ax1, ay1, ax2, ay2 = boxA
    bx1, by1, bx2, by2 = boxB
    return not (ax2 <= bx1 or ax1 >= bx2 or ay2 <= by1 or ay1 >= by2)

def shelves_with(items, shelves):
    return [sh for sh in shelves if any(is_overlap(sh, it) for it in items)]

def check_obstacle(anomalies, targets, name):
    if any(is_overlap(a, t) or is_inside(a, t) for a in anomalies for t in targets):
        return True
    return False