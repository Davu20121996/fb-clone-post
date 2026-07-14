import asyncio
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

import customtkinter as ctk

from config.settings import EXPORT_DIR, COOKIE_DIR
from utils.cookie_manager import (
    parse_cookie_string,
    parse_cookie_json,
    save_cookies,
    load_cookies,
    list_cookies,
    delete_cookie,
    get_cookie_status,
)
from utils.excel_helper import merge_excel_files

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

FONT = ("Segoe UI", 13)
FONT_BOLD = ("Segoe UI", 13, "bold")
FONT_TITLE = ("Segoe UI", 18, "bold")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("FB Scraper Studio")
        self.geometry("1100x720")
        self.minsize(900, 600)

        self.scraper = None
        self.scrape_thread = None

        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(self, fg_color="transparent")
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        self.tab_account = self.tabview.add("Quản lý tài khoản")
        self.tab_devtools = self.tabview.add("DevTools Capture")
        self.tab_comment = self.tabview.add("Cào Comment")
        self.tab_tools = self.tabview.add("Xử lý & Xuất dữ liệu")

        self._build_account_tab()
        self._build_devtools_tab()
        self._build_comment_tab()
        self._build_tools_tab()

        self.devtools_capture = None
        self.comment_scraper = None

        # Close browsers on app exit
        self.winfo_toplevel().protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        if self.devtools_capture:
            self.devtools_capture.close_browser()
        if self.comment_scraper:
            self.comment_scraper.close_browser()
        self.winfo_toplevel().destroy()

    def _build_account_tab(self):
        self.tab_account.grid_columnconfigure(0, weight=1)
        self.tab_account.grid_rowconfigure(2, weight=1)

        input_frame = ctk.CTkFrame(self.tab_account)
        input_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10), padx=10)
        input_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(input_frame, text="Cookie:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=(10, 0)
        )
        self.cookie_entry = ctk.CTkTextbox(
            input_frame, height=80, font=FONT, wrap="word"
        )
        self.cookie_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=(10, 0))

        ctk.CTkLabel(input_frame, text="Tên gợi nhớ:", font=FONT_BOLD).grid(
            row=1, column=0, sticky="w", padx=(10, 5), pady=(10, 10)
        )
        self.name_entry = ctk.CTkEntry(input_frame, font=FONT, placeholder_text="VD: Clone 01")
        self.name_entry.grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=(10, 10))

        btn_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=2, rowspan=2, sticky="ns", padx=(0, 10))
        btn_frame.grid_rowconfigure((0, 1), weight=1)

        self.add_btn = ctk.CTkButton(
            btn_frame,
            text="Thêm Cookie",
            font=FONT_BOLD,
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._add_cookie,
            height=36,
        )
        self.add_btn.grid(row=0, column=0, sticky="ew", pady=(10, 5), padx=5)

        self.check_all_btn = ctk.CTkButton(
            btn_frame,
            text="Kiểm tra tất cả",
            font=FONT,
            fg_color="#1565c0",
            hover_color="#0d47a1",
            command=self._check_all_cookies,
            height=36,
        )
        self.check_all_btn.grid(row=1, column=0, sticky="ew", pady=(0, 10), padx=5)

        self.cookie_table = ctk.CTkScrollableFrame(
            self.tab_account, fg_color="transparent"
        )
        self.cookie_table.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))

        self._refresh_cookie_table()

    def _refresh_cookie_table(self):
        for w in self.cookie_table.winfo_children():
            w.destroy()

        accounts = list_cookies()
        if not accounts:
            ctk.CTkLabel(
                self.cookie_table, text="Chưa có tài khoản nào.", font=FONT
            ).pack(pady=20)
            return

        header = ctk.CTkFrame(self.cookie_table, fg_color="transparent")
        header.pack(fill="x", pady=(0, 5))
        header.grid_columnconfigure((0, 1, 2), weight=1, uniform="col")

        ctk.CTkLabel(header, text="Tên tài khoản", font=FONT_BOLD).grid(
            row=0, column=0, padx=5
        )
        ctk.CTkLabel(header, text="Trạng thái", font=FONT_BOLD).grid(
            row=0, column=1, padx=5
        )
        ctk.CTkLabel(header, text="Thao tác", font=FONT_BOLD).grid(
            row=0, column=2, padx=5
        )

        for acc in accounts:
            row = ctk.CTkFrame(self.cookie_table, fg_color="transparent")
            row.pack(fill="x", pady=2)
            row.grid_columnconfigure((0, 1, 2), weight=1, uniform="col")

            status = get_cookie_status(acc)

            ctk.CTkLabel(row, text=acc, font=FONT, anchor="w").grid(
                row=0, column=0, sticky="w", padx=10, pady=4
            )
            status_label = ctk.CTkLabel(
                row,
                text=status,
                font=FONT_BOLD,
                text_color="#4caf50" if status == "Live" else "#f44336",
            )
            status_label.grid(row=0, column=1, padx=5, pady=4)

            btn_frame = ctk.CTkFrame(row, fg_color="transparent")
            btn_frame.grid(row=0, column=2, padx=5, pady=2)

            ctk.CTkButton(
                btn_frame,
                text="Xoá",
                font=FONT,
                fg_color="#d32f2f",
                hover_color="#b71c1c",
                width=60,
                command=lambda a=acc: self._delete_cookie(a),
            ).pack(side="left", padx=2)

    def _add_cookie(self):
        raw = self.cookie_entry.get("1.0", "end").strip()
        name = self.name_entry.get().strip()

        if not raw:
            messagebox.showwarning("Lỗi", "Vui lòng dán Cookie vào ô nhập!")
            return
        if not name:
            messagebox.showwarning("Lỗi", "Vui lòng nhập tên gợi nhớ!")
            return

        cookies = None

        if raw.startswith("["):
            cookies = parse_cookie_json(raw)

        if not cookies:
            cookies = parse_cookie_string(raw)

        if not cookies:
            messagebox.showerror("Lỗi", "Không thể phân tích cookie. Kiểm tra định dạng!")
            return

        save_cookies(cookies, name)
        messagebox.showinfo("Thành công", f"Đã lưu cookie '{name}' thành công!")
        self.cookie_entry.delete("1.0", "end")
        self.name_entry.delete(0, "end")
        self._refresh_cookie_table()

    def _delete_cookie(self, account_name):
        if messagebox.askyesno("Xác nhận", f"Xoá cookie '{account_name}'?"):
            delete_cookie(account_name)
            self._refresh_cookie_table()

    def _check_all_cookies(self):
        self.check_all_btn.configure(state="disabled", text="Đang kiểm tra...")
        threading.Thread(target=self._do_check_all, daemon=True).start()

    def _do_check_all(self):
        accounts = list_cookies()
        for acc in accounts:
            get_cookie_status(acc)
        self.after(0, lambda: self._refresh_cookie_table())
        self.after(0, lambda: self.check_all_btn.configure(state="normal", text="Kiểm tra tất cả"))
        self.after(0, lambda: messagebox.showinfo("Hoàn tất", "Đã kiểm tra tất cả tài khoản!"))

    def _build_devtools_tab(self):
        self.tab_devtools.grid_columnconfigure(0, weight=1)
        self.tab_devtools.grid_rowconfigure(2, weight=1)

        url_frame = ctk.CTkFrame(self.tab_devtools)
        url_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        url_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(url_frame, text="URL:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )
        self.devtools_url = ctk.CTkEntry(
            url_frame, font=FONT, placeholder_text="https://www.facebook.com/search/posts/?q=..."
        )
        self.devtools_url.grid(row=0, column=1, sticky="ew", padx=5, pady=10)
        self.devtools_url.insert(0, "https://www.facebook.com/")

        ctk.CTkLabel(url_frame, text="Account:", font=FONT_BOLD).grid(
            row=0, column=2, sticky="w", padx=(10, 5), pady=10
        )
        self.devtools_account = ctk.CTkOptionMenu(
            url_frame,
            values=list_cookies() or ["Chưa có tài khoản"],
            font=FONT,
        )
        self.devtools_account.grid(row=0, column=3, sticky="ew", padx=5, pady=10)

        ctk.CTkLabel(url_frame, text="Scroll:", font=FONT_BOLD).grid(
            row=0, column=4, sticky="w", padx=(10, 5), pady=10
        )
        self.devtools_scrolls = ctk.CTkEntry(url_frame, width=60, font=FONT)
        self.devtools_scrolls.grid(row=0, column=5, sticky="ew", padx=5, pady=10)
        self.devtools_scrolls.insert(0, "15")

        btn_frame = ctk.CTkFrame(self.tab_devtools, fg_color="transparent")
        btn_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=5)
        btn_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.devtools_start_btn = ctk.CTkButton(
            btn_frame,
            text="MỞ BROWSER + CAPTURE",
            font=FONT_BOLD,
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._devtools_start,
            height=40,
        )
        self.devtools_start_btn.grid(row=0, column=0, sticky="ew", padx=5)

        self.devtools_stop_btn = ctk.CTkButton(
            btn_frame,
            text="STOP & EXPORT EXCEL",
            font=FONT_BOLD,
            fg_color="#e65100",
            hover_color="#bf360c",
            command=self._devtools_stop,
            height=40,
            state="disabled",
        )
        self.devtools_stop_btn.grid(row=0, column=1, sticky="ew", padx=5)

        ctk.CTkButton(
            btn_frame,
            text="Mở thư mục Export",
            font=FONT,
            command=lambda: self._open_folder(EXPORT_DIR),
            height=40,
        ).grid(row=0, column=2, sticky="ew", padx=5)

        log_frame = ctk.CTkFrame(self.tab_devtools)
        log_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(5, 10))
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)

        self.devtools_log = ctk.CTkTextbox(
            log_frame, font=("Consolas", 11), state="disabled"
        )
        self.devtools_log.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)

        self.devtools_capture = None

    def _devtools_log(self, msg):
        def _do():
            self.devtools_log.configure(state="normal")
            self.devtools_log.insert("end", msg + "\n")
            self.devtools_log.see("end")
            self.devtools_log.configure(state="disabled")
        self.after(0, _do)

    def _devtools_start(self):
        print("[DEBUG] _devtools_start called")
        account = self.devtools_account.get()
        if account == "Chưa có tài khoản":
            messagebox.showwarning("Lỗi", "Vui lòng thêm cookie tài khoản trước!")
            return

        cookies = load_cookies(account)
        if not cookies:
            messagebox.showerror("Lỗi", f"Không tìm thấy cookie của '{account}'!")
            return

        url = self.devtools_url.get().strip()
        if not url:
            url = "https://www.facebook.com/"

        try:
            scroll_count = int(self.devtools_scrolls.get().strip())
        except ValueError:
            scroll_count = 0

        from core.network_capture import DevToolsCapture

        # Close old browser if exists
        if self.devtools_capture:
            self.devtools_capture.close_browser()

        self.devtools_capture = DevToolsCapture(cookies=cookies, log_callback=self._devtools_log)

        self.devtools_start_btn.configure(state="disabled", text="ĐANG CAPTURE...")
        self.devtools_stop_btn.configure(state="normal")

        self.after(0, lambda: self._devtools_log("=" * 50))
        self.after(0, lambda: self._devtools_log(f"BẮT ĐẦU DEVTOOLS CAPTURE"))
        self.after(0, lambda: self._devtools_log(f"Account: {account} | URL: {url}"))

        if scroll_count > 0:
            self.after(0, lambda: self._devtools_log(f"Auto-scroll: {scroll_count} lần, sau đó scroll chậm đến khi bấm STOP"))
            self.after(0, lambda: self._devtools_log(f"Bấm STOP khi thấy đủ dữ liệu (sẽ xuất Excel + GraphQL JSON)."))
        else:
            self.after(0, lambda: self._devtools_log(f"Chế độ thủ công: bấm STOP khi kết thúc."))

        self.after(0, lambda: self._devtools_log("=" * 50))

        print(f"[DEBUG] Starting browser: {url} (scrolls={scroll_count})")
        threading.Thread(target=self._devtools_run, args=(url, scroll_count), daemon=True).start()
        print("[DEBUG] Thread started")

    def _devtools_run(self, url, scroll_count=0):
        print("[DEBUG] _devtools_run thread started")
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            print("[DEBUG] Event loop created")

            try:
                print("[DEBUG] Running capture.run()...")
                loop.run_until_complete(self.devtools_capture.run(initial_url=url, scroll_count=scroll_count))
                print("[DEBUG] capture.run() completed (stop requested)")
            except Exception as e:
                print(f"[DEBUG ERROR] capture.run() failed: {e}")
                import traceback
                traceback.print_exc()
                self.after(0, lambda: self._devtools_log(f"[ERROR] {e}"))
                return

            self.after(0, lambda: self._devtools_log("\nProcessing captured data..."))
            print("[DEBUG] Running wait_and_export()...")
            try:
                posts, filepath = loop.run_until_complete(
                    self.devtools_capture.wait_and_export()
                )
                print(f"[DEBUG] wait_and_export() done: {len(posts)} posts, file={filepath}")
            except Exception as e:
                print(f"[DEBUG ERROR] wait_and_export() failed: {e}")
                traceback.print_exc()
                self.after(0, lambda: self._devtools_log(f"[ERROR] {e}"))
                return

            self.after(0, lambda: self._devtools_log(f"\nKẾT QUẢ: {len(posts)} posts"))
            if filepath:
                self.after(0, lambda: self._devtools_log(f"EXCEL: {filepath}"))
                self.after(0, lambda: self._devtools_log(f"Raw GraphQL JSON đã lưu trong thư mục export."))
                self.after(0, lambda: messagebox.showinfo(
                    "Hoàn tất",
                    f"Đã xuất {len(posts)} posts ra Excel.\nRaw GraphQL JSON lưu trong thư mục export."
                ))
            else:
                self.after(0, lambda: self._devtools_log("KHÔNG CÓ DỮ LIỆU!"))

            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.run_until_complete(loop.shutdown_default_executor())
            except Exception:
                pass
            loop.close()
            asyncio.set_event_loop(None)
        except Exception as e:
            print(f"[DEBUG FATAL] {e}")
            traceback.print_exc()

        self.devtools_capture = None
        self.after(0, lambda: self.devtools_start_btn.configure(
            state="normal", text="MỞ BROWSER + CAPTURE"
        ))
        self.after(0, lambda: self.devtools_stop_btn.configure(
            state="disabled", text="STOP & EXPORT EXCEL"
        ))
        print("[DEBUG] _devtools_run thread ended")

    def _devtools_stop(self):
        if not self.devtools_capture:
            return
        self._devtools_log("\nĐANG DỪNG...")
        self.devtools_stop_btn.configure(state="disabled", text="ĐANG DỪNG...")
        self.devtools_capture.request_stop()

    def _build_comment_tab(self):
        self.tab_comment.grid_columnconfigure(0, weight=1)
        self.tab_comment.grid_rowconfigure(3, weight=1)

        url_frame = ctk.CTkFrame(self.tab_comment)
        url_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        url_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(url_frame, text="URL bài viết:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )
        self.comment_url = ctk.CTkEntry(
            url_frame, font=FONT, placeholder_text="https://www.facebook.com/.../posts/..."
        )
        self.comment_url.grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        ctk.CTkLabel(url_frame, text="Account:", font=FONT_BOLD).grid(
            row=0, column=2, sticky="w", padx=(10, 5), pady=10
        )
        self.comment_account = ctk.CTkOptionMenu(
            url_frame,
            values=list_cookies() or ["Chưa có tài khoản"],
            font=FONT,
        )
        self.comment_account.grid(row=0, column=3, sticky="ew", padx=5, pady=10)

        ctk.CTkLabel(url_frame, text="Lượt scroll:", font=FONT_BOLD).grid(
            row=0, column=4, sticky="w", padx=(10, 5), pady=10
        )
        self.comment_scrolls = ctk.CTkEntry(url_frame, width=60, font=FONT)
        self.comment_scrolls.grid(row=0, column=5, sticky="ew", padx=5, pady=10)
        self.comment_scrolls.insert(0, "30")

        btn_frame = ctk.CTkFrame(self.tab_comment, fg_color="transparent")
        btn_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=5)
        btn_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.comment_start_btn = ctk.CTkButton(
            btn_frame,
            text="BẮT ĐẦU CÀO COMMENT",
            font=FONT_BOLD,
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._comment_start,
            height=40,
        )
        self.comment_start_btn.grid(row=0, column=0, sticky="ew", padx=5)

        self.comment_stop_btn = ctk.CTkButton(
            btn_frame,
            text="DỪNG LẠI",
            font=FONT_BOLD,
            fg_color="#d32f2f",
            hover_color="#b71c1c",
            command=self._comment_stop,
            height=40,
            state="disabled",
        )
        self.comment_stop_btn.grid(row=0, column=1, sticky="ew", padx=5)

        ctk.CTkButton(
            btn_frame,
            text="Mở thư mục Export",
            font=FONT,
            command=lambda: self._open_folder(EXPORT_DIR),
            height=40,
        ).grid(row=0, column=2, sticky="ew", padx=5)

        log_frame = ctk.CTkFrame(self.tab_comment)
        log_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(5, 10))
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)

        self.comment_log = ctk.CTkTextbox(
            log_frame, font=("Consolas", 11), state="disabled"
        )
        self.comment_log.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)

        self.comment_scraper = None

    def _comment_log(self, msg):
        def _do():
            self.comment_log.configure(state="normal")
            self.comment_log.insert("end", msg + "\n")
            self.comment_log.see("end")
            self.comment_log.configure(state="disabled")
        self.after(0, _do)

    def _comment_start(self):
        account = self.comment_account.get()
        if account == "Chưa có tài khoản":
            messagebox.showwarning("Lỗi", "Vui lòng thêm cookie tài khoản trước!")
            return

        cookies = load_cookies(account)
        if not cookies:
            messagebox.showerror("Lỗi", f"Không tìm thấy cookie của '{account}'!")
            return

        url = self.comment_url.get().strip()
        if not url:
            messagebox.showwarning("Lỗi", "Vui lòng nhập URL bài viết Facebook!")
            return

        try:
            max_scrolls = int(self.comment_scrolls.get().strip())
        except ValueError:
            max_scrolls = 30

        from core.comment_scraper import CommentScraper

        if self.comment_scraper:
            self.comment_scraper.close_browser()

        self.comment_scraper = CommentScraper(cookies=cookies, log_callback=self._comment_log)

        self.comment_start_btn.configure(state="disabled", text="ĐANG CÀO...")
        self.comment_stop_btn.configure(state="normal")

        self._comment_log("=" * 50)
        self._comment_log(f"BẮT ĐẦU CÀO COMMENT")
        self._comment_log(f"Account: {account} | URL: {url}")
        self._comment_log(f"Tối đa {max_scrolls} lượt scroll")
        self._comment_log("=" * 50)

        threading.Thread(target=self._comment_run, args=(url, max_scrolls), daemon=True).start()

    def _comment_run(self, url, max_scrolls):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                filepath = loop.run_until_complete(
                    self.comment_scraper.run(post_url=url, max_scrolls=max_scrolls)
                )
            except Exception as e:
                self._comment_log(f"[ERROR] {e}")
                traceback.print_exc()
                return
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                    loop.run_until_complete(loop.shutdown_default_executor())
                except Exception:
                    pass
                loop.close()
                asyncio.set_event_loop(None)

            if filepath:
                self._comment_log(f"\nKẾT QUẢ: Đã xuất file -> {filepath}")
                self.after(0, lambda: messagebox.showinfo(
                    "Hoàn tất", f"Đã xuất comments ra:\n{filepath}"
                ))
            else:
                self._comment_log("\nKHÔNG CÓ DỮ LIỆU!")
        except Exception as e:
            self._comment_log(f"[FATAL] {e}")
            traceback.print_exc()

        self.comment_scraper = None
        self.after(0, lambda: self.comment_start_btn.configure(
            state="normal", text="BẮT ĐẦU CÀO COMMENT"
        ))
        self.after(0, lambda: self.comment_stop_btn.configure(
            state="disabled"
        ))

    def _comment_stop(self):
        if not self.comment_scraper:
            return
        self._comment_log("\nĐANG DỪNG...")
        self.comment_stop_btn.configure(state="disabled", text="ĐANG DỪNG...")
        self.comment_scraper.stop()

    def _build_tools_tab(self):
        self.tab_tools.grid_columnconfigure(0, weight=1)
        self.tab_tools.grid_rowconfigure(0, weight=0)
        self.tab_tools.grid_rowconfigure(1, weight=0)
        self.tab_tools.grid_rowconfigure(2, weight=1)

        # === Row 0: JSON -> Excel ===
        json_frame = ctk.CTkFrame(self.tab_tools)
        json_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        json_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(json_frame, text="GraphQL JSON -> Excel:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )

        self.json_path_var = ctk.StringVar(value="Chưa chọn file...")
        ctk.CTkEntry(
            json_frame, textvariable=self.json_path_var, font=FONT, state="readonly"
        ).grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        ctk.CTkButton(
            json_frame,
            text="Chọn file JSON",
            font=FONT,
            fg_color="#1565c0",
            hover_color="#0d47a1",
            command=self._select_json_file,
        ).grid(row=0, column=2, sticky="w", padx=5, pady=10)

        self.parse_json_btn = ctk.CTkButton(
            json_frame,
            text="PARSE -> EXCEL",
            font=FONT_BOLD,
            fg_color="#e65100",
            hover_color="#bf360c",
            command=self._parse_json_to_excel,
            height=36,
        )
        self.parse_json_btn.grid(row=0, column=3, sticky="e", padx=(5, 10), pady=10)

        # === Row 1: Merge Excel ===
        merge_frame = ctk.CTkFrame(self.tab_tools)
        merge_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=5)
        merge_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(merge_frame, text="Hợp nhất theo thư mục:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )

        self.merge_path_var = ctk.StringVar(value="Chưa chọn thư mục...")
        ctk.CTkEntry(
            merge_frame, textvariable=self.merge_path_var, font=FONT, state="readonly"
        ).grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        ctk.CTkButton(
            merge_frame,
            text="Chọn thư mục",
            font=FONT,
            fg_color="#1565c0",
            hover_color="#0d47a1",
            command=self._select_merge_folder,
        ).grid(row=0, column=2, sticky="w", padx=5, pady=10)

        ctk.CTkButton(
            merge_frame,
            text="HỢP NHẤT",
            font=FONT_BOLD,
            fg_color="#e65100",
            hover_color="#bf360c",
            command=self._do_merge,
            height=36,
        ).grid(row=0, column=3, sticky="e", padx=(5, 10), pady=10)

        # === Row 1.5: Merge specific files ===
        merge_file_frame = ctk.CTkFrame(self.tab_tools)
        merge_file_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=5)
        merge_file_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(merge_file_frame, text="Hợp nhất file cụ thể:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )

        self.merge_file_var = ctk.StringVar(value="Chưa chọn file...")
        ctk.CTkEntry(
            merge_file_frame, textvariable=self.merge_file_var, font=FONT, state="readonly"
        ).grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        ctk.CTkButton(
            merge_file_frame,
            text="Chọn file Excel",
            font=FONT,
            fg_color="#1565c0",
            hover_color="#0d47a1",
            command=self._select_merge_files,
        ).grid(row=0, column=2, sticky="w", padx=5, pady=10)

        ctk.CTkButton(
            merge_file_frame,
            text="HỢP NHẤT FILE",
            font=FONT_BOLD,
            fg_color="#e65100",
            hover_color="#bf360c",
            command=self._do_merge_files,
            height=36,
        ).grid(row=0, column=3, sticky="e", padx=(5, 10), pady=10)

        # === Row 3: So sánh Reel & Tổng hợp ===
        compare_frame = ctk.CTkFrame(self.tab_tools)
        compare_frame.grid(row=3, column=0, sticky="ew", padx=10, pady=5)
        compare_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(compare_frame, text="So sánh Reel & Tổng hợp:", font=FONT_BOLD).grid(
            row=0, column=0, sticky="w", padx=(10, 5), pady=10
        )

        self.compare_var = ctk.StringVar(value="Chưa chọn file...")
        ctk.CTkEntry(
            compare_frame, textvariable=self.compare_var, font=FONT, state="readonly"
        ).grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        ctk.CTkButton(
            compare_frame,
            text="Chọn 2 file Excel",
            font=FONT,
            fg_color="#1565c0",
            hover_color="#0d47a1",
            command=self._select_compare_files,
        ).grid(row=0, column=2, sticky="w", padx=5, pady=10)

        ctk.CTkButton(
            compare_frame,
            text="SO SÁNH & TỔNG HỢP",
            font=FONT_BOLD,
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._do_compare_and_merge,
            height=36,
        ).grid(row=0, column=3, sticky="e", padx=(5, 10), pady=10)

        # === Row 5: Log chung ===
        self.tools_log = ctk.CTkTextbox(
            self.tab_tools, font=("Consolas", 11), state="disabled"
        )
        self.tools_log.grid(row=5, column=0, sticky="nsew", padx=10, pady=(5, 10))

        # Folder buttons
        folder_frame = ctk.CTkFrame(self.tab_tools, fg_color="transparent")
        folder_frame.grid(row=5, column=0, sticky="e", padx=10, pady=(0, 10))

        ctk.CTkButton(
            folder_frame,
            text="Mở thư mục Export",
            font=FONT,
            command=lambda: self._open_folder(EXPORT_DIR),
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            folder_frame,
            text="Mở thư mục Cookie",
            font=FONT,
            command=lambda: self._open_folder(COOKIE_DIR),
        ).pack(side="left", padx=5)

    def _tools_log(self, msg):
        def _do():
            self.tools_log.configure(state="normal")
            self.tools_log.insert("end", msg + "\n")
            self.tools_log.see("end")
            self.tools_log.configure(state="disabled")
        self.after(0, _do)

    def _open_folder(self, path):
        path = Path(path)
        if path.exists():
            import subprocess
            subprocess.Popen(f'explorer "{path.resolve()}"')

    def _select_json_file(self):
        files = filedialog.askopenfilenames(
            title="Chọn file JSON GraphQL",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if files:
            self._selected_json_files = list(files)
            if len(files) == 1:
                self.json_path_var.set(str(Path(files[0]).name))
            else:
                self.json_path_var.set(f"{len(files)} files selected")

    def _parse_json_to_excel(self):
        files = getattr(self, "_selected_json_files", None)
        if not files:
            messagebox.showwarning("Lỗi", "Vui lòng chọn file JSON trước!")
            return

        self.parse_json_btn.configure(state="disabled", text="Đang xử lý...")
        threading.Thread(target=self._do_parse_json, daemon=True).start()

    def _do_parse_json(self):
        import json
        import pandas as pd
        from datetime import datetime
        from core.graphql_parser import auto_parse_all, reset_search_skip
        reset_search_skip()

        EXCEL_COLUMNS = [
            "url", "post_id", "author_name", "author_id", "caption",
            "timestamp", "reactions", "comments", "shares",
            "media_type", "video_views", "top_reactions", "module_role",
        ]

        all_posts = []
        seen_ids = set()
        errors = []

        for fp in self._selected_json_files:
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as f:
                    raw = f.read()
                posts = auto_parse_all(raw)
                fname = Path(fp).name
                self._tools_log(f"  [OK] {fname}: {len(posts)} posts")
                for p in posts:
                    pid = p.get("post_id", "")
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        p["source_file"] = fname
                        all_posts.append(p)
                    elif not pid:
                        p["source_file"] = fname
                        all_posts.append(p)
            except Exception as e:
                errors.append(f"{Path(fp).name}: {e}")
                self._tools_log(f"  [ERR] {Path(fp).name}: {e}")

        if not all_posts:
            msg = "Không có dữ liệu nào được parse!"
            self._tools_log(msg)
            self.after(0, lambda: messagebox.showwarning("Kết quả", msg))
        else:
            df = pd.DataFrame(all_posts)
            for c in EXCEL_COLUMNS:
                if c not in df.columns:
                    df[c] = ""
            df = df[EXCEL_COLUMNS + (["source_file"] if "source_file" in df.columns else [])]

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            base = EXPORT_DIR / f"fb_graphql_{ts}"

            reel_df = df[df["media_type"].astype(str).str.lower() == "reel"]
            pv_df = df[df["media_type"].astype(str).str.lower() != "reel"]

            out_files = []
            if not reel_df.empty:
                fp = str(base) + "_reels.xlsx"
                reel_df.to_excel(fp, index=False, engine="openpyxl")
                out_files.append(fp)
                self._tools_log(f"Reels: {len(reel_df)} dòng -> {fp}")
            if not pv_df.empty:
                fp = str(base) + "_posts_videos.xlsx"
                pv_df.to_excel(fp, index=False, engine="openpyxl")
                out_files.append(fp)
                self._tools_log(f"Posts+Videos: {len(pv_df)} dòng -> {fp}")

            msg = f"Đã xuất {len(df)} dòng ra:\n" + "\n".join(out_files)
            if errors:
                msg += f"\nCảnh báo: {'; '.join(errors)}"
            self.after(0, lambda: messagebox.showinfo("Hoàn tất", msg))

        self.after(0, lambda: self.parse_json_btn.configure(state="normal", text="PARSE -> EXCEL"))

    def _select_merge_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa file Excel")
        if folder:
            self.merge_path_var.set(folder)

    def _do_merge(self):
        folder = self.merge_path_var.get()
        if not folder or folder == "Chưa chọn thư mục...":
            messagebox.showwarning("Lỗi", "Vui lòng chọn thư mục chứa file Excel!")
            return

        result = merge_excel_files(folder)
        self._tools_log(result)
        messagebox.showinfo("Kết quả", result)

    def _select_merge_files(self):
        files = filedialog.askopenfilenames(
            title="Chọn file Excel cần hợp nhất",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
        )
        if files:
            self._selected_merge_files = list(files)
            if len(files) == 1:
                self.merge_file_var.set(f"1 file: {Path(files[0]).name}")
            else:
                self.merge_file_var.set(f"{len(files)} files selected")

    def _do_merge_files(self):
        files = getattr(self, "_selected_merge_files", None)
        if not files:
            messagebox.showwarning("Lỗi", "Vui lòng chọn file Excel trước!")
            return

        from utils.excel_helper import merge_excel_files_by_paths
        result = merge_excel_files_by_paths(files)
        self._tools_log(result)
        messagebox.showinfo("Kết quả", result)

    def _select_compare_files(self):
        files = filedialog.askopenfilenames(
            title="Chọn 2 file Excel cần so sánh (facebook.xlsx + tool của bạn)",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
        )
        if files:
            self._compare_files = list(files)[:2]
            names = [Path(f).name for f in self._compare_files]
            self.compare_var.set(" vs ".join(names))

    def _do_compare_and_merge(self):
        files = getattr(self, "_compare_files", None)
        if not files or len(files) < 2:
            messagebox.showwarning("Lỗi", "Vui lòng chọn đủ 2 file Excel!")
            return

        threading.Thread(target=self._do_compare_worker, daemon=True).start()

    def _do_compare_worker(self):
        import pandas as pd
        from datetime import datetime
        from config.settings import EXPORT_DIR

        try:
            self.after(0, lambda: self._tools_log("Đang xử lý tổng hợp..."))

            dfs = [pd.read_excel(fp, engine="openpyxl") for fp in self._compare_files]
            df1, df2 = dfs[0], dfs[1]

            df1['source'] = Path(self._compare_files[0]).name
            df2['source'] = Path(self._compare_files[1]).name

            result_df = pd.concat([df1, df2], ignore_index=True)

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out = EXPORT_DIR / f"tong_hop_{ts}.xlsx"
            result_df.to_excel(out, index=False, engine="openpyxl")

            msg = f"Tổng hợp: {len(df1)} + {len(df2)} = {len(result_df)} dòng\nOutput: {out}"
            self._tools_log(msg)
            self.after(0, lambda: messagebox.showinfo("Hoàn tất", msg))

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.after(0, lambda: messagebox.showerror("Lỗi", str(e)))
