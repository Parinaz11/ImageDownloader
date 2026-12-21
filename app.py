import io
import os
import queue
import re
import threading
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote
from tkinter import filedialog, messagebox

import customtkinter as ctk
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps
import shutil

ctk.set_appearance_mode('Dark')
BG = '#101522'
PANEL = '#1A2233'
BORDER = '#303B50'
ACCENT = '#7864F4'
MUTED = '#A3AFC4'
WHITE = '#F4F6FC'
MAX_BYTES = 40 * 1024 * 1024
def resource_path(name):
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / name


HEADERS = {'User-Agent': 'ImageDownloader/1.0 (image download utility)'}


def valid_url(url):
    p = urlparse(url)
    return p.scheme in ('http', 'https') and bool(p.netloc)


def read_response(session, url, limit, stop):
    with session.get(url, stream=True, timeout=(10, 25), headers=HEADERS) as r:
        r.raise_for_status()
        if int(r.headers.get('Content-Length', '0') or 0) > limit:
            raise ValueError('File exceeds size limit')
        data = bytearray()
        for chunk in r.iter_content(65536):
            if stop.is_set():
                raise InterruptedError('Cancelled')
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError('File exceeds size limit')
        return bytes(data), r.url, r.headers.get('Content-Type', '').lower()


def candidates(data, base):
    soup = BeautifulSoup(data, 'html.parser')
    tag = soup.find('base', href=True)
    if tag:
        base = urljoin(base, tag['href'])
    found = []
    for tag in soup.find_all(['img', 'source']):
        # Prefer lazy-loading attributes over placeholder src values.
        values = []
        for attr in ('data-src', 'data-original', 'data-lazy-src'):
            if tag.get(attr):
                values.append(tag[attr])
        srcset = tag.get('data-srcset') or tag.get('srcset')
        if srcset:
            options = []
            for part in srcset.split(','):
                bits = part.strip().split()
                if bits:
                    score = 1.0
                    if len(bits) > 1:
                        try:
                            score = float(bits[1].rstrip('wx'))
                        except ValueError:
                            pass
                    options.append((score, bits[0]))
            if options:
                values.insert(0, max(options, key=lambda x: x[0])[1])
        if not values and tag.name == 'img' and tag.get('src'):
            values.append(tag['src'])
        if values:
            url = urljoin(base, values[0].strip())
            if valid_url(url) and url not in found:
                found.append(url)
    return found


def save_image(data, url, folder, width, fmt, index):
    with Image.open(io.BytesIO(data)) as original:
        image = ImageOps.exif_transpose(original)
        w, h = image.size
        height = max(1, round(h * width / w))
        if width * height > 80_000_000:
            raise ValueError('Resized image exceeds 80 megapixels')
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        ext = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[fmt]
        stem = Path(unquote(urlparse(url).path)).stem or f'image_{index}'
        stem = re.sub(r'[^\w.-]+', '_', stem).strip(' ._')[:100] or f'image_{index}'
        # Avoid Windows reserved filenames and overwriting existing files.
        stem = 'img_' + stem
        path = folder / (stem + ext)
        n = 1
        while path.exists():
            path = folder / f'{stem}_{n}{ext}'
            n += 1
        if fmt == 'JPEG':
            rgba = image.convert('RGBA')
            bg = Image.new('RGB', image.size, 'white')
            bg.paste(rgba, mask=rgba.getchannel('A'))
            bg.save(path, 'JPEG', quality=95, optimize=True)
        else:
            image.save(path, fmt)
        return path.name, (w, h), (width, height)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('ImageDownloader')
        self._icon = None
        try:
            icon_path = resource_path('icon.ico')

            if icon_path.is_file():
                self.iconbitmap(default=str(icon_path))

        except Exception as e:
            print(f"Could not load application icon: {e}")
        # self._icon = None
        # try:
        #     from tkinter import PhotoImage
        #     icon_path = resource_path('icon.png')
        #     if icon_path.is_file():
        #         self._icon = PhotoImage(file=str(icon_path))
        #         self.iconphoto(True, self._icon)
        # except Exception:
        #     pass  # A missing/invalid icon must not prevent startup.
        self.geometry('980x760')
        self.minsize(800, 650)
        self.configure(fg_color=BG)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.running = False
        self.overrides = {}
        self.width_dialog = None
        self.url = ctk.StringVar()
        self.width = ctk.StringVar(value='1200')
        self.folder = ctk.StringVar(value=str(Path.home() / 'Downloads' / 'ImageDownloader'))
        self.fmt = ctk.StringVar(value='PNG')
        self.clear_folder = ctk.BooleanVar(value=False)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.build()
        self.after(100, self.poll)

    def label(self, parent, text, size=14, color=WHITE, weight='normal'):
        return ctk.CTkLabel(parent, text=text, text_color=color, font=ctk.CTkFont(family='Segoe UI', size=size, weight=weight), anchor='w')

    def field(self, parent, variable, placeholder):
        return ctk.CTkEntry(parent, textvariable=variable, placeholder_text=placeholder, height=42, corner_radius=9, fg_color=BG, border_color=BORDER, text_color=WHITE)

    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=28, pady=(22, 14))
        self.label(header, 'ImageDownloader', 29, WHITE, 'bold').pack(anchor='w')
        self.label(header, 'Download web images and resize them in one step.', 14, MUTED).pack(anchor='w')
        panel = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=16, border_width=1, border_color=BORDER)
        panel.grid(row=1, column=0, sticky='ew', padx=28, pady=(0, 14))
        panel.grid_columnconfigure(0, weight=1)
        self.label(panel, '01  /  Source URL', 15, WHITE, 'bold').grid(row=0, column=0, sticky='w', padx=18, pady=(14, 4))
        self.url_entry = self.field(panel, self.url, 'https://example.com/page or image.jpg')
        self.url_entry.grid(row=1, column=0, sticky='ew', padx=18)
        settings = ctk.CTkFrame(panel, fg_color='transparent')
        settings.grid(row=2, column=0, sticky='ew', padx=18, pady=(10, 0))
        settings.grid_columnconfigure(0, weight=1)
        settings.grid_columnconfigure(1, weight=1)
        self.label(settings, 'Width (px)', 13, MUTED).grid(row=0, column=0, sticky='w')
        self.label(settings, 'Output format', 13, MUTED).grid(row=0, column=1, sticky='w', padx=(12, 0))
        self.width_entry = self.field(settings, self.width, '1200')
        self.width_entry.grid(row=1, column=0, sticky='ew', padx=(0, 112))
        self.custom_width_btn = ctk.CTkButton(settings, text='Per image', width=102, height=42, fg_color=BORDER, hover_color='#414F68', command=self.edit_widths)
        self.custom_width_btn.grid(row=1, column=0, sticky='e')
        self.format_menu = ctk.CTkOptionMenu(settings, values=['PNG', 'JPEG', 'WEBP'], variable=self.fmt, height=42, fg_color=BG, button_color=ACCENT, button_hover_color='#6250D5', dropdown_fg_color=PANEL)
        self.format_menu.grid(row=1, column=1, sticky='ew', padx=(12, 0))
        self.label(panel, '02  /  Save folder', 15, WHITE, 'bold').grid(row=3, column=0, sticky='w', padx=18, pady=(12, 4))
        dest = ctk.CTkFrame(panel, fg_color='transparent')
        dest.grid(row=4, column=0, sticky='ew', padx=18)
        dest.grid_columnconfigure(0, weight=1)
        self.folder_entry = self.field(dest, self.folder, 'Choose output folder')
        self.folder_entry.grid(row=0, column=0, sticky='ew')
        self.browse = ctk.CTkButton(dest, text='Browse', width=90, height=42, fg_color=BORDER, hover_color='#414F68', command=self.choose_folder)
        self.browse.grid(row=0, column=1, padx=(10, 0))
        self.open_folder_btn = ctk.CTkButton(dest, text='Open folder', width=105, height=42, fg_color=BORDER, hover_color='#414F68', command=self.open_output_folder)
        self.open_folder_btn.grid(row=0, column=2, padx=(10, 0))
        self.clear_checkbox = ctk.CTkCheckBox(
            panel,
            text="Clear output folder before downloading",
            variable=self.clear_folder,
            onvalue=True,
            offvalue=False,
            checkbox_width=20,
            checkbox_height=20,
            corner_radius=5,
            border_width=2,
            fg_color=ACCENT,
            hover_color="#6250D5",
            text_color=MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=13)
        )

        self.clear_checkbox.grid(
            row=5,
            column=0,
            sticky="w",
            padx=18,
            pady=(10, 0)
        )
        actions = ctk.CTkFrame(panel, fg_color='transparent')
        actions.grid(row=6, column=0, sticky='ew', padx=18, pady=14)
        actions.grid_columnconfigure(0, weight=1)
        self.start = ctk.CTkButton(actions, text='Download & resize', height=44, fg_color=ACCENT, hover_color='#6250D5', font=ctk.CTkFont(size=15, weight='bold'), command=self.begin)
        self.start.grid(row=0, column=0, sticky='ew')
        self.cancel = ctk.CTkButton(actions, text='Cancel', width=85, height=44, fg_color=BORDER, state='disabled', command=self.stop.set)
        self.cancel.grid(row=0, column=1, padx=(10, 0))
        log = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=16, border_width=1, border_color=BORDER)
        log.grid(row=2, column=0, sticky='nsew', padx=28, pady=(0, 22))
        log.grid_columnconfigure(0, weight=1)
        log.grid_rowconfigure(3, weight=1)
        self.status = self.label(log, 'Activity  /  Ready', 15, WHITE, 'bold')
        self.status.grid(row=0, column=0, sticky='w', padx=18, pady=(12, 5))
        self.progress = ctk.CTkProgressBar(log, height=7, progress_color=ACCENT, fg_color=BG)
        self.progress.grid(row=1, column=0, sticky='ew', padx=18, pady=(0, 8))
        self.progress.set(0)
        self.log = ctk.CTkTextbox(log, fg_color=BG, text_color=MUTED, corner_radius=8, font=ctk.CTkFont(family='Consolas', size=12), height=90)
        self.log.grid(row=3, column=0, sticky='nsew', padx=18, pady=(0, 14))
        self.log.insert('end', 'Ready. Enter a page URL or a direct image URL.\n')
        self.log.configure(state='disabled')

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
            os.startfile(str(folder.resolve()))
        except (OSError, ValueError) as exc:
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

    def write(self, msg):
        self.log.configure(state='normal')
        self.log.insert('end', msg + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def busy(self, yes):
        self.running = yes
        state = 'disabled' if yes else 'normal'
        for widget in (
            self.url_entry,
            self.width_entry,
            self.folder_entry,
            self.format_menu,
            self.browse,
            self.start,
            self.custom_width_btn,
            self.clear_checkbox
        ):
        # for widget in (self.url_entry, self.width_entry, self.folder_entry, self.format_menu, self.browse, self.start, self.custom_width_btn):
            widget.configure(state=state)
        self.cancel.configure(state='normal' if yes else 'disabled')

    def begin(self):
        url = self.url.get().strip()
        if not valid_url(url):
            messagebox.showerror('Invalid URL', 'Enter a full http:// or https:// URL.')
            return
        try:
            width = int(self.width.get())
            if not 1 <= width <= 10000:
                raise ValueError()
        except ValueError:
            messagebox.showerror('Invalid width', 'Enter a width between 1 and 10000 pixels.')
            return
        if not self.folder.get().strip():
            messagebox.showerror('Save folder', 'Choose an output folder.')
            return
        folder = Path(self.folder.get().strip()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror('Save folder', str(e))
            return
        if self.clear_folder.get():
            confirmed = messagebox.askyesno(
                "Confirm folder cleanup",
                f"All files and subfolders inside:\n\n"
                f"{folder.resolve()}\n\n"
                "will be permanently deleted.\n\n"
                "Do you want to continue?",
                icon="warning"
            )

            if not confirmed:
                return

            try:
                target = folder.resolve()

                # Protect important directories.
                protected = {
                    Path.home().resolve(),
                    Path.cwd().resolve(),
                    Path(__file__).resolve().parent
                }

                if (
                    target == Path(target.anchor)
                    or any(target == p or target in p.parents
                        for p in protected)
                ):
                    messagebox.showerror(
                        "Unsafe folder",
                        "Please select a dedicated output folder."
                    )
                    return

                for item in target.iterdir():
                    if item.is_symlink():
                        item.unlink()
                    elif item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()

                self.write("Output folder cleared.")

            except OSError as e:
                messagebox.showerror(
                    "Cleanup failed",
                    f"Could not clear the output folder:\n{e}"
                )
                return
        
        self.stop.clear()
        self.busy(True)
        self.progress.set(0)
        self.status.configure(text='Activity  /  Fetching source')
        self.write('Fetching: ' + url)
        threading.Thread(target=self.worker, args=(url, folder, width, self.fmt.get(), dict(self.overrides)), daemon=True).start()

    def worker(self, url, folder, width, fmt, overrides):
        emit = lambda *event: self.events.put(event)
        ok = failed = 0
        try:
            with requests.Session() as session:
                data, final, content_type = read_response(session, url, MAX_BYTES, self.stop)
                direct = content_type.startswith('image/')
                if direct:
                    urls = [final]
                else:
                    urls = candidates(data, final)
                emit('log', f'Found {len(urls)} image URL(s).')
                for n in overrides:
                    if n > len(urls):
                        emit('log', f'Warning: image #{n} not found; override ignored.')
                for i, item in enumerate(urls, 1):
                    if self.stop.is_set():
                        break
                    try:
                        content = data if direct else read_response(session, item, MAX_BYTES, self.stop)[0]
                        name, before, after = save_image(content, item, folder, overrides.get(i, width), fmt, i)
                        ok += 1
                        emit('log', f'OK  {name}  {before[0]}x{before[1]} -> {after[0]}x{after[1]}')
                    except InterruptedError:
                        break
                    except Exception as e:
                        failed += 1
                        emit('log', f'Failed: {item} ({e})')
                    emit('progress', i / len(urls))
        except InterruptedError:
            pass
        except Exception as e:
            failed += 1
            emit('log', f'Error: {e}')
        finally:
            emit('done', ok, failed, self.stop.is_set())

    def poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == 'log':
                    self.write(event[1])
                elif event[0] == 'progress':
                    self.progress.set(event[1])
                    self.status.configure(text=f'Activity  /  {event[1]:.0%}')
                elif event[0] == 'done':
                    _, ok, failed, cancelled = event
                    self.busy(False)
                    state = 'Cancelled' if cancelled else 'Finished'
                    self.status.configure(text=f'Activity  /  {state} — {ok} saved, {failed} failed')
                    self.write(f'{state}: {ok} saved, {failed} failed.')
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def close(self):
        self.stop.set()
        self.destroy()


if __name__ == '__main__':
    App().mainloop()
