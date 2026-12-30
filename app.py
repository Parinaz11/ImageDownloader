import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import engine

ctk.set_appearance_mode('Dark')
BG = '#0F1420'
PANEL = '#19202F'
BORDER = '#323D54'
SUBTLE = '#283248'
HOVER = '#3A4662'
ACCENT = '#6C57E8'
ACCENT_HOVER = '#5A46D1'
WARN_BG = '#33291A'
WARN = '#F2C46D'
MUTED = '#A8B3C9'
WHITE = '#F4F6FC'
WEB, SAVED = 'Web address', 'Saved page'


def resource_path(name):
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / name


FONTS = {}


def font(size=13, weight='normal'):
    if (size, weight) not in FONTS:
        FONTS[size, weight] = ctk.CTkFont(family='Segoe UI', size=size, weight=weight)
    return FONTS[size, weight]


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('ImageDownloader')
        try:
            icon_path = resource_path('icon.ico')
            if icon_path.is_file():
                self.iconbitmap(default=str(icon_path))
        except Exception as e:
            print(f"Could not load application icon: {e}")
        high = self.winfo_screenheight() / self._get_window_scaling()
        self.geometry(f'1100x{int(max(600, min(690, high - 90)))}')
        self.minsize(960, 600)
        self.run_number = 0
        self.full_log = []
        self.sized = []  # (widget, height at normal size)
        self.zoom = 1.0
        self.resize_job = None
        self.last_size = None
        self.configure(fg_color=BG)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.running = False
        self.overrides = {}
        self.width_dialog = None
        self.width = ctk.StringVar(value='1200')
        self.folder = ctk.StringVar(value=str(Path.home() / 'Downloads' / 'ImageDownloader'))
        self.fmt = ctk.StringVar(value='PNG')
        self.clear_folder = ctk.BooleanVar(value=False)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.build()
        self.cover = tk.Frame(self, bg=BG)  # hides the redraw when maximizing or restoring
        self.bind('<Return>', self.on_enter)
        self.bind('<Configure>', self.on_resize, add='+')
        self.after(50, self.apply_zoom)
        self.after(100, self.poll)

    # ------------------------------------------------------------ widgets

    def label(self, parent, text, size=13, color=WHITE, weight='normal', **kw):
        return ctk.CTkLabel(parent, text=text, text_color=color, font=font(size, weight),
                            anchor='w', justify='left', **kw)

    def field(self, parent, placeholder, variable=None):
        # CustomTkinter hides placeholders when a textvariable is set.
        return self.size(ctk.CTkEntry(parent, textvariable=variable, placeholder_text=placeholder, height=42,
                                      corner_radius=8, fg_color=BG, border_color=BORDER, text_color=WHITE,
                                      font=font()), 42)

    def button(self, parent, text, command, primary=False, **kw):
        kw.setdefault('height', 40)
        kw.setdefault('font', font(13))
        return self.size(ctk.CTkButton(parent, text=text, command=command, corner_radius=8,
                                       fg_color=ACCENT if primary else SUBTLE,
                                       hover_color=ACCENT_HOVER if primary else HOVER, **kw), kw['height'])

    def size(self, widget, height):
        self.sized.append((widget, height))
        return widget

    def card(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=14)
        frame.grid_columnconfigure(0, weight=1)
        return frame

    # ------------------------------------------------------------ layout

    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        shell = self.shell = ctk.CTkFrame(self, fg_color='transparent')
        shell.grid(row=0, column=0, sticky='nsew')
        shell.grid_columnconfigure(0, weight=1, uniform='col')
        shell.grid_columnconfigure(1, weight=1, uniform='col')
        shell.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(shell, fg_color='transparent')
        header.grid(row=0, column=0, columnspan=2, sticky='ew', padx=24, pady=(16, 12))
        self.label(header, 'ImageDownloader', 24, WHITE, 'bold').pack(side='left')
        self.label(header, 'Download every image on a page, resized.', 13, MUTED).pack(side='left', padx=16, pady=(6, 0))

        left = ctk.CTkFrame(shell, fg_color='transparent')
        left.grid(row=1, column=0, sticky='nsew', padx=(24, 8), pady=(0, 20))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=2)
        left.grid_rowconfigure(1, weight=5)

        # Source
        src = self.card(left)
        src.grid(row=0, column=0, sticky='nsew')
        src.grid_rowconfigure((0, 1, 2, 4), weight=1)
        self.label(src, 'Source', 15, weight='bold').grid(row=0, column=0, sticky='w', padx=18, pady=(12, 6))
        row = ctk.CTkFrame(src, fg_color='transparent')
        row.grid(row=1, column=0, sticky='ew', padx=18)
        row.grid_columnconfigure(1, weight=1)
        self.mode = ctk.CTkSegmentedButton(row, values=[WEB, SAVED], height=42, command=self.set_mode,
                                           selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
                                           unselected_color=BG, unselected_hover_color=HOVER,
                                           fg_color=BG, font=font(12))
        self.size(self.mode, 42)
        self.mode.grid(row=0, column=0, padx=(0, 8))
        self.url_entry = self.field(row, 'https://example.com/page or image.jpg')
        self.file_entry = self.field(row, 'Choose a .html or .mhtml file')
        self.pick = self.button(row, 'Browse', self.choose_file, width=80)
        self.hint = self.label(src, '', 12, MUTED)
        self.hint.grid(row=2, column=0, sticky='w', padx=18, pady=(6, 0))
        self.original = ctk.CTkFrame(src, fg_color='transparent')
        self.original.grid_columnconfigure(0, weight=1)
        self.original_entry = self.field(self.original, 'Original page address (optional, filled in if found)')
        self.original_entry.grid(row=0, column=0, sticky='ew')
        ctk.CTkFrame(src, height=10, fg_color='transparent').grid(row=4, column=0)

        # Output
        out = self.card(left)
        out.grid(row=1, column=0, sticky='nsew', pady=12)
        out.grid_rowconfigure((0, 1, 2, 3), weight=1)
        self.label(out, 'Output', 15, weight='bold').grid(row=0, column=0, sticky='w', padx=18, pady=(12, 4))
        opts = ctk.CTkFrame(out, fg_color='transparent')
        opts.grid(row=1, column=0, sticky='ew', padx=18)
        opts.grid_columnconfigure(2, weight=1)
        opts.grid_columnconfigure(0, weight=0)
        self.label(opts, 'Width in pixels', 12, MUTED).grid(row=0, column=0, sticky='w')
        self.label(opts, 'Format', 12, MUTED).grid(row=0, column=2, sticky='w', padx=(16, 0))
        self.width_entry = self.field(opts, '1200', self.width)
        self.width_entry.configure(width=100)
        self.width_entry.grid(row=1, column=0, sticky='w')
        self.custom_width_btn = self.button(opts, 'Per image', self.edit_widths, width=110)
        self.custom_width_btn.grid(row=1, column=1, padx=(8, 0))
        self.format_menu = ctk.CTkSegmentedButton(opts, values=['PNG', 'JPEG', 'WEBP'], variable=self.fmt, height=42,
                                                  selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
                                                  unselected_color=BG, unselected_hover_color=HOVER, fg_color=BG, font=font(12))
        self.size(self.format_menu, 42)
        self.format_menu.grid(row=1, column=2, sticky='ew', padx=(16, 0))
        dest = ctk.CTkFrame(out, fg_color='transparent')
        dest.grid(row=2, column=0, sticky='ew', padx=18)
        dest.grid_columnconfigure((0, 1), weight=1, uniform='dest')
        self.label(dest, 'Save to', 12, MUTED).grid(row=0, column=0, sticky='w')
        self.folder_entry = self.field(dest, 'Choose output folder', self.folder)
        self.folder_entry.grid(row=1, column=0, columnspan=2, sticky='ew')
        self.browse = self.button(dest, 'Browse', self.choose_folder, height=38)
        self.browse.grid(row=2, column=0, sticky='ew', padx=(0, 4), pady=(8, 0))
        self.open_folder_btn = self.button(dest, 'Open folder', self.open_output_folder, height=38)
        self.open_folder_btn.grid(row=2, column=1, sticky='ew', padx=(4, 0), pady=(8, 0))
        self.clear_checkbox = ctk.CTkCheckBox(
            out, text='Empty this folder first (deletes its contents)', variable=self.clear_folder,
            checkbox_width=18, checkbox_height=18, corner_radius=4, border_width=2,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=MUTED, font=font(12))
        self.clear_checkbox.grid(row=3, column=0, sticky='w', padx=18, pady=(4, 8))

        actions = ctk.CTkFrame(left, fg_color='transparent')
        actions.grid(row=3, column=0, sticky='ew')
        actions.grid_columnconfigure(0, weight=1)
        self.start = self.button(actions, 'Download images', self.begin, primary=True, height=52, font=font(15, 'bold'))
        self.start.grid(row=0, column=0, sticky='ew')
        self.cancel = self.button(actions, 'Cancel', self.stop_now, height=52, width=90, state='disabled')
        self.cancel.grid(row=0, column=1, padx=(8, 0))

        # Activity
        log = self.card(shell)
        log.grid(row=1, column=1, sticky='nsew', padx=(8, 24), pady=(0, 20))
        log.grid_rowconfigure(3, weight=1)
        self.status = self.label(log, 'Ready', 15, weight='bold')
        self.status.grid(row=0, column=0, sticky='w', padx=18, pady=(12, 6))
        self.progress = ctk.CTkProgressBar(log, height=6, progress_color=ACCENT, fg_color=BG)
        self.progress.grid(row=1, column=0, sticky='ew', padx=18)
        self.progress.set(0)

        self.banner = ctk.CTkFrame(log, fg_color=WARN_BG, corner_radius=8)
        self.label(self.banner, 'This website blocked the app. Open the page in your browser, '
                   'scroll to the bottom, press Ctrl+S, then load that file here.', 12, WARN,
                   wraplength=320).pack(anchor='w', padx=12, pady=(10, 6))
        self.button(self.banner, 'Use a saved page', lambda: self.switch_to(SAVED), primary=True,
                    height=32).pack(anchor='w', padx=12, pady=(0, 10))

        self.log = ctk.CTkTextbox(log, fg_color=BG, text_color=MUTED, corner_radius=8,
                                  font=ctk.CTkFont(family='Consolas', size=12), wrap='word')
        self.log.grid(row=3, column=0, sticky='nsew', padx=18, pady=10)
        self.log.configure(state='disabled')
        tools = ctk.CTkFrame(log, fg_color='transparent')
        tools.grid(row=4, column=0, sticky='e', padx=18, pady=(0, 14))
        self.stop_btn = self.button(tools, 'Stop', self.stop_now, height=32, width=90, state='disabled')
        self.stop_btn.pack(side='left', padx=(0, 8))
        self.button(tools, 'Clear log', self.clear_log, height=32, width=90).pack(side='left', padx=(0, 8))
        self.button(tools, 'Copy log', self.copy_log, height=32, width=90).pack(side='left')
        self.style_log()
        self.clear_log()
        self.switch_to(WEB)

    # ------------------------------------------------------------ actions

    def switch_to(self, mode):
        if not self.running:
            self.mode.set(mode)
            self.set_mode(mode)

    def set_mode(self, mode):
        self.banner.grid_forget()
        if mode == WEB:
            self.file_entry.grid_forget()
            self.pick.grid_forget()
            self.original.grid_forget()
            self.url_entry.grid(row=0, column=1, columnspan=2, sticky='ew')
            self.hint.configure(text='Paste the address of a page or of a single image.')
        else:
            self.url_entry.grid_forget()
            self.file_entry.grid(row=0, column=1, sticky='ew')
            self.pick.grid(row=0, column=2, padx=(8, 0))
            self.original.grid(row=3, column=0, sticky='ew', padx=18, pady=(6, 0))
            self.hint.configure(text='In your browser: scroll to the bottom, then Ctrl+S, "Webpage, Complete".')

    def choose_file(self):
        path = filedialog.askopenfilename(
            title='Choose a saved page', filetypes=[('Saved web pages', '*.html *.htm *.mhtml *.mht')])
        if not path:
            return
        self.file_entry.delete(0, 'end')
        self.file_entry.insert(0, path)
        self.original_entry.delete(0, 'end')
        try:
            if not path.lower().endswith(('.mht', '.mhtml')):
                with open(path, 'rb') as f:
                    found = engine.saved_page_url(f.read(engine.MAX_BYTES))
                if found:
                    self.original_entry.insert(0, found)
        except OSError as e:
            messagebox.showerror('Saved page', f'Could not read the file.\n{e}')

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append('\n'.join(l for l in self.full_log if l != ' ').strip())

    def on_enter(self, event):
        if not self.running and event.widget.winfo_toplevel() is self:
            self.begin()

    def choose_folder(self):
        path = filedialog.askdirectory(initialdir=self.folder.get() if os.path.isdir(self.folder.get()) else str(Path.home()))
        if path:
            self.folder.set(path)

    def open_output_folder(self):
        raw = self.folder.get().strip()
        if not raw:
            messagebox.showwarning('Output folder', 'Choose an output folder first.')
            return
        try:
            folder = Path(raw).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            engine.open_folder(folder)
        except (OSError, ValueError, AttributeError) as exc:
            messagebox.showerror('Output folder', f'Could not open folder.\n{exc}')

    def edit_widths(self):
        if self.width_dialog is not None and self.width_dialog.winfo_exists():
            self.width_dialog.lift()
            return
        win = ctk.CTkToplevel(self)
        self.width_dialog = win
        win.title('Per-image widths')
        win.geometry('480x440')
        win.minsize(400, 330)
        win.configure(fg_color=BG)
        win.transient(self)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(2, weight=1)
        self.label(win, 'Per-image widths', 22, WHITE, 'bold').grid(row=0, column=0, sticky='w', padx=20, pady=(16, 3))
        self.label(win, 'Image numbers start at 1 in discovery order.', 13, MUTED).grid(row=1, column=0, sticky='w', padx=20, pady=(0, 10))
        scroll = ctk.CTkScrollableFrame(win, fg_color=PANEL, corner_radius=12)
        scroll.grid(row=2, column=0, sticky='nsew', padx=20, pady=(0, 10))
        scroll.grid_columnconfigure(0, weight=1)
        scroll.grid_columnconfigure(1, weight=1)
        self.label(scroll, 'Image #', 13, MUTED).grid(row=0, column=0, sticky='w')
        self.label(scroll, 'Width (px)', 13, MUTED).grid(row=0, column=1, sticky='w', padx=6)
        rows = []

        def add_row(number='', width=''):
            row = ctk.CTkFrame(scroll, fg_color='transparent')
            row.grid(row=len(rows)+1, column=0, columnspan=3, sticky='ew', pady=4)
            row.grid_columnconfigure((0, 1), weight=1)
            num = ctk.CTkEntry(row, placeholder_text='e.g. 1', height=34, fg_color=BG)
            val = ctk.CTkEntry(row, placeholder_text='e.g. 800', height=34, fg_color=BG)
            num.grid(row=0, column=0, sticky='ew')
            val.grid(row=0, column=1, sticky='ew', padx=6)
            num.insert(0, str(number)); val.insert(0, str(width))
            def remove():
                rows.remove((row, num, val))
                row.destroy()
                for j, (r, _, _) in enumerate(rows, 1):
                    r.grid_configure(row=j)
            ctk.CTkButton(row, text='×', width=32, height=34, fg_color=BORDER, command=remove).grid(row=0, column=2)
            rows.append((row, num, val))

        for number, width in self.overrides.items():
            add_row(number, width)
        if not rows:
            add_row()
        def save():
            result = {}
            for _, num, val in rows:
                a, b = num.get().strip(), val.get().strip()
                if not a and not b:
                    continue
                try:
                    n, w = int(a), int(b)
                    if n < 1 or not 1 <= w <= 10000 or n in result:
                        raise ValueError()
                except ValueError:
                    messagebox.showerror('Invalid values', 'Use unique image numbers ≥ 1 and widths from 1 to 10000 px.', parent=win)
                    return
                result[n] = w
            self.overrides = result
            self.custom_width_btn.configure(text=f'Per image ({len(result)})' if result else 'Per image')
            win.destroy()
        buttons = ctk.CTkFrame(win, fg_color='transparent')
        buttons.grid(row=3, column=0, sticky='ew', padx=20, pady=(0, 16))
        buttons.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(buttons, text='+ Add image', fg_color=BORDER, command=lambda: add_row()).grid(row=0, column=0, sticky='w')
        ctk.CTkButton(buttons, text='Save', fg_color=ACCENT, command=save).grid(row=0, column=1)

    def write(self, *parts, plain=None):
        """Add one log line made of (text, tags) pieces."""
        follow = self.log.yview()[1] > 0.98  # don't yank the view while reading back
        self.log.configure(state='normal')
        if self.empty_log:
            self.log.delete('1.0', 'end')
            self.empty_log = False
        for text, tags in parts:
            self.log._textbox.insert('end', text, tags)
        self.log._textbox.insert('end', '\n', parts[-1][1] if parts[-1][1] == 'run' else ())
        if follow:
            self.log.see('end')
        self.log.configure(state='disabled')
        self.full_log.append(plain or ''.join(t for t, _ in parts))

    def clear_log(self):
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        self.log._textbox.insert('end', 'Nothing yet. Each download appears here as its own numbered run.', 'dim')
        self.log.configure(state='disabled')
        self.full_log, self.empty_log = [], True

    def style_log(self):
        text = self.log._textbox  # fonts per tag need the underlying Tk widget
        px = lambda n: -round(n * self.zoom * self._get_window_scaling())
        text.tag_configure('run', font=('Segoe UI', px(14), 'bold'), foreground=WHITE, background=SUBTLE,
                           spacing1=8, spacing3=8, lmargin1=8)
        text.tag_configure('dim', font=('Segoe UI', px(12)), foreground=MUTED, lmargin1=30, lmargin2=30, spacing3=4)
        text.tag_configure('name', font=('Segoe UI', px(13)), foreground=WHITE, lmargin2=30, spacing1=6)
        text.tag_configure('ok', foreground='#6FD6A0')
        text.tag_configure('bad', foreground='#FF8F8F')
        text.tag_configure('sum', font=('Segoe UI', px(13), 'bold'), spacing1=10, spacing3=18, lmargin1=8)
        self.log.configure(font=ctk.CTkFont(family='Consolas', size=round(12 * self.zoom)))

    def on_resize(self, event=None):
        if event is None or event.widget is not self:
            return
        size = (event.width, event.height)
        if size == self.last_size:  # the window only moved
            return
        # A large instant change means maximize, restore or snap, not dragging.
        if self.last_size and max(abs(a - b) for a, b in zip(size, self.last_size)) > 150:
            self.cover.place(x=0, y=0, relwidth=1, relheight=1)
            self.cover.lift()
        self.last_size = size
        if self.resize_job:
            self.after_cancel(self.resize_job)
        self.resize_job = self.after(80, self.settle)

    def settle(self):
        self.apply_zoom()
        if self.cover.winfo_ismapped():
            self.update_idletasks()  # finish drawing underneath first
            self.resize_job = self.after(120, self.cover.place_forget)

    def apply_zoom(self):
        """Grow or shrink text and controls with the window."""
        scale = self._get_window_scaling()
        width, height = self.winfo_width() / scale, self.winfo_height() / scale
        if width < 100:  # not drawn yet
            self.after(50, self.apply_zoom)
            return
        if self.last_size is None:  # so the very first maximize is recognised
            self.last_size = (self.winfo_width(), self.winfo_height())
        zoom = round(max(0.86, min(1.5, width / 1100, height / 670)), 2)
        if zoom == self.zoom:
            return
        self.zoom = zoom
        for (size, _), shared in FONTS.items():
            shared.configure(size=round(size * zoom))
        for widget, base in self.sized:
            widget.configure(height=round(base * zoom))
        self.width_entry.configure(width=round(100 * zoom))
        self.clear_checkbox.configure(checkbox_width=round(18 * zoom), checkbox_height=round(18 * zoom))
        self.style_log()

    def busy(self, yes):
        self.running = yes
        state = 'disabled' if yes else 'normal'
        for widget in (self.mode, self.url_entry, self.file_entry, self.pick, self.original_entry,
                       self.width_entry, self.folder_entry, self.format_menu, self.browse,
                       self.start, self.custom_width_btn, self.clear_checkbox):
            widget.configure(state=state)
        for widget in (self.cancel, self.stop_btn):
            widget.configure(state='normal' if yes else 'disabled')

    def begin(self):
        if self.running:
            return
        mode = 'file' if self.mode.get() == SAVED else 'web'
        original = ''
        if mode == 'web':
            source = self.url_entry.get().strip()
            if source and '://' not in source:
                source = 'https://' + source
            if not engine.valid_url(source):
                messagebox.showerror('Web address', 'Enter a web address such as https://example.com.')
                return
        else:
            source = self.file_entry.get().strip().strip('"')
            original = self.original_entry.get().strip()
            if not Path(source).is_file():
                messagebox.showerror('Saved page', 'Choose a saved .html or .mhtml file.')
                return
            if original and not engine.valid_url(original):
                messagebox.showerror('Original address', 'Use a full https:// address, or leave it empty.')
                return
        try:
            width = int(self.width.get())
            if not 1 <= width <= 10000:
                raise ValueError()
        except ValueError:
            messagebox.showerror('Width', 'Enter a width between 1 and 10000 pixels.')
            return
        if not self.folder.get().strip():
            messagebox.showerror('Save folder', 'Choose an output folder.')
            return
        try:
            folder = Path(self.folder.get().strip()).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            folder = folder.resolve()
            clear = self.clear_folder.get()
            if clear:
                reason = engine.unsafe_to_clear(folder, source if mode == 'file' else None)
                if reason:
                    messagebox.showerror('Choose a dedicated folder', reason)
                    return
                if not messagebox.askyesno(
                        'Empty the output folder?',
                        f'All files and subfolders in:\n\n{folder}\n\nwill be permanently deleted '
                        'once the first new image is ready.', icon='warning'):
                    return
        except (OSError, ValueError, RuntimeError) as e:
            messagebox.showerror('Save folder', str(e))
            return

        job = dict(mode=mode, source=source, original_url=original, folder=folder, width=width,
                   fmt=self.fmt.get(), overrides=dict(self.overrides), clear=clear)
        # Fresh per run, so a stopped run can't report into the next one.
        self.stop, self.events = threading.Event(), queue.Queue()
        self.saved_count = 0
        self.busy(True)
        self.banner.grid_forget()
        self.progress.set(0)
        self.status.configure(text='Reading the page...')
        self.run_number += 1
        self.started = time.monotonic()
        short = Path(source).name if mode == 'file' else source
        short = short if len(short) <= 70 else short[:67] + '...'
        self.write((f'Run {self.run_number}   {time.strftime("%H:%M:%S")}', 'run'),
                   plain=f'\n=== Run {self.run_number} at {time.strftime("%H:%M:%S")} ===\nSource: {source}')
        self.write((short, 'dim'), plain=' ')
        events = self.events
        emit = lambda *event: events.put(event)
        threading.Thread(target=engine.run_job, args=(job, self.stop, emit), daemon=True).start()

    def stop_now(self):
        """Free the window at once, even if a request is still waiting on the website."""
        if not self.running:
            return
        self.stop.set()
        self.drain()  # log whatever had already finished
        if not self.running:
            return
        self.events = queue.Queue()
        self.busy(False)
        self.status.configure(text=f'Stopped: {self.saved_count} saved')
        self.write((f'Stopped: {self.saved_count} saved, {time.monotonic() - self.started:.0f} s', 'sum'))

    def poll(self):
        self.drain()
        self.after(100, self.poll)

    def drain(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == 'note':
                    self.write((event[1], 'dim'))
                elif event[0] == 'error':
                    self.write(('✕  ', ('name', 'bad')), (event[1], 'name'))
                elif event[0] == 'saved':
                    _, i, name, before, after = event
                    self.saved_count += 1
                    size = f'{before[0]}×{before[1]} to {after[0]}×{after[1]}'
                    self.write(('✓  ', ('name', 'ok')), (f'#{i}  {name}', 'name'), plain=f'Saved #{i} {name}  {size}')
                    self.write((size, 'dim'), plain=' ')
                elif event[0] == 'failed':
                    _, i, label, reason = event
                    short = label.rsplit('/', 1)[-1] or label
                    self.write(('✕  ', ('name', 'bad')), (f'#{i}  {short}', 'name'), plain=f'Failed #{i} {label}: {reason}')
                    self.write((reason, ('dim', 'bad')), plain=' ')
                elif event[0] == 'progress':
                    self.progress.set(event[1])
                    self.status.configure(text=f'Downloading, {event[1]:.0%}')
                elif event[0] == 'done':
                    _, ok, failed, cancelled, blocked = event
                    self.busy(False)
                    state = 'Cancelled' if cancelled else 'Finished'
                    self.status.configure(text=f'{state}: {ok} saved, {failed} failed')
                    self.write((f'{state}: {ok} saved, {failed} failed, {time.monotonic() - self.started:.0f} s', ('sum', 'bad' if failed else 'ok')))
                    if blocked and self.mode.get() == WEB and not cancelled:
                        self.banner.grid(row=2, column=0, sticky='ew', padx=18, pady=(10, 0))
        except queue.Empty:
            pass

    def close(self):
        self.stop.set()
        self.destroy()


if __name__ == '__main__':
    App().mainloop()