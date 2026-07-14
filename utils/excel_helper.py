import os
import glob
import pandas as pd
from datetime import datetime

from config.settings import EXCEL_COLUMNS, EXPORT_DIR


def export_to_excel(data, filename=None):
    if not data:
        return None

    df = pd.DataFrame(data, columns=EXCEL_COLUMNS)
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = EXPORT_DIR / f"fb_data_{timestamp}.xlsx"

    df.to_excel(filename, index=False, engine="openpyxl")
    return filename


def merge_excel_files(input_folder_path, output_file_path=None):
    all_files = glob.glob(os.path.join(input_folder_path, "*.xlsx"))
    if not all_files:
        return "Không tìm thấy file Excel nào trong thư mục đã chọn!"

    return _merge_file_list(all_files, output_file_path)


def merge_excel_files_by_paths(file_paths, output_file_path=None):
    if not file_paths:
        return "Chưa chọn file nào!"

    return _merge_file_list(file_paths, output_file_path)


def _merge_file_list(file_list, output_file_path=None):
    df_list = []
    errors = []
    for file in file_list:
        try:
            df = pd.read_excel(file, engine="openpyxl")
            if not df.empty:
                df_list.append(df)
        except Exception as e:
            errors.append(f"Lỗi đọc file {os.path.basename(file)}: {e}")

    if not df_list:
        return "Không có dữ liệu hợp lệ để hợp nhất!"

    combined_df = pd.concat(df_list, ignore_index=True)

    # Dedup by Post ID or URL if columns exist
    for col in ["post_id", "ID bài viết (Post ID)", "url", "Đường dẫn (URL Bài viết/Reel)"]:
        if col in combined_df.columns:
            combined_df.drop_duplicates(subset=[col], keep="first", inplace=True)
            break

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = output_file_path or (EXPORT_DIR / f"merged_{timestamp}")

    # Split by media_type
    mt_col = None
    for c in ["media_type", "Loại bài viết"]:
        if c in combined_df.columns:
            mt_col = c
            break

    reel_file = Path(str(base_name).replace(".xlsx", "") + "_reels.xlsx")
    pv_file = Path(str(base_name).replace(".xlsx", "") + "_posts_videos.xlsx")

    if mt_col:
        reels_df = combined_df[combined_df[mt_col].astype(str).str.lower().str.contains("reel")]
        pv_df = combined_df[~combined_df[mt_col].astype(str).str.lower().str.contains("reel")]
    else:
        reels_df = pd.DataFrame()
        pv_df = combined_df

    out_files = []
    if not reels_df.empty:
        reels_df.to_excel(reel_file, index=False, engine="openpyxl")
        out_files.append(f"Reels: {len(reels_df)} dòng -> {reel_file}")
    if not pv_df.empty:
        pv_df.to_excel(pv_file, index=False, engine="openpyxl")
        out_files.append(f"Posts+Videos: {len(pv_df)} dòng -> {pv_file}")

    msg = f"Đã hợp nhất {len(file_list)} file, {len(combined_df)} dòng (đã loại bỏ trùng lặp).\n"
    msg += "\n".join(out_files)
    if errors:
        msg += f"\nCảnh báo: {'; '.join(errors)}"
    return msg
