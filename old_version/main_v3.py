import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import easyocr
import numpy as np
from PIL import Image, ImageGrab, ImageTk


# ------------------------------------------------------------
# 設定・共有変数
# ------------------------------------------------------------
ALLOW_LIST = None
# 品番専用にする場合:
# ALLOW_LIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"

original_image = None
photo_image = None
start_x = 0
start_y = 0
roi_id = None
reader = None


# ------------------------------------------------------------
# 画像読み込み
# ------------------------------------------------------------
def open_image():
    path = filedialog.askopenfilename(
        filetypes=[("画像ファイル", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp")]
    )
    if not path:
        return

    try:
        with Image.open(path) as image:
            display_image(image)
    except Exception as exc:
        status.set(f"画像読み込みエラー: {exc}")
        return


def open_clipboard_image():
    try:
        image = ImageGrab.grabclipboard()
        if not isinstance(image, Image.Image):
            messagebox.showerror(
                "画像取得エラー", "クリップボードに画像がありません。"
            )
            return

        display_image(image)
    except Exception as exc:
        messagebox.showerror("画像取得エラー", f"画像を取得できません: {exc}")


def display_image(image):
    global original_image, photo_image, roi_id

    original_image = image.convert("RGB")
    photo_image = ImageTk.PhotoImage(original_image)
    cvs_image.delete("all")
    cvs_image.create_image(0, 0, image=photo_image, anchor="nw")
    cvs_image.configure(scrollregion=(0, 0, *original_image.size))
    cvs_image.xview_moveto(0)
    cvs_image.yview_moveto(0)
    roi_id = None
    result_text.set("")
    status.set("マウスで認識範囲を囲んでください")


# ------------------------------------------------------------
# マウスホイールによるスクロール
# ------------------------------------------------------------
def on_mouse_wheel(event):
    cvs_image.yview_scroll(-int(event.delta / 120), "units")
    return "break"


def on_shift_mouse_wheel(event):
    cvs_image.xview_scroll(-int(event.delta / 120), "units")
    return "break"


# ------------------------------------------------------------
# ROI指定
# ------------------------------------------------------------
def get_position(event):
    x = int(cvs_image.canvasx(event.x))
    y = int(cvs_image.canvasy(event.y))
    x = max(0, min(x, original_image.width))
    y = max(0, min(y, original_image.height))
    return x, y


def on_mouse_down(event):
    global start_x, start_y, roi_id

    if original_image is None:
        return

    start_x, start_y = get_position(event)
    if roi_id is not None:
        cvs_image.delete(roi_id)

    roi_id = cvs_image.create_rectangle(
        start_x, start_y, start_x, start_y, outline="red", width=2
    )


def on_mouse_move(event):
    if roi_id is None:
        return

    x, y = get_position(event)
    cvs_image.coords(roi_id, start_x, start_y, x, y)


def on_mouse_up(event):
    if roi_id is None:
        return

    x, y = get_position(event)
    cvs_image.coords(roi_id, start_x, start_y, x, y)
    x1, x2 = sorted((start_x, x))
    y1, y2 = sorted((start_y, y))

    if x2 - x1 < 5 or y2 - y1 < 5:
        return

    roi_image = original_image.crop((x1, y1, x2, y2))
    run_ocr(roi_image)


# ------------------------------------------------------------
# OCR・クリップボード
# ------------------------------------------------------------
def run_ocr(roi_image):
    result_text.set("")
    status.set("OCR処理中...")
    root.update_idletasks()

    try:
        result = reader.readtext(
            np.array(roi_image),
            detail=0,
            allowlist=ALLOW_LIST,
        )
        text = " ".join(result).strip()
        if not text:
            status.set("文字を認識できませんでした（コピーなし）")
            return

        result_text.set(text)
        root.clipboard_clear()
        root.clipboard_append(text)
        status.set("クリップボードにコピーしました")
    except Exception as exc:
        status.set(f"OCRエラー: {exc}")


# ------------------------------------------------------------
# メイン処理
# ------------------------------------------------------------
def main():
    global root, cvs_image, result_text, status, reader

    print("OCR初期化中...")
    reader = easyocr.Reader(["ja", "en"], gpu=False)

    root = tk.Tk()
    root.title("半自動OCRツール")
    root.geometry("1100x800")
    root.option_add("*Font", ("Yu Gothic UI", 11))

    result_text = tk.StringVar()
    status = tk.StringVar(value="画像を開いてください")

    frm_top = ttk.Frame(root, padding=5)
    frm_top.pack(fill=tk.X)
    ttk.Button(frm_top, text="画像を開く", command=open_image).pack(side=tk.LEFT)
    ttk.Button(
        frm_top, text="クリップボードから取得", command=open_clipboard_image
    ).pack(side=tk.LEFT, padx=5)

    frm_bottom = ttk.Frame(root, padding=5)
    frm_bottom.pack(side=tk.BOTTOM, fill=tk.X)
    ttk.Label(frm_bottom, text="認識結果").pack(anchor="w")
    ttk.Entry(frm_bottom, textvariable=result_text).pack(fill=tk.X)
    ttk.Label(frm_bottom, textvariable=status).pack(anchor="w")

    frm_image = ttk.Frame(root)
    frm_image.pack(fill=tk.BOTH, expand=True)
    frm_image.rowconfigure(0, weight=1)
    frm_image.columnconfigure(0, weight=1)

    cvs_image = tk.Canvas(frm_image, background="gray", highlightthickness=0)
    cvs_image.grid(row=0, column=0, sticky="nsew")
    scr_y = ttk.Scrollbar(frm_image, orient="vertical", command=cvs_image.yview)
    scr_y.grid(row=0, column=1, sticky="ns")
    scr_x = ttk.Scrollbar(frm_image, orient="horizontal", command=cvs_image.xview)
    scr_x.grid(row=1, column=0, sticky="ew")
    cvs_image.configure(xscrollcommand=scr_x.set, yscrollcommand=scr_y.set)

    cvs_image.bind("<ButtonPress-1>", on_mouse_down)
    cvs_image.bind("<B1-Motion>", on_mouse_move)
    cvs_image.bind("<ButtonRelease-1>", on_mouse_up)

    cvs_image.bind("<MouseWheel>", on_mouse_wheel)
    cvs_image.bind("<Shift-MouseWheel>", on_shift_mouse_wheel)

    root.mainloop()


if __name__ == "__main__":
    main()
