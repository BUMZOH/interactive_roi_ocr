import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import easyocr
import numpy as np
from PIL import Image, ImageGrab, ImageTk


# ------------------------------------------------------------
# 設定・共有変数
# ------------------------------------------------------------
# Noneの場合は文字制限なし。指定した文字列に認識候補を限定できる。
ALLOW_LIST = None
# 品番専用にする場合:
# ALLOW_LIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"

# OCR用の原寸画像とCanvas表示用の画像を保持する。
original_image = None
photo_image = None
start_x = 0
start_y = 0
# Canvas上に描画したROI矩形のアイテムID。
roi_id = None
reader_ja = None
reader_en = None
ocr_mode = None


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
        # Windowsのクリップボードから画像データを取得する。
        image = ImageGrab.grabclipboard()
        # ファイルパスのリストやNoneは画像データとして扱わない。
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

    # ファイル・クリップボード共通の表示処理。画像形式をRGBに統一する。
    original_image = image.convert("RGB")
    # 参照を共有変数に保持し、ガベージコレクションによる画像消失を防ぐ。
    photo_image = ImageTk.PhotoImage(original_image)
    cvs_image.delete("all")
    cvs_image.create_image(0, 0, image=photo_image, anchor="nw")
    # 原寸画像のサイズをスクロール可能範囲として設定する。
    cvs_image.configure(scrollregion=(0, 0, *original_image.size))
    # 新しい画像の読み込み時は表示位置と選択状態をリセットする。
    cvs_image.xview_moveto(0)
    cvs_image.yview_moveto(0)
    roi_id = None
    result_text.set("")
    status.set("マウスで認識範囲を囲んでください")


# ------------------------------------------------------------
# マウスホイールによるスクロール
# ------------------------------------------------------------
def on_mouse_wheel(event):
    # Windowsでは通常1目盛りが120。符号を反転して上方向に対応させる。
    cvs_image.yview_scroll(-int(event.delta / 120), "units")
    return "break"


def on_shift_mouse_wheel(event):
    # Shiftキー押下時は同じ回転量を左右スクロールに使用する。
    cvs_image.xview_scroll(-int(event.delta / 120), "units")
    return "break"


# ------------------------------------------------------------
# ROI指定
# ------------------------------------------------------------
def get_position(event):
    # ウィンドウ内のマウス座標をスクロール込みのCanvas座標に変換する。
    # 原寸表示かつ左上原点なので、そのまま元画像の座標として使用できる。
    x = int(cvs_image.canvasx(event.x))
    y = int(cvs_image.canvasy(event.y))
    # 画像の外側をドラッグしても切り出し範囲が画像内に収まるようにする。
    x = max(0, min(x, original_image.width))
    y = max(0, min(y, original_image.height))
    return x, y


def on_mouse_down(event):
    global start_x, start_y, roi_id

    if original_image is None:
        return

    # ドラッグ開始位置を記憶し、前回のROI矩形を削除する。
    start_x, start_y = get_position(event)
    if roi_id is not None:
        cvs_image.delete(roi_id)

    # 開始時点では幅・高さがゼロの矩形を作成する。
    roi_id = cvs_image.create_rectangle(
        start_x, start_y, start_x, start_y, outline="red", width=2
    )


def on_mouse_move(event):
    if roi_id is None:
        return

    x, y = get_position(event)
    # 既存の矩形の座標を更新する。新しい矩形は作成しない。
    cvs_image.coords(roi_id, start_x, start_y, x, y)


def on_mouse_up(event):
    if roi_id is None:
        return

    x, y = get_position(event)
    # 既存の矩形の座標を更新する。新しい矩形は作成しない。
    cvs_image.coords(roi_id, start_x, start_y, x, y)
    # ドラッグ方向に関係なく左上・右下の順に座標を並べる。
    x1, x2 = sorted((start_x, x))
    y1, y2 = sorted((start_y, y))

    # 単なるクリックや極端に小さい選択範囲ではOCRを実行しない。
    if x2 - x1 < 5 or y2 - y1 < 5:
        return

    # Canvasの表示画像ではなく、元画像から認識対象範囲を切り出す。
    roi_image = original_image.crop((x1, y1, x2, y2))
    run_ocr(roi_image)


# ------------------------------------------------------------
# OCR・クリップボード
# ------------------------------------------------------------
def run_ocr(roi_image):
    result_text.set("")
    status.set("OCR処理中...")
    # OCRで処理が止まる前に、保留中の画面描画を反映する。
    root.update_idletasks()

    try:
        # ラジオボタンの選択状態に応じて学習済みモデルを切り替える。
        reader = reader_en if ocr_mode.get() == "en" else reader_ja
        # Pillow画像をNumPy配列に変換し、detail=0で文字列のみ取得する。
        result = reader.readtext(
            np.array(roi_image),
            detail=0,
            allowlist=ALLOW_LIST,
        )
        # 複数の認識文字列を半角スペースで連結し、前後の空白を除去する。
        text = " ".join(result).strip()
        # 認識できなかった場合は既存のクリップボード内容を維持する。
        if not text:
            status.set("文字を認識できませんでした（コピーなし）")
            return

        result_text.set(text)
        # 既存のクリップボード内容を消去して認識結果で置き換える。
        root.clipboard_clear()
        root.clipboard_append(text)
        status.set("クリップボードにコピーしました")
    except Exception as exc:
        status.set(f"OCRエラー: {exc}")


# ------------------------------------------------------------
# メイン処理
# ------------------------------------------------------------
def main():
    global root, cvs_image, result_text, status
    global reader_ja, reader_en, ocr_mode

    # 2種類のモデルを起動時に読み込み、OCRのたびに初期化しない。
    # gpu=FalseでCPUを使用する。初回はモデルがダウンロードされる場合がある。
    print("OCR初期化中（日本語＋英語）...")
    reader_ja = easyocr.Reader(["ja", "en"], gpu=False)
    print("OCR初期化中（英数字専用）...")
    reader_en = easyocr.Reader(["en"], gpu=False)

    root = tk.Tk()
    root.title("半自動OCRツール")
    root.geometry("1100x800")
    root.option_add("*Font", ("Yu Gothic UI", 11))

    # ラジオボタンで共有する変数。初期状態は日本語＋英語。
    ocr_mode = tk.StringVar(value="ja")
    result_text = tk.StringVar()
    status = tk.StringVar(value="画像を開いてください")

    # 上段：画像取得ボタンと認識モード選択。
    frm_top = ttk.Frame(root, padding=5)
    frm_top.pack(fill=tk.X)
    ttk.Button(frm_top, text="画像を開く", command=open_image).pack(side=tk.LEFT)
    ttk.Button(
        frm_top, text="クリップボードから取得", command=open_clipboard_image
    ).pack(side=tk.LEFT, padx=5)

    rdo_ja = ttk.Radiobutton(
        frm_top, text="日本語＋英語", variable=ocr_mode, value="ja"
    )
    rdo_ja.pack(side=tk.LEFT, padx=(15, 5))
    rdo_en = ttk.Radiobutton(
        frm_top, text="英数字専用", variable=ocr_mode, value="en"
    )
    rdo_en.pack(side=tk.LEFT, padx=5)

    # 下段：認識結果と処理状態の表示。
    frm_bottom = ttk.Frame(root, padding=5)
    frm_bottom.pack(side=tk.BOTTOM, fill=tk.X)
    ttk.Label(frm_bottom, text="認識結果").pack(anchor="w")
    ttk.Entry(frm_bottom, textvariable=result_text).pack(fill=tk.X)
    ttk.Label(frm_bottom, textvariable=status).pack(anchor="w")

    # 中段：残りの領域を画像表示に使用し、内部はgridで配置する。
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
    # Canvasとスクロールバーを双方向に連動させる。
    cvs_image.configure(xscrollcommand=scr_x.set, yscrollcommand=scr_y.set)

    # 左ボタンの押下・移動・解放でROIの開始・更新・確定を行う。
    cvs_image.bind("<ButtonPress-1>", on_mouse_down)
    cvs_image.bind("<B1-Motion>", on_mouse_move)
    cvs_image.bind("<ButtonRelease-1>", on_mouse_up)

    # 通常のホイールは上下、Shift併用時は左右にスクロールする。
    cvs_image.bind("<MouseWheel>", on_mouse_wheel)
    cvs_image.bind("<Shift-MouseWheel>", on_shift_mouse_wheel)

    # イベント待ちを開始し、ウィンドウが閉じるまで操作を受け付ける。
    root.mainloop()


if __name__ == "__main__":
    main()
