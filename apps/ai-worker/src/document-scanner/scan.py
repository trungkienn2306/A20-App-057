import argparse
import os
import pathlib

import cv2

from doc_scanner import scan_document

if __name__ == "__main__":
    base_dir = pathlib.Path(__file__).parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--from_dir", default=str(base_dir / "input"))
    parser.add_argument("--to_dir", default=str(base_dir / "output"))
    args = parser.parse_args()

    success_dir = os.path.join(args.to_dir, "success")
    fail_dir = os.path.join(args.to_dir, "fail")
    pathlib.Path(success_dir).mkdir(parents=True, exist_ok=True)
    pathlib.Path(fail_dir).mkdir(parents=True, exist_ok=True)

    files = os.listdir(args.from_dir)
    for i, file in enumerate(files):
        filepath = os.path.join(args.from_dir, file)
        if os.path.isdir(filepath) or not filepath.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        image = cv2.imread(filepath)
        ok, result = scan_document(image)
        if ok and result.shape[1] > 1280:
            ratio = result.shape[1] / 1280
            result = cv2.resize(result, (0, 0), fx=1 / ratio, fy=1 / ratio, interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(success_dir if ok else fail_dir, file), result)
        print(f"{i+1}/{len(files)}", end="\r", flush=True)
    print("\nDone.")
